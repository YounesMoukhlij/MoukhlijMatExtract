# mme/extraction/filestatus.py
"""What came of every PDF the extraction has seen, one line each, in extraction_status.csv of the output folder
(next to papers.csv). The line of a PDF says whether it was extracted with values, read in full with none of the
values looked for (no data), could not be read because the file is damaged, failed for another reason, or was
skipped as a copy of another PDF — and what can be done about it. The damaged ones come first: those the web
part downloaded are deleted by themselves (`delete_damaged`) and the next download gets them again (a PDF of your own:
put a good copy in its place).

The file is rewritten at every save of a run, so it always says where each PDF stands now: a PDF read again
(a damaged one, replaced by a good copy) gets its new line; a PDF already in the database keeps the line of the run
that read it; a PDF no longer in the folder keeps its line, with pdf_in_folder "no". It holds the paths of this
computer, so a rebuild leaves it in place (exporter.RECORD_FILES); and it is written only when it changes.

extraction_log.csv, beside it, is the history: one line per PDF read, when, in which run, with what result. Lines
are only ever added. The Tracking window (gui/tracking.py) shows both."""

import csv
import io
import logging
import os
from datetime import datetime
from typing import Dict, List, Optional, Set

import pandas as pd

from . import safefile
from .exporter import CATEGORY_FIELDS
from .models import PaperData

STATUS_NAME = "extraction_status.csv"
# The history: one line per PDF read, every run kept (the status file holds each PDF's last result only).
LOG_NAME = "extraction_log.csv"
LOG_COLUMNS = ("time", "run", "file", "result", "values", "why", "paper_id")
# Records of this computer kept next to a database, not tables of it: left out of a rebuild's archive.
RECORDS = (STATUS_NAME, LOG_NAME)
COLUMNS = ("file", "result", "values", "materials", "why", "what_to_do", "pdf_in_folder", "paper_id", "checked_at",
           "path")
EXTRACTED, NO_DATA, DAMAGED, FAILED, COPY = "extracted", "no data", "damaged", "failed", "copy"
# The order of the file: what needs a person first.
ORDER = (DAMAGED, FAILED, NO_DATA, EXTRACTED, COPY)
TODO = {
    EXTRACTED: "Nothing: its values are in the database.",
    NO_DATA: "Nothing: the paper was read in full but holds none of the values looked for in its text and tables "
             "(a value printed only inside a figure is not read). Downloading it again gives the same file.",
    DAMAGED: "A PDF the web part downloaded is deleted by itself at the end of the extraction, and the next "
             "“3 · Download” looks for a good copy. For a PDF of your own, put a good copy in its place, or delete it "
             "(“Delete the extracted PDFs…” offers it). Until then it is tried again by every extraction.",
    FAILED: "Nothing at first: it is tried again by the next extraction. If it fails again, the log has the error.",
    COPY: "Nothing: the same file, or the same article, as another PDF, read once. “Delete the extracted PDFs…” "
          "deletes the copy too.",
}
GONE = "Deleted from the folder."
SAME_FILE = "the same file as "  # why a copy is one, then the paper it is a copy of
SAME_ARTICLE = "another file of the article "
_TIME = "%Y-%m-%d %H:%M:%S"


def path_of(output_dir: str) -> str:
    return os.path.join(output_dir, STATUS_NAME)


def log_path_of(output_dir: str) -> str:
    return os.path.join(output_dir, LOG_NAME)


def read_log(output_dir: str) -> List[Dict[str, str]]:
    """Every line of the history, oldest first; empty when there is none yet. A line still being written is left out."""
    try:
        with open(log_path_of(output_dir), encoding="utf-8-sig", newline="") as f:
            return [row for row in csv.DictReader(f) if row.get("file") and row.get("paper_id") is not None]
    except OSError:
        return []


def read(output_dir: str) -> List[Dict[str, str]]:
    """Every line of the file; empty when there is none yet."""
    try:
        with open(path_of(output_dir), encoding="utf-8-sig", newline="") as f:
            return [row for row in csv.DictReader(f) if row.get("file")]
    except OSError:
        return []


