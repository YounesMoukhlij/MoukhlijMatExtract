# mme/ranking/exporters.py
"""Writing the ranking down: the tables one opens (CSV, a workbook) and the whole of it for a
program (JSON).

    top_materials.csv    the materials that pass, best first
    all_materials.csv    every material with its class, the rejected ones too
    values.csv           every value behind them (activation energy, or conductivity), with its own class and where
                         it was read
    selection.xlsx       the three tables and the rule, in one workbook
    selection.json       everything, nested: each material with its values

Every cell is answered: what the database does not say is "not reported", a material with nothing
to check says "ok". A file is written beside its place and moved onto it when complete, so that an
interrupted run never leaves half a table."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from mme.extraction import safefile
from . import loader
from .about import NAME, VERSION
from .criteria import ACTIVATION_ENERGY, POLICIES, Quantity
from .models import NOT_REPORTED, Measurement, RankedMaterial, Selection, component_word
from .palette import REJECTED, class_colours, ink_on

SEPARATOR = " | "  # between the several answers of one cell, as in the database


def tally(answers: Iterable[str]) -> str:
    """What several values say of one thing: the answer when they agree, otherwise each answer
    with how many give it — "simulation (2) | experimental (1)"."""
    counts = Counter(answer for answer in answers if answer != NOT_REPORTED)
    if not counts:
        return NOT_REPORTED
    if len(counts) == 1:
        return next(iter(counts))
    return SEPARATOR.join(f"{answer} ({count})" for answer, count in
                          sorted(counts.items(), key=lambda item: (-item[1], item[0])))


# The family of a material 3 · Classification has not classified (no classification yet, or a database changed since).
NOT_CLASSIFIED = "not classified (run 3 · Classification)"


def structures(values: Iterable[Measurement]) -> str:
    """Every structure label the values carry, the most frequent first."""
    counts = Counter(label.strip() for value in values if value.structure != NOT_REPORTED
                     for label in value.structure.split("|") if label.strip())
    return SEPARATOR.join(sorted(counts, key=lambda label: (-counts[label], label))) or NOT_REPORTED


def material_row(material: RankedMaterial, quantity: Quantity = ACTIVATION_ENERGY) -> dict[str, Any]:
    """A material as one line of a table (its value under the quantity's columns: activation_energy_eV, Ea_min_eV …
    or ionic_conductivity_S_cm, sigma_min_S_cm …)."""
    values, evidence = material.values, material.evidence
    return {
        "rank": material.rank,
        "material": material.material,
        "class": material.energy_class.name,
        quantity.column: material.energy_eV,
        quantity.min_column: material.energy_min_eV,
        quantity.max_column: material.energy_max_eV,
        "n_values": len(values),
        "n_papers": len(material.papers),
        "class_of_values": SEPARATOR.join(f"{name} {count}" for name, count in material.votes),
        "rank_95": rank_interval(material),
        "p_top10": ONE_VALUE if len(values) == 1 else "not computed" if material.p_top is None else material.p_top,
        "evidence": material.evidence_tier,
        "verified": f"{material.verified} of {len(values)}",
        "checks": SEPARATOR.join(material.checks) or "ok",
        "confidence": material.confidence,
        "structure": structures(values),
        "crystal_family": tally(v.crystal_family or NOT_CLASSIFIED for v in values),
        "chemical_family": tally(v.chemical_family or NOT_CLASSIFIED for v in values),
        "data_origin": tally(v.data_origin for v in values),
        "transport_component": tally(v.transport_component for v in values),
        "attribution": tally(v.attribution for v in values),
        "temperature": tally(v.temperature for v in values),
        "papers": SEPARATOR.join(dict.fromkeys(v.paper_id for v in values)),
        "articles": SEPARATOR.join(dict.fromkeys(v.paper_title for v in values)),
        "source_paper": evidence.paper_id,
        "source_title": evidence.paper_title,
        "source_page": evidence.page,
        "source_sentence": evidence.sentence,
    }


def value_row(material: RankedMaterial, value: Measurement, selection: Selection) -> dict[str, Any]:
    """One value as one line of a table, under the material it counts for."""
    return {
        "rank": material.rank,
        "material": material.material,
        "material_class": material.energy_class.name,
        selection.quantity.column: value.energy_eV,
        "value_class": selection.criteria.classify(value.energy_eV).name,
        "reported_as": value.reported_as,
        "material_formula": value.material,
        "structure": value.structure,
        "crystal_family": value.crystal_family or NOT_CLASSIFIED,
        "chemical_family": value.chemical_family or NOT_CLASSIFIED,
        "temperature": value.temperature,
        "pressure": value.pressure,
        "data_origin": value.data_origin,
        "transport_component": value.transport_component,
        "attribution": value.attribution,
        "confidence": value.confidence,
        "paper_id": value.paper_id,
        "title": value.paper_title,
        "doi": value.doi,
        "year": value.year,
        "extracted_from": value.extracted_from,
        "page": value.page,
        "source": value.source,
        "section": value.section,
        "database": value.database,
        "sentence": value.sentence,
        "value_id": value.value_id,
        "verification": value.verification or "not checked",
        "arrhenius_check": value.arrhenius_text or "not checkable",
        "physics_check": value.physics or "nothing against it",
        "temperature_assumed": "yes" if value.temperature_assumed else "no",
    }


ONE_VALUE = "one value"


def rank_interval(material: RankedMaterial) -> str:
    """The 95 % interval of a material's rank over the resamplings: "3–7"; "" when none was made; "one value" for a
    material that rests on a single one, whose rank has no known uncertainty."""
    if len(material.values) == 1:
        return ONE_VALUE
    if not material.rank_high:
        return ""
    return str(material.rank_low) if material.rank_low == material.rank_high else \
        f"{material.rank_low}–{material.rank_high}"


def material_rows(materials: Iterable[RankedMaterial], quantity: Quantity = ACTIVATION_ENERGY) -> list[dict[str, Any]]:
    return [material_row(material, quantity) for material in materials]


def value_rows(selection: Selection) -> list[dict[str, Any]]:
    return [value_row(material, value, selection) for material in selection.materials for value in material.values]


def rule_rows(selection: Selection) -> list[tuple[str, Any]]:
    """What the ranking was made with and from, as (what, answer) lines."""
    criteria, q = selection.criteria, selection.quantity
    rows: list[tuple[str, Any]] = [(c.name, f"{c.rule} — {_count(selection.count(c), 'material')}")
                                   for c in criteria.classes]
    rows += [("Ranked by", f"{q.name} ({q.unit}), " + ("the highest first" if q.higher_is_better else "the lowest first"))]
    if selection.mobile_ion:
        rows += [("Mobile ion", f"{selection.mobile_ion} only: each conducting ion is ranked apart")]
    if q.higher_is_better:
        rows += [("Temperature", f"room temperature only: {criteria.room_temperature_text()}, or stated (or, with no "
                                 "temperature given, assumed) to be room temperature")]
    rows += [
        (f"{q.symbol} of a material", f"{selection.policy}: {POLICIES[selection.policy]}"),
        ("One material is", "one phase of a composition" if selection.by_phase else "one composition, whatever its phase"),
        ("Values taking part", f"{selection.filters.describe()} ({selection.values_used} of {selection.values_read})"),
        ("Borderline", f"within {criteria.borderline_margin:g} {q.margin_unit}{'' if q.margin_unit == 'eV' or criteria.borderline_margin == 1 else 's'} of a limit"),
        ("Low confidence", f"mean confidence of the values below {criteria.low_confidence:g}"),
        ("Rank intervals", f"95 % interval of each rank over {selection.bootstrap} resamplings of the values (seed "
                           f"{selection.seed}); p_top10: the share of them that put a material in the top "
                           f"{selection.top_n}; evidence A: 3 values or more from 2 papers or more, B: 2 values or "
                           "more, C: a single value" if selection.bootstrap else "not computed"),
        ("Criteria file", criteria.source),
    ]
    rows += [(f"Read from {report.path}", loader.describe(report)) for report in selection.databases]
    rows += [("Note", note) for note in selection.notes]
    rows += [("Written", selection.generated_at), ("Program", f"{NAME} {VERSION}")]
    return rows


def payload(selection: Selection) -> dict[str, Any]:
    """The whole ranking as plain data: what selection.json holds and what the report draws."""
    criteria, q = selection.criteria, selection.quantity

    def edges(c) -> dict[str, Any]:
        """Where a class starts and ends (None: open), in the unit of the quantity — and, for an activation energy,
        under the names earlier versions gave them."""
        start, end = c.lower, None if math.isinf(c.below) else c.below
        return {"from": start, "below": end, **({"from_eV": start, "below_eV": end} if q is ACTIVATION_ENERGY else {})}

    return {
        "program": {"name": NAME, "version": VERSION},
        "generated_at": selection.generated_at,
        "quantity": {"key": q.key, "name": q.name, "plural": q.plural, "symbol": q.symbol, "unit": q.unit,
                     "column": q.column, "min_column": q.min_column, "max_column": q.max_column,
                     "higher_is_better": q.higher_is_better, "log": q.log},
        "criteria": {
            "unit": q.unit, "file": criteria.source,
            "classes": [{"name": c.name, "rule": c.rule, **edges(c), "accepted": c.accepted,
                         "materials": selection.count(c)} for c in criteria.classes],
            "policy": selection.policy, "policy_meaning": POLICIES[selection.policy],
            f"borderline_margin_{'eV' if q is ACTIVATION_ENERGY else 'decades'}": criteria.borderline_margin,
            "low_confidence": criteria.low_confidence,
            **({"room_temperature_C": list(criteria.room_temperature_C)} if q.higher_is_better else {}),
        },
        "one_material_is": "phase" if selection.by_phase else "composition",
        "filters": {"description": selection.filters.describe(), **asdict(selection.filters)},
        "databases": [{**asdict(report), "summary": loader.describe(report)} for report in selection.databases],
        "notes": list(selection.notes),
        "summary": {"materials": len(selection.materials), "top_materials": len(selection.top),
                    "rejected": len(selection.rejected), "values_read": selection.values_read,
                    "values_used": selection.values_used, "papers": selection.papers_used},
        "materials": [{**material_row(material, q), "accepted": material.accepted, "checks": list(material.checks),
                       "rank_low": material.rank_low, "rank_high": material.rank_high,
                       "class_of_values": dict(material.votes),
                       "papers": list(dict.fromkeys(value.paper_id for value in material.values)),
                       "values": [_without(value_row(material, value, selection), "rank", "material", "material_class")
                                  for value in material.values]}
                      for material in selection.materials],
    }


def write_csv(selection: Selection, out_dir: Path, top: int | None = None) -> list[Path]:
    """The three tables as CSV files (UTF-8 with the mark Excel needs to read them right)."""
    q = selection.quantity
    tables = {
        "top_materials.csv": material_rows(selection.top[:top], q),
        "all_materials.csv": material_rows(selection.materials, q),
        "values.csv": value_rows(selection),
    }
    headers = {"top_materials.csv": material_columns(q), "all_materials.csv": material_columns(q),
               "values.csv": value_columns(q)}
    written = []
    for name, rows in tables.items():
        def save(path: Path, rows: list[dict[str, Any]] = rows, columns: Sequence[str] = headers[name]) -> None:
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        written.append(write_file(out_dir / name, save))
    return written


SUMMARY_COLUMNS = ("mobile_ion", "component", "materials", "superionic", "performant", "acceptable", "rejected", "best_material",
                   "best_Ea_eV", "best_class", "best_article", "values", "papers", "folder")


def summary_columns(quantity: Quantity = ACTIVATION_ENERGY) -> tuple[str, ...]:
    return tuple(quantity.best_column if c == "best_Ea_eV" else c for c in SUMMARY_COLUMNS)


def summary_row(component: str, selection: Selection, folder: str) -> dict[str, Any]:
    """One line of summary.csv: the ranking of an ion and a component in a few numbers, and its best material."""
    counts = {c.name.casefold(): selection.count(c) for c in selection.criteria.classes}
    best = selection.materials[0] if selection.materials else None
    q = selection.quantity
    none = f"no {q.name} of this component"
    return {
        "mobile_ion": selection.mobile_ion or "every ion",
        "component": component_word(selection.component or component), "materials": len(selection.materials),
        **{name: counts.get(name, 0) for name in ("superionic", "performant", "acceptable", "rejected")},
        "best_material": best.material if best else none,
        q.best_column: best.energy_eV if best else none,
        "best_class": best.energy_class.name if best else none,
        "best_article": best.evidence.paper_title if best else none,
        "values": selection.values_used, "papers": selection.papers_used,
        "folder": folder if best else "not written (nothing to rank)",
    }


def write_summary(selections: dict[str, Selection], out_dir: Path) -> Path:
    """summary.csv: the rankings of the ions and the components side by side."""
    rows = [summary_row(key, selection, f"{key}/") for key, selection in selections.items()]
    first = next(iter(selections.values()), None)
    columns = summary_columns(first.quantity if first is not None else ACTIVATION_ENERGY)

    def save(path: Path) -> None:
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
    return write_file(out_dir / "summary.csv", save)


def write_json(selection: Selection, out_dir: Path) -> Path:
    def save(path: Path) -> None:
        path.write_text(json.dumps(payload(selection), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return write_file(out_dir / "selection.json", save)


def write_xlsx(selection: Selection, out_dir: Path, top: int | None = None) -> Path:
    """The workbook: the materials that pass, all of them, every value, and the rule. Raises
    ImportError when openpyxl is not installed (the other files do not need it)."""
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    criteria = selection.criteria
    colours = dict(zip((c.name for c in criteria.classes), class_colours(len(criteria.classes) - 1) + [REJECTED]))
    header_font, header_fill = Font(bold=True), PatternFill("solid", fgColor="F0EFEC")
    header_border = Border(bottom=Side(style="thin", color="C3C2B7"))

    def put(page: Any, line: int, index: int, answer: Any) -> Any:
        """A cell holding the answer as it is: a sentence of a PDF can carry characters a
        workbook refuses, or begin with "=", which a workbook would take for a formula."""
        cell = page.cell(row=line, column=index)
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", answer) if isinstance(answer, str) else answer
        if isinstance(answer, str) and answer.startswith("="):
            cell.data_type = "s"
        return cell

    def sheet(title: str, columns: Sequence[str], rows: list[dict[str, Any]], class_columns: Sequence[str]) -> None:
        page = workbook.create_sheet(title)
        for index, column in enumerate(columns, start=1):
            head = put(page, 1, index, column)
            head.font, head.fill, head.border = header_font, header_fill, header_border
            cells = [put(page, line, index, row[column]) for line, row in enumerate(rows, start=2)]
            longest = max([len(column)] + [len(str(cell.value)) for cell in cells])
            page.column_dimensions[get_column_letter(index)].width = min(max(longest + 2, 9), 60)
            for cell in cells:
                if column in class_columns:
                    colour = colours[cell.value]
                    cell.fill = PatternFill("solid", fgColor=colour[1:].upper())
                    cell.font = Font(bold=True, color=ink_on(colour)[1:].upper())
                    cell.alignment = Alignment(horizontal="center")
                elif column.endswith("_eV"):
                    cell.number_format = "0.000"
                elif column.endswith("_S_cm"):
                    cell.number_format = "0.00E+00"
                elif column == "confidence":
                    cell.number_format = "0.00"
        page.freeze_panes = "C2"  # the header, the rank and the material stay in sight
        page.auto_filter.ref = page.dimensions

    workbook = Workbook()
    workbook.remove(workbook.active)
    q = selection.quantity
    sheet("Top materials", material_columns(q), material_rows(selection.top[:top], q), ("class",))
    sheet("All materials", material_columns(q), material_rows(selection.materials, q), ("class",))
    sheet("Values", value_columns(q), value_rows(selection), ("material_class", "value_class"))

    about = workbook.create_sheet("Rule")
    put(about, 1, 1, f"Selection of the top materials by {q.name}").font = Font(bold=True, size=13)
    for line, (what, answer) in enumerate(rule_rows(selection), start=3):
        label = put(about, line, 1, what)
        put(about, line, 2, answer)
        label.font = header_font
        if what in colours:
            label.fill = PatternFill("solid", fgColor=colours[what][1:].upper())
            label.font = Font(bold=True, color=ink_on(colours[what])[1:].upper())
    about.column_dimensions["A"].width, about.column_dimensions["B"].width = 28, 110

    return write_file(out_dir / "selection.xlsx", lambda path: workbook.save(path))


def write_file(path: Path, save: Callable[[Path], None]) -> Path:
    """Writes a file whole or not at all: beside its place first, then onto it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f".{path.name}.part")
    try:
        save(draft)
        safefile.replace(draft, path)
    except PermissionError:
        raise PermissionError(f"{path} cannot be written — is it open in another program? "
                              f"Close it and run again.") from None
    finally:
        draft.unlink(missing_ok=True)
    return path


