# mme/web/averageScrap/download_log.py
"""The record of every download: one line per paper tried, in download_log.csv of the job's papers folder — when,
in which run, what came of it in plain words (downloaded, not downloaded, waiting), where the copy came from or why
there is none, and what can be done. Written by every download, from the window or the terminal; read by the
Downloads tab of the Web scraping window. Lines are only ever added: the record of earlier runs is kept.

Next to it, download_status.csv says where every paper to download stands now, one line each (`write_status`):
downloaded, extracted, damaged, not downloaded (why, and what to do), waiting, to download, or its PDF deleted. A
paper whose PDF is deleted before it is extracted (a damaged one) is downloaded again by the next download; one
already extracted is not (its values are in the database)."""

import csv
import os
import threading
from datetime import datetime
from typing import Dict, List, Optional

from mme.extraction import safefile
from mme.web.averageScrap import by_hand
from mme.web.averageScrap.ids import file_stem
from mme.web.averageScrap.ledger import APPROVED, CLOSED, DOWNLOADED, EXTRACTED, FAILED, Candidate, Ledger

LOG_NAME = "download_log.csv"
COLUMNS = ("time", "run", "result", "doi", "title", "year", "journal", "source", "why", "what_to_do", "file",
           "link", "detail", "key")
GOT, MISSED, WAITING = "downloaded", "not downloaded", "waiting"
WAIT_WHY = "a site was busy or limited requests"
WAIT_TODO = "Nothing: it is tried again at the end of this download, or by the next one."
_lock = threading.Lock()


def path_of(folder: str) -> str:
    return os.path.join(folder, LOG_NAME)


def result_of(c: Candidate) -> str:
    """What came of a paper's download, in one word: downloaded, not downloaded, or waiting."""
    if c.status in (DOWNLOADED, EXTRACTED):
        return GOT
    if c.status == FAILED and (c.error or "").startswith("waiting"):
        return WAITING
    return MISSED


def entry(c: Candidate, run: str, when: Optional[datetime] = None) -> Dict[str, str]:
    """The line of the log for a paper, as it stands in the ledger after its download."""
    result = result_of(c)
    if result == GOT:
        why, todo = "", ""
    elif result == WAITING:
        why, todo = WAIT_WHY, WAIT_TODO
    else:
        reason = by_hand.reason_of(c) if c.status in (FAILED, CLOSED) else by_hand.NOT_FOUND
        why, todo = reason, by_hand.REASONS[reason]
    return {"time": (when or datetime.now()).strftime("%Y-%m-%d %H:%M:%S"), "run": run, "result": result,
            "doi": c.doi, "title": c.title, "year": str(c.year or ""), "journal": c.journal,
            "source": c.source_used if result == GOT else "", "why": why, "what_to_do": todo,
            "file": c.file if result == GOT else "",
            "link": f"https://doi.org/{c.doi}" if c.doi else (c.landing_url or ""),
            "detail": (c.error or "")[:300] if result != GOT else "", "key": c.key}


def add(folder: str, row: Dict[str, str]) -> None:
    """Appends one line (the header first, for a new log). A log that cannot be written is said, not fatal."""
    path = path_of(folder)
    with _lock:
        new = not os.path.exists(path) or os.path.getsize(path) == 0
        with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            if new:
                writer.writeheader()
            writer.writerow(row)


def read(folder: str) -> List[Dict[str, str]]:
    """Every line of the log, oldest first. Empty when there is none yet. A line still being written by a running
    download (read half-way: its last column, the key, missing) is left for the next reading."""
    try:
        with open(path_of(folder), encoding="utf-8-sig", newline="") as f:
            return [row for row in csv.DictReader(f) if row.get("key") and row.get("result")]
    except OSError:
        return []


