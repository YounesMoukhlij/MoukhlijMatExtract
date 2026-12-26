# mme/web/averageScrap/stats.py
"""The statistics of a web job, as charts (mme/extraction/stats.py): how far its papers went (found → proposed →
downloaded → extracted → with an activation energy), who found them, where the copies came from, why the others were
not had, the publishers, the years, the searches day by day — then the charts of its database. Everything is read
from the job's ledger, download log and database, never changed."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

from mme.extraction.stats import Chart, by_year, capital, database_charts, ordered, rows, share

from .job import LABELS
from .ledger import CLOSED, DOWNLOADED, EXTRACTED, FAILED

_HAD = (DOWNLOADED, EXTRACTED)
_STATUS_NAMES = {"new": "Found, not scored yet", "screened": "Proposed, waiting for review", "approved": "Approved, "
                 "to download", "rejected": "Not proposed", "downloaded": "Downloaded", "extracted": "Extracted",
                 "failed": "No copy found (to retry)", "closed": "No legal copy (to get by hand)"}
# Where each paper is now, coloured as a state (mme/extraction/charts.py, HUES): done in green, waiting in blue,
# to retry in amber, to get by hand in orange, left aside in grey.
_STATUS_COLOURS = {"new": "neutral", "screened": "blue/soft", "approved": "blue", "rejected": "neutral",
                   "downloaded": "aqua", "extracted": "good", "failed": "warning", "closed": "serious"}
# One colour per stage of the work, the same in every chart: what the searches found, the legal copies had, the
# copies not had.
SEARCH, COPIES, MISSING = "violet", "aqua", "red"
_NAMES = {**LABELS, "doi list": "DOI list", "repository": "Repository", "unknown": "Not stated", "other": "Other",
          "publisher": "Publisher's page"}


def _ledger(folder: str) -> List[Tuple[str, str, str, int, str]]:
    """(status, decision, publisher, year, found_by) of every paper of the job's ledger, read without changing it."""
    path = os.path.join(folder, "ledger.sqlite")
    if not os.path.exists(path):
        return []
    db = sqlite3.connect(f"file:{os.path.abspath(path)}?mode=ro", uri=True, timeout=30)
    try:
        return [(s or "new", d or "", (p or "").strip() or "unknown", int(y or 0), f or "[]")
                for s, d, p, y, f in db.execute("SELECT status, decision, publisher, year, found_by FROM candidates")]
    except sqlite3.DatabaseError:
        return []
    finally:
        db.close()


def _searches_per_day(folder: str) -> Counter:
    path = os.path.join(folder, "ledger.sqlite")
    if not os.path.exists(path):
        return Counter()
    db = sqlite3.connect(f"file:{os.path.abspath(path)}?mode=ro", uri=True, timeout=30)
    try:
        return Counter(day for (day,) in db.execute(
            "SELECT substr(at, 1, 10) FROM searches WHERE search NOT LIKE 'snowball|%'") if day)
    except sqlite3.DatabaseError:
        return Counter()
    finally:
        db.close()


def _source_of(found: str) -> str:
    """"openalex: garnet …" → "openalex"; "arxiv: … (through OpenAlex)" → "arxiv"."""
    return found.split(":", 1)[0].strip() or "?"


def _name(source: str) -> str:
    """How a source is named in a chart: "semanticscholar" → "Semantic Scholar", "doi list" → "DOI list"."""
    return _NAMES.get(source.lower(), capital(source))


def _publishers(names: Counter) -> Dict[str, str]:
    """Each spelling of a publisher → the one name it is shown under: "American Chemical Society (ACS)" and
    "American Chemical Society" are one publisher, named the way most of its papers spell it."""
    groups: Dict[str, Counter] = defaultdict(Counter)
    for name, n in names.items():
        groups[re.sub(r"\s*\([^)]*\)\s*$", "", name).strip().lower() or name.lower()][name] += n
    shown = {}
    for spellings in groups.values():
        best = re.sub(r"\s*\([^)]*\)\s*$", "", spellings.most_common(1)[0][0]).strip()
        for name in spellings:
            shown[name] = "Publisher not stated" if best.lower() == "unknown" else best
    return shown


