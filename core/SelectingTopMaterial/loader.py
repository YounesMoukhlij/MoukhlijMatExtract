# SelectingTopMaterial/loader.py
"""Reading the activation energies — or, for a ranking by ionic conductivity, the conductivities at room temperature —
back from the results folders MoukhlijMatExtract writes (LocalExtraction/local_output/ and WebScraping/web_output/).

Only the files are read — activation_energy.csv (ionic_conductivity.csv), and papers.csv beside it for titles and DOIs —
never the code that wrote them, so the selection keeps working whatever the extraction becomes,
and nothing here can change a database. A folder written by an earlier version has other columns
(source_type for extracted_from, no n_assumed): what a row does not say is left "not reported"."""

from __future__ import annotations

import csv
import json
import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import replace
from pathlib import Path

from LocalExtraction.conditions import condition, shown
from LocalExtraction.exporter import article_title
from LocalExtraction.species import recorded_ion

from .criteria import ACTIVATION_ENERGY, QUANTITIES, Quantity
from .models import NOT_REPORTED, DatabaseReport, Measurement

# The results folders of a project, from its root, in the order they are trusted when two of them
# hold the same paper: the local articles, then the ones fetched from the web.
KNOWN_DATABASES = ("LocalExtraction/local_output", "WebScraping/web_output")
TABLE, PAPERS, UNASSIGNED = "activation_energy.csv", "papers.csv", "unassigned_values.csv"
PENDING = "rebuild_pending.json"  # left by an extraction while it rebuilds the database, removed at its end

_FORMULA_COLUMNS = ("material_formula", "normalized_formula", "formula", "material")
_ENERGY_COLUMNS = ACTIVATION_ENERGY.columns
TABLES = tuple(q.table for q in QUANTITIES.values())  # a folder holding one of them is a database: never written into
_MISSING = {"", "none", "nan", "null", "n/a", "na", "unspecified", "unknown"}
_DEFAULT_CONFIDENCE = 0.5

_ELEMENTS = frozenset(
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y "
    "Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re "
    "Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg "
    "Cn Nh Fl Mc Lv Ts Og".split())
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")

_CRYSTAL_SYSTEMS = ("cubic", "tetragonal", "orthorhombic", "monoclinic", "hexagonal", "trigonal",
                    "rhombohedral", "triclinic")
_DISORDERED = ("amorphous", "glass-ceramic", "glass", "glassy")
_GREEK = {"α": "α", "alpha": "α", "β": "β", "ꞵ": "β", "beta": "β", "γ": "γ", "gamma": "γ", "δ": "δ", "delta": "δ"}
# How the extraction names a doped sample whose composition the paper does not write (LocalExtraction/chemistry.py).
_DOPED = re.compile(r"\s*(?:(\d+(?:\.\d+)?\s?(?:(?:at|mol)\s?)?%)\s+)?([A-Z][a-z]?(?:\s?[-,/]\s?[A-Z][a-z]?)*)[-\s]"
                    r"(?:co-?)?(?:doped|substituted|stabili[sz]ed)\s")
_GREEK_PHASE = re.compile(rf"({'|'.join(_GREEK)})(?:[\s\-−‐–]*(?:phase|form|type|polymorph))?", re.IGNORECASE)


def _quantity(quantity: str | Quantity) -> Quantity:
    return quantity if isinstance(quantity, Quantity) else QUANTITIES[quantity]


def is_database(folder: Path) -> bool:
    """Whether a folder is a database of MoukhlijMatExtract (it holds one of the tables a ranking reads)."""
    return any((Path(folder) / table).exists() for table in TABLES)


def discover(project_root: Path, quantity: str | Quantity = ACTIVATION_ENERGY) -> list[Path]:
    """The results folders of a project that hold activation energies (or the quantity named)."""
    table = _quantity(quantity).table
    return [project_root / name for name in KNOWN_DATABASES if (project_root / name / table).is_file()]


def job_databases(project_root: Path, quantity: str | Quantity = ACTIVATION_ENERGY) -> list[Path]:
    """The databases of the web jobs other than the default one (WebScraping/web_output_<job>, one per job file),
    those that hold activation energies (or the quantity named)."""
    folder = Path(project_root) / "WebScraping"
    if not folder.is_dir():
        return []
    table = _quantity(quantity).table
    return sorted(p for p in folder.glob("web_output_*") if p.is_dir() and (p / table).is_file())