def last_run(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """The lines of the latest run. A paper tried again later in the same run keeps its last line only."""
    if not rows:
        return []
    run = rows[-1]["run"]
    latest: Dict[str, Dict[str, str]] = {}
    for row in rows:
        if row["run"] == run:
            latest[row["key"]] = row
    return list(latest.values())


# ----------------------------------------------------------------------
# download_status.csv: where every paper to download stands now
# ----------------------------------------------------------------------
STATUS_NAME = "download_status.csv"
STATUS_COLUMNS = ("status", "doi", "title", "year", "journal", "file", "extraction", "why", "what_to_do", "source",
                  "link", "key")
DAMAGED, PDF_DELETED, EXTRACTED_GONE, TO_DOWNLOAD = "damaged", "PDF deleted", "extracted, PDF deleted", "to download"
# The order of the file: what needs a person first.
STATUS_ORDER = (DAMAGED, MISSED, WAITING, PDF_DELETED, TO_DOWNLOAD, GOT, "extracted", EXTRACTED_GONE)


def file_of(c: Candidate) -> str:
    """The name of the paper's PDF in the papers folder."""
    return c.file or f"{file_stem(c.key)}.pdf"


def status_rows(folder: str, ledger: Ledger, output_dir: str = "") -> List[Dict[str, str]]:
    """One line per paper approved for download, as it stands now. The extraction's result of each PDF is read
    from extraction_status.csv of `output_dir` (mme/extraction/filestatus.py), when there is one."""
    from mme.extraction import filestatus  # the extraction's record of each PDF
    extraction = {row["file"]: row for row in filestatus.read(output_dir)} if output_dir else {}
    rows = []
    for c in ledger.all(APPROVED, DOWNLOADED, EXTRACTED, FAILED, CLOSED):
        name = file_of(c)
        here = os.path.isfile(os.path.join(folder, name))
        read = extraction.get(name, {}) if c.status in (DOWNLOADED, EXTRACTED) else {}
        result, why, todo = "", "", ""
        if c.status == APPROVED:
            result, why, todo = TO_DOWNLOAD, "approved, not tried yet", "Nothing: the next “3 · Download” gets it."
        elif c.status in (FAILED, CLOSED):
            result = result_of(c)
            line = entry(c, "")
            why, todo = line["why"], line["what_to_do"]
        elif c.status == DOWNLOADED and not here:
            result, why = PDF_DELETED, "its PDF is no longer in the papers folder, and it was not extracted"
            todo = "Nothing: the next “3 · Download” gets it again."
        elif c.status == DOWNLOADED and read.get("result") == filestatus.DAMAGED:
            result, why = DAMAGED, read.get("why", "the file cannot be read")
            todo = "Delete the PDF from the papers folder: the next “3 · Download” gets it again."
        elif c.status == DOWNLOADED:
            result, todo = GOT, ("Nothing: tried again by the next extraction." if read.get("result") == filestatus.FAILED
                                 else "Nothing: the next extraction reads it.")
            why = read.get("why", "") if read.get("result") == filestatus.FAILED else ""
        elif not here:
            result, why = EXTRACTED_GONE, "its PDF was deleted after it was extracted"
            todo = "Nothing: its values are in the database; it is not downloaded again."
        else:
            result = "extracted"
            why = read.get("why", "")
            todo = filestatus.TODO.get(read.get("result", ""), "Nothing: its values are in the database.")
        rows.append({"status": result, "doi": c.doi, "title": c.title, "year": str(c.year or ""), "journal": c.journal,
                     "file": name if c.status in (DOWNLOADED, EXTRACTED) else "",
                     "extraction": read.get("result", ""), "why": why, "what_to_do": todo,
                     "source": c.source_used if c.status in (DOWNLOADED, EXTRACTED) else "",
                     "link": f"https://doi.org/{c.doi}" if c.doi else (c.landing_url or ""), "key": c.key})
    order = {status: n for n, status in enumerate(STATUS_ORDER)}
    rows.sort(key=lambda r: (order.get(r["status"], len(STATUS_ORDER)), r["doi"] or r["key"]))
    return rows


def write_status(folder: str, ledger: Ledger, output_dir: str = "") -> Dict[str, int]:
    """Writes download_status.csv in the papers folder; returns how many papers are in each status."""
    rows = status_rows(folder, ledger, output_dir)
    path = os.path.join(folder, STATUS_NAME)
    os.makedirs(folder, exist_ok=True)
    temporary = path + ".tmp"
    with _lock:
        with open(temporary, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=STATUS_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        safefile.replace(temporary, path)
    counts: Dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return counts
