# LocalExtraction/tracking.py
"""What the Tracking window shows (gui/tracking.py), read from the records a part already keeps — nothing here writes:

  - the timeline: every download (download_log.csv) and every PDF read (extraction_log.csv), newest first;
  - the downloads: where each paper to download stands now (download_status, from the ledger), web part only;
  - the extractions: what came of each PDF (extraction_status.csv);
  - the runs: each extraction (run_manifest.json) and each download (the runs of download_log.csv), when and how long.

A part gives a `Source`: how to read its `Snapshot`, and the files whose change means there is something new to show."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from . import filestatus

DOWNLOAD, EXTRACTION = "Download", "Extraction"
TIMELINE, DOWNLOADS, EXTRACTIONS, RUNS = "Timeline", "Downloads", "Extractions", "Runs"


@dataclass
class Event:
    """One thing that happened to one article: downloaded, not downloaded, read, found damaged …"""
    time: str        # "2026-12-04 14:03:22"
    stage: str       # DOWNLOAD | EXTRACTION
    result: str      # downloaded | not downloaded | waiting | extracted | no data | damaged | failed | copy
    article: str     # its title (or file name, or DOI)
    detail: str      # where it came from, or why not
    todo: str        # what can be done
    path: str = ""   # its PDF
    link: str = ""   # its page
    key: str = ""    # the paper (its DOI) or the file


@dataclass
class Snapshot:
    events: List[Event] = field(default_factory=list)
    downloads: Optional[List[Dict[str, str]]] = None  # None: the part does not download
    extractions: List[Dict[str, str]] = field(default_factory=list)
    runs: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class Source:
    """What a window gives the Tracking window: its name, how to read the snapshot (on a working thread), the files
    and folders whose change means something new (checked on the window's thread: a stat each), where the PDFs and
    the database are, and the file each tab is read from (“Open the file”)."""
    name: str
    read: Callable[[], Snapshot]
    watched: List[str]
    output_dir: str
    input_dir: str
    files: Dict[str, str] = field(default_factory=dict)


def signature(paths: List[str]) -> tuple:
    """The size and date of each file or folder: when it changes, the snapshot is read again."""
    found = []
    for path in paths:
        try:
            stat = os.stat(path)
            found.append((path, stat.st_size, stat.st_mtime_ns))
        except OSError:
            found.append((path, -1, 0))
    return tuple(found)


def _time(text: str) -> str:
    return (text or "").replace("T", " ")[:19]


def took(seconds: float) -> str:
    seconds = int(round(seconds or 0))
    if seconds < 60:
        return f"{seconds} s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} min {seconds:02d} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"


def titles_of(output_dir: str) -> Dict[str, str]:
    """The title of each file name of the database (papers.csv)."""
    from .exporter import read_table
    path = os.path.join(output_dir, "papers.csv")
    try:
        papers = read_table(path) if os.path.exists(path) else None
    except Exception:
        return {}
    if papers is None or not {"filename", "title"} <= set(papers.columns):
        return {}
    return {name: title for name, title in zip(papers["filename"], papers["title"]) if title and title != "NONE"}


def extractions(output_dir: str, input_dir: str, titles: Dict[str, str]) -> List[Dict[str, str]]:
    """The lines of extraction_status.csv, each with its title and the PDF's path."""
    rows = []
    for row in filestatus.read(output_dir):
        row = dict(row)
        row["title"] = titles.get(row["file"], "")
        if not row.get("path"):
            row["path"] = os.path.join(input_dir, row["file"])
        rows.append(row)
    return rows


def extraction_events(output_dir: str, input_dir: str, titles: Dict[str, str]) -> List[Event]:
    """Every PDF read, from the history; the PDFs read before the history existed, from their last result."""
    events, seen = [], set()
    for row in filestatus.read_log(output_dir):
        seen.add((row["file"], row["time"]))
        events.append(Event(row["time"], EXTRACTION, row["result"], titles.get(row["file"]) or row["file"],
                            row.get("why", ""), filestatus.TODO.get(row["result"], ""),
                            os.path.join(input_dir, row["file"]), key=row["file"]))
    for row in filestatus.read(output_dir):
        if row.get("checked_at") and (row["file"], row["checked_at"]) not in seen:
            events.append(Event(row["checked_at"], EXTRACTION, row["result"], titles.get(row["file"]) or row["file"],
                                row.get("why", ""), row.get("what_to_do", ""),
                                row.get("path") or os.path.join(input_dir, row["file"]), key=row["file"]))
    return events


def run_rows(output_dir: str) -> List[Dict[str, str]]:
    """The runs recorded in run_manifest.json of the folder: when, what, how it ended, how long, what it did."""
    path = os.path.join(output_dir, "run_manifest.json")
    try:
        with open(path, encoding="utf-8") as f:
            runs = json.load(f).get("runs", [])
    except (OSError, ValueError, AttributeError):
        return []
    rows = []
    for run in runs:
        if not isinstance(run, dict):
            continue
        counts = run.get("counts") or {}
        summary = " · ".join(f"{str(name).replace('_', ' ')} {value}" for name, value in counts.items()
                             if not isinstance(value, (dict, list)))
        rows.append({"started": _time(run.get("started", "")), "part": str(run.get("part", "")).capitalize(),
                     "status": str(run.get("status", "")), "duration": took(run.get("seconds", 0)),
                     "summary": summary})
    return rows


def local_source(input_dir: str, output_dir: str) -> Source:
    """The Tracking source of a folder of PDFs read into a database (1 · Local extraction)."""
    def read() -> Snapshot:
        titles = titles_of(output_dir)
        events = extraction_events(output_dir, input_dir, titles)
        events.sort(key=lambda e: e.time, reverse=True)
        return Snapshot(events, None, extractions(output_dir, input_dir, titles), run_rows(output_dir))
    watched = [filestatus.log_path_of(output_dir), filestatus.path_of(output_dir),
               os.path.join(output_dir, "run_manifest.json"), os.path.join(output_dir, "papers.csv"), input_dir]
    return Source(os.path.basename(os.path.normpath(output_dir)), read, watched, output_dir, input_dir,
                  {TIMELINE: filestatus.log_path_of(output_dir), EXTRACTIONS: filestatus.path_of(output_dir),
                   RUNS: os.path.join(output_dir, "run_manifest.json")})