def polymorph(structure: str) -> str:
    """The phase a structure names — "cubic | garnet" → "cubic", "β-phase" → "β-phase" — and
    nothing when it only names a family (garnet, NASICON): two phases of one composition are two
    materials to whoever asks for them apart, a family is not."""
    for label in (part.strip() for part in structure.split("|")):
        lowered = label.casefold()
        if lowered in _CRYSTAL_SYSTEMS or lowered in _DISORDERED:
            return lowered
        greek = _GREEK_PHASE.fullmatch(label)
        if greek:
            return f"{_GREEK[greek.group(1).casefold()]}-phase"
    return ""


def doping(formula: str) -> tuple[tuple[str, ...], str]:
    """The dopants a sample is named with, and their amount when the paper writes it: "Ta-Al-doped Li7La3Zr2O12" →
    (("Al", "Ta"), ""), "12.5% Zr-doped LiTaSiO5" → (("Zr",), "12.5%"). Nothing for a plain formula."""
    named = _DOPED.match(formula)
    if not named:
        return (), ""
    return tuple(sorted(set(re.findall(r"[A-Z][a-z]?", named.group(2))))), "".join((named.group(1) or "").split())


def material_key(formula: str, composition: str = "") -> tuple[str, tuple[str, ...]]:
    """What makes two rows the same material, and the elements it is made of: the composition
    when the database gives it — Li1.3Al0.3Ti1.7(PO4)3 and Li1.3Ti1.7Al0.3(PO4)3 are one
    material — otherwise the formula as it is spelled.

    The composition of a sample named after its parent ("Ga-doped Li7La3Zr2O12") is the parent's: the dopant is added
    to it ("La3 Li7 O12 Zr2 + Ga"), so that it is never taken for the undoped compound."""
    try:
        amounts = json.loads(composition) if composition else None
    except ValueError:
        amounts = None
    if isinstance(amounts, dict) and amounts:
        parts = []
        for element, amount in sorted(amounts.items()):
            if isinstance(amount, (int, float)) and not isinstance(amount, bool):
                parts.append(f"{element}{round(float(amount), 4):g}")
            else:  # a variable composition: Na1-xLa1-xZrxCl4 has "1-x" of Na
                parts.append(f"{element}[{''.join(str(amount).split())}]")
        dopants, share = doping(formula)
        added = f" + {f'{share} ' if share else ''}{'-'.join(dopants)}" if dopants else ""
        return " ".join(parts) + added, tuple(sorted({*amounts, *dopants}))
    spelled = "".join(formula.translate(_SUBSCRIPTS).split())
    elements = sorted({symbol for symbol in re.findall(r"[A-Z][a-z]?", spelled) if symbol in _ELEMENTS})
    return f"formula:{spelled}", tuple(elements)


def load(databases: Sequence[Path], root: Path | None = None, verifications: Path | None = None,
         quantity: str | Quantity = ACTIVATION_ENERGY,
         room_temperature=None, classes=None) -> tuple[list[Measurement], list[DatabaseReport]]:
    """Every activation energy of the folders — or every ionic conductivity at room temperature (`quantity`;
    `room_temperature`: whether a temperature in K is one, Criteria.at_room_temperature) — each paper counted once.
    The activation energies a person read from the Arrhenius plots of a database (LocalExtraction.digitize) take part
    too, where the paper prints none for that material. An activation energy is taken as a person checked it: a value marked wrong
    takes no part, a corrected one takes part as corrected (LocalExtraction.verification; `verifications`: the folder
    holding the checks, ~/MoukhlijMatExtract by default). Each value also carries its Arrhenius cross-check.

    A paper that several folders hold — an earlier copy of a database, or an article that sits in
    LocalExtraction/papers/ and was fetched from the web as well — is read from the first
    folder that has it, so that one result never weighs twice in a ranking.

    `classes` (a Classification.link.Link): each value takes the crystal and chemical family 3 · Classification gave
    its material; a class folder of the classification carries them in its own columns."""
    values: list[Measurement] = []
    reports: list[DatabaseReport] = []
    claimed: dict[str, str] = {}  # paper → the folder its values are taken from
    for path in databases:
        found, report, covered = _load_database(Path(path), root, claimed, verifications, _quantity(quantity),
                                                room_temperature, classes)
        values.extend(found)
        reports.append(report)
        for paper in covered:
            claimed.setdefault(paper, report.name)
    return values, reports


