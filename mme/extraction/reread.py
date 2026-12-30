# mme/extraction/reread.py
"""Reads the sentences of a database again with today's rules, without the PDFs, into a copy of it.

    python -m mme.extraction.reread <database>              -> <database>/reread/ (the database is not touched)
    python -m mme.extraction.reread <database> --accept     -> the copy takes the database's place

A database grows over months: its values were read by several versions of the program, and the PDFs are deleted once
they are read. Every value keeps its sentence, though, so the rules of today can be applied to all of them alike:
  - the number and its unit are read again (quantities.py, normalizer.py). A value the rules no longer read is taken out;
    one they read otherwise ("3.1(2) × 10−4", read as 10−4 before) is corrected;
  - what is worked out from the sentence is worked out again: the moving ion, the kind of energy or of diffusion, the
    plausibility and `needs_check`; the temperature and pressure the paper does not state go to their own columns;
  - a value of a doped sample stored under its parent compound ("1.46 mS/cm through Ga-doping", under Li7La3Zr2O12) goes to
    the sample its sentence names, or to unassigned_values.csv when it does not say doped with what (resample.py);
  - so does a value whose sentence names its material for something else: "PEO with LLZO filler reached 10−4 S/cm", "without
    residual LiBr". It goes to the compound the sentence gives it for, or to unassigned_values.csv;
  - a value whose sentence cites its source is `cited`;
  - an article counts once: the rows of a paper written twice are kept once, and a second file of an article (the same
    DOI and title) gives no values.

What it cannot do, for want of the PDF: choose a material by what the rest of the paper says, read a value the database
does not have, or read a table's cell again (a cell keeps its number and its material; its flags are worked out again).

The copy holds every table, database.json, and two files to decide with: `reread_report.md` (counts before and after)
and `reread_changes.csv` (every value changed, moved or taken out, with its sentence and the reason)."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import pandas as pd

from . import quantities
from .context import not_a_result
from .diffusion import PREFACTOR, diffusion_kind
from .dopants import speaks_of_doping
from .energy import energy_kind
from .exporter import (_CONDITION_BASIS, _SCOPED, COLUMNS, NOT_RECORDED, QUANTITY_TABLES, RECORD_FILES, TABLE_NAMES,
                       StrictExporter, _papers_of, _position, _table_chunks, read_table)
from .extractor import _ROTATION, ExtractorEngine
from .normalizer import DataNormalizer
from .provenance import Run, extracted_with
from .resample import KNOWN, UNTOLD, Named, PaperMaterials, Resampler, elements_of, of_no_material, rehome, with_added
from .review import needs_check
from .folderlock import hold
from .safefile import MOMENT, replace, until_free
from .schema import write_csv
from .scope import ELECTROLYTE, material_scope
from .species import mobile_species, paper_ion, plausibility
from .study import is_quoted, technique
from .workbook import ILLEGAL_XML_CHARS

# The copy stands in the database's folder, as previous_<date> does: beside it, it would be taken for another database.
COPY = "reread"
REPORT, CHANGES, SOURCE = "reread_report.md", "reread_changes.csv", "reread_source.json"
CHANGE_COLUMNS = ("change", "table", "paper_id", "material_formula", "new_material", "old_value", "new_value", "old_raw",
                  "new_raw", "why", "sentence")
CORRECTED, REMOVED, MOVED, REPEATED, SECOND_FILE = ("corrected", "taken out", "moved to another quantity", "repeated row",
                                                    "second file of an article")
RENAMED, ANOTHER, UNASSIGNED = "given to the doped sample", "given to another compound", "left without a material"
_TABLE_OF = {prop: (table, value, unit) for prop, table, value, unit in QUANTITY_TABLES}
_MARK = re.compile(r"\s*\(of [^)]*\)\s*$")  # "activation energy (of a reaction)"
_BASIS_PART = re.compile(r" \| (?=(?:structure|temperature|pressure|origin|component|ion|kind): )")
_FORMULA = re.compile(r"[A-Z][a-z]?[\d.()x+−–-]*[A-Z][\w.()+−–-]*|\b[A-Z]{3,}\b")  # "Li6PS5Cl", "LLZO": anything like a compound's name
_SAME = 1e-3  # two readings of one number: the tables round what the sentence gives

Row = Dict[str, Any]
Key = Tuple[str, str, str]  # (paper_id, the value, the sentence)


def _float(text: object) -> Optional[float]:
    try:
        return float(str(text).split(" ", 1)[0])
    except (TypeError, ValueError):
        return None


def _key(paper: object, value: object, sentence: object) -> Key:
    """database.json keeps the control characters a PDF leaves in a sentence ("25 \\x03C"); the tables hold none."""
    number = _float(value)
    return str(paper), "" if number is None else f"{number:.4g}", ILLEGAL_XML_CHARS.sub("", str(sentence))


def _close(a: Optional[float], b: Optional[float]) -> bool:
    return a is not None and b is not None and abs(a - b) <= _SAME * max(abs(a), abs(b))


@dataclass
class _Reading:
    """A value today's rules read in a sentence, or the reason why they leave it out."""
    q: quantities.Quantity
    normalized: str
    dismissed: str = ""

    @property
    def number(self) -> Optional[float]:
        return _float(self.normalized)


