# mme/evaluation/sheet.py
"""The annotation workbook: a random, reproducible sample of papers and every value the program
extracted from them, to be marked correct / partly / wrong by a person reading the paper — plus a sheet
for the values the program missed. The reference ("gold") values come from it; see score.py."""

from __future__ import annotations

import hashlib
import os
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import pandas as pd

from mme.extraction.conditions import shown
from mme.extraction.config import NO_FORMULA
from mme.extraction.duplicates import is_a_copy
from mme.extraction.fileurls import file_url, path_from_url

from .about import COMPONENTS, ERROR_TYPES, ORIGINS, PROPERTIES, VERDICTS
from . import properties as props
from mme.extraction.safefile import put_in_place

MISSED_ROWS = 400  # blank rows of the Missed sheet, with their drop-down lists

# The columns of the Values sheet: what the program extracted, then what the annotator fills in.
SHOWN = ["row_id", "paper_no", "paper_id", "title", "pdf", "property", "material", "value", "unit", "component",
         "origin", "mobile_ion", "plausibility", "temperature", "attribution", "extracted_from", "page", "confidence",
         "sentence"]
TO_FILL = ["verdict", "true_material", "true_value", "true_unit", "true_component", "true_origin",
           "error_type", "note"]
HIDDEN = ["source"]
VALUES_COLUMNS = SHOWN + TO_FILL + HIDDEN
PAPERS_COLUMNS = ["paper_no", "paper_id", "title", "doi", "year", "pdf", "values_extracted", "done", "annotator",
                  "note", "source", "pdf_is"]
NOT_FOUND_COLUMNS = ["paper_id", "title", "doi", "address", "why"]
# What pdf_is says of a PDF that was deleted since the extraction.
SAME, ANOTHER = "downloaded again: the same file", "downloaded again: another file, its pages can differ"
_IS = {"yes": SAME, "no": ANOTHER}
PROPERTY_COLUMNS = ["property", "unit", "in_extraction_settings", "values_to_check"]
MISSED_COLUMNS = ["paper_id", "property", "material", "value", "unit", "component", "origin", "page", "sentence",
                  "note"]

GUIDE = """How to annotate — read this once
Goal: a reference set to measure how accurately MoukhlijMatExtract extracts values. Work paper by paper.

1. Papers sheet: open the paper (pdf column: the PDF on this computer; the Values sheet has the same link on every
   row). Read the whole paper, tables and figures' captions included. pdf_is, the last column, says when the PDF was
   downloaded again and is another file than the one the values were read from: its page numbers can differ.
2. Values sheet: for every row of that paper, set "verdict":
   • correct — a value the paper reports for that material, and every shown field (material, value, unit, component,
     origin) is right.
   • partly — a real value of the paper for that property, but a field is wrong: write the right one in true_material,
     true_value (+ true_unit), true_component or true_origin. Leave the true_ columns of the right fields empty.
     If the wrong field has no true_ column (the kind of energy, this work or cited, the ion, the temperature), say it in note.
   • wrong — not a value of this property for a material of this paper (another property, another species, a cited
     value, a duplicate, …). Pick an error_type.
   A material “no formula” is a value read without the formula of its material (“the SPE”, “sample SN5”). Its material is
   right when the paper gives no formula for it; when it gives one, the row is partly, with the formula in true_material.
   “no formula: 1 M LiPF6 in EC/DMC” names the liquid electrolyte of the value: right when that is the electrolyte.
   A general statement (“an electrolyte needs 1 mS/cm”) is of no material: wrong.
   For partly and wrong rows, error_type says what went wrong (it feeds the error analysis).
3. Missed sheet: add one row for every value of a property of the drop-down list (every property chosen in the
   extraction settings) the paper reports that is NOT in the Values sheet (or is there only as a wrong row):
   paper_id (drop-down), property (drop-down), material (formula as written), value, unit (eV, meV, kJ/mol; S/cm,
   mS/cm, S/m; cm2/s, m2/s; for another property the unit as printed: Å, nm, GPa, …; empty = the unit of the
   About sheet's list), component and origin when the paper says. A property that is a word (a space group, a
   functional) has that word as its value.
4. Papers sheet: set done = yes when the paper is finished. Only papers marked done are scored.

What counts as a value: a value of one of the properties of the list (an activation energy, an ionic conductivity,
…) reported for a specific material, measured or computed in this paper or quoted from another one (quoted values
count, but their attribution is "cited"). Values only in figures count only when the text or a table gives the number.
A value given for several temperatures is one value per temperature.

Double annotation (agreement): give a copy of the workbook to a second person, and compare with
mme-eval agree first.xlsx second.xlsx — journals expect agreement on at least 20 % of the papers.
Then: save this file, and press Compute the scores in the Evaluate window (or run mme-eval score in a
terminal)."""


