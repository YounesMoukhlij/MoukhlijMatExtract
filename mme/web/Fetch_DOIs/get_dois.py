"""Collect DOIs for keywords from the open scholarly sources, and store them in a CSV file (and the
bare DOIs in a text file). In the Web scraping window this is "1 · Fetch DOIs"; "2 · Search" then
searches with the DOIs saved (each checked like the keyword results: OpenAlex record, abstract, score),
and "3 · Download" looks for the legal open-access copy of each (Unpaywall, PubMed Central, arXiv, …).

The keywords are the search queries of the project's job file,
configs/electrolyte/sse.yaml (the one WebScraping searches with), unless others are given
on the command line. The job's years, max_per_query, sources and
contact_email are used too.

Sources: OpenAlex, Crossref, Semantic Scholar and arXiv, searched here, and every other source the job's
search.sources lists (Europe PMC, OpenAIRE, CORE, DataCite, OSTI.GOV, HAL, CiNii Research, …), searched with
the program's own clients (WebScraping/averageScrap/sources/); one that needs a key you have not set is
skipped, with a line saying so. All are asked through the interfaces they offer to programs, the sources
of a keyword at the same time. Every run adds its new DOIs to the
list already saved (one row per DOI), and the list is saved as the search goes on.

Speed: each source has its own line of keywords, asked one at a time at its own pace. A keyword waits a few
seconds for its sources, not for the slowest one: that one catches up on its own while the others go on.

How many: --count N adds N new DOIs (1 or more) and stops. Without it there is no
limit: the search goes on until you stop it (Ctrl-C here, Stop in the window) —
what was found is always saved. The new DOIs are shared out over all the
keywords, so they come from the whole topic, not only from the first keyword.

Enough keywords: running the same keywords again mostly finds DOIs already in
the list, so when they run dry the search goes on with more keywords, made of
the job's own topic and property words ("argyrodite" + "ionic conductivity"; for
keywords given on the command line: each one + a property word). --no-expand
keeps to the keywords given.

    python get_dois.py                                  # no limit, until you stop it
    python get_dois.py --count 500                      # 500 new DOIs, then stop
    python get_dois.py "solid electrolyte" "LLZO garnet" --count 50
    python get_dois.py --job configs/my_job.yaml --max 50

Keys are read from ~/MoukhlijMatExtract/.env when it exists (MME_EMAIL,
OPENALEX_API_KEY, SEMANTIC_SCHOLAR_API_KEY); none is required.
"""

import argparse
import csv
import json
import math
import os
import re
import signal
import sys
import threading
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import requests
import yaml

if not __package__:  # run as a script (python mme/web/Fetch_DOIs/get_dois.py): make the package importable
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from mme.extraction import runcontrol, safefile  # noqa: E402
from mme.extraction.keysafe import without_keys  # noqa: E402
from mme.extraction.livesettings import FileWatch  # noqa: E402
from mme.web.averageScrap import ratelimit  # noqa: E402  (a host's pace shared by every process of the program)
from mme.web.averageScrap.sources.common import mentions_most  # noqa: E402
from mme.extraction.about import PROJECT_HOME, command_name, enter_project_home, found_here, version_text  # noqa: E402

HERE = Path(__file__).resolve().parent            # WebScraping/Fetch_DOIs (where the code lives)
# The DOI list and the job file live in ~/MoukhlijMatExtract — not where the package is installed —
# next to the rest of the project's data (and where the scraper looks).
OUTPUT = PROJECT_HOME / "WebScraping" / "Fetch_DOIs" / "dois.csv"
JOB_FILE = PROJECT_HOME / "configs" / "electrolyte" / "sse.yaml"
# The API keys: ~/MoukhlijMatExtract/.env, the file of the API keys window and of every other part, read first; the
# file an earlier version kept beside the package only adds what that one lacks (an old key there must not win).
ENV_FILE = HERE.parent / "averageScrap" / ".env"

PER_SOURCE = 100       # results asked from each source per keyword, if the job does not say
EXTRA_PER_SOURCE = 50  # results asked per source for a keyword made of topic + property words
EXTRA_MIN_SHARE = 5    # new DOIs one such keyword may add at least (fewer keywords, faster runs)
LOOKUP_EVERY = 50      # extra keywords between two look-ups of the details the sources left out
CROSSREF_LOOKUPS = 200  # DOIs asked of Crossref, one by one, in one look-up of the missing details
REFUSED_REST = 600     # seconds a source sits out after refusing or not answering (its own retries spent)
REFUSALS_IN_A_ROW = 3  # after so many, the source is left out for SOURCE_AWAY: its searches go to the watcher
SOURCE_AWAY = 3600     # seconds such a source is left out before it is tried again
PATIENCE = 15          # seconds a keyword waits for a source once another has answered; a slower one catches up on its own
WAITING_SAID = 30      # seconds between two lines that say how far the slower sources are, once the keywords are done
SAVE_SHARE = 20        # the list is saved again after this many times what a save takes (a long list: not every keyword)
SEARCH_KEPT_DAYS = 30  # a keyword a source answered in full is not asked again for this many days (--refresh: now)

# The words extra keywords are made of when the job file lists none (screen.topic_words / property_words).
FALLBACK_TOPICS = ["solid electrolyte", "solid-state electrolyte", "superionic conductor", "fast ion conductor",
                   "lithium-ion conductor", "sodium-ion conductor", "argyrodite", "garnet", "NASICON", "LISICON",
                   "LGPS", "perovskite", "antiperovskite", "sulfide electrolyte", "oxide electrolyte",
                   "halide electrolyte", "hydride electrolyte", "polymer electrolyte"]
FALLBACK_PROPERTIES = ["ionic conductivity", "activation energy", "migration barrier", "diffusion coefficient",
                       "ion transport", "Arrhenius", "electrochemical stability"]

COLUMNS = ["doi", "title", "year", "authors", "venue", "keywords",
           "found_by", "doi_basis", "details_from", "link"]
DETAILS = ["title", "year", "authors", "venue"]
SETS = ["keywords", "found_by", "doi_basis", "details_from"]  # "; "-joined in the CSV
NOT_LISTED = "not listed by OpenAlex or Crossref"
# A detail of a DOI saved before its look-up ran (the search was stopped first): the next run looks it up.
NOT_LOOKED_UP = "not looked up yet (the next run looks it up)"

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s?#&\"'<>]+", re.I)
# Link endings that follow the DOI in publisher URLs, e.g. frontiersin.org/articles/<doi>/full
URL_TAILS = re.compile(r"/(full|abstract|pdf|epdf|meta|html|fulltext|summary)$", re.I)

CROSSREF_FIELDS = "DOI,title,issued,author,container-title,publisher,type,abstract"
OPENALEX_FIELDS = "doi,title,publication_year,authorships,primary_location"
# Research works only: no dictionary entries, errata, peer reviews, ...
OPENALEX_FILTER = "has_doi:true,type:!paratext,type:!reference-entry,type:!erratum,type:!peer-review"
CROSSREF_FILTER = ",".join("type:" + t for t in (
    "journal-article", "proceedings-article", "posted-content", "book-chapter",
    "report", "dissertation"))
KINDS = {"posted-content": "preprint", "dissertation": "thesis", "report": "report"}
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"


# ---------------- setup ----------------

def load_env(path):
    """Put the KEY=value lines of path in os.environ (the shell's values win)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and not line.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def load_job(path):
    """What get_dois.py uses of a job file: its queries, years, max_per_query, sources, contact_email,
    and the topic and property words of its screening (to make more keywords when needed)."""
    if not path.exists():
        return {}
    job = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    search, screen = job.get("search") or {}, job.get("screen") or {}

    def words(values):
        return [str(v).strip() for v in values or [] if str(v).strip()]
    return {
        "queries": words(search.get("queries")),
        "years": tuple(search["years"]) if search.get("years") else None,
        "max": search.get("max_per_query"),
        "sources": search.get("sources"),
        "email": job.get("contact_email") or "",
        "topic_words": words(screen.get("topic_words")),
        "doi_list": str(search.get("doi_list") or ""),
        "property_words": words(screen.get("property_words")),
    }


from mme.web.averageScrap.job import KeysWatch, load_env as _load_main_env  # noqa: E402
_load_main_env()
load_env(ENV_FILE)
EMAIL = ""

SESSION = requests.Session()
RETRY_STATUS = (429, 500, 502, 503, 504)  # a rate limit or a busy server: wait, then ask again
RETRIES = 5
MAX_WAIT = 60.0  # seconds; a longer Retry-After is cut to this


def set_contact(email):
    """The e-mail the APIs are told about (it gets you their faster, polite lanes)."""
    global EMAIL
    EMAIL = email
    SESSION.headers["User-Agent"] = f"get_dois.py (mailto:{email})" if email else "get_dois.py"


def _retry_wait(attempt, response=None):
    """Seconds to wait before asking again: the site's Retry-After when it gives one, else 2, 4, 8, ... s."""
    try:
        given = float(response.headers.get("Retry-After", "")) if response is not None else 0.0
    except (TypeError, ValueError):  # absent, or written as a date
        given = 0.0
    if not given and response is not None and response.status_code == 429:
        given = 15.0 * 2 ** attempt  # "too many requests": a real pause (15, 30, 60 s), not a moment
    return min(MAX_WAIT, given or 2.0 * 2 ** attempt)


