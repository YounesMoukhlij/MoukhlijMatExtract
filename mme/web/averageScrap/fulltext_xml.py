# mme/web/averageScrap/fulltext_xml.py
"""The publisher's XML of the open-access papers, from Europe PMC (its open-access subset, free and without a key),
saved beside the PDF: "10.1021_x.xml" next to "10.1021_x.pdf". The extraction reads the text from it
(mme/extraction/fulltext.py): the tables, the superscripts and the citations are stated there, not guessed.

xml_status.csv, in the papers folder, keeps what was answered for every DOI, so that each one is asked once — and again
after ASK_AGAIN_DAYS when there was none, for a paper can be added later."""

from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests

from mme.extraction import runcontrol, safefile
from mme.extraction.fulltext import article_xml, beside
from mme.web.averageScrap.http import HttpError, PoliteClient
from mme.web.averageScrap.pdf_folder import pdf_folder
from mme.web.averageScrap.sidecar import sidecar_path, write_sidecar

API = "https://www.ebi.ac.uk/europepmc/webservices/rest"
STATUS_NAME = "xml_status.csv"
COLUMNS = ["doi", "file", "result", "pmcid", "license", "url", "asked_at"]
SAVED, NONE, NO_TEXT = "saved", "no open-access XML", "no full text in the XML"
ASK_AGAIN_DAYS = 60
BATCH = 25         # DOIs in one question
AT_ONCE = 4        # XML files downloaded at once: Europe PMC takes seconds to write one
GIVE_UP_AFTER = 3  # requests in a row without an answer


def read_status(folder: str) -> Dict[str, Dict[str, str]]:
    """What was answered for each DOI (in lower case)."""
    try:
        with open(os.path.join(folder, STATUS_NAME), encoding="utf-8-sig", newline="") as f:
            return {row["doi"].lower(): {c: row.get(c) or "" for c in COLUMNS} for row in csv.DictReader(f) if row.get("doi")}
    except (OSError, KeyError, csv.Error, UnicodeDecodeError):
        return {}


def _write_status(folder: str, status: Dict[str, Dict[str, str]]) -> None:
    path = os.path.join(folder, STATUS_NAME)
    with open(path + ".part", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS)
        writer.writeheader()
        writer.writerows(status.values())
    safefile.replace(path + ".part", path)


def _recent(row: Optional[Dict[str, str]]) -> bool:
    try:
        return row is not None and datetime.now() - datetime.fromisoformat(row["asked_at"]) < timedelta(days=ASK_AGAIN_DAYS)
    except ValueError:
        return False


def _save(folder: str, file: str, doi: str, found: Dict[str, Any], data: bytes, url: str) -> None:
    pdf = os.path.join(folder, file)
    path = beside(pdf)
    with open(path + ".part", "wb") as f:
        f.write(data)
    safefile.replace(path + ".part", path)
    if not os.path.exists(pdf) and not os.path.exists(sidecar_path(pdf)):  # the XML is all there is of this paper
        write_sidecar(pdf, {"doi": doi, "title": str(found.get("title") or "").rstrip("."), "source_service": "europepmc",
                            "source_url": url, "license": found.get("license") or "",
                            "retrieved_at": datetime.now().isoformat(timespec="seconds"),
                            "sha256": hashlib.sha256(data).hexdigest()})


def fetch(client: PoliteClient, folder: str, papers: Dict[str, str], stop_event=None, wanted=lambda: True,
          say=logging.info) -> int:
    """Saves the XML of the `papers` ({PDF file name: DOI}) of a papers folder that have one at Europe PMC; returns how many. `wanted`: read
    before every question, so that the setting turned off during the download holds at once."""
    from mme.extraction.jats import holds_full_text  # the PDF reader comes with it: loaded when needed
    status, pdfs = read_status(folder), pdf_folder(folder)
    os.makedirs(pdfs, exist_ok=True)
    todo = [(file, doi) for file, doi in papers.items()
            if doi.startswith("10.") and '"' not in doi and not article_xml(beside(os.path.join(pdfs, file)))
            and not (_recent(status.get(doi.lower())) and status[doi.lower()]["result"] != SAVED)]
    if not todo:
        return 0
    say(f"Publisher's XML: asking Europe PMC about {len(todo)} paper(s) …")
    saved = silent = unanswered = 0

    def note(doi: str, file: str, result: str, found: Dict[str, Any], url: str = "") -> None:
        status[doi.lower()] = {"doi": doi, "file": os.path.basename(beside(file)) if result == SAVED else "", "result": result,
                               "pmcid": found.get("pmcid") or "", "license": found.get("license") or "", "url": url,
                               "asked_at": datetime.now().isoformat(timespec="seconds")}
    def get(url: str) -> Optional[requests.Response]:
        try:
            return client.get(url)
        except requests.RequestException as error:
            logging.debug(f"{url}: {error}")
            return None

    pool = concurrent.futures.ThreadPoolExecutor(AT_ONCE)
    try:
        for start in range(0, len(todo), BATCH):
            batch = todo[start:start + BATCH]
            runcontrol.check(stop_event)
            if not wanted():
                say("Publisher's XML: turned off in the settings — the papers left are not asked.")
                break
            try:
                answer = client.get_json(f"{API}/search", params={
                    "query": " OR ".join(f'DOI:"{doi}"' for _, doi in batch), "format": "json", "resultType": "core",
                    "pageSize": 100})
                silent = 0
            except (requests.RequestException, HttpError, ValueError) as error:
                silent, unanswered = silent + 1, unanswered + len(batch)
                logging.debug(f"Europe PMC did not answer: {error}")
                if silent >= GIVE_UP_AFTER:
                    say("Publisher's XML: Europe PMC does not answer; the papers left are asked at the next download.")
                    break
                continue
            results: List[Dict[str, Any]] = ((answer or {}).get("resultList") or {}).get("result") or []
            open_ones = {str(r.get("doi", "")).lower(): r for r in results if r.get("isOpenAccess") == "Y" and r.get("pmcid")}
            asked = []
            for file, doi in batch:
                found = open_ones.get(doi.lower())
                if found is None:
                    note(doi, file, NONE, {})
                    continue
                url = f"{API}/{found['pmcid']}/fullTextXML"
                asked.append((file, doi, found, url, pool.submit(runcontrol.task(stop_event, get, url))))
            for file, doi, found, url, answered in asked:
                response = answered.result()
                if response is None:
                    unanswered += 1
                    continue  # not noted: asked again at the next download
                if response.status_code == 200 and holds_full_text(response.content):
                    _save(pdfs, file, doi, found, response.content, url)
                    note(doi, file, SAVED, found, url)
                    saved += 1
                elif response.status_code in (200, 404):
                    note(doi, file, NO_TEXT if response.status_code == 200 else NONE, found, url)
                else:
                    unanswered += 1
            _write_status(folder, status)
            done = start + len(batch)
            if done % (BATCH * 20) == 0 and done < len(todo):
                say(f"Publisher's XML: {done} of {len(todo)} paper(s) asked, {saved} saved …")
    except runcontrol.StepStopped:
        logging.info("Stopped — the XML files saved are kept; the papers left are asked at the next download.")
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
        _write_status(folder, status)
    said = f"Publisher's XML: {saved} saved" + (" — the next extraction reads these papers from it." if saved else ".")
    if unanswered:
        said += f" Europe PMC did not answer for {unanswered} paper(s): they are asked again at the next download."
    say(said)
    return saved