def _without(row: dict[str, Any], *columns: str) -> dict[str, Any]:
    return {column: answer for column, answer in row.items() if column not in columns}


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


_MATERIAL_COLUMNS = (
    "rank", "material", "class", "activation_energy_eV", "Ea_min_eV", "Ea_max_eV", "n_values", "n_papers",
    "class_of_values", "rank_95", "p_top10", "evidence", "verified", "checks", "confidence", "structure",
    "crystal_family", "chemical_family", "data_origin", "transport_component", "attribution",
    "temperature", "papers", "articles", "source_paper", "source_title", "source_page", "source_sentence")
_VALUE_COLUMNS = (
    "rank", "material", "material_class", "activation_energy_eV", "value_class", "reported_as", "material_formula",
    "structure", "crystal_family", "chemical_family", "temperature", "pressure", "data_origin", "transport_component",
    "attribution", "confidence",
    "paper_id", "title", "doi", "year", "extracted_from", "page", "source", "section", "database", "sentence",
    "value_id", "verification", "arrhenius_check", "physics_check")


def material_columns(quantity: Quantity = ACTIVATION_ENERGY) -> tuple[str, ...]:
    """The columns of top_materials.csv and all_materials.csv, under the names of the quantity ranked."""
    names = {"activation_energy_eV": quantity.column, "Ea_min_eV": quantity.min_column, "Ea_max_eV": quantity.max_column}
    return tuple(names.get(c, c) for c in _MATERIAL_COLUMNS)


def value_columns(quantity: Quantity = ACTIVATION_ENERGY) -> tuple[str, ...]:
    """The columns of values.csv. A conductivity has no Arrhenius cross-check (that is of activation energies), and
    says whether its room temperature was assumed."""
    if quantity is ACTIVATION_ENERGY:
        return _VALUE_COLUMNS
    return tuple(quantity.column if c == "activation_energy_eV" else c for c in _VALUE_COLUMNS
                 if c != "arrhenius_check") + ("temperature_assumed",)