class SourceResting(requests.HTTPError):
    """A source said its limit is used up until a time further off than MAX_WAIT (OpenAlex's daily budget): it is not
    asked again before then. An HTTP 429, so the watcher asks the search again later (refused_now). `rest`: the seconds
    left until then."""

    rest = 0.0


_RESTING = {}  # host -> time.time() until which it is not asked (its limit is used up)
_RESTING_LOCK = threading.Lock()


_limit_reset = ratelimit.limit_reset


def _until(seconds):
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def _resting(host):
    """The SourceResting to raise for `host` while it rests, else None."""
    with _RESTING_LOCK:
        left = _RESTING.get(host, 0.0) - time.time()
        if left <= 0:
            _RESTING.pop(host, None)
            return None
    response = requests.Response()
    response.status_code = 429
    error = SourceResting(f"429 {host}: its limit is used up, not asked again for {_until(left)}", response=response)
    error.rest = left
    return error


def get(url, params=None, headers=None):
    """GET, asked again up to RETRIES times on a rate limit, a busy server or a dropped connection.
    The waits are made here, not inside requests, so that Pause holds them and Stop (or Ctrl-C) ends them. A host
    whose limit counts every request of the user (Semantic Scholar: 1 a second across all its endpoints) is asked in
    its turn among all the requests of the program, a retry too, whatever else is running (ratelimit.py).
    A host that says its limit is used up for longer than MAX_WAIT (OpenAlex's daily budget) rests until then: every
    request to it fails at once (SourceResting), instead of waiting out five retries per keyword."""
    host = urlsplit(url).netloc.lower()
    for attempt in range(RETRIES + 1):
        resting = _resting(host)
        if resting is not None:
            raise resting
        ratelimit.wait_turn(host, runcontrol.sleep)
        try:
            response = SESSION.get(url, params=params, headers=headers, timeout=30)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == RETRIES:
                raise
            runcontrol.sleep(_retry_wait(attempt))
            continue
        if response.status_code == 429:
            reset = _limit_reset(response)
            if reset > MAX_WAIT:
                response.close()
                with _RESTING_LOCK:
                    _RESTING[host] = max(_RESTING.get(host, 0.0), time.time() + reset)
                raise _resting(host)
        if response.status_code in RETRY_STATUS and attempt < RETRIES:
            wait = _retry_wait(attempt, response)
            response.close()
            runcontrol.sleep(wait)
            continue
        try:
            response.raise_for_status()
        except requests.HTTPError as error:
            raise without_keys(error)  # its text is the address, key included
        return response


def mailto():
    return {"mailto": EMAIL} if EMAIL else {}


def openalex_auth():
    key = os.environ.get("OPENALEX_API_KEY", "")
    return {**({"api_key": key} if key else {}), **mailto()}


# ---------------- records ----------------

def clean_doi(text):
    """The first DOI in text (a DOI, a doi.org link, a publisher URL), lowercase, or ''."""
    match = DOI_RE.search(unquote(text or ""))
    if not match:
        return ""
    doi = match.group(0).rstrip(".,;)]}")
    while URL_TAILS.search(doi):
        doi = URL_TAILS.sub("", doi)
    return doi.lower()


def record(doi, title="", year="", authors=(), venue="", basis=""):
    return {
        "doi": clean_doi(doi),
        "title": " ".join(str(title or "").split()),
        "year": str(year or ""),
        "authors": "; ".join(a for a in authors if a),
        "venue": " ".join(str(venue or "").split()),
        "basis": basis,
    }


def first(values):
    return values[0] if values else ""


def simple(text):
    return " ".join(re.findall(r"\w+", (text or "").lower()))


def openalex_record(work, basis):
    source = (work.get("primary_location") or {}).get("source") or {}
    authors = [(a.get("author") or {}).get("display_name") for a in work.get("authorships") or []]
    return record(work.get("doi"), work.get("title"), work.get("publication_year"),
                  authors, source.get("display_name"), basis)


def crossref_record(item, basis):
    parts = (item.get("issued") or {}).get("date-parts") or [[]]
    year = parts[0][0] if parts and parts[0] else ""
    authors = [" ".join(filter(None, (a.get("given"), a.get("family")))) or a.get("name", "")
               for a in item.get("author") or []]
    venue = first(item.get("container-title"))
    if not venue and item.get("type") in KINDS:
        # Preprints and theses have no journal: name the server or university.
        venue = f"{KINDS[item['type']]}, {item.get('publisher', 'publisher not given')}"
    return record(item.get("DOI"), first(item.get("title")), year, authors, venue, basis)


# ---------------- sources ----------------
# Each takes the keyword, how many results to ask for and the years (first, last) or None.

def from_openalex(keyword, limit, years):
    filters = OPENALEX_FILTER + (f",publication_year:{years[0]}-{years[1]}" if years else "")
    params = {"search": keyword, "filter": filters, "per-page": min(100, limit),
              "select": OPENALEX_FIELDS, **openalex_auth()}
    paging = "api_key" in params  # OpenAlex refuses (HTTP 401) a page past the first without a key
    found, cursor = [], "*"
    while cursor and len(found) < limit:
        data = get("https://api.openalex.org/works", {**params, "cursor": cursor}).json()
        found += [openalex_record(work, "given by OpenAlex") for work in data["results"]]
        cursor = data["meta"].get("next_cursor") if data["results"] and paging else None
    return found[:limit]


def from_crossref(keyword, limit, years):
    # Crossref matches any one word ("garnet" alone brings geology papers), so
    # keep only the items whose title or abstract has most words of the keyword.
    filters = CROSSREF_FILTER + (f",from-pub-date:{years[0]},until-pub-date:{years[1]}" if years else "")
    found, cursor, seen = [], "*", 0
    while cursor and seen < limit:
        message = get("https://api.crossref.org/works", {
            "query.bibliographic": keyword, "filter": filters, "rows": min(100, limit - seen),
            # with a cursor, Crossref drops relevance order unless asked for it
            "cursor": cursor, "sort": "relevance",
            "select": CROSSREF_FIELDS, **mailto()}).json()["message"]
        items = message["items"]
        seen += len(items)
        found += [crossref_record(item, "given by Crossref") for item in items
                  if mentions_most(keyword, f"{first(item.get('title'))} {item.get('abstract', '')}")
                  and "dictionary" not in first(item.get("container-title")).lower()]
        cursor = message.get("next-cursor") if items else None
    return found


def from_semantic_scholar(keyword, limit, years):
    key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "")
    headers = {"x-api-key": key} if key else None
    found, offset = [], 0
    while offset < limit:
        data = get("https://api.semanticscholar.org/graph/v1/paper/search", {
            "query": keyword, "fields": "title,year,venue,authors,externalIds",
            "limit": min(100, limit - offset), "offset": offset,
            **({"year": f"{years[0]}-{years[1]}"} if years else {})}, headers).json()
        papers = data.get("data") or []
        for paper in papers:
            doi = (paper.get("externalIds") or {}).get("DOI")
            if doi:
                found.append(record(doi, paper.get("title"), paper.get("year"),
                                    [a.get("name") for a in paper.get("authors") or []],
                                    paper.get("venue"), "given by Semantic Scholar"))
        offset += len(papers)
        if not papers or "next" not in data:
            break  # the next page waits its turn in get(): one request a second, across the whole program
    return found


def from_arxiv(keyword, limit, years):
    query = " AND ".join(f"all:{word}" for word in re.findall(r"[\w-]+", keyword))
    if years:
        query += f" AND submittedDate:[{years[0]}01010000 TO {years[1]}12312359]"
    found = []
    for start in range(0, limit, 100):
        if start:
            runcontrol.sleep(3)  # arXiv asks for 3 s between requests (a wait Pause holds and Stop ends)
        feed = ET.fromstring(get("https://export.arxiv.org/api/query", {
            "search_query": query, "start": start, "max_results": min(100, limit - start),
            "sortBy": "relevance"}).content)
        entries = feed.findall(f"{ATOM}entry")
        for entry in entries:
            arxiv_id = re.sub(r"v\d+$", "", entry.findtext(f"{ATOM}id", "").split("/abs/")[-1])
            journal_doi = entry.findtext(f"{ARXIV}doi", "")
            if journal_doi:
                doi, basis = journal_doi, "journal DOI given by arXiv"
            else:
                doi, basis = f"10.48550/arXiv.{arxiv_id}", "arXiv's own DOI (no journal DOI listed)"
            found.append(record(
                doi, entry.findtext(f"{ATOM}title"), entry.findtext(f"{ATOM}published", "")[:4],
                [a.findtext(f"{ATOM}name") for a in entry.findall(f"{ATOM}author")],
                entry.findtext(f"{ARXIV}journal_ref") or "arXiv (preprint)", basis))
        if len(entries) < 100:
            break
    return found


# (name shown, name in the job's search.sources, function)
SOURCES = [
    ("OpenAlex", "openalex", from_openalex),
    ("Crossref", "crossref", from_crossref),
    ("Semantic Scholar", "semanticscholar", from_semantic_scholar),
    ("arXiv", "arxiv", from_arxiv),
]


NATIVE = {key for _, key, _ in SOURCES}  # the sources this file searches itself