def readings(sentence: str) -> List[_Reading]:
    """Every transport value of the sentence, as the extraction reads it (extractor._process_sentence)."""
    found = []
    for q in quantities.find(sentence):
        normalized = DataNormalizer.normalize(q.raw, q.kind)
        if normalized == "NONE" or (q.prop == "Activation_Energy" and not (_float(normalized) or 0) > 0):
            continue
        found.append(_Reading(q, normalized, not_a_result(sentence, q.anchor[0], q.list_start, q.span,
                                                          energy=q.kind == "energy") or ""))
    return found


def _where(sentence: str, raw: str) -> Optional[int]:
    """Where the number of a stored value stands in its sentence."""
    at = sentence.find(raw) if raw not in ("", "NONE") else -1
    return at if at >= 0 else _position(sentence, raw)


def _match(row: Row, prop: str, value: Optional[float], found: List[_Reading]) -> Tuple[Optional[_Reading], str]:
    """The reading of today for a stored value, and why there is none."""
    at = _where(row["sentence"], str(row.get("raw_value", "")))

    def nearest(options: List[_Reading]) -> Optional[_Reading]:
        return min(options, key=lambda r: abs(r.q.span[0] - at) if at is not None else 0, default=None)

    same = [r for r in found if _close(r.number, value)]
    kept = nearest([r for r in same if not r.dismissed and r.q.prop == prop]) or nearest([r for r in same if not r.dismissed])
    if kept:
        return kept, ""
    if same:
        return None, f"not a result: {same[0].dismissed}"
    if at is None:
        return None, "the number is not in its sentence as today's rules read it"
    over = [r for r in found if r.q.span[0] <= at < r.q.span[1]]
    good = nearest([r for r in over if not r.dismissed])
    if good:
        return good, ""
    return None, f"not a result: {over[0].dismissed}" if over else "today's rules read no value there"


def _with_basis(basis: str, name: str, why: str) -> str:
    parts = [p for p in _BASIS_PART.split(basis) if p and p not in ("NONE", "nan")]
    said = f"{name}: {why}"
    for i, part in enumerate(parts):
        if part.startswith(f"{name}: "):
            parts[i] = said
            return " | ".join(parts)
    return " | ".join([*parts, said])


def _assumed(basis: str) -> int:
    parts = dict(p.split(": ", 1) for p in _BASIS_PART.split(basis) if ": " in p)
    return sum(1 for name in _CONDITION_BASIS if parts.get(name, "").startswith("assumed"))


def work_out(row: Row, prop: str, main_ion: Tuple[Optional[str], int], domain: str, reading: Optional[_Reading] = None) -> None:
    """Fills the columns that follow from a value's sentence, material and number, as a new extraction does."""
    _, column, _ = _TABLE_OF[prop]
    sentence, formula = str(row.get("sentence", "")), str(row.get("material_formula", "") or "")
    raw, basis = str(row.get("raw_value", "")), str(row.get("basis", ""))
    at = _position(sentence, raw)
    if prop == "Activation_Energy" and reading is not None:
        name = reading.q.term or _MARK.sub("", str(row.get("reported_as", "")))
        start, end = reading.q.anchor
        what = "a rotation" if _ROTATION.search(sentence, start, end) else \
            ExtractorEngine._not_migration(sentence, (start, end), str(row.get("title", "")))
        row["reported_as"] = f"{name} (of {what})" if what else name
    elif prop == "Activation_Energy" and row.get("extracted_from") == "Table" and not _MARK.search(str(row.get("reported_as", ""))):
        what = ExtractorEngine.not_of_ions(str(row.get("title", "")), f"{sentence} {row.get('reported_as', '')}")
        row["reported_as"] = f"{row.get('reported_as', '')} (of {what})" if what else row.get("reported_as", "")
    ion, why = mobile_species(prop, sentence, "" if formula in ("NONE", "nan") else formula, *main_ion)
    row["mobile_ion"], basis = ion, _with_basis(basis, "ion", why)
    if row.get("attribution") == "this work" and reading is not None and is_quoted(sentence, "", reading.q.span):
        row["attribution"] = "cited"
    note = material_scope(formula, str(row.get("composition", "")), sentence, at, domain) if prop in _SCOPED else ""
    if prop == "Activation_Energy":
        kind, why = energy_kind(str(row.get("reported_as", "")), sentence, str(row.get("data_origin", "")), technique(sentence), None, at)
        before = str(row.get("energy_kind", "") or "")
        # The first reading knew the method of the whole paper; a sentence alone settles only what it states.
        if why.startswith("stated") or before in ("", "NONE", "nan", "unspecified") or before.startswith("not recorded"):
            row["energy_kind"], basis = kind, _with_basis(basis, "kind", why)
    elif prop == "Diffusion_Coefficient":
        row["diffusion_kind"], why = diffusion_kind(sentence, at)
        basis = _with_basis(basis, "kind", why)
        if row["diffusion_kind"] == PREFACTOR:
            note = "; it is ".join(filter(None, (note, "the prefactor D0, not a diffusion coefficient")))
    row["basis"], row["n_assumed"] = basis, str(_assumed(basis))
    row["plausibility"] = plausibility(prop, row[column], ion, str(row.get("reported_as", "")), note,
                                       row.get("temperature", ""))
    row["needs_check"] = needs_check(row["plausibility"], row.get("confidence", ""), row.get("material_link", ""), sentence, formula)