def _load_database(path: Path, root: Path | None, claimed: dict[str, str], verifications: Path | None = None,
                   quantity: Quantity = ACTIVATION_ENERGY,
                   room_temperature=None, classes=None) -> tuple[list[Measurement], DatabaseReport, set[str]]:
    table = path if path.is_file() else path / quantity.table
    folder = table.parent
    report = DatabaseReport(name=folder.name or str(folder), path=_shown(folder, root), quantity=quantity.key)
    if not folder.is_dir():
        return [], replace(report, problem="folder not found"), set()
    try:
        rows = _read(table)
    except FileNotFoundError:
        why = "its rebuild is not finished — run that part again" if (folder / PENDING).exists() else \
            f"no {quantity.table} in it — run the extraction first"
        return [], replace(report, problem=why), set()
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        return [], replace(report, problem=f"{table.name} cannot be read ({error})"), set()

    columns = set(rows[0]) if rows else set()
    if rows and not (columns & set(_FORMULA_COLUMNS) and columns & set(quantity.columns)):
        return [], replace(report, rows=len(rows),
                           problem=f"{table.name} has no {_FORMULA_COLUMNS[0]} / {quantity.columns[0]} column"), set()

    papers = _papers(folder)
    covered = {about["key"] for about in papers.values()}
    kept: dict[tuple, Measurement] = {}
    already_read = repeated = unreadable = marked_wrong = other_temperature = 0
    from LocalExtraction import digitize
    from LocalExtraction.arrhenius import NOT_CHECKABLE, cross_check, kelvin
    from LocalExtraction.verification import Verifications, apply, of_table, row_id
    prop = of_table(quantity.table)
    energy = quantity is ACTIVATION_ENERGY
    # Read by hand from an Arrhenius plot (the Verify tab): after the printed values, which come first.
    digitized = digitize.values(folder, verifications) if energy else []
    checked = Verifications.of(folder, verifications, prop)  # the checks by hand (the Verify tab)
    arrhenius = cross_check(folder) if energy else {}
    for row in [*rows, *digitized]:
        identity = row_id(row, prop)
        verdict = checked.get(identity)
        row = apply(row, verdict)
        if row is None:  # marked wrong by a person
            marked_wrong += 1
            continue
        value = _measurement(row, papers, report.name, quantity)
        if value is None:
            unreadable += 1
            continue
        crystal, chemical = families_of(row, folder.name, classes)
        if crystal or chemical:
            value = replace(value, crystal_family=crystal, chemical_family=chemical)
        if not energy:  # a conductivity: at room temperature only
            temperature, assumed = kelvin(condition(row)[0])
            assumed = assumed or condition(row)[1]
            if temperature is None or not (assumed or room_temperature is None or room_temperature(temperature)):
                other_temperature += 1
                continue
            value = replace(value, temperature_assumed=condition(row)[1])
        test = arrhenius.get(identity)
        if test is not None and abs(test.reported_eV - value.energy_eV) > 1e-9:  # a corrected number: judged anew
            test = test.against(value.energy_eV)
        value = replace(value, value_id=identity, verification=verdict.verdict if verdict else "",
                        arrhenius=test.status if test and test.status != NOT_CHECKABLE else "",
                        arrhenius_text=test.text if test and test.status != NOT_CHECKABLE else "")
        covered.add(value.paper_key)
        if value.paper_key in claimed:
            already_read += 1
            continue
        if value.extracted_from == digitize.SOURCE and any(_printed_instead(v, value) for v in kept.values()):
            repeated += 1  # the paper prints its own number for it: the slope of its plot is the same result
            continue
        # A paper states its result in the abstract, then again in the text: one value, not two.
        same = (value.paper_key, value.material_key, value.polymorph, quantity.settled(value.energy_eV),
                value.data_origin, value.transport_component)
        if same in kept:
            repeated += 1
            if value.confidence <= kept[same].confidence:
                continue
        kept[same] = value

    found = list(kept.values())
    return found, replace(
        report, rows=len(rows) + len(digitized), values=len(found), papers=len({v.paper_key for v in found}),
        already_read=already_read, repeated=repeated, unreadable=unreadable, marked_wrong=marked_wrong,
        verified=sum(1 for v in found if v.verification),
        inconsistent=sum(1 for v in found if v.arrhenius == "inconsistent"), other_temperature=other_temperature,
        unassigned=_unassigned(folder, papers, claimed, quantity), partial=(folder / PENDING).exists()), covered