@dataclass
class Database:
    folder: Path
    papers: pd.DataFrame
    values: pd.DataFrame  # every extracted value of every property, one row each


def _read(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except FileNotFoundError:
        return pd.DataFrame()


def read_database(folder: Path) -> Database:
    """The papers and the extracted values of one results folder (local_output, web_output, …)."""
    folder = Path(folder)
    papers = _read(folder / "papers.csv")
    if "same_paper_as" in papers:  # a second file of an article has no value of its own: it is not drawn
        papers = papers[[not is_a_copy(row) for row in papers.to_dict("records")]]
    frames = []
    for prop, (column, unit, _log) in PROPERTIES.items():
        table = _read(folder / f"{prop}.csv")
        if table.empty or column not in table:
            continue
        frames.append(pd.DataFrame({
            "paper_id": table["paper_id"], "title": table.get("title", ""), "property": prop,
            "material": table.get("material_formula", ""), "value": table[column], "unit": unit,
            "component": table.get("transport_component", ""), "origin": table.get("data_origin", ""),
            "mobile_ion": table.get("mobile_ion", ""), "plausibility": table.get("plausibility", ""),
            "temperature": [shown(row) for row in table.to_dict("records")], "attribution": table.get("attribution", ""),
            "extracted_from": table.get("extracted_from", ""), "page": table.get("page", ""),
            "confidence": table.get("confidence", ""), "sentence": table.get("sentence", ""),
            "source": folder.name,
        }))
    table = _read(folder / "properties.csv")
    if "property_name" in table:  # every property but the four, which have a table each (Ionic_Radius, Band_Gap, …)
        frames.append(_listed(table[~table["property_name"].map(props.key).isin(list(PROPERTIES))], folder))
    table = _read(folder / "unassigned_values.csv")
    if "property_name" in table:  # every property, the four too: the values whose material has no formula
        frames.append(_listed(table if "material_formula" in table else table.assign(material_formula=NO_FORMULA), folder))
    frames = [frame for frame in frames if len(frame)]
    values = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=SHOWN + HIDDEN)
    return Database(folder, papers, values)


def _listed(table: pd.DataFrame, folder: Path) -> pd.DataFrame:
    """The rows of properties.csv or unassigned_values.csv, one value each, its property in property_name: the number in
    the unit the extraction normalized it to — the text, for a property that is a word."""
    rows = []
    for row in table.to_dict("records"):
        prop = props.key(row["property_name"])
        if not prop:
            continue
        normalized = str(row.get("normalized_value") or "").strip()
        if props.is_text(prop):
            value, unit = normalized or str(row.get("raw_value") or "").strip(), ""
            if not value or value.upper() == "NONE":
                continue
        else:
            value, unit = props.number_and_unit(normalized)
            if value is None:
                continue  # not a number the extraction could normalize: nothing to check
            unit = PROPERTIES[prop][1] if prop in PROPERTIES else unit.replace("angstrom", "Å").replace("**", "") or props.unit_of(prop)
        rows.append({"paper_id": row.get("paper_id", ""), "title": row.get("title", ""), "property": prop,
                     "material": row.get("material_formula", ""), "value": value, "unit": unit, "component": "",
                     "origin": row.get("data_origin", ""), "mobile_ion": "", "plausibility": "",
                     "temperature": shown(row), "attribution": row.get("attribution", ""),
                     "extracted_from": row.get("extracted_from", ""), "page": row.get("page", ""),
                     "confidence": row.get("confidence", ""), "sentence": row.get("sentence", ""),
                     "source": folder.name})
    return pd.DataFrame(rows)


