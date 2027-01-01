# mme/web/averageScrap/source_pdfs.py
"""The PDFs behind a result, kept together: `mme-web pdfs <ranking>/values.csv --top 20`.

A ranking, or a set of values checked by hand, can only be checked again with the papers in hand, and the PDFs of a
large database are often deleted once extracted. This puts the PDF of every paper of a list in one folder,
<results folder>/source_pdfs/:
  - a PDF still in the job's papers folder is copied;
  - one that is gone is downloaded again, from the same legal sources as any paper of the job;
  - one that cannot be had is listed with its address, to be opened by hand.
source_pdfs.csv says which is which, and whether the file is the very one the values were read from (its checksum):
a paper downloaded again can be another version of it, whose pages differ.

The list is any CSV with a `paper_id` column: the values.csv of a ranking (its `rank` column is what --top reads), a table
of a database, a list of your own. Nothing is changed in the database or in the job's list of papers, and “Delete the
extracted PDFs…” does not touch this folder. The PDFs are other people's work: do not share the folder."""

from __future__ import annotations

import csv
import hashlib
import logging
import os
import shutil
import sqlite3
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, List, Optional

from mme.extraction import runcontrol
from mme.extraction.safefile import put_in_place

from .fetch import DOWNLOADED, Outcome
from .ledger import Candidate, _from_row
from .pdf_folder import pdf_at
from .sidecar import sidecar_path

FOLDER, REPORT = "source_pdfs", "source_pdfs.csv"
AT_ONCE = 8  # papers looked for at the same time: most of the wait is for slow sites, each asked at its own pace
COLUMNS = ("paper_id", "doi", "title", "rank", "materials", "result", "file", "same_file", "source", "address", "why")
KEPT, COPIED, AGAIN, MISSING = "here already", "copied", "downloaded again", "not found"


class NoList(ValueError):
    """The list cannot be used: what is wrong with it, for the person who gave it."""


def _rows(path: Path) -> List[Dict[str, str]]:
    csv.field_size_limit(1 << 30)
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def wanted(path: Path, top: Optional[int] = None) -> Dict[str, Dict[str, str]]:
    """paper_id → its best rank and its materials, in the order of the list; with `top`, only the papers of the
    materials ranked so high."""
    try:
        rows = _rows(path)
    except OSError as error:
        raise NoList(f"{path} cannot be read: {error.strerror or error}") from None
    if not rows or "paper_id" not in rows[0]:
        raise NoList(f"{path} has no paper_id column: give the values.csv of a ranking, or a CSV with that column")
    if top is not None and "rank" not in rows[0]:
        raise NoList(f"{path} has no rank column, which --top reads: give the values.csv of a ranking")
    found: Dict[str, Dict[str, str]] = {}
    for row in rows:
        rank = (row.get("rank") or "").strip()
        if top is not None and not (rank.isdigit() and int(rank) <= top):
            continue
        paper = (row.get("paper_id") or "").strip()
        if not paper:
            continue
        mine = found.setdefault(paper, {"rank": rank, "materials": ""})
        if rank.isdigit() and (not mine["rank"].isdigit() or int(rank) < int(mine["rank"])):
            mine["rank"] = rank
        material = (row.get("material") or row.get("material_formula") or "").strip()
        if material and material not in mine["materials"].split("; "):
            mine["materials"] = "; ".join(filter(None, (mine["materials"], material)))
    return found


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _known(ledger: Path, paper: Dict[str, str]) -> Candidate:
    """What the job knows of the paper (where its open copies are), read without writing; else what papers.csv says."""
    doi = paper.get("doi", "")
    doi = "" if doi in ("NONE", "nan") else doi
    if ledger.is_file():
        try:
            db = sqlite3.connect(f"{ledger.resolve().as_uri()}?mode=ro", uri=True, timeout=30)
            db.row_factory = sqlite3.Row
            try:
                row = db.execute("SELECT * FROM candidates WHERE (file != '' AND file = ?) OR (doi != '' AND doi = ? COLLATE NOCASE) LIMIT 1",
                                 (paper.get("filename", ""), doi)).fetchone()
            finally:
                db.close()
            if row is not None:
                return _from_row(row)
        except sqlite3.Error as error:
            logging.debug(f"{ledger} could not be read: {error}")
    year = paper.get("publication_year", "")
    return Candidate(key=doi or paper["paper_id"], doi=doi, title=paper.get("title", ""),
                     openalex_id="" if paper.get("openalex_id") in (None, "NONE") else paper["openalex_id"],
                     year=int(year) if year.isdigit() else 0)