@dataclass
class _Result:
    changes: List[Dict[str, Any]] = field(default_factory=list)
    # What became of a value, for the files that repeat it (properties, relations, database.json): its new cells, or
    # None when it was taken out.
    fate: Dict[Key, Optional[Dict[str, str]]] = field(default_factory=dict)
    # The values of a doped sample: what the files say of their material from now on, by the value and the material it had.
    homes: Dict[Tuple[Key, str], Dict[str, str]] = field(default_factory=dict)
    # What became of a whole material whose formula was read wrong: database.json keeps no sentence for a value of a table
    # without a caption, so that its values are found by the material.
    remade: Dict[Tuple[str, str], Dict[str, str]] = field(default_factory=dict)
    materials: Optional[PaperMaterials] = None
    unassigned: List[Row] = field(default_factory=list)  # rows of properties.csv that go to unassigned_values.csv
    before: Dict[str, Counter] = field(default_factory=dict)
    after: Dict[str, Counter] = field(default_factory=dict)
    highlights: Dict[str, Dict[str, Tuple[float, str]]] = field(default_factory=lambda: defaultdict(dict))
    counts: Dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))


_NO_DOI = "no DOI printed in the paper"  # as an extraction writes it


def _papers(folder: Path) -> Tuple[pd.DataFrame, Set[str], Set[str]]:
    """papers.csv with one row for each paper and `same_paper_as` filled, the ids it held twice, and the second files."""
    from .fulltext import READ
    from .pipeline import ArticlesByDoi, own_doi
    dois: Dict[str, str] = {}
    papers = read_table(str(folder / "papers.csv"))
    if {"doi", "filename", "metadata_basis"} <= set(papers.columns):  # a DOI no service confirmed can be a cited paper's
        before = dict(zip(papers["paper_id"], papers["doi"]))
        from_xml = papers["extracted_with"].astype(str).str.contains(READ, regex=False) if "extracted_with" in papers \
            else [False] * len(papers)  # the publisher's XML states the paper's own DOI
        papers["doi"] = [
            own_doi(name, doi) or _NO_DOI if basis.startswith("the PDF itself") and not xml else doi
            for name, doi, basis, xml in zip(papers["filename"], papers["doi"], papers["metadata_basis"].astype(str), from_xml)]
        dois = {pid: doi for pid, doi in zip(papers["paper_id"], papers["doi"]) if doi != before[pid]}
    twice = set(papers.loc[papers["paper_id"].duplicated(), "paper_id"])
    if twice:  # the reading that found the most materials first
        order = pd.to_numeric(papers.get("n_materials", 0), errors="coerce").fillna(0)
        papers = papers.loc[order.sort_values(ascending=False, kind="stable").index].drop_duplicates("paper_id").sort_index()
    if "same_paper_as" not in papers:
        papers["same_paper_as"] = "NONE"
    articles, originals = ArticlesByDoi(), []
    for row in papers.to_dict("records"):
        original = articles.original_of(row)
        originals.append(original or "NONE")
        if not original:
            articles.add(row)
    papers["same_paper_as"] = [new if new != "NONE" else old or "NONE" for new, old in zip(originals, papers["same_paper_as"])]
    second = set(papers.loc[~papers["same_paper_as"].isin(["NONE", NOT_RECORDED]), "paper_id"])
    papers.attrs["dois"] = dois  # the DOIs corrected, for database.json and the report
    return papers, twice, second