def _paper_key(row) -> str:
    doi = str(row.get("doi", "") or "").strip().lower()
    if doi and doi != "none":
        return "doi:" + doi
    sha = str(row.get("file_sha256", "") or "").strip()
    return "sha:" + sha if sha and sha != "none" else "id:" + str(row.get("paper_id", ""))


def _papers_once(databases: Sequence[Database]) -> List[Dict[str, str]]:
    """Every paper of the databases, in a fixed order. A paper in two databases is taken from the first."""
    rows, seen = [], set()
    for database in databases:
        if database.papers.empty:
            continue
        for _, row in database.papers.iterrows():
            key = _paper_key(row)
            if key in seen:
                continue
            seen.add(key)
            rows.append({**row.to_dict(), "source": database.folder.name, "_key": key})
    rows.sort(key=lambda r: (r["source"], r["paper_id"]))
    return rows


def sample_papers(databases: Sequence[Database], count: int, seed: int) -> pd.DataFrame:
    """`count` papers drawn at random — with and without extracted values alike, so the recall is honest —
    the same ones for the same databases and seed."""
    rows = _papers_once(databases)
    chosen = random.Random(seed).sample(rows, min(count, len(rows))) if rows else []
    chosen.sort(key=lambda r: (r["source"], r["paper_id"]))
    return pd.DataFrame(chosen)


def _pdf_link(row) -> str:
    """The link of the paper's PDF on this computer ("" when the paper has none): Excel opens the file itself."""
    path = str(row.get("pdf_path", "") or "")
    return file_url(path) if path else ""


class NoPaperToDraw(ValueError):
    """None of the papers of the databases can be drawn (no PDF of them is on this computer any more)."""


def _recorded_paths(folder: Path) -> Dict[str, str]:
    """Where the extraction last read each PDF of a results folder (its status file), by file name and by paper id.
    Read once per folder: a database of tens of thousands of papers is looked through in a moment."""
    from mme.extraction import filestatus
    found: Dict[str, str] = {}
    for line in filestatus.read(str(folder)):
        path = line.get("path") or ""
        if not path:
            continue
        found.setdefault("file:" + (line.get("file") or ""), path)
        if line.get("paper_id"):
            found.setdefault("id:" + line["paper_id"], path)
    return found


def _local_pdf(recorded: Dict[str, str], row) -> str:
    """Where the PDF of a paper is on this computer now, "" when it was deleted (or never was here): where the
    extraction last read it (the status file), else where papers.csv says it was read from."""
    candidates = [recorded.get("file:" + str(row.get("filename", "") or "")),
                  recorded.get("id:" + str(row.get("paper_id", "") or "")),
                  path_from_url(str(row.get("source_url", "") or ""))]
    return next((os.path.abspath(c) for c in candidates if c and os.path.isfile(c)), "")