def copies(output_dir: str, input_dir: str, papers: Set[str], deleted: bool = False) -> Set[str]:
    """The PDFs of a folder the last extraction found to be the same file as a paper of the database (`papers`: its
    file names and ids), under another name. One put there since is not known yet: it is not among them. `deleted`:
    those deleted since are given too (their values are the paper's, in the database)."""
    found = set()
    for row in read(output_dir):
        if row.get("result") != COPY or row.get("why", "").removeprefix(SAME_FILE) not in papers:
            continue
        if not os.path.exists(os.path.join(input_dir, row["file"])):
            if deleted:
                found.add(row["file"])
            continue
        try:
            changed = os.path.getmtime(os.path.join(input_dir, row["file"]))
            if changed <= datetime.strptime(row.get("checked_at", ""), _TIME).timestamp() + 1:
                found.add(row["file"])
        except (OSError, ValueError):
            continue
    return found


def not_read(output_dir: str, since: float = 0.0) -> List[Dict[str, str]]:
    """The PDFs that could not be read (damaged, or failed) in the runs since then."""
    found = []
    for row in read(output_dir):
        if row.get("result") in (DAMAGED, FAILED):
            try:
                if datetime.strptime(row.get("checked_at", ""), _TIME).timestamp() + 1 >= since:
                    found.append(row)
            except ValueError:
                continue
    return found


def is_damage(error: BaseException) -> bool:
    """True when the error is the file's, not the program's: a PDF that does not open, or that PyMuPDF cannot read."""
    from .parser import DamagedPDF
    from .readers import UnreadableFile
    module = type(error).__module__ or ""
    return isinstance(error, (DamagedPDF, UnreadableFile)) or module.split(".")[0] in ("fitz", "pymupdf", "mupdf")


def looks_like_pdf(path: str) -> bool:
    """Whether the file starts as a PDF does (%PDF in its first kilobyte): a web page saved under .pdf does not."""
    try:
        with open(path, "rb") as f:
            return b"%PDF" in f.read(1024)
    except OSError:
        return True  # not there, or not readable: nothing said of it here


NOT_A_PDF = ("it is not a PDF (a web page or another file saved under .pdf), though it entered the database as a "
             "paper with no data before such files were caught — download it again")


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
        self.run = datetime.now().strftime(_TIME)  # the run each line of the history belongs to
        self._events: List[Dict[str, str]] = []  # the lines of the history not written yet

    def _set(self, filename: str, path: str, result: str, why: str, values: str = "", materials: str = "",
             paper_id: str = "") -> None:
        self.rows[filename] = {"file": filename, "result": result, "values": values, "materials": materials,
                               "why": why, "what_to_do": TODO[result], "pdf_in_folder": "yes", "paper_id": paper_id,
                               "checked_at": datetime.now().strftime(_TIME),
                               "path": os.path.abspath(path)}
        row = self.rows[filename]
        self._events.append({"time": row["checked_at"], "run": self.run, "file": filename, "result": result,
                             "values": values, "why": why, "paper_id": paper_id})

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
        if isinstance(error, OSError) and error.strerror:  # the file is there, and this computer does not give it now
            why = (f"the file could not be opened ({error.strerror}): another program holds it, it is in a cloud folder and "
                   "not downloaded, or you have no right to read it")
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
            here = os.path.isfile(row.get("path") or "")
            if not here and os.path.isfile(os.path.join(self.input_dir, row["file"])):
                here = True  # the folder was moved, or its PDFs put in another one
                row["path"] = os.path.abspath(os.path.join(self.input_dir, row["file"]))
            row["pdf_in_folder"] = "yes" if here else "no"
            # A file read in full with no value that is no PDF at all (an error page saved under .pdf, taken in before
            # such files were caught): damaged, so that it is not taken for extracted — deleted, it is downloaded again.
            if here and row["result"] in (EXTRACTED, NO_DATA) and row.get("values") in ("", "0"):
                if not looks_like_pdf(row["path"]):
                    row.update(result=DAMAGED, values="", why=NOT_A_PDF)
            if not here and row["result"] in (DAMAGED, FAILED):
                row["what_to_do"] = GONE + " A web paper is downloaded again by the next “3 · Download”."
            elif not here:
                row["what_to_do"] = GONE + (" Its values stay in the database; it is not downloaded again."
                                            if row["result"] in (EXTRACTED, NO_DATA) else
                                            " The paper it was a copy of is in the database; it is not downloaded again."
                                            if row["result"] == COPY else "")
            else:
                row["what_to_do"] = TODO.get(row["result"], row.get("what_to_do", ""))
        order = {result: n for n, result in enumerate(ORDER)}
        rows = sorted(self.rows.values(), key=lambda r: (r.get("pdf_in_folder") != "yes",
                                                          order.get(r.get("result"), len(ORDER)), r["file"].lower()))
        self._write_events()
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
        safefile.replace(temporary, path)

    def _write_events(self) -> None:
        """Appends the PDFs read since the last save to the history (the header first, for a new one)."""
        if not self._events:
            return
        os.makedirs(self.output_dir, exist_ok=True)
        path = log_path_of(self.output_dir)
        new = not os.path.exists(path) or os.path.getsize(path) == 0
        with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=LOG_COLUMNS, extrasaction="ignore")
            if new:
                writer.writeheader()
            writer.writerows(self._events)
        self._events = []


