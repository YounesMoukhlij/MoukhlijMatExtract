# WebScraping/doctor.py
"""`python -m WebScraping --check`: what this setup can and cannot do, before a long run finds out the
hard way. Every line says what it tried and what came back."""

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Iterator, List, Optional, Tuple

import pandas as pd
import requests

from WebScraping.averageScrap import sources
from WebScraping.averageScrap.elsevier import Elsevier
from WebScraping.averageScrap.http import HttpError, PoliteClient
from WebScraping.averageScrap.job import KEY_SIGNUP, Job
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.openalex_files import RATE_LIMIT
from WebScraping.averageScrap.resolve import APS, HAL, OPENAIRE, OSTI, PMC_CLOUD, SEMANTIC_SCHOLAR, WAYBACK
from WebScraping.averageScrap.sources.openalex import BASE as OPENALEX
from WebScraping.averageScrap.wiley import Wiley

_UNPAYWALL_TEST_DOI = "10.1038/nature12373"  # an open-access paper Unpaywall certainly knows
_TEST_DOI = "10.1038/s41467-021-21488-7"     # an open-access paper every repository service can be asked about
_WILEY_TEST_DOI = "10.1002/advs.202000196"   # an open-access Wiley article: any valid token fetches it
_SCOPUS_TEST_DOI = "10.1016/j.ssi.2016.01.042"  # a paper Scopus certainly has the abstract of
# The sources of `fetch.sources` that are also search services: they are checked as those.
_SEARCH_SERVICES = ("crossref", "core", "ads")
# One small request per source of `fetch.sources` that needs no key: can it be reached from here?
_PROBES = {
    "pmc": ("PubMed Central (open-access set)", f"{PMC_CLOUD}/", {"list-type": "2", "prefix": "PMC7902639.", "max-keys": "1"}),
    "osti": ("OSTI (US Department of Energy)", OSTI, {"doi": _TEST_DOI}),
    "hal": ("HAL (France)", HAL, {"q": f'doiId_s:"{_TEST_DOI}"', "rows": 1, "wt": "json"}),
    "semanticscholar": ("Semantic Scholar", f"{SEMANTIC_SCHOLAR}/DOI:{_TEST_DOI}", {"fields": "externalIds"}),
    "openaire": ("OpenAIRE", OPENAIRE, {"pid": _TEST_DOI}),
    "aps": ("APS (open-access articles)", f"{APS}/10.1103/PhysRevResearch.6.043210", None),
    "wayback": ("Wayback Machine (Internet Archive)", WAYBACK, {"url": "arxiv.org", "output": "json", "limit": 1}),
}


# What a check is about, in the order the window shows them.
ESSENTIAL, SEARCH, COPIES = "The essentials", "Finding the papers", "Downloading the papers"
GROUPS = (ESSENTIAL, SEARCH, COPIES)
WORKS, PROBLEM, MISSING = "works", "problem", "missing"  # MISSING: a key that is not set, so its service is skipped


# Access that is not simply a free key: The Lens comes with an institutional subscription (or a trial);
# BASE answers registered networks. Their message says so instead of "a key is free".
NOT_FREE = {"LENS_API_TOKEN", "BASE_ACCESS"}


@dataclass(frozen=True)
class Finding:
    """One thing that was tried. `text` is the whole sentence, as the terminal prints it: "what: what came back"."""
    ok: bool
    text: str
    group: str
    key: str = ""            # the setting (its name in .env) this service waits for, when it is not set
    essential: bool = False  # nothing works without it

    @property
    def state(self) -> str:
        return WORKS if self.ok else MISSING if self.key else PROBLEM

    @property
    def what(self) -> str:
        return self.text.partition(": ")[0]

    @property
    def said(self) -> str:
        return self.text.partition(": ")[2]


def _probe_doi(papers_csv: str) -> str:
    """An Elsevier DOI from the papers already in the database: a paper the subscription is known to cover."""
    try:
        dois = pd.read_csv(papers_csv, usecols=["doi"], dtype=str)["doi"].dropna()
    except Exception:
        return ""
    return next((d for d in dois if d.lower().startswith("10.1016/")), "")