def _reread_values(folder: Path, twice: Set[str], second: Set[str], domain: str) -> Tuple[Dict[str, List[Row]], _Result]:
    result = _Result()
    sentences: Dict[str, List[str]] = defaultdict(list)
    tables: Dict[str, pd.DataFrame] = {}
    for prop, (table, _, _) in _TABLE_OF.items():
        tables[prop] = StrictExporter._split_conditions(read_table(str(folder / f"{table}.csv")))
        for pid, sentence in zip(tables[prop]["paper_id"], tables[prop]["sentence"]):
            sentences[pid].append(sentence)
    main_ions = {pid: paper_ion(found) for pid, found in sentences.items()}
    result.materials = PaperMaterials(read_table(str(folder / "materials.csv")),
                                      {pid for pid, found in sentences.items() if any(map(_may_move, found))})
    resampler = Resampler()
    read: Dict[str, List[_Reading]] = {}
    kept: Dict[str, List[Row]] = {prop: [] for prop in _TABLE_OF}
    seen: Set[tuple] = set()

    def note(change: str, table: str, row: Row, old: object, why: str, new: object = "", new_raw: str = "",
             material: str = "") -> None:
        result.changes.append({"change": change, "table": table, "paper_id": row["paper_id"],
                               "material_formula": row.get("material_formula", ""), "new_material": material, "old_value": old,
                               "new_value": new, "old_raw": row.get("raw_value", ""), "new_raw": new_raw, "why": why,
                               "sentence": row["sentence"]})

    for prop, (table, column, _) in _TABLE_OF.items():
        result.before[table] = Counter(_state(v) for v in tables[prop].get("plausibility", ()))
        for row in tables[prop].to_dict("records"):
            pid, sentence, old = row["paper_id"], str(row["sentence"]), row[column]
            key = _key(pid, old, sentence)
            if pid in second:
                note(SECOND_FILE, table, row, old, "the values of the article's first file are kept")
                continue
            reading, target = None, prop
            if row.get("extracted_from") != "Table" and not sentence.startswith("read from "):
                if sentence not in read:
                    read[sentence] = readings(sentence)
                reading, why = _match(row, prop, _float(old), read[sentence])
                if reading is None:
                    note(REMOVED, table, row, old, why)
                    result.fate.setdefault(key, None)
                    continue
                target = reading.q.prop
                if (prop, target) == ("Electronic_Conductivity", "Ionic_Conductivity") and "ionic" not in sentence.lower():
                    target = prop  # called electronic in the sentence before, which the table does not have
            # One number of a sentence is one value, whatever it was read as before. The rows of a paper read once may
            # repeat (a value printed twice): only those of a paper written twice are compared as a whole.
            place = reading.q.span if reading is not None else None
            same = (pid, target, sentence, row.get("material_formula"), place) if place else \
                (pid, target, sentence, row.get("material_formula"), old, row.get("raw_value"), row.get("source"))
            changed = reading is not None and not _close(reading.number, _float(old))
            if (pid in twice or changed) and same in seen:
                note(REPEATED, table, row, old, "the same number of the same sentence is there already")
                result.fate.setdefault(key, None)
                continue
            seen.add(same)
            new_table, new_column, _ = _TABLE_OF[target]
            if changed:
                new_raw = " ".join(reading.q.raw)
                note(CORRECTED if target == prop else MOVED, table, row, old, "read again", f"{reading.number:g}", new_raw)
                row["raw_value"] = new_raw
            elif target != prop:
                note(MOVED, table, row, old, f"the sentence calls it {target.replace('_', ' ').lower()}", old, row.get("raw_value", ""))
            if target != prop:
                row.pop(column)
                row["reported_as"] = (reading.q.term if target == "Activation_Energy" else "") or target.replace("_", " ").lower()
            if changed or target != prop:
                row[new_column] = f"{reading.number!r}"
            sound = result.materials.sound(pid, row.get("material_id", "NONE"))
            if sound == UNTOLD:
                note(UNASSIGNED, new_table, row, old, "its formula counts more atoms than a compound has: subscripts or a number read into it")
                result.homes[key, row["material_id"]] = result.remade[pid, row["material_id"]] = {"material_id": "NONE"}
                result.fate[key] = _fate(target, reading, row, changed)
                continue
            named = _of_a_doped_sample(resampler, row, reading, read[sentence]) if reading is not None and not sound else None
            if named == UNTOLD:
                note(UNASSIGNED, new_table, row, old, "it is of a doped sample, and the sentence does not say doped with what")
                result.homes[key, row["material_id"]] = {"material_id": "NONE"}
                result.fate[key] = _fate(target, reading, row, changed)
                continue
            why = "the sentence gives it for the doped sample"
            if sound:
                named, why = sound, "its formula read again: the subscripts printed after it, or a zero for an O"
            elif named is None and reading is not None and row.get("material_id", "NONE") != "NONE" and "composition" in row:
                named, why = resampler.elsewhere(sentence, row["material_formula"], reading.q, reading.normalized,
                                                 _siblings(read[sentence], reading)) or (None, "")
                if named == UNTOLD:
                    note(UNASSIGNED, new_table, row, old, why)
                    result.homes[key, row["material_id"]] = {"material_id": "NONE"}
                    result.fate[key] = _fate(target, reading, row, changed)
                    continue
            if named:
                note(ANOTHER if named.another else RENAMED, new_table, row, old, why, material=named.formula)
                had, cells = row["material_id"], result.materials.cells(row, named)
                row.update({k: v for k, v in cells.items() if k in row})
                if named.another:
                    row["basis"] = _with_basis(str(row.get("basis", "")), "structure", KNOWN)
                result.homes[key, had] = cells
                if sound:
                    result.remade[pid, had] = cells
            work_out(row, target, main_ions[pid], domain, reading)
            result.fate[key] = _fate(target, reading, row, changed)
            kept[target].append(row)
            result.counts[pid][new_table] += 1
            number, top = _float(row[new_column]), result.highlights[pid].get(target)
            if number is not None and str(row.get("material_id", "NONE")) != "NONE" and (
                    top is None or (number < top[0] if target == "Activation_Energy" else number > top[0])):
                result.highlights[pid][target] = (number, row["material_formula"])
    for prop, (table, _, _) in _TABLE_OF.items():
        result.after[table] = Counter(_state(row["plausibility"]) for row in kept[prop])
    return kept, result