def program_source(name, client, contact=""):
    """(label, search) for a search source of the program (WebScraping/averageScrap/sources/) this file has no
    search of its own for: its candidates with a DOI, as records. None for a name the program does not know."""
    from mme.web.averageScrap import sources as program
    from mme.web.averageScrap.job import LABELS
    if name not in program.CLASSES:
        return None
    source = program.make(name, client, contact)
    label = LABELS.get(name, name)

    def search(keyword, limit, years):
        return [record(c.doi, c.title, c.year, c.authors, c.journal, f"given by {label}")
                for c in source.search(keyword, years, limit) if c.doi]
    search.available, search.key_name = source.available, source.key_name
    search.own_keywords_only = source.own_keywords_only
    return label, search


def job_sources(wanted, client=None, contact=""):
    """The searches of a run, in the job's order of search.sources: this file's own four (all four when the job
    lists none of them), then the program's other sources it lists. Returns (searches, skipped), skipped being the
    labels of the sources left out for want of a key."""
    wanted = list(wanted or [])
    searches = [(name, search) for name, key, search in SOURCES if not wanted or key in wanted]
    if not searches:  # the job searches none of these four: ask them all
        searches = [(name, search) for name, _, search in SOURCES]
    skipped = []
    others = [name for name in wanted if name not in NATIVE]
    if others:
        if client is None:
            from mme.web.averageScrap.http import PoliteClient
            client = PoliteClient(contact)
        for name in others:
            made = program_source(name, client, contact)
            if made is None:
                continue
            label, search = made
            if search.available():
                searches.append((label, search))
            else:
                skipped.append(label)
    return searches, skipped


# ---------------- stopping ----------------
# Ctrl-C in a terminal and Stop in the window (which ends the process politely) both end the search
# where it is; what was found is then saved. A stop that comes while the list is being changed
# waits for the change to be finished, so the list is never saved half-changed.

class StopRequested(BaseException):
    """The search was stopped; what it found is kept. (A BaseException, like KeyboardInterrupt,
    so that the sources' `except Exception` do not swallow it.)"""


_STOP = threading.Event()      # a stop was asked for
_CRITICAL = threading.Event()  # the list is being changed: a stop waits until the change is done


def _on_stop(signum, frame):
    if not _STOP.is_set():  # the first stop: a box says to wait while what was found is saved
        runcontrol.say_box("wait", runcontrol.signal_words(signum), "Fetch DOIs")
    _STOP.set()
    if not _CRITICAL.is_set():
        raise StopRequested()


def _check_stop():
    if _STOP.is_set():
        raise StopRequested()


def _on_signals(handler):
    for sig in runcontrol.stop_signals():  # Ctrl-C, kill, the terminal closed, Ctrl-Break
        try:
            signal.signal(sig, handler)
        except (ValueError, AttributeError, OSError):  # not the main thread, or no such signal here
            pass


# ---------------- table ----------------

def new_row(doi):
    return {"doi": doi, **{f: "" for f in DETAILS}, **{s: set() for s in SETS}}


def missing_details(row):
    return not all(row[f] for f in DETAILS)


def fill(row, rec, label):
    """Fill the row's empty title/year/authors/venue from rec."""
    filled = False
    for field in DETAILS:
        if not row[field] and rec[field]:
            row[field] = rec[field]
            filled = True
    if filled:
        row["details_from"].add(label)


def add_all(rows, records, source, keyword, room=None):
    """Add records to rows; return how many DOIs are new. A DOI already in the list only gains the
    keyword and the source that found it again; at most `room` new DOIs are added (None: no limit)."""
    new = 0
    _CRITICAL.set()  # a stop that comes now waits until the list is whole again
    try:
        for rec in records:
            doi = rec["doi"]
            if not doi:
                continue
            if doi not in rows:
                if room is not None and new >= room:
                    continue  # this keyword's share is in; a later keyword or run may add it
                rows[doi] = new_row(doi)
                new += 1
            row = rows[doi]
            row["keywords"].add(keyword)
            row["found_by"].add(source)
            row["doi_basis"].add(rec["basis"])
            fill(row, rec, source)
    finally:
        _CRITICAL.clear()
    _check_stop()
    return new


def fill_details(rows, only=None):
    """Look up by DOI the titles, years, authors and venues no source gave — of the DOIs in `only`,
    or of every DOI of the list. Returns the DOIs still to look up: a service did not answer for them,
    or they came after the CROSSREF_LOOKUPS one call asks. (A service that does not know a DOI answered.)"""
    dois = rows if only is None else [doi for doi in only if doi in rows]
    missing = [doi for doi in dois if missing_details(rows[doi])]
    left = set()
    for i in range(0, len(missing), 50):
        batch = [doi for doi in missing[i:i + 50] if "|" not in doi and "," not in doi]
        try:
            works = get("https://api.openalex.org/works", {
                "filter": "doi:" + "|".join(batch), "per-page": 50,
                "select": OPENALEX_FIELDS, **openalex_auth()}).json()["results"]
        except requests.RequestException:
            left.update(batch)
            continue
        for work in works:
            rec = openalex_record(work, "")
            if rec["doi"] in rows:
                fill(rows[rec["doi"]], rec, "OpenAlex (by DOI)")

    unknown = [doi for doi in missing if missing_details(rows[doi])]
    left.update(unknown[CROSSREF_LOOKUPS:])
    for doi in unknown[:CROSSREF_LOOKUPS]:
        try:
            item = get(f"https://api.crossref.org/works/{quote(doi)}", mailto()).json()["message"]
        except requests.RequestException as error:
            if getattr(error.response, "status_code", None) != 404:  # 404: e.g. arXiv's own DOIs are not in Crossref
                left.add(doi)
            continue
        fill(rows[doi], crossref_record(item, ""), "Crossref (by DOI)")
    return {doi for doi in left if missing_details(rows[doi])}


def load(path, unlooked=None):
    """The list earlier runs saved: the CSV, and the bare DOIs of the text file next to it — a DOI in
    either one is already in the list, so it is never added twice nor dropped when the list is saved
    again (a DOI only in the text file, e.g. added by hand, gets a row of its own). One row per DOI,
    whatever its case. A detail marked "not listed" or "not looked up yet" is emptied (a source that
    finds the DOI again may fill it); the DOIs marked "not looked up yet", and those only in the text
    file, go into `unlooked`: their look-up has not run. A DOI looked up already, even in vain, is not
    looked up again (unless --refresh)."""
    rows = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8-sig") as file:
            for line in csv.DictReader(file):
                row = {column: line.get(column) or "" for column in COLUMNS}
                row["doi"] = clean_doi(row["doi"]) or row["doi"].strip().lower()
                if not row["doi"]:
                    continue
                for column in SETS:
                    row[column] = set(filter(None, row[column].split("; ")))
                for field in DETAILS:
                    if row[field] == NOT_LOOKED_UP and unlooked is not None:
                        unlooked.add(row["doi"])
                    if row[field] in (NOT_LISTED, NOT_LOOKED_UP):
                        row[field] = ""  # filled if a source gives it; looked up again only if never looked up
                if row["doi"] in rows:  # the same DOI twice (another case): one row with what both say
                    kept = rows[row["doi"]]
                    for column in SETS:
                        kept[column] |= row[column]
                    for field in DETAILS:
                        kept[field] = kept[field] or row[field]
                else:
                    rows[row["doi"]] = row
    text = path.with_suffix(".txt")
    if text.exists():
        for line in text.read_text(encoding="utf-8-sig").splitlines():
            doi = clean_doi(line)
            if doi and doi not in rows:
                rows[doi] = new_row(doi)
                rows[doi]["found_by"].add(f"{text.name} (not in {path.name})")
                if unlooked is not None:
                    unlooked.add(doi)  # added by hand: never looked up
    return rows


def save(rows, path, unlooked=()):
    """Write the list: the CSV, and the bare DOIs next to it. A detail no source gave reads "not
    looked up yet" for a DOI in `unlooked` (its look-up has not run), else "not listed"."""
    path.parent.mkdir(parents=True, exist_ok=True)  # the folder may not exist yet (a fresh working folder)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        for row in rows.values():
            out = dict(row)
            for column in SETS:
                out[column] = "; ".join(sorted(row[column]))
            for field in DETAILS:
                out[field] = row[field] or (NOT_LOOKED_UP if row["doi"] in unlooked else NOT_LISTED)
            out["details_from"] = out["details_from"] or "only the DOI was found"
            out["link"] = "https://doi.org/" + row["doi"]
            writer.writerow(out)
    safefile.replace(temporary, path, safefile.UNATTENDED)  # never a half-written CSV; open in Excel: waited for
    save_doi_list(rows, path.with_suffix(".txt"))


def save_doi_list(rows, path):
    """Write the bare DOIs, one per line (e.g. 10.1088/1361-6463/aad926), next to the CSV; kept in
    step with the CSV."""
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        for row in rows.values():
            if row["doi"]:
                file.write(row["doi"] + "\n")
    safefile.replace(temporary, path, safefile.UNATTENDED)  # never leaves a half-written list


# ---------------- searches already done ----------------

def searched_path(out):
    """Where the searches already run are remembered: next to the list (dois.csv -> dois.searched.json)."""
    return out.with_suffix(".searched.json")