def _printed_instead(printed: Measurement, plotted: Measurement) -> bool:
    """Whether a value the paper prints is the one its plot gives: the same material, origin and component (a
    component one of the two does not state may be the same)."""
    components = {v.transport_component for v in (printed, plotted)} - {NOT_REPORTED}
    return (printed.extracted_from != plotted.extracted_from and printed.paper_key == plotted.paper_key
            and printed.material_key == plotted.material_key and printed.data_origin == plotted.data_origin
            and len(components) < 2)


def _measurement(row: dict[str, str], papers: dict[str, dict[str, str]], database: str,
                 quantity: Quantity = ACTIVATION_ENERGY) -> Measurement | None:
    """One row of activation_energy.csv (or ionic_conductivity.csv); nothing when it names no material or gives no
    value above zero — such a row cannot be ranked."""
    formula = _cell(row, *_FORMULA_COLUMNS)
    energy = _number(_cell(row, *quantity.columns))
    if not formula or energy is None or energy <= 0:
        return None
    confidence = _number(_cell(row, "confidence"))
    structure = _cell(row, "structure")
    paper_id = _cell(row, "paper_id") or "unknown paper"
    about = papers.get(paper_id, {})
    key, elements = material_key(formula, _cell(row, "composition"))
    return Measurement(
        material=formula, material_key=key, elements=elements, energy_eV=energy,
        reported_as=_cell(row, "reported_as") or quantity.name,
        structure=structure or NOT_REPORTED, polymorph=polymorph(structure),
        # A conductivity says in temperature_assumed that its temperature is a default; an activation energy, here.
        temperature=(shown(row) if quantity is ACTIVATION_ENERGY else condition(row)[0]) or NOT_REPORTED,
        pressure=shown(row, "pressure") or NOT_REPORTED,
        data_origin=_cell(row, "data_origin") or NOT_REPORTED,
        transport_component=_cell(row, "transport_component") or NOT_REPORTED,
        attribution=_cell(row, "attribution") or NOT_REPORTED,
        confidence=_DEFAULT_CONFIDENCE if confidence is None else min(max(confidence, 0.0), 1.0),
        paper_id=paper_id, paper_key=about.get("key", paper_id),
        paper_title=article_title(about.get("title"), paper_id), doi=about.get("doi") or NOT_REPORTED,
        year=about.get("year") or NOT_REPORTED, database=database,
        extracted_from=_cell(row, "extracted_from", "source_type") or NOT_REPORTED,
        page=_cell(row, "page") or NOT_REPORTED, source=_cell(row, "source") or NOT_REPORTED,
        section=_cell(row, "section") or NOT_REPORTED, sentence=_cell(row, "sentence") or NOT_REPORTED,
        mobile_ion=recorded_ion(row["mobile_ion"], row.get("basis")) if "mobile_ion" in row else "Li+",
        plausibility=_cell(row, "plausibility") or "in range",
        energy_kind=_cell(row, "energy_kind") or "")


def families_of(row: dict[str, str], database: str, classes=None) -> tuple[str, str]:
    """(crystal family, chemical family) of the material of a value: the row's own columns in a class folder of
    3 · Classification, else what the classification's links say of it (`classes`); ("", "") when not classified."""
    crystal, chemical = _cell(row, "crystal_structure"), _cell(row, "structure_family")
    if crystal or chemical:
        return crystal, chemical
    if classes is None:
        return "", ""
    found = classes.of(_cell(row, "database") or database, _cell(row, "paper_id"), _cell(row, "material_id"))
    return (found.crystal_structure, found.structure_family) if found else ("", "")


def _papers(folder: Path) -> dict[str, dict[str, str]]:
    """What papers.csv says of each paper of the folder; a folder without one still ranks, its
    papers then being known by their file names only."""
    try:
        rows = _read(folder / PAPERS)
    except (OSError, UnicodeDecodeError, csv.Error):
        return {}
    papers: dict[str, dict[str, str]] = {}
    for row in rows:
        paper_id = _cell(row, "paper_id", "filename")
        if not paper_id or paper_id in papers:
            continue
        given = _cell(row, "doi")
        doi = _doi(given)
        # A paper is matched across folders by a real DOI only; what the database says instead of
        # one ("no DOI printed in the paper") is still what is shown.
        papers[paper_id] = {"key": f"doi:{doi}" if doi else paper_id, "doi": doi or given,
                            "title": _cell(row, "title"), "year": _cell(row, "publication_year", "year")}
    return papers