def _fate(prop: str, reading: Optional[_Reading], row: Row, changed: bool) -> Dict[str, str]:
    return {"property_name": prop, "normalized_value": reading.normalized if reading is not None and changed else "",
            "raw_value": row["raw_value"], "mobile_ion": row["mobile_ion"], "reported_as": row["reported_as"],
            "attribution": row.get("attribution", "")}


def _of_a_doped_sample(resampler: Resampler, row: Row, reading: _Reading, found: Sequence[_Reading]) -> Optional[Named]:
    """The sample a value stored under a parent compound is of, when its sentence tells (resample.py)."""
    if row.get("material_id", "NONE") == "NONE" or "composition" not in row:
        return None
    return resampler.sample(row["sentence"], row["material_formula"], elements_of(row["composition"]), reading.q, reading.normalized,
                            _siblings(found, reading))


def _siblings(found: Sequence[_Reading], reading: _Reading) -> List[Tuple[int, int]]:
    return [r.q.span for r in found if not r.dismissed and r.q.prop == reading.q.prop]


def _may_move(sentence: str) -> bool:
    """Whether a value of the sentence can go to a material its paper does not have yet: a doped sample, or one of several."""
    return speaks_of_doping(sentence) or len(_FORMULA.findall(sentence)) > 1


def _state(plausible: object) -> str:
    return "flagged" if str(plausible).startswith("check") else "in range"


def _write(rows: pd.DataFrame, path: Path, columns: Sequence[str]) -> None:
    order = [c for c in columns if c in rows.columns] + [c for c in rows.columns if c not in columns]
    StrictExporter._strict_none(rows[order]).to_csv(path, index=False, encoding="utf-8-sig")


def _other_table(source: Path, target: Path, name: str, twice: Set[str], second: Set[str], result: _Result) -> None:
    """A table that repeats the values, or holds none of them, copied a piece at a time with the same changes."""
    columns, pieces = _table_chunks(str(source))
    seen: Set[int] = set()
    added = {pid: list(rows) for pid, rows in result.materials.added.items()}
    first = True
    for piece in pieces():
        piece = piece[~piece["paper_id"].isin(second)]
        if twice:
            doubled = piece["paper_id"].isin(twice)
            marks = pd.util.hash_pandas_object(piece.loc[doubled].drop(columns=["source_folder"], errors="ignore"), index=False)
            repeated = [i for i, mark in marks.items() if mark in seen or seen.add(mark)]
            piece = piece.drop(index=repeated)
        if name in ("properties", "relations", "unassigned_values"):
            piece = _follow(piece, name, result)
        if name == "materials":
            piece = with_added(piece, added)
            unsound = result.materials.unsound
            piece = piece[[i not in unsound.get(pid, ()) for pid, i in zip(piece["paper_id"], piece["material_id"])]]
        if name == "summary":
            piece = _summary(piece, result)
        if len(piece) or first:
            piece.to_csv(target, mode="w" if first else "a", header=first, index=False,
                         encoding="utf-8-sig" if first else "utf-8")
            first = False
    if name == "unassigned_values" and result.unassigned:
        order = _in_order(columns, name)
        pd.DataFrame(result.unassigned).reindex(columns=order, fill_value="NONE").to_csv(target, mode="a", header=False, index=False,
                                                                                         encoding="utf-8")