def collect(listed: Dict[str, Dict[str, str]], database: Path, papers_folder: Path, out: Path,
            fetch: Callable[[Candidate], Outcome], workers: int = 1,
            progress: Optional[Callable[[int, int], None]] = None) -> List[Dict[str, str]]:
    """The PDF of every paper of `listed` put in `out`, `workers` at a time; the lines of the report, which is written at
    the end, stopped or not: the next run goes on. `fetch` downloads one into `out`; `progress(done, of)` after each."""
    with open(database / "papers.csv", encoding="utf-8-sig", newline="") as f:  # row by row: it can hold 30,000 papers
        known = {row["paper_id"]: row for row in csv.DictReader(f) if row.get("paper_id") in listed}
    before = {row["paper_id"]: row for row in _rows(out / REPORT)} if (out / REPORT).is_file() else {}
    out.mkdir(parents=True, exist_ok=True)
    finished: Dict[str, Dict[str, str]] = {}
    counting = threading.Lock()  # two that end together: each is told its own number

    def one(paper_id: str, mine: Dict[str, str]) -> None:
        line = _one(paper_id, mine, known.get(paper_id), before.get(paper_id, {}), database, papers_folder, out, fetch)
        with counting:
            finished[paper_id] = line
            logging.info(f"[{len(finished)}/{len(listed)}] {paper_id}: {line['result']}"
                         + (f" — {line['address']}" if line["result"] == MISSING else ""))
            if progress is not None:
                progress(len(finished), len(listed))

    pool = ThreadPoolExecutor(max_workers=max(1, workers))
    try:
        for future in [pool.submit(runcontrol.task(runcontrol.current(), one, *item)) for item in listed.items()]:
            future.result()
    finally:
        pool.shutdown(cancel_futures=True)
        report = [finished[paper] for paper in listed if paper in finished]
        kept = report + [row for paper, row in before.items() if paper not in finished]  # those of an earlier list stay
        part = out / (REPORT + ".part")
        with open(part, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(kept)
        put_in_place(part, out / REPORT)
    return report


def _one(paper_id: str, mine: Dict[str, str], paper: Optional[Dict[str, str]], old: Dict[str, str], database: Path,
         papers_folder: Path, out: Path, fetch: Callable[[Candidate], Outcome]) -> Dict[str, str]:
    """The PDF of one paper put in `out`; its line of the report."""
    line = {**dict.fromkeys(COLUMNS, ""), "paper_id": paper_id, **mine}
    if paper is None:
        line.update(result=MISSING, why=f"it is not in {database.name}")
        return line
    doi = paper.get("doi", "")
    line.update(doi=doi, title=paper.get("title", ""),
                address=f"https://doi.org/{doi}" if doi not in ("", "NONE") else paper.get("source_url", ""))
    name = os.path.basename(paper.get("filename") or paper_id)
    here = out / (old.get("file") or name)
    source = Path(pdf_at(str(papers_folder), name))
    if here.is_file():
        line.update(result=KEPT, source=old.get("source", ""))
    elif source.is_file():
        here = out / name
        part = here.with_name(here.name + ".part")
        shutil.copyfile(source, part)
        put_in_place(part, here)
        if os.path.isfile(sidecar_path(str(source))):
            shutil.copyfile(sidecar_path(str(source)), sidecar_path(str(here)))
        line.update(result=COPIED, source=paper.get("source_service", ""))
    else:
        outcome = fetch(_known(papers_folder / "ledger.sqlite", paper))
        if outcome.status != DOWNLOADED:
            line.update(result=MISSING, why=outcome.error or "no legal copy was found")
            return line
        here = out / outcome.file
        line.update(result=AGAIN, source=outcome.service)
    recorded = paper.get("file_sha256", "")
    line.update(file=here.name, same_file=("yes" if _sha256(here) == recorded else "no") if len(recorded) == 64
                else "not known")
    return line


def said(report: List[Dict[str, str]], out: Path) -> str:
    counts = Counter(line["result"] for line in report)
    other = sum(line["same_file"] == "no" for line in report)
    text = (f"{len(report)} papers: " + ", ".join(f"{counts[r]} {r}" for r in (KEPT, COPIED, AGAIN, MISSING) if counts[r])
            + f".\nFolder: {out}\nReport: {out / REPORT}")
    if other:
        text += (f"\n{other} of them are another file than the one the values were read from (another version of the paper, "
                 "or the same one marked with another date): the pages can differ.")
    if counts[MISSING]:
        text += f"\nThe {counts[MISSING]} not found are listed with their address, to be opened by hand."
    return text


def job_of(database: Path, home: Path):
    """The job whose papers are extracted into `database`, None when no job file of `home`/configs says so."""
    from mme.home import job_files

    from .about import output_for
    from .job import load_job
    for path in job_files(str(home / "configs")):
        try:
            job = load_job(path)
        except (OSError, ValueError) as error:
            logging.debug(f"{path} skipped: {error}")
            continue
        if (home / output_for(job)).resolve() == Path(database).resolve():
            return job
    return None


def downloads(job, out: Path) -> Callable[[Candidate], Outcome]:
    """What downloads one paper into `out`, from the legal sources of the job."""
    from .elsevier import Elsevier
    from .fetch import Downloader
    from .http import PoliteClient
    from .resolve import Resolver
    from .wiley import Wiley
    client = PoliteClient(job.email())
    sources = job.fetch.sources
    downloader = Downloader(str(out), client, Resolver(client, sources, job.email(),
                                                       Elsevier.from_env() if "elsevier" in sources else None,
                                                       Wiley.from_env() if "wiley" in sources else None),
                            job.fetch.max_pdf_mb)

    def fetch(candidate: Candidate) -> Outcome:
        outcome = downloader.fetch(candidate)
        return downloader.fetch(candidate, resume=outcome) if outcome.later else outcome

    return fetch


def run(listed: Path, database: Path, job, out: Optional[Path] = None, top: Optional[int] = None) -> int:
    papers = wanted(listed, top)
    if not (database / "papers.csv").is_file():
        raise NoList(f"There is no database in {database}: give its folder with --output")
    out = out or database / FOLDER
    print(said(collect(papers, database, Path(job.fetch.folder), out, downloads(job, out), AT_ONCE), out))
    return 0