def findings(job: Job, client: PoliteClient, probe_doi: str = "", papers_csv: str = os.path.join("output", "papers.csv"),
             elsevier: Optional[Elsevier] = None, wiley: Optional[Wiley] = None) -> Iterator[Finding]:
    """What was tried and what came back, each the moment it is known."""

    email = job.email()
    yield Finding(bool(email), "contact email: set" if email else
                  "contact email: NOT set. Unpaywall needs one and OpenAlex answers faster with one: "
                  "set contact_email in the job file or MME_EMAIL", ESSENTIAL, key="" if email else "MME_EMAIL")

    for label, url, params in (("OpenAlex", f"{OPENALEX}/works", {"per-page": 1}),
                               ("arXiv API", "https://export.arxiv.org/api/query", {"search_query": "all:electrolyte", "max_results": 1})):
        try:
            status = client.get(url, params=params).status_code
            yield Finding(status == 200, f"{label}: {'reachable' if status == 200 else f'HTTP {status}'}", ESSENTIAL,
                          essential=label == "OpenAlex")
        except requests.RequestException as error:
            yield Finding(False, f"{label}: no answer ({type(error).__name__})", ESSENTIAL, essential=label == "OpenAlex")

    if email:
        try:
            status = client.get(f"https://api.unpaywall.org/v2/{_UNPAYWALL_TEST_DOI}", params={"email": email}).status_code
            yield Finding(status == 200, f"Unpaywall: {'works with your email' if status == 200 else f'HTTP {status}'}", COPIES)
        except requests.RequestException as error:
            yield Finding(False, f"Unpaywall: no answer ({type(error).__name__})", COPIES)
    else:
        yield Finding(False, "Unpaywall: skipped (no contact email)", COPIES, key="MME_EMAIL")

    elsevier = elsevier or Elsevier.from_env()
    if elsevier is None:
        yield Finding(False, "Elsevier: ELSEVIER_API_KEY is not set, so Elsevier papers can only come from open copies. "
                             "Get a free key at https://dev.elsevier.com/ (while on your university's network), then put "
                             "ELSEVIER_API_KEY=... in ~/MoukhlijMatExtract/.env", COPIES, key="ELSEVIER_API_KEY")
    else:
        doi = probe_doi or _probe_doi(papers_csv)
        if not doi:
            yield Finding(False, "Elsevier: key found, but there is no Elsevier DOI to test it with: pass --probe-doi "
                                 "10.1016/...", COPIES)
        else:
            yield Finding(True, "Elsevier: key found (+ institutional token: closed papers from any network)"
                          if elsevier.insttoken else
                          "Elsevier: key found, no institutional token — closed Elsevier papers download only on your "
                          "university's network (campus or VPN); the test below says whether this network is one", COPIES)
            for ok, text in elsevier.check(client, doi):
                yield Finding(ok, f"Elsevier, {text}", COPIES)

    if "wiley" in job.fetch.sources:
        wiley = wiley or Wiley.from_env()
        if wiley is None:
            yield Finding(False, "Wiley: WILEY_TDM_TOKEN is not set, so Wiley papers can only come from other copies. "
                                 "A token is free: sign in at https://onlinelibrary.wiley.com/library-info/resources/"
                                 "text-and-datamining, then put WILEY_TDM_TOKEN=... in ~/MoukhlijMatExtract/.env", COPIES,
                          key="WILEY_TDM_TOKEN")
        else:
            ok, text = wiley.check(client, _WILEY_TEST_DOI)
            yield Finding(ok, f"Wiley: {text}", COPIES)

    if "springeroa" in job.fetch.sources:
        key = os.environ.get("SPRINGER_NATURE_OA_KEY", "").strip()
        if not key:
            yield Finding(False, "Springer Nature (open access): SPRINGER_NATURE_OA_KEY is not set, so open Springer, "
                                 "Nature and BMC papers come only from other copies. The key is free: "
                                 + KEY_SIGNUP["SPRINGER_NATURE_OA_KEY"], COPIES, key="SPRINGER_NATURE_OA_KEY")
        else:
            try:
                response = client.get("https://api.springernature.com/openaccess/json", stream=True,
                                      params={"q": "keyword:battery", "p": 1, "api_key": key}, no_retry={429, 500, 502, 503})
                status = response.status_code
                response.close()
                yield Finding(status == 200, "Springer Nature (open access): " + (
                    "the Open Access API key works" if status == 200 else
                    f"HTTP {status} (the Open Access API key was refused — copy it again from API Management)"
                    if status in (401, 403) else f"HTTP {status}"), COPIES)
            except requests.RequestException as error:
                yield Finding(False, f"Springer Nature (open access): no answer ({type(error).__name__})", COPIES)

    if "openalexpdf" in job.fetch.sources:
        key = os.environ.get("OPENALEX_API_KEY", "").strip()
        if not key:
            yield Finding(False, "OpenAlex's PDFs: OPENALEX_API_KEY is not set, so its own copies of open-access papers "
                                 "(about 100 a day) are not used. The key is free: https://openalex.org/settings/api",
                          COPIES, key="OPENALEX_API_KEY")
        else:
            try:
                limits = client.get_json(RATE_LIMIT, params={"api_key": key})["rate_limit"]
                files = int(float(limits["daily_remaining_usd"]) / float(limits["endpoint_costs_usd"]["content"]) + 1e-6)
                yield Finding(True, f"OpenAlex's PDFs: the key works, {files} free file(s) left today", COPIES)
            except HttpError as error:
                yield Finding(False, f"OpenAlex's PDFs: HTTP {error.status}", COPIES)
            except requests.RequestException as error:
                yield Finding(False, f"OpenAlex's PDFs: no answer ({type(error).__name__})", COPIES)
            except (ValueError, KeyError, TypeError, ZeroDivisionError):
                yield Finding(False, "OpenAlex's PDFs: its answer could not be read", COPIES)

    for name in job.fetch.sources:
        if name not in _PROBES:
            continue
        label, url, params = _PROBES[name]
        try:
            # A check says what it finds now: a service in trouble is reported, not waited for.
            response = client.get(url, params=params, stream=True, no_retry={429, 500, 502, 503, 504},
                                  headers={"Accept": "application/pdf"} if name == "aps" else None)
            status = response.status_code
            response.close()
            yield Finding(status == 200, f"{label}: {'reachable' if status == 200 else f'HTTP {status}'}", COPIES)
        except requests.RequestException as error:
            yield Finding(False, f"{label}: no answer ({type(error).__name__})", COPIES)

    yield from _search_services(job, client, probed=[n for n in job.fetch.sources if n in _PROBES])

    folder = job.fetch.folder
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".write-test")
        open(probe, "w").close()
        os.remove(probe)
        yield Finding(True, f"download folder {folder}: writable", ESSENTIAL, essential=True)
    except OSError as error:
        yield Finding(False, f"download folder {folder}: {error}", ESSENTIAL, essential=True)