# ----------------------------------------------------------------------
# Deleting the PDFs already extracted (their values stay in the database)
# ----------------------------------------------------------------------
READ = (EXTRACTED, NO_DATA)
DELETABLE = (*READ, COPY)


def _checksums(output_dir: str) -> Dict[str, str]:
    """The checksum papers.csv recorded for each file name ("" when it recorded none)."""
    from .exporter import read_table
    path = os.path.join(output_dir, "papers.csv")
    try:
        papers = read_table(path) if os.path.exists(path) else pd.DataFrame()
    except Exception:
        return {}
    if "filename" not in papers.columns:
        return {}
    sums = papers["file_sha256"] if "file_sha256" in papers.columns else [""] * len(papers)
    return {name: (sha or "") for name, sha in zip(papers["filename"], sums)}


def _sha256(path: str) -> str:
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def deletable(output_dir: str, input_dir: str, files: Optional[List[str]] = None) -> List[Dict[str, object]]:
    """The PDFs that can be deleted without losing anything: still in the folder, and the very content of a paper of
    the database (its checksum is one papers.csv recorded, under this name or another: a copy was read once, as the
    paper it is a copy of). A paper read in full before checksums were recorded is known by its name. `files`: only
    these file names. Each one as {file, path, bytes}. Damaged, failed and not yet extracted PDFs are never among
    them."""
    sums = _checksums(output_dir)
    contents = {sha for sha in sums.values() if len(sha) == 64}
    found = []
    for row in read(output_dir):
        name = row["file"]
        if files is not None and name not in files:
            continue
        if row.get("result") not in DELETABLE:
            continue
        path = row.get("path") if os.path.isfile(row.get("path") or "") else os.path.join(input_dir, name)
        if not os.path.isfile(path):
            continue
        by_name = row["result"] in READ and name in sums and len(sums[name]) != 64
        if not by_name and _sha256(path) not in contents:
            continue  # another file now under that name: it was not read
        found.append({"file": name, "path": path, "bytes": os.path.getsize(path)})
    return found


def damaged(output_dir: str, input_dir: str, files: Optional[List[str]] = None) -> List[Dict[str, object]]:
    """The PDFs the extraction found damaged, still in the folder and still damaged: each is opened again, so that a
    good copy put in its place since is never among them. `files`: only these. Each one as {file, path, bytes}."""
    from .pdflib import damage_of
    found = []
    for row in read(output_dir):
        name = row["file"]
        if row.get("result") != DAMAGED or (files is not None and name not in files):
            continue
        path = row.get("path") if os.path.isfile(row.get("path") or "") else os.path.join(input_dir, name)
        if os.path.isfile(path) and (not looks_like_pdf(path) or damage_of(path)):
            found.append({"file": name, "path": path, "bytes": os.path.getsize(path)})
    return found


def downloaded_file(pdf_path: str) -> bool:
    """Whether this is the very file the web part downloaded: the record beside it holds its checksum."""
    import json
    record = sidecar_of(pdf_path)
    if record is None:
        return False
    try:
        with open(record, encoding="utf-8") as f:
            return json.load(f).get("sha256") == _sha256(pdf_path)
    except (OSError, ValueError):
        return False