def _find_pdfs(databases: Sequence["Database"], getter_for: Optional[Callable[[Path], Optional["Getter"]]]
               ) -> Tuple[int, Dict[str, "Getter"]]:
    """Gives each paper `pdf_path`, "" when its PDF was deleted. Where deleted PDFs can be got again (`getter_for` of
    the folder), every paper stays; elsewhere only those with their PDF do, since a paper is checked against it.
    Returns how many were left out, and what gets the PDFs again, by the name of the results folder."""
    left_out = 0
    getters: Dict[str, Getter] = {}
    for db in databases:
        if db.papers.empty:
            continue
        recorded = _recorded_paths(db.folder)
        paths = [_local_pdf(recorded, row) for row in db.papers.to_dict("records")]
        getter = getter_for(db.folder) if getter_for is not None and not all(paths) else None
        if getter is not None:
            getters[db.folder.name] = getter
            db.papers = db.papers.assign(pdf_path=paths)
            continue
        keep = pd.Series([bool(p) for p in paths], index=db.papers.index)
        left_out += int((~keep).sum())
        db.papers = db.papers.assign(pdf_path=paths)[keep].reset_index(drop=True)
        if len(db.values):
            db.values = db.values[db.values["paper_id"].isin(set(db.papers["paper_id"]))].reset_index(drop=True)
    return left_out, getters


# Gets the PDFs of the papers of a results folder again: paper_id → its line of the report (source_pdfs.collect), with
# `path`, where the PDF now is ("" when it could not be had).
Getter = Callable[[List[str]], Dict[str, Dict[str, str]]]


def draw(databases: Sequence[Database], count: int, seed: int, getters: Dict[str, Getter]
         ) -> Tuple[pd.DataFrame, List[Dict[str, str]]]:
    """The papers of sample_papers, each with its PDF: one deleted since the extraction is got again. A paper whose PDF
    cannot be had is replaced by the next one of an order as random as the draw, fixed by the seed. Returns the papers
    and those that could not be had. At most three times `count` papers are tried: without the internet, it ends."""
    first = sample_papers(databases, count, seed).to_dict("records")
    taken = {row["_key"] for row in first}
    spare = sorted((row for row in _papers_once(databases) if row["_key"] not in taken),
                   key=lambda row: hashlib.sha256(f"{seed}:{row['_key']}".encode()).hexdigest())
    line_up = (first + spare)[:max(3 * count, 20)]
    drawn, lost = [], []
    while line_up and len(drawn) < count:
        batch, line_up = line_up[:count - len(drawn)], line_up[count - len(drawn):]
        got: Dict[str, Dict[str, Dict[str, str]]] = {}
        for source, get in getters.items():
            away = [row["paper_id"] for row in batch if row["source"] == source and not row.get("pdf_path")]
            got[source] = get(away) if away else {}
        for row in batch:
            line = {} if row.get("pdf_path") else got.get(row["source"], {}).get(row["paper_id"], {})
            if line.get("path"):
                row = {**row, "pdf_path": line["path"], "pdf_is": _IS.get(line.get("same_file", ""), "downloaded again")}
            if row.get("pdf_path"):
                drawn.append(row)
            else:
                doi = row.get("doi", "")
                lost.append({"paper_id": row["paper_id"], "title": row.get("title", ""), "doi": "" if doi == "NONE" else doi,
                             "address": line.get("address", ""), "why": line.get("why", "")})
    drawn.sort(key=lambda r: (r["source"], r["paper_id"]))
    return pd.DataFrame(drawn), lost