def _follow(piece: pd.DataFrame, name: str, result: _Result) -> pd.DataFrame:
    """The rows of properties.csv or relations.csv, with what became of their values."""
    value = "value" if name == "relations" else "normalized_value"
    if name != "relations":
        piece = StrictExporter._split_conditions(piece.copy())
    rows = []
    for row in piece.to_dict("records"):
        if row["property_name"] in _TABLE_OF:
            before = row[value]
            fate = result.fate.get(_key(row["paper_id"], before, row["sentence"]), "")
            if fate is None:
                continue
            if fate:
                row["property_name"] = fate["property_name"]
                if fate["normalized_value"]:
                    row[value] = fate["normalized_value"]
                    row["unit"] = fate["normalized_value"].split(" ", 1)[1]
                    if "raw_value" in row:
                        row["raw_value"] = fate["raw_value"]
                if fate["attribution"] and "attribution" in row:
                    row["attribution"] = fate["attribution"]
            home = result.homes.get((_key(row["paper_id"], before, row["sentence"]), row.get("material_id", "")))
            if home and home["material_id"] == "NONE":
                if name == "properties":
                    result.unassigned.append(of_no_material(row))
                continue
            row.update({k: v for k, v in (home or {}).items() if k in row})
            if home and "structure" in home and "basis" in row:
                row["basis"] = _with_basis(str(row["basis"]), "structure", KNOWN)
        rows.append(row)
    piece = pd.DataFrame(rows, columns=list(piece.columns))
    return piece[_in_order(piece.columns, name)]


def _in_order(columns: Sequence[str], name: str) -> List[str]:
    """The columns of a table as an extraction orders them, then any other."""
    return [c for c in COLUMNS[name] if c in columns] + [c for c in columns if c not in COLUMNS[name]]


def _summary(piece: pd.DataFrame, result: _Result) -> pd.DataFrame:
    """summary.csv: the counts of every paper, and the best values of those with a value changed."""
    piece = piece.drop_duplicates("paper_id").copy()
    changed = {c["paper_id"] for c in result.changes}
    for table, _, _ in _TABLE_OF.values():
        piece[f"n_{table}"] = [str(result.counts[pid][table]) if pid in result.counts else "0" for pid in piece["paper_id"]]

    def best(pid: str) -> str:
        found = result.highlights.get(pid, {})
        return " · ".join(f"{prop.replace('_', ' ').lower()}: {found[prop][0]:.4g} {unit} ({found[prop][1]})"
                          for prop, (_, _, unit) in _TABLE_OF.items() if prop in found) or "no transport value tied to a material"

    for pid in result.materials.added if "materials" in piece else ():
        names = result.materials.names(pid)
        piece.loc[piece["paper_id"] == pid, ["n_materials", "materials"]] = [str(len(names)), StrictExporter.names_text(names)]
    piece["highlights"] = [best(pid) if pid in changed else text for pid, text in zip(piece["paper_id"], piece["highlights"])]
    return piece


def _json(source: Path, target: Path, second: Set[str], result: _Result, dois: Dict[str, str]) -> None:
    """database.json with the same changes, a paper at a time."""
    def follow(node: Any, pid: str) -> Any:
        if isinstance(node, list):
            return [new for item in node for new in [follow(item, pid)] if new is not None]
        if not isinstance(node, dict):
            return node
        value = "normalized_value" if "normalized_value" in node else "value" if "extraction_method" in node else ""
        if value and "sentence" in node:
            key = _key(pid, node[value], node["sentence"])
            fate = result.fate.get(key, "")
            if fate is None:
                return None
            if fate:
                if fate["normalized_value"]:
                    node[value], node["unit"] = fate["normalized_value"], fate["normalized_value"].split(" ", 1)[1]
                node.update({k: fate[k] for k in ("raw_value", "mobile_ion", "reported_as", "attribution") if k in node and fate[k]})
            home = result.homes.get((key, node.get("material_id", ""))) or result.remade.get((pid, node.get("material_id", "")))
            if home and home["material_id"] == "NONE":
                if "extraction_method" in node:  # a relation ties a value to a material
                    return None
                node.update({k: "NONE" for k in ("material_id", "material_formula", "material_link", "structure") if k in node})
                if isinstance(node.get("basis"), dict):
                    node["basis"].pop("structure", None)
            elif home:
                node.update({k: home[k] for k in ("material_id", "material_formula", "structure") if k in node and k in home})
                if "structure" in home and isinstance(node.get("basis"), dict):
                    node["basis"]["structure"] = KNOWN
            return node
        return {k: follow(v, pid) if k in ("materials", "properties", "paper_level_properties", "relations")
                or isinstance(v, (dict, list)) and k.isupper() or k in _TABLE_OF else v for k, v in node.items()}

    seen: Set[str] = set()
    moved = {key[0] for key, _ in result.homes}
    with open(target, "w", encoding="utf-8") as out:
        out.write('{\n  "papers": [')
        for paper in _papers_of(str(source)):
            pid = paper.get("paper_id") or paper.get("filename")
            if pid in second or pid in seen:
                continue
            doi = (paper.get("metadata") or {}).get("doi")
            if pid in dois and isinstance(doi, dict):
                doi.update({k: dois[pid] for k in ("raw_value", "normalized_value", "sentence") if k in doi})
            paper = follow(paper, pid)
            if pid in moved or pid in result.materials.unsound:
                rehome(paper, result.materials.added.get(pid, ()), result.materials.unsound.get(pid, ()))
            text = json.dumps(paper, indent=2, ensure_ascii=False).replace("\n", "\n    ")
            out.write((",\n    " if seen else "\n    ") + text)
            seen.add(pid)
        out.write("\n  ]\n}" if seen else "]\n}")


