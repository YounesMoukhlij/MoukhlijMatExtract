# mme/evaluation/legal.py
"""Where each paper's copy came from, and whether its text may be shared.

  origins_of(databases, log)   paper_id -> (a legal copy is recorded?, how the copy was obtained). The papers to
                               annotate are drawn among those with a legal copy only (sheet.py), so that the
                               evaluation never rests on a copy of unknown or unlawful origin.
  licenses_of(databases)       paper_id -> (license, title), from papers.csv.
  shareable(license)           whether a license lets anyone share the paper's own words (CC BY, CC0, public
                               domain): the gold standard keeps a value's sentence only for these (gold.py)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

import pandas as pd

# Licenses that let anyone copy and adapt the text, commercially too, with attribution only.
SHAREABLE = re.compile(r"^(?:cc[- ]?by(?:[- ]?\d(?:\.\d)?)?|cc0|public[- ]domain|pd)$", re.IGNORECASE)


def shareable(license_text: str) -> bool:
    return bool(SHAREABLE.match((license_text or "").strip()))


# How a paper's copy was obtained, as far as a record shows it. A copy with no record ("a file of this
# computer", or put into the folder by hand and taken up as "already in the folder") cannot be shown to be
# a legal one; a copy the log of the earlier downloader says came from a shadow library is not.
_UNRECORDED = {"", "NONE", "a file of this computer", "already in the folder"}
_SHADOW = re.compile(r"sci-?hub|sci-?net|libgen|library\s*genesis|z-?library|anna.?s\s*archive", re.IGNORECASE)


def earlier_downloads(log: Optional[Path]) -> Dict[str, str]:
    """doi -> where the earlier downloader (its log, WebScraping/papers/scrape_log.csv) saved it from."""
    if not log or not Path(log).exists():
        return {}
    try:
        table = pd.read_csv(log, dtype=str, keep_default_na=False, on_bad_lines="skip", encoding="utf-8-sig")
    except (OSError, ValueError, pd.errors.ParserError):
        return {}
    if not {"doi", "result", "source"} <= set(table.columns):
        return {}
    saved = table[table["result"].str.strip().str.lower() == "saved"]
    return {doi.strip().lower(): source.strip() for doi, source in zip(saved["doi"], saved["source"]) if doi.strip()}


def origins_of(databases: Sequence[Path], log: Optional[Path] = None) -> Dict[str, Tuple[bool, str]]:
    """paper_id -> (whether a legal copy is recorded, how its copy was obtained). Legal: a copy a legal source
    gave (recorded with it, or in the earlier downloader's log), or one of the user's own PDFs (part 1).
    Not legal: a copy from a shadow library, or a downloaded copy with no record of where it came from."""
    earlier = earlier_downloads(log)
    found: Dict[str, Tuple[bool, str]] = {}
    for folder in databases:
        path = Path(folder) / "papers.csv"
        if not path.exists():
            continue
        own = "local" in Path(folder).name.lower()  # LocalExtraction: PDFs the user put there themselves
        papers = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        for row in papers.itertuples(index=False):
            service = str(getattr(row, "source_service", "") or "").strip()
            log_source = earlier.get(str(getattr(row, "doi", "") or "").strip().lower(), "")
            # The source recorded with the copy extracted comes first: a paper an earlier tool took from a
            # shadow library, then downloaded again from a legal source, is the legal copy.
            if service not in _UNRECORDED and not _SHADOW.search(service):
                origin = (True, f"downloaded from {service}")
            elif log_source and _SHADOW.search(log_source):
                origin = (False, f"a copy from a shadow library ({log_source})")
            elif service not in _UNRECORDED:
                origin = (False, f"a copy from a shadow library ({service})")
            elif log_source:
                origin = (True, f"downloaded from {log_source} (by an earlier version)")
            elif own:
                origin = (True, "the user's own copy")
            else:
                origin = (False, "no record of where the copy came from")
            found.setdefault(row.paper_id, origin)
    return found


def licenses_of(databases: Sequence[Path]) -> Dict[str, Tuple[str, str]]:
    """paper_id -> (license, title), from the papers.csv of each database (the first one wins)."""
    known: Dict[str, Tuple[str, str]] = {}
    for folder in databases:
        path = Path(folder) / "papers.csv"
        if not path.exists():
            continue
        papers = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        for row in papers.itertuples(index=False):
            known.setdefault(row.paper_id, (getattr(row, "license", "") or "not stated", getattr(row, "title", "")))
    return known
