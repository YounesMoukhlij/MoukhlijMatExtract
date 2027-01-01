# mme/web/averageScrap/elsewhere.py
"""What the rest of the main folder (~/MoukhlijMatExtract) knows of a paper. Each job keeps its own ledger and its own
database (about.output_for): without this, a paper one job downloaded is downloaded again by every other job that
finds it. Before a download, the DOI of each paper to fetch is looked up in

  - the ledger of every other job (WebScraping/papers*/ledger.sqlite, and the folder of each job file of configs/):
    the papers it downloaded or extracted, and their PDF;
  - every database of the main folder (WebScraping/web_output*/papers.csv, LocalExtraction/*/papers.csv): the papers
    it extracted.

Then (fetch.Downloader):

  - its PDF is still in another job's folder, with the record of the legal source it came from: it is copied into
    this job's folder with that record (and where it was copied from) — nothing is downloaded;
  - another job or database extracted it, but no PDF of it is left: it is downloaded for this job (its database needs
    the paper), and the log says so.

Read only: the other ledgers are opened read-only, and nothing of another job is ever changed. A PDF without a record
of its source (put in a folder by hand) is not copied: a legal copy is looked for, as for such a PDF in the job's own
folder (fetch.py)."""

from __future__ import annotations

import csv
import glob
import logging
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from mme.web.averageScrap.ids import candidate_key
from mme.web.averageScrap.pdf_folder import pdf_at

LEDGER = "ledger.sqlite"
DATABASE = "papers.csv"
DOWNLOADED, EXTRACTED = "downloaded", "extracted"  # the statuses of ledger.py that leave a PDF or values behind


@dataclass(frozen=True)
class Known:
    """A paper as another job or database knows it."""
    where: str      # the folder that knows it, as people read it: "WebScraping/papers_garnet_nasicon"
    status: str     # downloaded | extracted
    path: str = ""  # its PDF there ("" when the record names none: a database lists file names, not places)


def _home() -> Path:
    from mme.extraction.about import PROJECT_HOME
    return PROJECT_HOME


def _same(a: str, b: str) -> bool:
    try:
        return os.path.realpath(a) == os.path.realpath(b)
    except OSError:
        return False


def _shown(path: str, home: Path) -> str:
    """A folder as people read it: from the main folder when it is inside it, else in full."""
    real, base = os.path.realpath(path), os.path.realpath(home)
    try:
        inside = os.path.commonpath([real, base]) == base
    except ValueError:  # another drive (Windows)
        inside = False
    return os.path.relpath(real, base) if inside else os.path.abspath(path)


def _job_folders(home: Path) -> List[str]:
    """The PDF folder of each job file of the main folder's configs/ (relative ones read from the main folder). Only
    fetch.folder is read: a job file whose other settings do not pass (being edited) still names its folder."""
    import yaml
    from mme.home import job_files
    from mme.web.averageScrap.job import DEFAULT_FOLDER
    folders = []
    for path in job_files(home / "configs"):
        try:
            with open(path, encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}
            folder = str(((raw.get("fetch") or {}).get("folder")) or DEFAULT_FOLDER)
        except Exception:  # a file that is not YAML: its folder, if under WebScraping/, is found by the glob
            continue
        folders.append(folder if os.path.isabs(folder) else str(home / folder))
    return folders


def ledger_folders(folder: str, home: Optional[Path] = None) -> List[str]:
    """The PDF folders of the other jobs that have a ledger: those of the main folder and those beside `folder`
    (a job whose folder is elsewhere). `folder` itself is not one of them."""
    home = Path(home) if home is not None else _home()
    found = [os.path.dirname(p) for p in glob.glob(str(home / "WebScraping" / "*" / LEDGER))]
    found += _job_folders(home)
    found += [os.path.dirname(p) for p in glob.glob(os.path.join(os.path.dirname(os.path.abspath(folder)), "*", LEDGER))]
    kept: List[str] = []
    for candidate in found:
        if os.path.isfile(os.path.join(candidate, LEDGER)) and not _same(candidate, folder) \
                and not any(_same(candidate, other) for other in kept):
            kept.append(candidate)
    return kept


def database_files(output_dir: str = "", home: Optional[Path] = None) -> List[str]:
    """The papers.csv of every database of the main folder (and beside `output_dir`), but that of `output_dir`."""
    home = Path(home) if home is not None else _home()
    found = glob.glob(str(home / "WebScraping" / "web_output*" / DATABASE))
    found += glob.glob(str(home / "LocalExtraction" / "*" / DATABASE))
    if output_dir:
        found += glob.glob(os.path.join(os.path.dirname(os.path.abspath(output_dir)), "*", DATABASE))
    kept: List[str] = []
    for path in found:
        if output_dir and _same(os.path.dirname(path), output_dir):
            continue
        if not any(_same(path, other) for other in kept):
            kept.append(path)
    return kept


def _from_ledger(folder: str, home: Path) -> Iterable[tuple]:
    """(key, Known) for each paper this ledger downloaded or extracted. Opened read-only: a ledger another window
    is writing is read as it stands, never locked or changed."""
    uri = Path(os.path.abspath(os.path.join(folder, LEDGER))).as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        rows = db.execute("SELECT key, status, file FROM candidates WHERE status IN (?, ?)",
                          (DOWNLOADED, EXTRACTED)).fetchall()
    finally:
        db.close()
    where = _shown(folder, home)
    for key, status, file in rows:
        yield key, Known(where, status, pdf_at(folder, file) if file else "")


def _from_database(path: str, home: Path) -> Iterable[tuple]:
    """(key, Known) for each paper of a database (its DOI, else its arXiv id)."""
    where = _shown(os.path.dirname(path), home)
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = candidate_key(row.get("doi") or "")
            if key:
                yield key, Known(where, EXTRACTED)


class Elsewhere:
    """What the other jobs and databases of the main folder know, read once (a download asks it for every paper)."""

    def __init__(self, folder: str, output_dir: str = "", home: Optional[Path] = None):
        self.folder = folder
        home = Path(home) if home is not None else _home()
        self.known: Dict[str, List[Known]] = {}
        self.read: List[str] = []  # the ledgers and databases read
        sources = ([(p, _from_ledger) for p in ledger_folders(folder, home)]
                   + [(p, _from_database) for p in database_files(output_dir, home)])
        for path, reader in sources:
            try:
                for key, known in reader(path, home):
                    self.known.setdefault(key, []).append(known)
                self.read.append(path)
            except (OSError, sqlite3.Error, csv.Error, UnicodeDecodeError) as error:
                logging.debug(f"What {path} knows could not be read: {error}")

    def of(self, key: str) -> List[Known]:
        return self.known.get(key, [])

    def copy_of(self, key: str) -> Optional[Known]:
        """Another job's PDF of this paper that may be copied: still there, not empty, with the record of the legal
        source it came from. None when there is none."""
        from mme.web.averageScrap.fetch import has_legal_record
        for known in self.of(key):
            if known.path and os.path.isfile(known.path) and os.path.getsize(known.path) > 0 \
                    and has_legal_record(known.path):
                return known
        return None

    def extracted_by(self, key: str) -> List[str]:
        """The other jobs and databases that extracted this paper."""
        return list(dict.fromkeys(k.where for k in self.of(key) if k.status == EXTRACTED))