def _report(folder: Path, out: Path, papers: int, twice: Set[str], second: Set[str], result: _Result, dois: int) -> str:
    changes = Counter((c["table"], c["change"]) for c in result.changes)
    kinds = (CORRECTED, REMOVED, MOVED, RENAMED, ANOTHER, UNASSIGNED, REPEATED, SECOND_FILE)
    lines = [f"# {folder.name}, its sentences read again", "",
             f"{datetime.now():%Y-%m-%d %H:%M} · {extracted_with()}", "",
             f"The database itself was not changed. This copy holds {papers:,} papers. {len(twice):,} of them were in the "
             f"database twice; {len(second):,} are a second file of an article already there. {dois:,} DOIs were corrected or "
             "filled from the name of the file.", "",
             "| Values | before | after | in range before | in range after | " + " | ".join(kinds) + " |",
             "|---|" + "---|" * (4 + len(kinds))]
    for _, (table, _, _) in _TABLE_OF.items():
        before, after = result.before[table], result.after[table]
        lines.append(f"| {table.replace('_', ' ')} | {sum(before.values()):,} | {sum(after.values()):,} | {before['in range']:,} | "
                     f"{after['in range']:,} | " + " | ".join(f"{changes[table, k]:,}" for k in kinds) + " |")
    why = Counter((c["change"], c["why"]) for c in result.changes if c["change"] in (REMOVED,))
    lines += ["", "Why values were taken out:", ""] + [f"- {reason}: {n:,}" for (_, reason), n in why.most_common()]
    lines += ["", f"\"{RENAMED}\": the value was stored under the parent compound, and its sentence gives it for the doped sample. "
              f"\"{ANOTHER}\": the sentence names the stored material too, but gives the value for the other one, "
              "or its formula was read wrong (\"LiLaNbO53212\" is Li5La3Nb2O12). "
              f"\"{UNASSIGNED}\": the sentence says that the value is of none of the materials it names (a composite with a polymer, "
              "a doped sample it does not name, an impurity …); the value is in `unassigned_values.csv`.",
              "", f"Every change, with its sentence: `{CHANGES}`.", "",
              "To put this copy in the database's place (the present files go to `previous_<date>/`):", "",
              f"    python -m mme.extraction.reread \"{folder}\" --accept"
              + ("" if out.resolve() == (folder / COPY).resolve() else f" --out \"{out}\""), ""]
    text = "\n".join(lines)
    (out / REPORT).write_text(text, encoding="utf-8")
    return text


def _state_of(folder: Path) -> Dict[str, List[int]]:
    """The size and date of each table: whether the database changed since it was read again."""
    paths = [folder / f"{t}.csv" for t in TABLE_NAMES]
    return {path.name: [path.stat().st_size, path.stat().st_mtime_ns] for path in paths if path.exists()}


