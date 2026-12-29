# mme/extraction/waiting.py
"""The papers read and not merged into the database yet, in papers_waiting.jsonl of the results folder.

A save writes every table and database.json anew: about a second for 1,000 papers, half a minute for 30,000. Done every
50 papers, a long run into a large database spent a good part of its time on it. So each batch is added at the end of
this file first — a moment, whatever the size of the database, and on the disk at once — and the papers are merged into
the database when enough of them wait (`due`), when the run ends, and when it is stopped.

Nothing is lost when a run is cut short: the next extraction into the folder merges what waits here before it looks for
what is left to read. Merging twice changes nothing, a paper taking the place of its own earlier rows.

One line for each paper: its rows in every table, and its record in database.json. The last line may be cut (the power
went while it was written): that paper is read again."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, Iterable, Iterator, List

NAME = "papers_waiting.jsonl"
MOST = 500  # papers: what one merge holds in memory, and how far the tables may be behind the PDFs read


def path_of(output_dir: str) -> str:
    return os.path.join(output_dir, NAME)


def due(waiting: int, stored: int, batch: int) -> bool:
    """Whether the papers waiting are merged now: a tenth of the database, MOST at the most, a batch at the least. A
    small database is up to date at every batch, as its save takes a moment."""
    return waiting >= max(batch, min(MOST, stored // 10))


def _whole_lines(path: str) -> None:
    """Takes off a last line that was cut, so that the next paper does not join it."""
    with open(path, "rb+") as f:
        end = f.seek(0, os.SEEK_END)
        while end:
            start = max(0, end - 65536)
            f.seek(start)
            found = f.read(end - start).rfind(b"\n")
            if found >= 0:
                end = start + found + 1
                break
            end = start
        f.truncate(end)


def add(output_dir: str, papers: Iterable[Dict[str, Any]]) -> None:
    """Adds papers at the end of the file, on the disk when it returns."""
    os.makedirs(output_dir, exist_ok=True)
    path = path_of(output_dir)
    if os.path.exists(path):
        _whole_lines(path)
    with open(path, "a", encoding="utf-8") as f:
        for paper in papers:
            f.write(json.dumps(paper) + "\n")  # in ASCII: any character a PDF gives can be written
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass  # a network folder that cannot be asked


def _read(path: str) -> Iterator[Dict[str, Any]]:
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                paper = json.loads(line)
                paper["paper_id"], paper["rows"], paper["record"]
            except (ValueError, KeyError, TypeError):
                logging.info(f"A line of {NAME} was cut short: its paper is read again.")
                continue
            yield paper


def papers(output_dir: str) -> List[Dict[str, Any]]:
    """The papers waiting, each once: read twice, as it was read last."""
    path = path_of(output_dir)
    if not os.path.exists(path):
        return []
    last: Dict[str, Dict[str, Any]] = {}
    for paper in _read(path):
        last.pop(paper["paper_id"], None)
        last[paper["paper_id"]] = paper
    return list(last.values())


def rows_of(waiting: List[Dict[str, Any]], table: str) -> List[Dict[str, Any]]:
    """The rows the papers waiting have in a table."""
    found = []
    for paper in waiting:
        columns, rows = paper["rows"].get(table, ((), ()))
        found += [dict(zip(columns, row)) for row in rows]
    return found


def clear(output_dir: str) -> None:
    path = path_of(output_dir)
    if os.path.exists(path):
        os.remove(path)
