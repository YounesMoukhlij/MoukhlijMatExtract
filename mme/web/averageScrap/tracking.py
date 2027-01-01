# mme/web/averageScrap/tracking.py
"""The Tracking source of a web job (mme/extraction/tracking.py): every download of download_log.csv and every PDF
read, where each paper to download stands now (from the ledger), what came of each PDF, and the runs — the downloads
(one per run of the log) and the extractions (run_manifest.json)."""

from __future__ import annotations

import os
from typing import Dict, List

from mme.extraction import filestatus
from mme.extraction.tracking import (DOWNLOAD, DOWNLOADS, EXTRACTIONS, RUNS, TIMELINE, Event, Snapshot, Source,
                                      extraction_events, extractions, run_rows, titles_of)

from . import download_log
from .download_log import GOT, MISSED, WAITING
from .ledger import Ledger
from .pdf_folder import pdf_at, pdf_folder


def download_events(folder: str) -> List[Event]:
    """Every paper tried, one event per line of the download log."""
    events = []
    for row in download_log.read(folder):
        got = row["result"] == GOT
        events.append(Event(row["time"], DOWNLOAD, row["result"], row.get("title") or row.get("doi") or row["key"],
                            f"from {row['source']}" if got and row.get("source") else row.get("why", ""),
                            row.get("what_to_do", ""), pdf_at(folder, row["file"]) if row.get("file") else "",
                            row.get("link", ""), row["key"]))
    return events


def download_runs(folder: str) -> List[Dict[str, str]]:
    """One line per download run of the log: when it began and ended, and what came of its papers."""
    runs: Dict[str, Dict[str, Dict[str, str]]] = {}
    ends: Dict[str, str] = {}
    for row in download_log.read(folder):
        runs.setdefault(row["run"], {})[row["key"]] = row  # a paper tried again in the run: its last line
        ends[row["run"]] = max(ends.get(row["run"], ""), row["time"])
    rows = []
    for run, papers in runs.items():
        count = {GOT: 0, MISSED: 0, WAITING: 0}
        for row in papers.values():
            count[row["result"]] = count.get(row["result"], 0) + 1
        rows.append({"started": run[:19], "part": "Download", "status": "finished", "duration": _span(run, ends[run]),
                     "summary": f"{len(papers)} paper(s) tried · {count[GOT]} downloaded · {count[MISSED]} not "
                                f"downloaded · {count[WAITING]} waiting"})
    return rows


def _span(start: str, end: str) -> str:
    from datetime import datetime
    from mme.extraction.tracking import took
    try:
        seconds = (datetime.strptime(end[:19], "%Y-%m-%d %H:%M:%S") - datetime.strptime(start[:19], "%Y-%m-%d %H:%M:%S")).total_seconds()
    except ValueError:
        return ""
    return took(max(seconds, 0))


def web_source(name: str, folder: str, ledger: Ledger, output_dir: str) -> Source:
    """The Tracking source of the job `name`: its papers folder, its ledger, its results folder."""
    pdfs = pdf_folder(folder)

    def read() -> Snapshot:
        downloads = download_log.status_rows(folder, ledger, output_dir)
        titles = {row["file"]: row["title"] for row in downloads if row.get("file") and row.get("title")}
        titles = {**titles_of(output_dir), **titles}  # what the source said of a paper beats the PDF's guess
        for row in downloads:
            row["path"] = pdf_at(folder, row["file"]) if row.get("file") else ""
        events = download_events(folder) + extraction_events(output_dir, pdfs, titles)
        events.sort(key=lambda e: e.time, reverse=True)
        runs = download_runs(folder) + run_rows(output_dir)
        runs.sort(key=lambda r: r["started"], reverse=True)
        return Snapshot(events, downloads, extractions(output_dir, pdfs, titles), runs)
    ledger_file = os.path.join(folder, "ledger.sqlite")
    watched = [download_log.path_of(folder), ledger_file, ledger_file + "-wal", filestatus.log_path_of(output_dir),
               filestatus.path_of(output_dir), os.path.join(output_dir, "run_manifest.json"),
               os.path.join(output_dir, "papers.csv"), pdfs]
    return Source(name, read, watched, output_dir, pdfs,
                  {TIMELINE: download_log.path_of(folder), DOWNLOADS: os.path.join(folder, download_log.STATUS_NAME),
                   EXTRACTIONS: filestatus.path_of(output_dir), RUNS: os.path.join(output_dir, "run_manifest.json")})