def _unassigned(folder: Path, papers: dict[str, dict[str, str]], claimed: dict[str, str],
                quantity: Quantity = ACTIVATION_ENERGY) -> int:
    """How many activation energies (conductivities) the extraction found but tied to no material: they are in
    the database, they cannot be ranked, and whoever reads the ranking should know they exist."""
    try:
        rows = _read(folder / UNASSIGNED)
    except (OSError, UnicodeDecodeError, csv.Error):
        return 0
    count = 0
    for row in rows:
        paper_id = _cell(row, "paper_id")
        named = _cell(row, "property_name").casefold()
        if (("activation" in named) if quantity is ACTIVATION_ENERGY else ("ionic" in named and "conductiv" in named)) \
                and papers.get(paper_id, {}).get("key", paper_id) not in claimed:
            count += 1
    return count


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _cell(row: dict[str, str], *names: str) -> str:
    """The first of the named columns the row answers; "" when it answers none (the database
    writes NONE for that)."""
    for name in names:
        text = (row.get(name) or "").strip()
        if text.casefold() not in _MISSING:
            return text
    return ""


def _number(text: str) -> float | None:
    text = text.strip().replace("−", "-")
    if "," in text and "." not in text:  # 0,25 — a decimal comma
        text = text.replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _doi(text: str) -> str:
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", text.strip(), flags=re.IGNORECASE).casefold()
    return doi if doi.startswith("10.") else ""


def _shown(path: Path, root: Path | None) -> str:
    """A folder as it is named in the reports: from the project, when it is inside it."""
    try:
        return str(path.resolve().relative_to(root.resolve())) if root else str(path)
    except ValueError:
        return str(path)


def describe(report: DatabaseReport) -> str:
    """One line on what a folder gave: "20 values · 7 papers", with what was left aside."""
    q = QUANTITIES.get(report.quantity, ACTIVATION_ENERGY)
    if report.problem:
        return report.problem
    if not report.rows:
        return f"holds no {q.name} yet"
    if not report.values and report.already_read == report.rows:
        return f"nothing new: its {_count(report.rows, 'value')} are of papers already read from another folder"
    parts = [f"{_count(report.values, 'value')} · {_count(report.papers, 'paper')}"]
    if report.already_read:
        parts.append(f"{_count(report.already_read, 'value')} of papers already read from another folder")
    if report.repeated:
        parts.append(f"{_count(report.repeated, 'repeated value')} counted once")
    if report.unreadable:
        parts.append(f"{_count(report.unreadable, 'row')} without a material or a usable "
                     + ("energy" if q is ACTIVATION_ENERGY else "value"))
    if report.other_temperature:
        parts.append(f"{_count(report.other_temperature, 'value')} at another temperature than room temperature (left out)")
    if report.verified or report.marked_wrong:
        parts.append(f"{_count(report.verified, 'value')} checked by hand"
                     + (f", {report.marked_wrong} marked wrong (left out)" if report.marked_wrong else ""))
    if report.inconsistent:
        parts.append(f"{_count(report.inconsistent, 'value')} the paper's own conductivities disagree with (Arrhenius)")
    if report.partial:
        parts.append("only partly rebuilt (a run was stopped): run that part again to rank all its papers")
    return " · ".join(parts)


def _count(number: int, noun: str, plural: str = "") -> str:
    return f"{number} {noun if number == 1 else plural or noun + 's'}"


def unassigned_note(reports: Iterable[DatabaseReport]) -> str:
    """What to say of the activation energies that could not take part, if there are any."""
    reports = list(reports)
    count = sum(report.unassigned for report in reports)
    if not count:
        return ""
    q = QUANTITIES.get(reports[0].quantity, ACTIVATION_ENERGY)
    return (f"{_count(count, q.name, q.plural)} of the database "
            f"{'is' if count == 1 else 'are'} tied to no material and cannot be ranked (see {UNASSIGNED}).")