def load_searched(path):
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_searched(searched, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(searched, file, indent=1, sort_keys=True)
    safefile.replace(temporary, path)


def missed_path(out):
    """Where the searches a run missed are listed: next to the list (dois.csv -> dois.missed.csv)."""
    return out.with_suffix(".missed.csv")


def asked_of(sources, of_job):
    """The sources a keyword goes to: all of them for one of the job; for one made of topic and property words, those
    that are no small collection (Source.own_keywords_only)."""
    return [(name, search) for name, search in sources if of_job or not getattr(search, "own_keywords_only", False)]


def load_missed(path):
    """The searches earlier runs missed (report_missed): (source, keyword as `simple` writes it) -> the row of the list."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            return {(row["source"], simple(row["keyword"])): row for row in csv.DictReader(file)
                    if row.get("source") and row.get("keyword")}
    except (OSError, csv.Error, UnicodeDecodeError):
        return {}


def still_missed(before, missed, searched, sources, years, depths):
    """Those of the searches missed `before` that this run did not come to either, as missed_searches gives them: stopped
    early, it would otherwise leave a list without them, and the next run would not ask them first. One answered since,
    or whose source or keyword is no longer asked, is left out. `depths`: keyword -> how many results are asked."""
    names, listed = {name for name, _ in sources}, {(name, simple(keyword)) for name, keyword, _, _ in missed}
    known = {simple(keyword): (keyword, depth) for keyword, depth in depths.items()}
    kept = []
    for (name, words), row in before.items():
        if name in names and words in known and (name, words) not in listed:
            keyword, depth = known[words]
            if not already_searched(searched, search_key(name, keyword, years), depth):
                kept.append((name, keyword, row.get("keyword_from") == "the job", row.get("why") or "not reached"))
    return kept


def missed_searches(used, searched, sources, years):
    """The searches the last run went through without an answer: (source, keyword, of the job?, why). A keyword the run
    did not come to (stopped, or its count reached) is not one of them."""
    closed, failed, cut = used.get("closed") or {}, used.get("failed") or {}, used.get("cut") or set()
    refused = {(name, keyword) for name, _, keyword, _ in used.get("refused") or []}
    missed = []
    for keyword, depth, of_job in used.get("went") or []:
        for name, _ in asked_of(sources, of_job):
            one = (name, keyword)
            if one in cut or already_searched(searched, search_key(name, keyword, years), depth):
                continue  # (cut: answered, but the count asked for was reached)
            why = (f"key refused ({closed[name]})" if name in closed else f"failed ({failed[one]})" if one in failed
                   else "refused: too many requests, or no answer" if one in refused
                   else "not reached: a slow or busy site")
            missed.append((name, keyword, of_job, why))
    return missed


def report_missed(missed, path):
    """Lists the searches missed in `path` (no file when there is none), and says how many by source and why
    (the window reads the line: panel._MISSED_LINE)."""
    if not missed:
        path.unlink(missing_ok=True)  # the list of an earlier run
        return
    counts = {}
    for name, _, _, why in missed:
        counts.setdefault(name, {}).setdefault(why.replace(";", ","), []).append(1)
    by_source = sorted(((sum(map(len, whys.values())), name, max(whys, key=lambda why: len(whys[why])))
                        for name, whys in counts.items()), reverse=True)
    said = "; ".join(f"{name}: {number:,} ({why})" for number, name, why in by_source)
    try:
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("w", encoding="utf-8-sig", newline="") as file:
            table = csv.writer(file)
            table.writerow(["source", "keyword", "keyword_from", "why"])
            table.writerows((name, keyword, "the job" if of_job else "topic and property words", why)
                            for name, keyword, of_job, why in missed)
        safefile.replace(temporary, path)
        listed = f"Listed one by one in {path}"
    except OSError as error:  # open in Excel, a full disk: the DOIs are saved, only this list is not
        listed = f"Their list could not be written ({error.__class__.__name__})"
    print(f"\nMissed searches: {len(missed):,}, asked again by the next run — {said}. {listed}")


def search_key(source, keyword, years):
    return f"{source}|{simple(keyword)}|{list(years) if years else 'all years'}"


def already_searched(searched, key, depth):
    """The day `key` was searched in full, at least `depth` results deep, within SEARCH_KEPT_DAYS;
    None when it has to be searched."""
    entry = searched.get(key) if searched is not None else None
    if not entry or entry.get("depth", 0) < depth:
        return None
    try:
        at = datetime.fromisoformat(entry["at"])
    except (KeyError, TypeError, ValueError):
        return None
    if (datetime.now(timezone.utc) - at).total_seconds() > SEARCH_KEPT_DAYS * 86400:
        return None
    return at.date().isoformat()


# ---------------- keywords ----------------

def spread(items):
    """The items in an order that jumps across the list. Word lists are written grouped (synonyms
    side by side: "solid electrolyte", "solid-state electrolyte", ...), and neighbours find the same
    papers; a stride with no common factor with the length visits every item once, far apart."""
    n = len(items)
    step = max(1, round(n * 0.382))
    while math.gcd(step, n) != 1:
        step += 1
    return [items[(k * step) % n] for k in range(n)]


def list_of(job, out):
    """Where the DOIs go: --out when given, else the job's own list (search.doi_list, read from the home
    folder), else the shared list. A job's DOIs never land in another job's list."""
    if out is not None:
        return out
    if job.get("doi_list"):
        listed = Path(job["doi_list"])
        return listed if listed.is_absolute() else PROJECT_HOME / listed
    return OUTPUT


def main_topic(queries, topics):
    """The job's main topic, to keep its extra keywords on it: its first topic word, when at least half of
    its queries are about it ("solid electrolyte" in the electrolyte job). None when the job spans several
    subjects (a job on garnets and NASICONs: "garnet" added to every NASICON keyword would lose them)."""
    if not topics or not queries:
        return None
    first = simple(topics[0])
    share = sum(1 for query in queries if first in simple(query)) / len(queries)
    return topics[0] if share >= 0.5 else None


def extra_keywords(base, topics, properties, anchor=None):
    """Keywords beyond the base ones, for when those no longer find new DOIs: each topic with each
    property ("argyrodite ionic conductivity"), in an order where both change from one keyword to the
    next and jump across the word lists — so any number of them covers many kinds of material and
    many properties — without the base keywords, repeats, or pairs where one word holds the other.

    `anchor` (the job's main topic, e.g. "solid electrolyte") is added to a keyword whose topic does
    not share a word with it: "graph neural network shear modulus" alone finds papers of any field,
    "graph neural network shear modulus solid electrolyte" those of the topic."""
    seen = {simple(k) for k in base}
    anchor_words = set(simple(anchor).split()) if anchor else set()
    topics = spread(list(dict.fromkeys(t for t in topics if simple(t))))
    properties = spread(list(dict.fromkeys(p for p in properties if simple(p))))
    pairs = sorted(((i, j) for i in range(len(topics)) for j in range(len(properties))),
                   key=lambda pair: (pair[0] + pair[1], pair[0]))
    keywords = []
    for i, j in pairs:
        topic, prop = simple(topics[i]), simple(properties[j])
        if prop in topic or topic in prop:
            continue
        keyword = f"{topics[i]} {properties[j]}"
        if anchor_words and not anchor_words & set(topic.split()):
            keyword += f" {anchor}"
        if simple(keyword) not in seen:
            seen.add(simple(keyword))
            keywords.append(keyword)
    return keywords


def collect(rows, keywords, sources, limit, years, count=None, extra=(), after_keyword=None, used=None,
            searched=None, refresh=False, changed=None, already=0, missed=()):
    """Ask every source every keyword and add what they find to `rows`; return how many new DOIs
    were added.

    With `count`, it stops once that many new DOIs are in, and shares them out over the keywords:
    each keyword may add its share of what is still missing (a keyword that adds less leaves more
    for the next), so the new DOIs come from all the keywords. If the base keywords run dry first, it
    goes on with the `extra` ones. Without `count`, it uses every base keyword, then every extra one,
    until none is left or the search is stopped. `after_keyword(phase, number, total)` is called
    after each keyword (the caller saves there); `used` counts the base and extra keywords used.
    `searched` (optional) remembers which source answered which keyword in full: one already answered
    is skipped (unless `refresh`), and each one answered in full now is added to it. So a search stopped and started
    again goes on from where it was: a keyword every source answered is passed over, and the searches done are counted
    from those of the earlier runs. The extra keywords the most sources have still to answer come first, so that those
    left to the slow sources alone hold nothing up. `missed`: the searches earlier runs missed, (source, keyword) as
    load_missed gives them: the keywords most sources missed come first, those of the job before the extra ones.

    The sources of a keyword are asked at the same time (each is another server, with its own pace), and their
    answers are added in the order of `sources`. A keyword does not wait for its slowest source: once one source has
    answered, the others have PATIENCE seconds more; one that needs longer goes on with its own line of keywords
    (_Lane) while the search moves on, and its answers are added when they come. Once the last keyword is asked, the
    slower sources end their searches of the base keywords; those of the extra ones they had not reached are left for
    the next run (`used["left"]`: source -> how many), so that one slow source does not hold the run for days. The
    threads work for the step that runs the search: Pause holds them, Stop ends them.
    A source that refused or did not answer (its retries spent) sits out REFUSED_REST seconds, then goes on with its
    line; after REFUSALS_IN_A_ROW, or when it says its limit is used up, its searches are left to the watcher.
    A source that refuses the key (HTTP 401 or 403) at its first search, or REFUSALS_IN_A_ROW times in a row after it
    answered, is not asked again in this run (`used["closed"]`: source -> what it said).
    `changed()` (optional) says that the settings of the run changed: the searches under way end, those still waiting are
    let go, and `collect` returns, to be called again with the new settings (`already`: the new DOIs of this run so far,
    counted in `count` and in what is returned). What was answered is in `searched`, so it is not asked twice."""
    used = used if used is not None else {}
    control = _SearchControl(runcontrol.current())
    pool = ThreadPoolExecutor(max_workers=max(1, len(sources)), thread_name_prefix="get_dois")
    try:
        return _Collection(pool, control, rows, sources, years, count, after_keyword, used, searched,
                           refresh, changed, already, missed).run(keywords, limit, extra)
    finally:
        control.set()  # threads still asking (the search was stopped, or has its count) stop waiting and asking
        pool.shutdown(wait=False, cancel_futures=True)


class _SearchControl(runcontrol.RunControl):
    """The control of a search's threads: paused and stopped with the step that runs it, if any, and ended with the
    search itself (Ctrl-C in a terminal, or the count reached) without stopping that step."""

    def __init__(self, step=None):
        super().__init__()
        self._step = step if isinstance(step, runcontrol.RunControl) else None

    def is_set(self):
        return super().is_set() or (self._step is not None and self._step.is_set())

    def hold(self):
        return super().hold() if self._step is None else self._step.hold()

    def look(self, force=False):
        if self._step is not None:
            self._step.look(force)


class _Ask:
    """One keyword to ask of one source."""

    def __init__(self, name, search, key, keyword, depth):
        self.name, self.search, self.key, self.keyword, self.depth = name, search, key, keyword, depth
        self.behind = False  # its source was still on earlier keywords (or resting) when this one came
        self.answer = None   # the answer to come (a Future), once asked
        self.error = None
        self.done = False


class _Lane:
    """The line of one source: its searches, asked one at a time in the order of the keywords."""

    def __init__(self):
        self.waiting, self.running = deque(), None
        self.rest_until = self.away_until = 0.0  # time.monotonic()
        self.refusals = 0  # in a row
        self.answered, self.denials, self.closed = False, 0, False  # its key refused (in a row): asked no more

    @property
    def behind(self):
        return self.running is not None or bool(self.waiting) or time.monotonic() < self.rest_until


class _Collection:
    """One run of `collect`: the lines of the sources, and the list their answers go to. Everything here but the
    searches themselves runs in the thread that called `collect`."""

    def __init__(self, pool, control, rows, sources, years, count, after_keyword, used, searched, refresh,
                 changed=None, already=0, missed=()):
        self.pool, self.control, self.rows, self.sources, self.years = pool, control, rows, sources, years
        self.count, self.after_keyword, self.used, self.searched = count, after_keyword, used, searched
        self.refresh = refresh
        self.changed = changed
        self.missed = missed  # the searches earlier runs missed
        self.missed_by = {}   # keyword -> how many of its sources missed it, for the order
        self.lanes = {}  # source -> _Lane
        self.added = already
        self.base = set()  # the base keywords: the slower sources are waited for on these only
        self.done = self.total = 0  # searches (keyword × source): answered, by the earlier runs too, and in all
        self.at = self.to_go = 0  # the keywords of this run: the one it is at, and how many have something to ask

    @property
    def enough(self):
        return self.count is not None and self.added >= self.count

    @property
    def outdated(self):
        """Whether the settings changed since this search began: it ends, and another goes on with the new ones."""
        return self.changed is not None and self.changed()

    def left_of(self, words, depth):
        """The keywords some source has still to answer: (how many sources, its place in the list, the keyword). Counts
        the searches of `words`, and those done."""
        left = []
        for place, keyword in enumerate(words, 1):
            asked = asked_of(self.sources, keyword in self.base)
            missing = [name for name, _ in asked if self.refresh
                       or not already_searched(self.searched, search_key(name, keyword, self.years), depth)]
            self.total += len(asked)
            self.done += len(asked) - len(missing)
            if missing:
                left.append((len(missing), place, keyword))
                if self.missed:
                    words_of_it = simple(keyword)
                    self.missed_by[keyword] = sum((name, words_of_it) in self.missed for name in missing)
        self.to_go += len(left)
        return left

    def nothing_left(self, keyword, depth):
        """Whether the sources that refused their key are the only ones this keyword was left to."""
        closed = {name for name, lane in self.lanes.items() if lane.closed}
        return bool(closed) and not any(
            name not in closed and (self.refresh or not already_searched(
                self.searched, search_key(name, keyword, self.years), depth))
            for name, _ in asked_of(self.sources, keyword in self.base))

    def how_far(self):
        """The end of a line that says how far the search is (the window reads it: panel._KEYWORD_LINE)."""
        so_far = f"{self.added} of {self.count}" if self.count is not None else str(self.added)
        return (f"   (searches done: {self.done} of {self.total}; keyword {self.at} of {self.to_go}; "
                f"new DOIs so far: {so_far})")

    def run(self, keywords, limit, extra):
        phases = [("base", list(keywords), limit), ("extra", list(extra), min(limit, EXTRA_PER_SOURCE))]
        self.base = set(keywords)
        # (with a count, the extra keywords are counted only once they are needed)
        plans = {phase: self.left_of(words, depth) for phase, words, depth in phases if phase == "base" or self.count is None}
        if self.done:
            print(f"\n{self.done} of the {self.total} searches (keyword × source) were already fetched by the earlier runs: "
                  f"the search goes on from there, {self.to_go} keywords have something left to ask.")
        for phase, words, depth in phases:
            if not words or self.enough:
                continue
            if self.outdated:
                break
            if phase == "extra":
                if self.count is not None:  # are the extra keywords needed? The slower sources may have the rest
                    self.catch_up()
                    if self.enough or self.outdated:
                        break
                print(f"\nThe {len(keywords)} keywords gave {self.added} new DOIs"
                      + (f" of the {self.count} asked for" if self.count is not None else " so far")
                      + f"; going on with {len(words)} more keywords, made of topic and property words.")
            left = plans[phase] if phase in plans else self.left_of(words, depth)
            if phase == "extra":  # (all alike in a first run: the order stays)
                left.sort(key=lambda one: -one[0])
            # What earlier runs missed first: the keywords most sources missed, then the fewer, then those never asked.
            left.sort(key=lambda one: -self.missed_by.get(one[2], 0))
            passed = len(words) - len(left)
            self.used[phase] = self.used.get(phase, 0) + passed
            self.used["skipped"] = self.used.get("skipped", 0) + passed * len(asked_of(self.sources, phase == "base"))
            for number, (_, place, keyword) in enumerate(left, 1):
                if self.enough or self.outdated:
                    break
                room = None
                if self.count is not None:
                    share = math.ceil((self.count - self.added) / (len(left) - number + 1))
                    room = min(self.count - self.added, max(share, EXTRA_MIN_SHARE if phase == "extra" else 1))
                self.at += 1
                self.used.setdefault("went", []).append((keyword, depth, phase == "base"))
                if self.nothing_left(keyword, depth):
                    self.used[phase] = self.used.get(phase, 0) + 1
                    continue
                print(f"\n=== [{'' if phase == 'base' else 'extra '}{place}/{len(words)}] {keyword}{self.how_far()}")
                self.keyword(keyword, depth, room)
                self.used[phase] = self.used.get(phase, 0) + 1
                if self.after_keyword is not None:
                    self.after_keyword(phase, number, len(left))
        if not self.enough and self.outdated:
            self.let_go()
        elif not self.enough:
            self.leave_extra()
            left = self.used.get("left")
            if left:
                print(f"\nEvery keyword was asked — {sum(left.values()):,} searches of the extra keywords, not reached by "
                      f"the slower sources, are left for the next run: {_numbered(left)}")
            self.catch_up()
            if self.outdated:
                self.let_go()
            else:
                self.leave_extra()  # an extra keyword refused meanwhile
        return self.added

    def let_go(self):
        """The settings changed: the searches under way end (PATIENCE seconds at most) and their DOIs are added; those
        waiting are let go. The search that goes on plans them again if the new settings still want them."""
        self.used["asked"] = self.used.get("asked", 0) - sum(len(lane.waiting) for lane in self.lanes.values())
        for lane in self.lanes.values():
            lane.waiting.clear()
        began = time.monotonic()
        while any(lane.running for lane in self.lanes.values()) and time.monotonic() - began < PATIENCE:
            for ask in self.step():
                self.take(ask, None if self.count is None else max(0, self.count - self.added), late=True)
            self.pause_a_moment()
        self.used["asked"] -= sum(lane.running is not None for lane in self.lanes.values())

    def keyword(self, keyword, depth, room):
        """Asks every source the keyword, and adds what comes within PATIENCE. A base keyword left to slow sources only
        is not waited for (each ends its line of them in the end, `catch_up`); an extra one waits for one answer at
        least: the search ends with the last extra keyword, whatever the slower sources have not reached."""
        waits = self.count is not None or keyword not in self.base
        asks = []  # in the order of `sources`
        for name, search in asked_of(self.sources, keyword in self.base):
            key = search_key(name, keyword, self.years)
            when = None if self.refresh else already_searched(self.searched, key, depth)
            if when:
                print(f"  {name}: already fetched on {when} — skipped")
                self.used["skipped"] = self.used.get("skipped", 0) + 1
                continue
            ask, lane = _Ask(name, search, key, keyword, depth), self.lanes.setdefault(name, _Lane())
            if lane.closed:
                continue
            self.used["asked"] = self.used.get("asked", 0) + 1
            self.used.setdefault("keywords", set()).add(keyword)
            if time.monotonic() < lane.away_until:
                self.leave_to_watcher(ask)
                continue
            ask.behind = lane.behind
            lane.waiting.append(ask)
            asks.append(ask)
        answered, began = [], time.monotonic()
        said_at = began
        while True:
            for ask in self.step():
                if ask in asks:
                    answered.append(ask)
                else:
                    self.take(ask, None if self.count is None else self.count - self.added, late=True)
                    if self.after_keyword is not None:  # a keyword may wait long for a slow source: saved meanwhile
                        self.after_keyword("late", 0, 0)
            missing = [ask for ask in asks if not ask.done]
            if self.outdated or not missing or ((len(missing) < len(asks) or not waits) and (
                    all(ask.behind for ask in missing) or time.monotonic() - began >= PATIENCE)):
                break
            if time.monotonic() - said_at >= WAITING_SAID:
                said_at = time.monotonic()
                print(f"  still asking {', '.join(ask.name for ask in missing)}{self.how_far()}")
            self.pause_a_moment()
        for ask in sorted(answered, key=asks.index):
            new = self.take(ask, room)
            if room is not None:
                # this keyword's share is in: the sources still to add only mark the DOIs already in the list
                room = max(0, room - new)
        for ask in missing:
            if not ask.behind and not self.outdated:
                print(f"  {ask.name}: slower than the others — the search goes on, its DOIs are added as they come")

    def step(self):
        """Sends each free source the next search of its line; returns the searches that ended."""
        ended = []
        for lane in self.lanes.values():
            ask = lane.running
            if ask is not None and ask.answer.done():
                lane.running, ask.done, ask.error = None, True, ask.answer.exception()
                if ask.error is not None and not isinstance(ask.error, Exception):
                    raise ask.error  # Stop
                ended.append(ask)
                lane.answered = lane.answered or ask.error is None
                lane.denials = lane.denials + 1 if denied(ask.error) else 0
                if lane.denials >= (REFUSALS_IN_A_ROW if lane.answered else 1):
                    self.close(ask.name, lane, ask.error)
                if ask.error is None or not refused_now(ask.error):
                    lane.refusals = 0
                else:
                    lane.refusals += 1
                    lane.rest_until = time.monotonic() + REFUSED_REST
                    rest = getattr(ask.error, "rest", 0.0)  # its limit is used up for so long, it says
                    if rest > MAX_WAIT:
                        self.used.setdefault("used_up", {})[ask.name] = time.monotonic() + rest
                    if lane.refusals >= REFUSALS_IN_A_ROW or rest > MAX_WAIT:
                        lane.refusals, lane.away_until = 0, time.monotonic() + max(SOURCE_AWAY, rest)
                        self.leave_line(lane)
            if lane.running is None and lane.waiting and time.monotonic() >= lane.rest_until:
                ask = lane.waiting.popleft()
                ask.answer = self.pool.submit(runcontrol.task(self.control, ask.search, ask.keyword, ask.depth, self.years))
                lane.running = ask
        return ended

    def pause_a_moment(self):
        """Waits for the next answer (0.2 s at most, so that Pause and Stop are heard)."""
        runcontrol.check()
        running = [lane.running.answer for lane in self.lanes.values() if lane.running is not None]
        if running:
            wait(running, timeout=0.2, return_when=FIRST_COMPLETED)
        else:
            time.sleep(0.2)

    def leave_to_watcher(self, ask):
        ask.done = True
        self.used.setdefault("refused", []).append((ask.name, ask.search, ask.keyword, ask.depth))

    def leave_line(self, lane):
        """Leaves the searches waiting for a source to the watcher."""
        while lane.waiting:
            self.leave_to_watcher(lane.waiting.popleft())

    def close(self, name, lane, error):
        """The source refused its key: what waits for it is not asked, nor left to the watcher (the next run asks it)."""
        lane.closed = True
        refused = self.used.get("refused") or []
        kept = [search for search in refused if search[0] != name]
        self.used["asked"] -= len(lane.waiting) + len(refused) - len(kept)
        self.used["refused"] = kept
        while lane.waiting:
            lane.waiting.popleft().done = True
        self.used.setdefault("closed", {})[name] = _refusal_said(error)

    def leave_extra(self):
        """Leaves for the next run the searches of extra keywords a source has not reached, or refused: there may be
        thousands, days of work for a slow source. They are not remembered as done, so the next run asks them."""
        left = []
        for lane in self.lanes.values():
            left += [ask.name for ask in lane.waiting if ask.keyword not in self.base]
            lane.waiting = deque(ask for ask in lane.waiting if ask.keyword in self.base)
        refused = self.used.get("refused") or []
        left += [name for name, _, keyword, _ in refused if keyword not in self.base]
        if left:
            self.used["refused"] = [search for search in refused if search[2] in self.base]
            self.used["asked"] -= len(left)
            counts = self.used.setdefault("left", {})
            for name in left:
                counts[name] = counts.get(name, 0) + 1

    def take(self, ask, room, late=False):
        """Adds the answer of a search to the list; returns how many new DOIs it gave."""
        name = f"{ask.name} · {ask.keyword}" if late else ask.name
        if ask.error is not None:  # one failing source must not stop the others
            if self.lanes[ask.name].closed:
                key = getattr(ask.search, "key_name", "")
                print(f"  {name}: refused ({_refusal_said(ask.error)}) — not asked again in this run"
                      + (f". Is {key} right, and its subscription approved by the service?" if key else ""))
            elif refused_now(ask.error):
                self.leave_to_watcher(ask)
                lane = self.lanes[ask.name]
                rest = max(lane.rest_until, lane.away_until) - time.monotonic()
                print(f"  {name}: refused ({ask.error.__class__.__name__}: {ask.error}) — the watcher asks again later"
                      + (f"; sitting out for {_until(rest)}" if rest > 0 else ""))
            else:
                self.used.setdefault("failed", {})[ask.name, ask.keyword] = _failure_said(ask.error)
                print(f"  {name}: failed ({ask.error.__class__.__name__}: {ask.error})")
            return 0
        found = ask.answer.result()
        self.used["answered"] = self.used.get("answered", 0) + 1
        self.used["given"] = self.used.get("given", 0) + len(found)
        given = {rec["doi"] for rec in found if rec["doi"]}
        fresh = {doi for doi in given if doi not in self.rows}
        new = add_all(self.rows, found, ask.name, ask.keyword, room)
        self.added += new
        known = len(given) - len(fresh)
        print(f"  {name}: {len(found)} DOIs ({new} new"
              + (f", {known} already in the list — skipped" if known else "") + ")")
        if new == len(fresh):  # every DOI it gave is in
            self.done += 1
        else:
            self.used.setdefault("cut", set()).add((ask.name, ask.keyword))
        if self.searched is not None and new == len(fresh):
            self.used["in_full"] = self.used.get("in_full", 0) + 1
            self.searched[ask.key] = {"depth": ask.depth, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        return new

    def catch_up(self):
        """Waits for the slower sources to end their lines (or until the count is reached). When the only searches
        left are of sources that sit out, they are left to the watcher. Says how far they are as it starts, then
        every WAITING_SAID seconds (the window shows it: panel._WAITING_LINE)."""
        total, said_at = None, 0.0
        while not self.enough and not self.outdated:
            waiting = {name: len(lane.waiting) + (lane.running is not None) for name, lane in self.lanes.items()}
            left = sum(waiting.values())
            total = left if total is None else total
            if left and (not said_at or time.monotonic() - said_at >= WAITING_SAID):
                said_at = time.monotonic()
                so_far = f"{self.added} of {self.count}" if self.count is not None else str(self.added)
                print(f"\nWaiting for the slower sources to end their searches: {total - left} of {total} done, left: "
                      f"{_numbered(waiting)}   (new DOIs so far: {so_far})")
            for ask in self.step():
                self.take(ask, None if self.count is None else self.count - self.added, late=True)
                if self.after_keyword is not None:
                    self.after_keyword("late", 0, 0)
            if not any(lane.running for lane in self.lanes.values()):
                for lane in self.lanes.values():
                    self.leave_line(lane)
                return
            self.pause_a_moment()


def start_over(used):
    """The counts of a run whose settings changed, for the search that goes on: it plans again what was refused, failed or
    left, and passes over what this run answered already (not "already done" by an earlier run)."""
    used["asked"] = used.get("asked", 0) - len(used.get("refused") or [])
    for name in ("refused", "used_up", "went", "left", "failed", "closed", "base", "extra"):
        used.pop(name, None)
    used["skipped"] = -used.get("in_full", 0)


def _numbered(counts):
    """“Crossref (226), Zenodo (128)”: the sources with something left, the most first."""
    return ", ".join(f"{name} ({number})" for name, number in sorted(counts.items(), key=lambda item: -item[1]) if number)


def denied(exc):
    """Whether a source refused who asks (HTTP 401 or 403): a wrong key, or one without the right to this service. Not
    when it says that the limit of the key is used up."""
    if getattr(exc, "over_limit", False):
        return False
    response = getattr(exc, "response", None)
    return (response.status_code if response is not None else getattr(exc, "status", None)) in (401, 403)


def _refusal_said(exc):
    """“HTTP 403: You cannot consume this service”: the status and the service's own words, without the address asked
    (it may hold the key)."""
    response = getattr(exc, "response", None)
    code = response.status_code if response is not None else getattr(exc, "status", "")
    words = re.search(r'"message"\s*:\s*"([^"]{1,200})"', response.text if response is not None else str(exc))
    return f"HTTP {code}" + (f": {words[1]}" if words else "")


def _failure_said(exc):
    response = getattr(exc, "response", None)
    has_code = response is not None or isinstance(getattr(exc, "status", None), int)
    return _refusal_said(exc) if has_code else exc.__class__.__name__


def refused_now(exc):
    """Whether a source's failure is a "not now" worth asking again later: too many requests, a limit used up, a busy
    server, a connection that broke or timed out."""
    if getattr(exc, "over_limit", False):
        return True
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        return code in (408, 425, 429) or code >= 500
    code = getattr(exc, "status", None)  # the program's own clients (averageScrap/http.py HttpError)
    if isinstance(code, int):
        return code in (408, 425, 429) or code >= 500
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


def recheck(rows, used, searched, years, count=None, added=0, after_round=None, changed=None):
    """The watcher's rounds: the keyword searches a source refused are asked again after a pause of
    2, 5, 10 then 15 minutes (Ctrl-C or Stop ends the wait; what is still refused is asked by the next
    run, since it is not remembered as done). A source that says its limit is used up for longer than the rounds is not
    waited for: the next run asks it first. `changed()` true (the settings changed) ends them too. Returns how many
    new DOIs they added."""
    from mme.web.averageScrap.watcher import ROUNDS_MINUTES
    new_total = 0
    for number, minutes in enumerate(ROUNDS_MINUTES, 1):
        rounds_end = time.monotonic() + 60 * sum(ROUNDS_MINUTES[number - 1:])
        used_up = {name for name, until in (used.get("used_up") or {}).items() if until > rounds_end}
        waiting = [one for one in used.get("refused") or [] if one[0] not in used_up]
        if not waiting or (count is not None and added + new_total >= count):
            break
        print(f"\nWatcher: {len(waiting)} keyword search(es) refused by a source that limits or did not answer "
              f"requests — asked again in {minutes} min (round {number} of {len(ROUNDS_MINUTES)}). "
              "Ctrl-C / Stop leaves them for the next run.")
        if changed is None:
            runcontrol.sleep(minutes * 60)
        else:  # in short waits, so that settings saved meanwhile are followed now
            ends = time.monotonic() + minutes * 60
            while not changed() and time.monotonic() < ends:
                runcontrol.sleep(min(LOOK_EVERY, max(0.0, ends - time.monotonic())))
            if changed():
                break
        used["refused"] = [one for one in used["refused"] if one[0] in used_up]
        refusals = {}  # source -> how many in a row: a source still down is not asked its whole line again
        for name, search, keyword, asked in waiting:
            if refusals.get(name, 0) >= REFUSALS_IN_A_ROW or (changed is not None and changed()):
                used["refused"].append((name, search, keyword, asked))
                continue
            used["asked"] = used.get("asked", 0) + 1
            try:
                found = search(keyword, asked, years)
            except Exception as exc:
                if refused_now(exc):
                    if getattr(exc, "rest", 0.0) > MAX_WAIT:
                        used.setdefault("used_up", {})[name] = time.monotonic() + exc.rest
                    used["refused"].append((name, search, keyword, asked))
                    refusals[name] = refusals.get(name, 0) + 1
                elif denied(exc):  # its key refused: the rest of its line is not asked either
                    refusals[name] = REFUSALS_IN_A_ROW
                if not refused_now(exc):
                    used.setdefault("failed", {})[name, keyword] = _failure_said(exc)
                print(f"  {name} · {keyword}: refused again ({exc.__class__.__name__})")
                continue
            refusals[name] = 0
            used["answered"] = used.get("answered", 0) + 1
            used["later"] = used.get("later", 0) + 1
            used["given"] = used.get("given", 0) + len(found)
            room = None if count is None else max(0, count - added - new_total)
            fresh = {rec["doi"] for rec in found if rec["doi"] and rec["doi"] not in rows}
            new = add_all(rows, found, name, keyword, room)
            new_total += new
            print(f"  {name} · {keyword}: {len(found)} DOIs ({new} new) — answered on a later try")
            if searched is not None and new == len(fresh):
                used["in_full"] = used.get("in_full", 0) + 1
                searched[search_key(name, keyword, years)] = {
                    "depth": asked, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if after_round is not None:
            after_round()
    return new_total


def watch_report(used, before, total):
    """The watcher's report of a run of Fetch DOIs: keywords and searches checked, DOIs."""
    still, left = len(used.get("refused") or []), sum((used.get("left") or {}).values())
    return (f"\nWatcher report — keywords checked: {len(used.get('keywords') or ()):,}; searches (keyword × source): "
            f"{used.get('asked', 0):,} asked, {used.get('answered', 0):,} answered, "
            f"{used.get('later', 0):,} of them on a later try, {still:,} still refused (asked again next run), "
            f"{max(0, used.get('skipped', 0)):,} already done"
            + (f", {left:,} of the extra keywords left for the next run" if left else "")
            + f"; DOIs: {used.get('given', 0):,} given by the sources, "
            f"{total - before:,} new, {total:,} in the list."
            + "".join(f" {name} refused its key ({said}) and was left out." for name, said in (used.get("closed") or {}).items()))


def positive_count(text):
    """--count: a whole number from 1 up."""
    try:
        number = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if number < 1:
        raise argparse.ArgumentTypeError(f"{number}: the number of DOIs must be 1 or more")
    return number


# ---------------- the settings of a run ----------------

LOOK_EVERY = 1.0  # seconds between two looks at the job file, for settings saved during the run


class RunSettings:
    """What a run asks (keywords, extra keywords, sources, years, results per source), read from its job file. Saved
    again during the run — in the window, or by hand — the file is read again: `changed()` is then true until `follow()`,
    and the search goes on with the new settings. A source, a keyword or years added are asked; those taken away are not
    any more; one put back is asked what it had not answered."""

    def __init__(self, args):
        self.args, self._news, self._looked, self._client = args, "", time.monotonic(), None
        # Made before the file is read: saved in between, it is read again at the first look.
        self._watch = FileWatch(str(args.job), lambda path: load_job(Path(path)), self._saved, "settings of the job")
        self.job = load_job(args.job)
        self.skipped = []
        self._keys = KeysWatch()  # an API key saved during the run holds for it too

    def take(self):
        """The settings of the run, from the job read last."""
        args, job = self.args, self.job
        set_contact(os.environ.get("MME_EMAIL") or job.get("email", ""))
        self.keywords = args.keywords or job.get("queries") or []
        self.years = job.get("years")
        self.limit = args.max or job.get("max") or PER_SOURCE
        self.sources, self.skipped = self._sources()
        self.expand()

    def _sources(self):
        wanted = self.job.get("sources")
        if self._client is None and any(name not in NATIVE for name in wanted or []):
            from mme.web.averageScrap.http import PoliteClient
            self._client = PoliteClient(EMAIL)  # one for the run: it keeps each site's pace when the settings change
        return job_sources(wanted, client=self._client, contact=EMAIL)

    def expand(self):
        """The extra keywords, made of topic and property words."""
        job, properties = self.job, self.job.get("property_words") or FALLBACK_PROPERTIES
        if self.args.no_expand:
            self.extra = []
        elif self.args.keywords:  # keywords of your own: each of them with a property word
            self.extra = extra_keywords(self.keywords, self.keywords, properties)
        else:  # the job's queries: its topic words with its property words, kept on the job's main topic
            topics = job.get("topic_words") or FALLBACK_TOPICS
            self.extra = extra_keywords(self.keywords, topics, properties, anchor=main_topic(self.keywords, topics))

    def depths(self):
        """keyword -> how many results are asked of each source: the extra ones, then the job's own (they win)."""
        return {**dict.fromkeys(self.extra, min(self.limit, EXTRA_PER_SOURCE)), **dict.fromkeys(self.keywords, self.limit)}

    def _asks(self):
        return {"keywords": list(self.keywords), "extra keywords": list(self.extra),
                "sources": [name for name, _ in self.sources], "years": self.years, "results per source": self.limit}

    def _saved(self, job):
        if not (self.args.keywords or job.get("queries")):
            raise ValueError("no keyword is left in it")
        before, self.job = self._asks(), job
        self.take()
        after = self._asks()
        news = [name if not isinstance(after[name], list) else
                f"{name} ({len(set(after[name]) - set(before[name]))} added, {len(set(before[name]) - set(after[name]))} "
                "taken away)" for name in after if after[name] != before[name]]
        if news:
            self._news = ", ".join(news)

    def changed(self):
        if time.monotonic() - self._looked >= LOOK_EVERY:
            self._looked = time.monotonic()
            try:
                self._watch()
            except ValueError as error:
                print(f"\nThe settings were saved, but {error}: the search goes on with those it has.")
            self._look_at_keys()
        return bool(self._news)

    def _look_at_keys(self):
        """A key set or replaced: the sources it opens are asked, those that had refused the old one too."""
        from mme.web.averageScrap import sources as program
        wanted = self.job.get("sources") or [key for _, key, _ in SOURCES]
        used = {getattr(program.CLASSES.get(name), "key_name", "") for name in wanted} | {"MME_EMAIL"}
        used |= {"OPENALEX_API_KEY"} if "openalex" in wanted else set()
        used |= {"ELSEVIER_INSTTOKEN"} if "scopus" in wanted else set()
        changed = sorted(self._keys() & used)
        if changed:
            self.take()
            self._news = ", ".join(filter(None, [self._news, f"API keys ({', '.join(changed)})"]))

    def follow(self):
        """Says what changed; the search goes on with it."""
        print(f"\nSettings changed during the search, followed from now on: {self._news}. The searches already answered "
              "are kept.")
        self._news = ""


# ---------------- main ----------------

def main(argv=None):
    """The command (mme-dois). `argv`: its arguments (default: the command line) — the Web scraping
    window calls it with its own."""
    parser = argparse.ArgumentParser(prog=command_name("mme-dois", "mme.web.Fetch_DOIs.get_dois"),
                                     description="Collect DOIs for keywords into a CSV file (and the bare "
                                                 "DOIs into a text file next to it). Each run adds to the list.")
    parser.add_argument("--version", action="version", version=version_text("mme-dois"))
    parser.add_argument("keywords", nargs="*",
                        help='e.g. "solid electrolyte" "LLZO garnet" (default: the queries of the job file)')
    parser.add_argument("--count", "-n", type=positive_count, metavar="N",
                        help="how many NEW DOIs to add to the list (1 or more), then stop. Without it there is "
                             "no limit: the search goes on until you stop it (Ctrl-C); what was found is kept")
    parser.add_argument("--job", type=Path, default=JOB_FILE,
                        help="job file whose queries, years, sources and max_per_query are used "
                             "(default: configs/electrolyte/sse.yaml)")
    parser.add_argument("--max", type=int,
                        help=f"results asked from each source per keyword "
                             f"(default: the job's max_per_query, else {PER_SOURCE})")
    parser.add_argument("--out", type=Path, default=None,
                        help=f"CSV file (default: the job's doi_list, else WebScraping/Fetch_DOIs/{OUTPUT.name})")
    parser.add_argument("--refresh", action="store_true",
                        help=f"ask the sources again the keywords they already answered (by default a keyword a "
                             f"source answered in the last {SEARCH_KEPT_DAYS} days is skipped)")
    parser.add_argument("--no-expand", action="store_true",
                        help="use only the keywords given: do not go on with keywords made of topic and "
                             "property words when they run dry")
    args = parser.parse_args(argv)
    args.job = found_here(args.job)  # before the move into the home folder
    enter_project_home("dois")

    # A job the package ships, not made yet (a fresh folder): made from the shipped one, with the others.
    from mme.web.averageScrap.about import starter_job
    if not args.job.exists() and (args.job != JOB_FILE or not args.keywords):
        args.job = Path(starter_job(str(args.job)))
    if not args.job.exists() and args.job != JOB_FILE:
        sys.exit(f"There is no job file {args.job}")
    run = RunSettings(args)
    args.out = list_of(run.job, args.out)
    set_contact(os.environ.get("MME_EMAIL") or run.job.get("email", ""))
    if not isinstance(runcontrol.current(), runcontrol.RunControl):  # run as a command (the window checked at its start)
        from mme.web.averageScrap.keycheck import print_at_start
        print_at_start()

    if not args.keywords and not run.job.get("queries"):
        try:
            args.keywords = [k.strip() for k in input("Keywords, separated by commas: ").split(",") if k.strip()]
        except EOFError:  # no terminal to ask in (run from the window)
            args.keywords = []
        if not args.keywords:
            sys.exit("No keywords given.")
    run.take()
    if run.skipped:
        print(f"Left out for want of their key (see the API keys window): {', '.join(run.skipped)}.")

    origin, extra, years = "the command line" if args.keywords else args.job, run.extra, run.years
    more = (f" (+ {len(extra)} more made of topic and property words, "
            + ("used if these run dry)" if args.count else "used after them)") if extra else "")
    print(f"{len(run.keywords)} keywords from {origin}{more}; "
          f"{f'years {years[0]}-{years[1]}' if years else 'all years'}; "
          f"up to {run.limit} results per source; sources: {', '.join(name for name, _ in run.sources)}")
    print(f"Goal: {args.count} new DOIs, added to the list." if args.count else
          "Goal: no limit — the search goes on until you stop it (Ctrl-C, or Stop in the window); "
          "every DOI found is kept.")

    unlooked = set()  # DOIs whose missing details have not been looked up yet
    rows = load(args.out, unlooked)
    before = len(rows)
    print(f"The list holds {before} DOIs ({args.out.name} and {args.out.with_suffix('.txt').name}); a DOI already in it is "
          "skipped, only new ones are added.")
    known = set(rows)
    # Details to look up this run: of the DOIs never looked up. One looked up before and not listed by OpenAlex or
    # Crossref is not asked again every run (--refresh: every DOI that lacks a detail).
    retry = {doi for doi, row in rows.items() if missing_details(row) and (args.refresh or doi in unlooked)}

    def checkpoint(phase=None, number=0, total=0, lookup=False):
        """Takes in the DOIs added since the last call, looks up the details the sources left out
        (after the base keywords, every LOOKUP_EVERY extra keywords, and at the end), and saves — between two
        keywords only when the last save is SAVE_SHARE times its own length ago."""
        fresh = rows.keys() - known
        known.update(fresh)
        unlooked.update(fresh)
        retry.update(doi for doi in fresh if missing_details(rows[doi]))
        lookup = lookup or (phase == "base" and number == total) or (phase == "extra" and number % LOOKUP_EVERY == 0)
        if lookup and retry:
            print(f"\nLooking up the missing titles, years, authors and venues of {len(retry)} DOIs ...")
            left = fill_details(rows, only=retry) or set()  # not answered: asked again later, and by the next run
            for waiting in (retry, unlooked):
                waiting.clear()
                waiting.update(left)
        began = time.monotonic()
        if phase is None or lookup or began >= next_save[0]:
            save(rows, args.out, unlooked)
            save_searched(searched, searched_file)
            ended = time.monotonic()
            next_save[0] = ended + SAVE_SHARE * (ended - began)

    next_save = [0.0]  # time.monotonic() from which a keyword saves the list again
    searched_file = searched_path(args.out)
    searched = load_searched(searched_file)
    missed_before = load_missed(missed_path(args.out))
    if missed_before:
        by_source = {}
        for name, *_ in still_missed(missed_before, [], searched, run.sources, run.years, run.depths()):
            by_source[name] = by_source.get(name, 0) + 1
        if by_source:
            print(f"{sum(by_source.values()):,} searches missed by earlier runs are asked first: {_numbered(by_source)}")
    used, added, refresh = {}, 0, args.refresh
    began_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stopped = False
    # Run on its own (mme-dois), Ctrl-C is caught here; run as a step of a window or of mme-web, the
    # step's own Stop (or Ctrl-C) is used, and its handler is left as it was.
    own_signals = not isinstance(runcontrol.current(), runcontrol.RunControl)
    before_signals = {sig: signal.getsignal(sig) for sig in runcontrol.stop_signals()} if own_signals else {}
    _STOP.clear()
    if own_signals:
        _on_signals(_on_stop)
    try:
        while True:
            added = collect(rows, run.keywords, run.sources, run.limit, run.years, args.count, run.extra, checkpoint, used,
                            searched, refresh, run.changed, added, missed_before)
            if not run.changed():
                added += recheck(rows, used, searched, run.years, args.count, added, checkpoint, run.changed)
            if not run.changed() or (args.count is not None and added >= args.count):
                break
            run.follow()
            start_over(used)
            if refresh:  # what this run asked again already is not asked a third time
                refresh = False
                for key in [key for key, one in searched.items() if str(one.get("at") or "") < began_at]:
                    del searched[key]
        checkpoint(lookup=True)  # the details of the last DOIs, and the final save
    except (StopRequested, runcontrol.StepStopped):  # Ctrl-C, or Stop in the window
        stopped = True
        if own_signals:
            _on_signals(signal.SIG_IGN)  # a second press must not cut the save short
        print("\nStopped — saving what was found ...")
        checkpoint()
        if own_signals:
            runcontrol.say_box("done")
    finally:
        for sig, handler in before_signals.items():
            try:
                signal.signal(sig, handler)
            except (ValueError, OSError, TypeError):
                pass

    added, total = len(rows) - before, len(rows)
    extras = used.get("extra", 0)
    keywords_used = (f"{used.get('base', 0)} of the {len(run.keywords)} keywords"
                     + (f" and {extras} extra keyword{'s' if extras > 1 else ''}" if extras else ""))
    if stopped:
        print(f"\nStopped after {keywords_used}: {added} new DOIs kept; {total} in the list."
              + (" The details not looked up yet are looked up by the next run." if unlooked else ""))
    elif args.count and added < args.count:
        print(f"\nOnly {added} new DOIs could be found (you asked for {args.count}): all {keywords_used} were used"
              + (", but not by every source — run it again to go on with those left" if used.get("left") else "")
              + (" — run without --no-expand to try more keywords." if args.no_expand else "."))
    else:
        print(f"\n{added} new DOIs added" + (f" (you asked for {args.count})" if args.count else "")
              + f", from {keywords_used}; {total} in the list.")
    if used.get("skipped", 0) > 0:
        print(f"{used['skipped']} keyword searches were already fetched and skipped (--refresh asks them again).")
    print(watch_report(used, before, total))
    missed = missed_searches(used, searched, run.sources, run.years)
    missed += still_missed(missed_before, missed, searched, run.sources, run.years, run.depths())
    report_missed(missed, missed_path(args.out))
    print(f"Saved: {args.out} (full records) and {args.out.with_suffix('.txt')} (bare DOIs, one per line). "
          "In the Web scraping window they become candidates; “3 · Download” fetches their legal open-access copies.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