def web_charts(job_name: str, papers_folder: str, output: str) -> List[Chart]:
    """The charts of a web job: its ledger (in `papers_folder`), its download log, then its database (`output`)."""
    ledger = _ledger(papers_folder)
    database = Path(output)
    charts: List[Chart] = []
    where = f"the ledger of {job_name}"
    if ledger:
        found = len(ledger)
        proposed = sum(1 for _, d, _, _, _ in ledger if d == "yes")
        had = sum(1 for s, _, _, _, _ in ledger if s in _HAD)
        extracted = len(rows(database / "papers.csv"))
        with_ea = len({r.get("paper_id") for r in rows(database / "activation_energy.csv")})
        stages = [("Found by the searches", found), ("Proposed by the screening", proposed),
                  ("Legal copies downloaded", had), ("Papers extracted", extracted),
                  ("With at least one activation energy", with_ea)]
        ratio = f"1 in {found / with_ea:,.0f} papers found yields an activation energy" if with_ea else \
            f"{found:,} papers found, {had:,} downloaded"
        charts.append(Chart("corpus-funnel", ratio, "funnel", [s for s, _ in stages], [float(n) for _, n in stages],
                            accent=len(stages) - 1, hue="blue", note=f"From {where} and its database; papers extracted can "
                                                         "include some downloaded by an earlier run"))

        statuses = Counter(s for s, _, _, _, _ in ledger)
        labels, values = ordered(statuses)
        charts.append(Chart("ledger-status", f"{proposed:,} of {found:,} papers found were proposed "
                                             f"({share(proposed, found)})",
                            "barh", [_STATUS_NAMES.get(l, l) for l in labels], values, unit="papers",
                            colours=[_STATUS_COLOURS.get(l, "neutral") for l in labels], note=f"From {where}: where each paper is now"))

        per_source: Counter = Counter()
        for *_, found_by in ledger:
            try:
                sources = {_source_of(entry) for entry in json.loads(found_by)}
            except (TypeError, ValueError):
                continue
            per_source.update(_name(source) for source in sources)
        if per_source:
            labels, values = ordered(per_source, top=14, other="Other")
            charts.append(Chart("found-per-source", f"{labels[0]} found the most papers ({values[0]:,.0f})",
                                "barh", labels, values, unit="papers (a paper found by several sources counts in each)",
                                accent=0, hue=SEARCH, note=f"From {where} (found_by)"))

        years = Counter(y for _, _, _, y, _ in ledger if 1950 <= y <= 2100)
        if years:
            labels, values, accent, peak = by_year(years)
            charts.append(Chart("found-by-year", f"Most papers found were published in {peak} "
                                                 f"({years[peak]:,} of {found:,})",
                                "bar", labels, values, unit="papers", accent=accent, hue=SEARCH, note=f"From {where} (year of publication)"))

        by_publisher: Dict[str, Counter] = defaultdict(Counter)
        shown = _publishers(Counter(p for _, d, p, _, _ in ledger if d == "yes"))
        for status, decision, publisher, _, _ in ledger:
            if decision == "yes":
                by_publisher[shown[publisher]]["proposed"] += 1
                by_publisher[shown[publisher]]["downloaded"] += status in _HAD
        top = sorted(by_publisher.items(), key=lambda kv: -kv[1]["proposed"])[:10]
        if top:
            name, c = top[0]
            charts.append(Chart("publishers", f"{name}: {share(c['downloaded'], c['proposed'])} of its "
                                              f"{c['proposed']:,} proposed papers downloaded",
                                "grouped", [n for n, _ in top],
                                series={"Proposed": [float(c["proposed"]) for _, c in top],
                                        "Downloaded": [float(c["downloaded"]) for _, c in top]},
                                series_colours=[SEARCH, COPIES], unit="papers", note=f"From {where}: the ten publishers with the most papers proposed"))

        failed_keys = {s for s in (FAILED, CLOSED)}
        not_had = sum(1 for s, _, _, _, _ in ledger if s in failed_keys)
        last_why: Dict[str, str] = {}
        for r in rows(Path(papers_folder) / "download_log.csv"):
            if r.get("result") in ("failed", "closed", "waiting", "not found") or r.get("why"):
                last_why[r.get("key") or r.get("doi") or ""] = capital(r.get("why") or r.get("result") or "?")
        whys = Counter(last_why.values())
        whys.pop("", None)
        if whys:
            labels, values = ordered(whys, top=7, other="Other")
            charts.append(Chart("download-failures", f"{not_had:,} papers had no copy yet; the most common reason: "
                                                     f"{labels[0]}", "barh", labels, values,
                                unit="papers (the last attempt of each)", accent=0, hue=MISSING,
                                note=f"From the download log of {job_name} (download_log.csv)"))

    copies = Counter(_name(r.get("source_service") or "unknown") for r in rows(database / "papers.csv"))
    if copies:
        labels, values = ordered(copies, top=10, other="Other")
        charts.append(Chart("copies-per-source", f"{labels[0]} gave the most legal copies "
                                                 f"({share(values[0], sum(values))})",
                            "barh", labels, values, unit="papers extracted", accent=0, hue=COPIES,
                            note=f"From the database of {job_name} (papers.csv, source_service)"))

    days = _searches_per_day(papers_folder)
    if days:
        span = sorted(days)
        charts.append(Chart("searches-per-day", f"{sum(days.values()):,} searches finished, the last on {span[-1]}",
                            "bar", span, [float(days[d]) for d in span], unit="searches finished", hue=SEARCH,
                            note=f"From {where} (each search finished in full; skipped ones are not counted again)"))

    return charts + database_charts(database, f"the database of {job_name}")
