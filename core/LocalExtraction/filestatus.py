# LocalExtraction/filestatus.py
"""What came of every PDF the extraction has seen, one line each, in extraction_status.csv of the output folder
(next to papers.csv). The line of a PDF says whether it was extracted with values, read in full with none of the
values looked for (no data), could not be read because the file is damaged, failed for another reason, or was
skipped as a copy of another PDF — and what can be done about it. The damaged ones come first: delete them from
the papers folder and the next download of the web part gets them again (a PDF of your own: put a good copy in
its place).

The file is rewritten at every save of a run, so it always says where each PDF stands now: a PDF read again
(a damaged one, replaced by a good copy) gets its new line; a PDF already in the database keeps the line of the run
that read it; a PDF no longer in the folder keeps its line, with pdf_in_folder "no". It holds the paths of this
computer, so it is never part of a release (export/Release leaves it out); and it is written only when it changes."""

import csv
import io
import os
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from .exporter import CATEGORY_FIELDS
from .models import PaperData

STATUS_NAME = "extraction_status.csv"
COLUMNS = ("file", "result", "values", "materials", "why", "what_to_do", "pdf_in_folder", "paper_id", "checked_at",
           "path")
EXTRACTED, NO_DATA, DAMAGED, FAILED, COPY = "extracted", "no data", "damaged", "failed", "copy"
# The order of the file: what needs a person first.
ORDER = (DAMAGED, FAILED, NO_DATA, EXTRACTED, COPY)
TODO = {
    EXTRACTED: "Nothing: its values are in the database.",
    NO_DATA: "Nothing: the paper was read in full but holds none of the values looked for in its text and tables "
             "(a value printed only inside a figure is not read). Downloading it again gives the same file.",
    DAMAGED: "Delete this PDF: the next “3 · Download” of the web part gets it again. For a PDF of your own, put "
             "a good copy in its place. Until then it is tried again by every extraction.",
    FAILED: "Nothing at first: it is tried again by the next extraction. If it fails again, the log has the error.",
    COPY: "Nothing: the same file as another PDF of the folder, read once. The copy can be deleted.",
}
GONE = "Deleted from the folder."


def path_of(output_dir: str) -> str:
    return os.path.join(output_dir, STATUS_NAME)


def read(output_dir: str) -> List[Dict[str, str]]:
    """Every line of the file; empty when there is none yet."""
    try:
        with open(path_of(output_dir), encoding="utf-8-sig", newline="") as f:
            return [row for row in csv.DictReader(f) if row.get("file")]
    except OSError:
        return []


def is_damage(error: BaseException) -> bool:
    """True when the error is the file's, not the program's: a PDF that does not open, or that PyMuPDF cannot read."""
    from .parser import DamagedPDF
    module = type(error).__module__ or ""
    return isinstance(error, DamagedPDF) or module.split(".")[0] in ("fitz", "pymupdf", "mupdf")


def count_values(paper: PaperData) -> int:
    """The values found in the paper (every property, a material named or not), after any restriction of the run."""
    return sum(len(cands) for name in CATEGORY_FIELDS for cands in (getattr(paper, name, {}) or {}).values())


class ExtractionStatus:
    """The lines of extraction_status.csv: read at the start of a run, changed PDF by PDF, written by `save`."""

    def __init__(self, output_dir: str, input_dir: str, properties: Optional[set] = None):
        self.output_dir = output_dir
        self.input_dir = input_dir
        self.properties = properties
        self.rows: Dict[str, Dict[str, str]] = {row["file"]: row for row in read(output_dir)}

    def _set(self, filename: str, path: str, result: str, why: str, values: str = "", materials: str = "",
             paper_id: str = "") -> None:
        self.rows[filename] = {"file": filename, "result": result, "values": values, "materials": materials,
                               "why": why, "what_to_do": TODO[result], "pdf_in_folder": "yes", "paper_id": paper_id,
                               "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                               "path": os.path.abspath(path)}

    def extracted(self, filename: str, path: str, paper: PaperData) -> str:
        """Records a PDF read in full: extracted, or no data when none of the values looked for is in it."""
        values = count_values(paper)
        if values:
            result, why = EXTRACTED, f"{values} value(s) found"
        else:
            wished = f" of the chosen properties ({', '.join(sorted(self.properties))})" if self.properties else ""
            result, why = NO_DATA, f"read in full ({len(paper.materials)} material(s) named): no value{wished} found"
        self._set(filename, path, result, why, str(values), str(len(paper.materials)), paper.pid)
        return result

    def failed(self, filename: str, path: str, error: Optional[BaseException]) -> str:
        """Records a PDF that could not be read: damaged (the file's fault) or failed (anything else)."""
        result = DAMAGED if error is not None and is_damage(error) else FAILED
        why = str(error) if error is not None else "no paper came out of it"
        from .parser import DamagedPDF
        if result == DAMAGED and not isinstance(error, DamagedPDF):  # PyMuPDF's own words: said as a damaged file
            why = f"the file cannot be read ({why}) — damaged or incomplete"
        self._set(filename, path, result, why[:300])
        return result

    def copy(self, filename: str, path: str, why: str) -> None:
        self._set(filename, path, COPY, why)

    def counts(self) -> Dict[str, int]:
        found: Dict[str, int] = {}
        for row in self.rows.values():
            if row.get("pdf_in_folder") == "yes":
                found[row["result"]] = found.get(row["result"], 0) + 1
        return found

    def save(self, known: Optional[pd.DataFrame] = None) -> None:
        """Writes the file. The PDFs the database holds from a run before this file existed get a line of their own
        (extracted earlier); whether each PDF is still in the folder is checked again."""
        if known is not None and len(known) and "filename" in known.columns:
            for record in known.to_dict("records"):
                name = record.get("filename") or ""
                if name and name not in self.rows:
                    self.rows[name] = {"file": name, "result": EXTRACTED, "values": "",
                                       "materials": str(record.get("n_materials", "")),
                                       "why": "in the database from an earlier run (values not counted here)",
                                       "what_to_do": TODO[EXTRACTED], "paper_id": record.get("paper_id") or name,
                                       "checked_at": "", "path": os.path.abspath(os.path.join(self.input_dir, name))}
        for row in self.rows.values():
            here = os.path.isfile(row.get("path") or "") or os.path.isfile(os.path.join(self.input_dir, row["file"]))
            row["pdf_in_folder"] = "yes" if here else "no"
            if not here and row["result"] in (DAMAGED, FAILED):
                row["what_to_do"] = GONE + " A web paper is downloaded again by the next “3 · Download”."
            elif not here:
                row["what_to_do"] = GONE + (" Its values stay in the database; it is not downloaded again."
                                            if row["result"] in (EXTRACTED, NO_DATA) else "")
            else:
                row["what_to_do"] = TODO.get(row["result"], row.get("what_to_do", ""))
        order = {result: n for n, result in enumerate(ORDER)}
        rows = sorted(self.rows.values(), key=lambda r: (r.get("pdf_in_folder") != "yes",
                                                          order.get(r.get("result"), len(ORDER)), r["file"].lower()))
        text = io.StringIO()
        writer = csv.DictWriter(text, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        path = path_of(self.output_dir)
        content = text.getvalue().encode("utf-8-sig")
        try:
            with open(path, "rb") as f:
                if f.read() == content:
                    return  # unchanged: the file keeps its date (the later steps go by the dates of the folder's files)
        except OSError:
            pass
        os.makedirs(self.output_dir, exist_ok=True)
        temporary = path + ".tmp"
        with open(temporary, "wb") as f:
            f.write(content)
        os.replace(temporary, path)
