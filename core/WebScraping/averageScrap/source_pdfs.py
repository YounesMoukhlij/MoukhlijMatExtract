# WebScraping/averageScrap/source_pdfs.py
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
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, List, Optional

from LocalExtraction import runcontrol
from LocalExtraction.safefile import put_in_place

from .fetch import DOWNLOADED, Outcome
from .ledger import Candidate, _from_row
from .sidecar import sidecar_path

FOLDER, REPORT = "source_pdfs", "source_pdfs.csv"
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
            fetch: Callable[[Candidate], Outcome]) -> List[Dict[str, str]]:
    """The PDF of every paper of `listed` put in `out`; the lines of the report, which is written as it goes: stopped,
    the next run goes on. `fetch` downloads one into `out`."""
    with open(database / "papers.csv", encoding="utf-8-sig", newline="") as f:  # row by row: it can hold 30,000 papers
        known = {row["paper_id"]: row for row in csv.DictReader(f) if row.get("paper_id") in listed}
    before = {row["paper_id"]: row for row in _rows(out / REPORT)} if (out / REPORT).is_file() else {}
    out.mkdir(parents=True, exist_ok=True)
    report: List[Dict[str, str]] = []
    try:
        for number, (paper_id, mine) in enumerate(listed.items(), 1):
            runcontrol.check()
            paper = known.get(paper_id)
            line = {**dict.fromkeys(COLUMNS, ""), "paper_id": paper_id, **mine}
            report.append(line)
            if paper is None:
                line.update(result=MISSING, why=f"it is not in {database.name}")
                continue
            doi = paper.get("doi", "")
            line.update(doi=doi, title=paper.get("title", ""),
                        address=f"https://doi.org/{doi}" if doi not in ("", "NONE") else paper.get("source_url", ""))
            name = os.path.basename(paper.get("filename") or paper_id)
            old = before.get(paper_id, {})
            here = out / (old.get("file") or name)
            source = papers_folder / name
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
                    logging.info(f"[{number}/{len(listed)}] {paper_id}: not found — {line['address']}")
                    continue
                here = out / outcome.file
                line.update(result=AGAIN, source=outcome.service)
            recorded = paper.get("file_sha256", "")
            line.update(file=here.name, same_file=("yes" if _sha256(here) == recorded else "no") if len(recorded) == 64
                        else "not known")
            logging.info(f"[{number}/{len(listed)}] {paper_id}: {line['result']}")
    finally:
        done = {line["paper_id"] for line in report}
        kept = report + [row for paper, row in before.items() if paper not in done]  # those of an earlier list stay
        part = out / (REPORT + ".part")
        with open(part, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(kept)
        put_in_place(part, out / REPORT)
    return report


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


def run(listed: Path, database: Path, job, out: Optional[Path] = None, top: Optional[int] = None) -> int:
    from .elsevier import Elsevier
    from .fetch import Downloader
    from .http import PoliteClient
    from .resolve import Resolver
    from .wiley import Wiley
    papers = wanted(listed, top)
    if not (database / "papers.csv").is_file():
        raise NoList(f"There is no database in {database}: give its folder with --output")
    out = out or database / FOLDER
    client = PoliteClient(job.email())
    sources = job.fetch.sources
    downloader = Downloader(str(out), client, Resolver(client, sources, job.email(),
                                                       Elsevier.from_env() if "elsevier" in sources else None,
                                                       Wiley.from_env() if "wiley" in sources else None),
                            job.fetch.max_pdf_mb)

    def fetch(candidate: Candidate) -> Outcome:
        outcome = downloader.fetch(candidate)
        return downloader.fetch(candidate, resume=outcome) if outcome.later else outcome

    print(said(collect(papers, database, Path(job.fetch.folder), out, fetch), out))
    return 0