def delete_damaged(output_dir: str, input_dir: str) -> Dict[str, object]:
    """The damaged PDFs the web part downloaded, moved to the Trash with their records, without a question: they hold
    nothing for the database, and the next download looks for a good copy. A damaged PDF of your own stays: nothing
    would bring it back. Returns what `delete_extracted` does."""
    chosen = [item for item in damaged(output_dir, input_dir) if downloaded_file(str(item["path"]))]
    if not chosen:
        return {"deleted": 0, "bytes": 0, "records": 0, "failed": [], "to_trash": False}
    result = delete_extracted(output_dir, input_dir, chosen=chosen, leftovers=[])
    if result["deleted"]:
        logging.info(f"{result['deleted']} damaged PDF(s) of the web part {'moved to the Trash' if result['to_trash'] else 'deleted'}"
                     f" ({', '.join(str(item['file']) for item in chosen[:5])}{' …' if len(chosen) > 5 else ''}): the next "
                     "“3 · Download” looks for a good copy.")
    for name, why in result["failed"]:
        logging.warning(f"The damaged {name} could not be deleted: {why}")
    return result


def sidecar_of(pdf_path: str) -> Optional[str]:
    """The JSON the web download wrote next to this PDF (mme/web/averageScrap/sidecar.py: same name, .json), when
    there is one. Only a file that is such a record counts: a JSON object naming its source and checksum — never a
    JSON of your own that happens to share the name. Its content is in papers.csv once the PDF is extracted."""
    import json
    path = os.path.splitext(pdf_path)[0] + ".json"
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return path if isinstance(data, dict) and "sha256" in data and "source_service" in data else None


def leftover_sidecars(output_dir: str, input_dir: str) -> List[Dict[str, object]]:
    """The download records left in the folder by a PDF deleted earlier (before deleting took its record along): the
    paper read in full and in the database, its PDF gone. Each one as {file, path, bytes}."""
    sums = _checksums(output_dir)
    found = []
    for row in read(output_dir):
        name = row["file"]
        if row.get("result") not in READ or name not in sums:
            continue
        pdf = os.path.join(input_dir, name)
        if os.path.isfile(pdf) or os.path.isfile(row.get("path") or ""):
            continue
        sidecar = sidecar_of(pdf)
        if sidecar:
            found.append({"file": os.path.basename(sidecar), "path": sidecar, "bytes": os.path.getsize(sidecar)})
    return found


def delete_extracted(output_dir: str, input_dir: str, files: Optional[List[str]] = None,
                     chosen: Optional[List[Dict[str, object]]] = None,
                     leftovers: Optional[List[Dict[str, object]]] = None) -> Dict[str, object]:
    """Moves the deletable PDFs (`deletable`; `chosen`: what it gave, already checked) to the Trash (deleted for good
    where there is none), each with the download record next to it (`sidecar_of`), and the records left by PDFs
    deleted earlier (`leftovers`: what `leftover_sidecars` gave; found here for the whole folder when not given), then
    brings extraction_status.csv up to date. Returns {deleted, bytes, records, failed: [(file, why)], to_trash}. A web
    paper whose PDF is deleted this way is not downloaded again: it is extracted."""
    from pathlib import Path
    from . import outputs
    if chosen is None:
        chosen = deletable(output_dir, input_dir, files)
    if leftovers is None:
        leftovers = leftover_sidecars(output_dir, input_dir) if files is None else []
    failed = outputs.delete([Path(str(item["path"])) for item in chosen])
    gone = {str(path) for path, _ in failed}
    done = [item for item in chosen if str(item["path"]) not in gone]
    # A record goes only with its PDF: a PDF that could not be deleted keeps it.
    records = [p for p in (sidecar_of(str(item["path"])) for item in done) if p]
    records += [str(item["path"]) for item in leftovers if os.path.isfile(str(item["path"]))]
    record_failed = outputs.delete([Path(p) for p in records])
    failed += record_failed
    freed = sum(int(item["bytes"]) for item in done)
    from .exporter import read_table
    papers = os.path.join(output_dir, "papers.csv")
    try:
        ExtractionStatus(output_dir, input_dir).save(read_table(papers) if os.path.exists(papers) else None)
    except Exception:
        pass  # the status is brought up to date by the next run
    return {"deleted": len(done), "bytes": freed, "records": len(records) - len(record_failed),
            "failed": [(os.path.basename(str(path)), why) for path, why in failed], "to_trash": outputs.TO_TRASH}