def reread(folder: Path, out: Optional[Path] = None, domain: str = ELECTROLYTE) -> str:
    """Writes the copy; returns its report. `folder` is only read."""
    folder = Path(folder)
    out = Path(out) if out else folder / COPY
    if out.exists() and any(out.iterdir()) and not (out / SOURCE).exists():
        raise FileExistsError(f"{out} exists and is not a copy made by this command: give another folder (--out)")
    if out.resolve() == folder.resolve():
        raise ValueError("the copy needs a folder of its own")
    missing = [t for t in TABLE_NAMES if not (folder / f"{t}.csv").exists()]
    if missing:
        raise FileNotFoundError(f"{folder} is no complete database: {', '.join(missing)} missing")
    out.mkdir(parents=True, exist_ok=True)
    run = Run("reread", out, settings={"database": str(folder), "domain": domain}, with_model=True)
    state = _state_of(folder)
    papers, twice, second = _papers(folder)
    dois = papers.attrs["dois"]
    logging.info(f"Reading the sentences of {len(papers):,} papers again…")
    kept, result = _reread_values(folder, twice, second, domain)
    for prop, (table, _, _) in _TABLE_OF.items():
        rows = pd.DataFrame(kept[prop]) if kept[prop] else pd.DataFrame(columns=COLUMNS[table])
        _write(rows.sort_values("paper_id", kind="stable") if len(rows) else rows, out / f"{table}.csv", COLUMNS[table])
    kept.clear()
    papers["extracted_with"] = [f"{text} · sentences read again with {extracted_with()}" for text in papers["extracted_with"]] \
        if "extracted_with" in papers else extracted_with()
    if "n_materials" in papers:
        papers["n_materials"] = [str(len(result.materials.names(pid))) if pid in result.materials.added or pid in result.materials.unsound else n
                                 for pid, n in zip(papers["paper_id"], papers["n_materials"])]
    _write(papers, out / "papers.csv", COLUMNS["papers"])
    for name in TABLE_NAMES:
        if name != "papers" and name not in {table for table, _, _ in _TABLE_OF.values()}:
            _other_table(folder / f"{name}.csv", out / f"{name}.csv", name, twice, second, result)
    if (folder / "database.json").exists():
        logging.info("Writing database.json…")
        _json(folder / "database.json", out / "database.json", second, result, dois)
    with open(out / CHANGES, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, CHANGE_COLUMNS)
        writer.writeheader()
        writer.writerows(result.changes)
    if _state_of(folder) != state:
        raise RuntimeError(f"{folder} changed while it was read (an extraction is running): run this again once it is over")
    (out / SOURCE).write_text(json.dumps({"database": str(folder.resolve()), "tables": state}, indent=2), encoding="utf-8")
    text = _report(folder, out, len(papers), twice, second, result, len(dois))
    run.finish({"papers": len(papers), **{f"values_{t}": sum(c.values()) for t, c in result.after.items()}})
    return text


def accept(folder: Path, out: Optional[Path] = None) -> Path:
    """See _accept. FolderBusy while an extraction writes the folder."""
    with hold(str(folder), wait=False):
        return _accept(folder, out)


def _accept(folder: Path, out: Optional[Path] = None) -> Path:
    """Puts the copy in the database's place; the present files are kept in previous_<date>/. Returns that folder."""
    folder = Path(folder)
    out = Path(out) if out else folder / COPY
    try:
        source = json.loads((out / SOURCE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise FileNotFoundError(f"{out} holds no finished copy: run this without --accept first") from None
    if source["database"] != str(folder.resolve()) or source["tables"] != _state_of(folder):
        raise RuntimeError(f"{folder} changed since the copy was made (papers were added): make the copy again first")
    kept = folder / f"previous_{datetime.now():%Y%m%d_%H%M%S}"
    names = [n for n in os.listdir(folder) if (n.endswith(".csv") and n not in RECORD_FILES) or n in ("database.json", "database.xlsx", REPORT)]
    until_free([folder / name for name in names], MOMENT)  # all moved, or none
    kept.mkdir()
    for name in sorted(names, key=lambda n: n == "papers.csv"):  # papers.csv last, as a save does
        replace(folder / name, kept / name)
    for name in [*(f"{t}.csv" for t in TABLE_NAMES if t != "papers"), "database.json", "papers.csv"]:
        if (out / name).exists():
            shutil.move(str(out / name), str(folder / name))
    for name in (REPORT, CHANGES):
        shutil.move(str(out / name), str(folder / name))
    for name in (SOURCE, "run_manifest.json"):  # what is left of the copy
        (out / name).unlink(missing_ok=True)
    if not any(out.iterdir()):
        out.rmdir()
    write_csv(folder)  # data_dictionary.csv went with the files before it
    StrictExporter(str(folder)).export_excel()
    return kept


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mme.extraction.reread", description=__doc__.split("\n")[0])
    parser.add_argument("database", help="A results folder (web_output_<job>, local_output)")
    parser.add_argument("--out", help="Where the copy goes (default: <database>/reread)")
    parser.add_argument("--domain", choices=("electrolyte", "cathode", "anode"), default=ELECTROLYTE, help="What the papers are about")
    parser.add_argument("--accept", action="store_true", help="Put the copy in the database's place")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    folder = Path(args.database).expanduser()
    try:
        if args.accept:
            print(f"Done. The files as they were are in {accept(folder, args.out and Path(args.out).expanduser())}")
        else:
            print(reread(folder, args.out and Path(args.out).expanduser(), args.domain))
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Nothing was changed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