def _search_services(job: Job, client: PoliteClient, probed: List[str]) -> Iterator[Finding]:
    """One search of one result per search or abstract service of the job (OpenAlex and arXiv are
    checked above): reachable, the key works — or the key is missing, and where it is had."""
    names = [*job.search.sources, *job.search.abstract_sources, *(n for n in job.fetch.sources if n in _SEARCH_SERVICES)]
    for name in dict.fromkeys(names):
        if name in ("openalex", "arxiv") or name in probed:
            continue
        source = sources.make(name, client, job.email())
        if not source.available():
            signup = KEY_SIGNUP.get(source.key_name, "")
            how = (f"A key is free: {signup}; then " if source.key_name not in NOT_FREE else f"Access: {signup}; then ") \
                if signup else "Then "
            value = "yes" if source.key_name == "BASE_ACCESS" else "..."
            yield Finding(False, f"{source.label}: {source.key_name} is not set, so it is skipped. "
                                 + how + f"put {source.key_name}={value} in ~/MoukhlijMatExtract/.env", SEARCH,
                          key=source.key_name)
            continue
        works = "the key works" if source.key else "reachable"
        yield Finding(*_try(source.label, works, lambda: next(iter(source.search("solid electrolyte", None, 1)), None)),
                      SEARCH)
        if name == "scopus" and "scopus" in job.search.abstract_sources:
            paper = Candidate(key=_SCOPUS_TEST_DOI, doi=_SCOPUS_TEST_DOI)
            ok, text = _try("Scopus abstracts", "yes", lambda: source.abstract(paper))
            yield Finding(ok, text + (" (only on your university's network, or with ELSEVIER_INSTTOKEN)"
                                      if text.endswith(("HTTP 401", "HTTP 403")) else ""), SEARCH)


def _try(label: str, works: str, call) -> Tuple[bool, str]:
    try:
        call()
        return True, f"{label}: {works}"
    except HttpError as error:
        meaning = {401: "the key was refused", 403: "the key was refused", 429: "no more requests allowed for now"}
        return False, f"{label}: HTTP {error.status}" + (f" ({meaning[error.status]})" if error.status in meaning
                                                         and not label.endswith("abstracts") else "")
    except requests.RequestException as error:
        return False, f"{label}: no answer ({type(error).__name__})"
    except (ValueError, ET.ParseError):
        return False, f"{label}: its answer cannot be read"


def check(job: Job, client: PoliteClient, probe_doi: str = "", papers_csv: str = os.path.join("output", "papers.csv"),
          elsevier: Optional[Elsevier] = None, wiley: Optional[Wiley] = None) -> int:
    """Prints the report; the exit code says whether the essentials (the search, the folder) are there."""
    ready = True
    for found in findings(job, client, probe_doi, papers_csv, elsevier, wiley):
        print(f"  [{'ok' if found.ok else '!!'}] {found.text}", flush=True)
        ready = ready and (found.ok or not found.essential)
    return 0 if ready else 1