def build(databases: Sequence[Database], papers: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """The sheets of the workbook for the papers drawn, as tables."""
    values_by_source = {db.folder.name: db.values for db in databases}
    paper_rows, value_rows = [], []
    for number, (_, paper) in enumerate(papers.iterrows(), start=1):
        all_values = values_by_source.get(paper["source"])
        mine = all_values[all_values["paper_id"] == paper["paper_id"]] if all_values is not None and len(all_values) else []
        paper_rows.append({
            "paper_no": number, "paper_id": paper["paper_id"], "title": paper.get("title", ""),
            "doi": paper.get("doi", "") if paper.get("doi", "") not in ("NONE",) else "",
            "year": paper.get("publication_year", ""), "pdf": _pdf_link(paper), "values_extracted": len(mine),
            "done": "", "annotator": "", "note": "", "source": paper["source"],
            "pdf_is": paper["pdf_is"] if isinstance(paper.get("pdf_is"), str) else "",
        })
        if len(mine):
            order = props.order(mine["property"])
            mine = mine.assign(_order=mine["property"].map(order.index), _last=mine["material"].astype(str).str.startswith(NO_FORMULA)).sort_values(
                ["_order", "_last", "material"], kind="stable")
            link = _pdf_link(paper)  # each value row opens its paper too
            for _, value in mine.iterrows():
                value_rows.append({**{c: value.get(c, "") for c in SHOWN if c in value}, "paper_no": number,
                                   "pdf": link, "source": paper["source"]})
    values = pd.DataFrame(value_rows, columns=VALUES_COLUMNS)
    values["row_id"] = [f"V{n:05d}" for n in range(1, len(values) + 1)]
    values = values.astype(object).fillna("")
    # Every property the Missed sheet offers: the four, those chosen in the extraction settings, those with values.
    chosen = {p for db in databases for p in props.wished(db.folder)}
    counts = values["property"].value_counts().to_dict() if len(values) else {}
    listed = pd.DataFrame([{"property": p, "unit": props.unit_of(p), "in_extraction_settings": "yes" if p in chosen else "",
                            "values_to_check": int(counts.get(p, 0))} for p in props.listed(databases)],
                          columns=PROPERTY_COLUMNS)
    return {"papers": pd.DataFrame(paper_rows, columns=PAPERS_COLUMNS), "values": values, "properties": listed}


def fingerprint(databases: Iterable[Database]) -> str:
    digest = hashlib.sha256()
    for database in databases:
        for name in ["papers", *PROPERTIES, "properties", "unassigned_values"]:
            path = database.folder / f"{name}.csv"
            if path.exists():
                digest.update(path.name.encode())
                digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def write(path: Path, sheets: Dict[str, pd.DataFrame], about: Dict[str, str]) -> None:
    """The workbook: Guide, Papers, Values, Missed, About — with drop-down lists, the columns to fill in
    yellow, a link to each PDF."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    bold, header_fill = Font(bold=True), PatternFill("solid", fgColor="DCE6F1")
    fill_me = PatternFill("solid", fgColor="FFF6CC")
    book = Workbook()

    guide = book.active
    guide.title = "Guide"
    for n, line in enumerate(GUIDE.splitlines(), start=1):
        guide.cell(row=n, column=1, value=line).font = Font(bold=(n == 1), size=13 if n == 1 else 11)
    guide.column_dimensions["A"].width = 130

    def table(title: str, frame: pd.DataFrame, columns: List[str], widths: Dict[str, int], yellow: Iterable[str],
              blank_rows: int = 0):
        sheet = book.create_sheet(title)
        sheet.append(columns)
        for cell in sheet[1]:
            cell.font, cell.fill = bold, header_fill
        for record in frame[columns].itertuples(index=False):
            sheet.append([_cell(v) for v in record])
        last = max(sheet.max_row, 1 + blank_rows)
        for name in yellow:
            col = get_column_letter(columns.index(name) + 1)
            for row in range(2, last + 1):
                sheet[f"{col}{row}"].fill = fill_me
        for name, width in widths.items():
            sheet.column_dimensions[get_column_letter(columns.index(name) + 1)].width = width
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{max(last, 2)}"
        return sheet, last

    def choose(sheet, columns, name, options, last):
        if last < 2:
            return  # no row to choose for (no value was extracted from the papers drawn)
        col = get_column_letter(columns.index(name) + 1)
        rule = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
        rule.error, rule.errorTitle = "Pick one of the list (or leave it empty).", name
        sheet.add_data_validation(rule)
        rule.add(f"{col}2:{col}{last}")

    papers = sheets["papers"]
    sheet, last = table("Papers", papers, PAPERS_COLUMNS,
                        {"paper_id": 34, "title": 70, "doi": 28, "pdf": 14, "note": 30, "pdf_is": 48}, ["done", "annotator", "note"])
    choose(sheet, PAPERS_COLUMNS, "done", ["yes"], last)
    pdf_col = PAPERS_COLUMNS.index("pdf") + 1
    for row in range(2, last + 1):
        cell = sheet.cell(row=row, column=pdf_col)
        if cell.value:
            cell.hyperlink, cell.value, cell.font = cell.value, "open the PDF", Font(color="1F5F99", underline="single")
    sheet.column_dimensions[get_column_letter(PAPERS_COLUMNS.index("source") + 1)].hidden = True

    values = sheets["values"]
    sheet, last = table("Values", values, VALUES_COLUMNS,
                        {"paper_id": 26, "title": 30, "property": 20, "material": 20, "sentence": 90, "true_material": 18,
                         "error_type": 24, "note": 30}, TO_FILL)
    choose(sheet, VALUES_COLUMNS, "verdict", VERDICTS, last)
    choose(sheet, VALUES_COLUMNS, "true_component", COMPONENTS, last)
    choose(sheet, VALUES_COLUMNS, "true_origin", ORIGINS, last)
    choose(sheet, VALUES_COLUMNS, "error_type", ERROR_TYPES, last)
    pdf_col = VALUES_COLUMNS.index("pdf") + 1  # each value opens its paper, as in the Papers sheet
    for row in range(2, last + 1):
        cell = sheet.cell(row=row, column=pdf_col)
        if cell.value:
            cell.hyperlink, cell.value, cell.font = cell.value, "open the PDF", Font(color="1F5F99", underline="single")
    sheet.column_dimensions[get_column_letter(pdf_col)].width = 14
    sentence_col = get_column_letter(VALUES_COLUMNS.index("sentence") + 1)
    for row in range(2, last + 1):
        sheet[f"{sentence_col}{row}"].alignment = Alignment(wrap_text=False, vertical="top")
    sheet.column_dimensions[get_column_letter(VALUES_COLUMNS.index("source") + 1)].hidden = True

    missed = pd.DataFrame(columns=MISSED_COLUMNS)
    sheet, last = table("Missed", missed, MISSED_COLUMNS,
                        {"paper_id": 34, "property": 22, "material": 22, "sentence": 60, "note": 30}, MISSED_COLUMNS,
                        blank_rows=MISSED_ROWS)
    # The paper drop-down reads the Papers sheet (a literal list would pass Excel's 255-character limit).
    paper_col = get_column_letter(PAPERS_COLUMNS.index("paper_id") + 1)
    rule = DataValidation(type="list", formula1=f"=Papers!${paper_col}$2:${paper_col}${len(papers) + 1}",
                          allow_blank=True)
    sheet.add_data_validation(rule)
    rule.add(f"A2:A{last}")
    # The property drop-down reads the Properties sheet: every property chosen in the extraction settings (a literal
    # list of thirty of them would pass the same limit).
    listed = sheets.get("properties")
    if listed is None or listed.empty:
        listed = pd.DataFrame([{"property": p, "unit": props.unit_of(p), "in_extraction_settings": "",
                                "values_to_check": ""} for p in PROPERTIES], columns=PROPERTY_COLUMNS)
    rule = DataValidation(type="list", formula1=f"=Properties!$A$2:$A${len(listed) + 1}", allow_blank=True)
    rule.error, rule.errorTitle = "Pick a property of the list (the Properties sheet).", "property"
    sheet.add_data_validation(rule)
    prop_col = get_column_letter(MISSED_COLUMNS.index("property") + 1)
    rule.add(f"{prop_col}2:{prop_col}{last}")
    choose(sheet, MISSED_COLUMNS, "component", COMPONENTS, last)
    choose(sheet, MISSED_COLUMNS, "origin", ORIGINS, last)

    sheet, _ = table("Properties", listed, PROPERTY_COLUMNS,
                     {"property": 32, "unit": 14, "in_extraction_settings": 22, "values_to_check": 16}, [])
    sheet.cell(row=len(listed) + 3, column=1,
               value="The properties of the Missed sheet's drop-down list. A value written with no unit is read in the "
                     "unit shown here.").font = Font(italic=True)

    lost = sheets.get("not_found")
    if lost is not None and len(lost):
        sheet, _ = table("Not found", lost, NOT_FOUND_COLUMNS,
                         {"paper_id": 34, "title": 70, "doi": 28, "address": 44, "why": 60}, [])
        sheet.cell(row=len(lost) + 3, column=1,
                   value="Drawn too, but their PDF was deleted and could not be downloaded again: the next papers at "
                         "random took their place. Nothing to fill in here.").font = Font(italic=True)

    info = book.create_sheet("About")
    for key, value in about.items():
        info.append([key, value])
        info.cell(row=info.max_row, column=1).font = bold
    info.column_dimensions["A"].width = 26
    info.column_dimensions["B"].width = 110

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    book.save(temporary)
    put_in_place(temporary, path)  # never a half-written workbook


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, float) and value != value:
        return ""
    if isinstance(value, str):
        number = _as_number(value)
        return value if number is None else number
    return value


def _as_number(text: str) -> Optional[float]:
    """"0.31" → 0.31 so Excel shows numbers as numbers (ids and DOIs stay text)."""
    stripped = text.strip()
    if not stripped or stripped[0] == "0" and len(stripped) > 1 and stripped[1] != ".":
        return None
    try:
        number = float(stripped)
    except ValueError:
        return None
    return int(number) if number.is_integer() and "." not in stripped and "e" not in stripped.lower() else number


def _keep(database: Database, keep: pd.Series) -> int:
    """Only the papers `keep` is true for stay in the database, with their values; returns how many were left out."""
    database.papers = database.papers[keep].reset_index(drop=True)
    if len(database.values):
        database.values = database.values[
            database.values["paper_id"].isin(set(database.papers["paper_id"]))].reset_index(drop=True)
    return int((~keep).sum())


def _legal_only(databases: Sequence[Database], log: Optional[Path] = None) -> int:
    """Keeps in each database only the papers with a legal copy recorded (or the user's own PDFs, part 1);
    returns how many were left out."""
    from .legal import origins_of
    origins = origins_of([db.folder for db in databases], log)
    return sum(_keep(db, db.papers["paper_id"].map(lambda paper_id: origins.get(paper_id, (False, ""))[0]))
               for db in databases if not db.papers.empty)


def _name(text: object) -> str:
    """A paper as a list names it, its file or its DOI, written one way: 10.1002/ADFM.1 is 10.1002_adfm.1.pdf."""
    name = str(text or "").strip().lower().replace("/", "_")
    return name[:-4] if name.endswith(".pdf") else name


def _not_read(databases: Sequence[Database], already_read: Iterable[str]) -> int:
    """Takes out of each database the papers listed as read before; returns how many there were."""
    listed = {_name(line) for line in already_read} - {""}
    named_by = ["paper_id", "filename", "doi"]
    return sum(_keep(db, ~db.papers.reindex(columns=named_by).map(_name).isin(listed).any(axis=1))
               for db in databases if listed and not db.papers.empty)


def _only_subject(databases: Sequence[Database],
                  subject_of: Callable[[Path, List[Dict[str, str]]], Optional[Set[str]]]) -> int:
    """Keeps in each database only the papers of the subject measured; returns how many were left out."""
    left_out = 0
    for db in databases:
        chosen = subject_of(db.folder, db.papers.to_dict("records")) if not db.papers.empty else None
        if chosen is not None:
            left_out += _keep(db, db.papers["paper_id"].isin(chosen))
    return left_out


def make(sources: Sequence[Path], out: Path, count: int, seed: int, version: str,
         legal_only: bool = False, log: Optional[Path] = None,
         getter_for: Optional[Callable[[Path], Optional[Getter]]] = None,
         subject_of: Optional[Callable[[Path, List[Dict[str, str]]], Optional[Set[str]]]] = None,
         already_read: Iterable[str] = ()) -> Dict[str, int]:
    """Draws the papers and writes the workbook. `getter_for(results folder)` gives what downloads its deleted PDFs
    again, or None: only its papers whose PDF is still here are drawn then. `subject_of(results folder, its papers)`
    gives the papers of the subject measured (subject.py), or None to draw from them all. `already_read`: the papers
    (file names, or DOIs) the rules were written or checked with, never drawn."""
    databases = [read_database(Path(s)) for s in sources if Path(s).is_dir()]
    papers_in_all = sum(len(db.papers) for db in databases)
    read_before = _not_read(databases, already_read)
    if read_before and not any(len(db.papers) for db in databases):
        raise NoPaperToDraw(f"No paper can be drawn: all {read_before:,} are listed as read before, to write or check "
                            "the extraction rules. The accuracy is measured on papers the rules have never seen.")
    left_out = _legal_only(databases, log) if legal_only else 0
    off_subject = _only_subject(databases, subject_of) if subject_of is not None else 0
    if off_subject and not any(len(db.papers) for db in databases):
        raise NoPaperToDraw(f"No paper can be drawn: none of the {off_subject:,} papers is a scientific article about "
                            "batteries. In a terminal, mme-eval sheet --any-subject draws from every paper.")
    deleted, getters = _find_pdfs(databases, getter_for)
    if not any(len(db.papers) for db in databases):
        raise NoPaperToDraw(
            "No paper can be drawn: none of the papers" + (" with a record of a legal copy" if legal_only else "")
            + f" has its PDF on this computer any more ({deleted:,} PDF(s) deleted or moved). A paper is checked "
            "against its PDF, so only papers whose PDF is still here are drawn. Download or extract papers again, "
            "then make the Excel file.")
    papers, lost = draw(databases, count, seed, getters)
    if papers.empty:
        raise NoPaperToDraw(f"None of the {len(lost)} papers tried has its PDF on this computer, and none could be "
                            "downloaded again. Check the internet connection, then make the Excel file again.")
    sheets = build(databases, papers)
    sheets["not_found"] = pd.DataFrame(lost, columns=NOT_FOUND_COLUMNS)
    again = int((sheets["papers"]["pdf_is"] != "").sum())
    about = {
        "made": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "software": f"MoukhlijMatExtract {version}".strip(),
        "databases": " ; ".join(str(db.folder) for db in databases),
        "databases fingerprint": fingerprint(databases),
        "papers in the databases": str(papers_in_all),
        "papers drawn from": ("only those with a legal copy recorded (or the authors' own): "
                              f"{papers_in_all - read_before - left_out} of {papers_in_all}") if legal_only else "every paper",
        "papers read before (not drawn)": str(read_before),
        "subject": (f"only the scientific articles about batteries (mme/evaluation/subject.py): {off_subject} other papers "
                    "were not drawn") if subject_of is not None else "every paper",
        "papers without their PDF here (not drawn)": str(deleted),
        "papers drawn": str(len(sheets["papers"])),
        "PDFs downloaded again": f"{again} ({int((sheets['papers']['pdf_is'] == SAME).sum())} the same file as the one read)",
        "papers replaced (PDF not found)": str(len(lost)),
        "seed": str(seed),
        "values to check": str(len(sheets["values"])),
        "tolerance": "activation energy: 1 % or 0.002 eV; conductivities, diffusion: 2 % (log scale)",
    }
    write(out, sheets, about)
    return {"papers": len(sheets["papers"]), "values": len(sheets["values"]),
            "without_values": int((sheets["papers"]["values_extracted"] == 0).sum()) if len(sheets["papers"]) else 0,
            "left_out": left_out, "deleted": deleted, "again": again, "lost": len(lost),
            "off_subject": off_subject, "read_before": read_before}
