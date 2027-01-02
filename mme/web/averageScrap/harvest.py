# mme/web/averageScrap/harvest.py
"""The web project end to end: discover -> screen -> (your review) -> fetch -> extract.

Every stage is resumable because every step is recorded in the ledger (WebScraping/papers/ledger.sqlite):
run it again after a crash, a Ctrl-C or a review and it carries on, never fetching a paper twice."""

import json
from collections import Counter
import logging
import os
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import FIRST_COMPLETED, CancelledError, Future, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Tuple

import requests

from mme.extraction.exporter import read_table
from mme.extraction import crashlog, livesettings, runcontrol, safefile
from mme.web.averageScrap import screening
from mme.web.averageScrap import abstracts, by_hand, download_log, fulltext_xml, learn, openalex_files, retry, sources
from mme.web.averageScrap.elsevier import Elsevier
from mme.web.averageScrap.fetch import HAND_LIST, NOT_ENTITLED_MARK, Downloader, Outcome, SiteBlocks, _host
from mme.web.averageScrap.http import HttpError, PoliteClient
from mme.web.averageScrap.ids import arxiv_id, candidate_key, normalize_doi
from mme.web.averageScrap.job import KEY_SIGNUP, LABELS, LIMITS, NEEDS, Job, KeysWatch
from mme.web.averageScrap.ledger import (BACK_IN_LINE, DOI_LIST, APPROVED, APPROVED_BY_SETTING, CLOSED, DOWNLOADED, EXTRACTED, FAILED, NEW, NO, REJECTED,
                                             SCREENED, SEARCH_KEPT_DAYS, YES,
                                             Candidate, Ledger, Listed, Paper, copy_of)
from mme.web.averageScrap.resolve import (NOT_FOUND_ADVICE, OPENALEX_WORKS, S2_BATCH_SIZE, SPRINGER_PREFIXES, Resolver,
                                              email_advice)
from mme.web.averageScrap.pdf_folder import gather, pdf_at, pdf_folder
from mme.web.averageScrap.sidecar import read_provenance
from mme.web.averageScrap.retry import MAX_ATTEMPTS
from mme.web.averageScrap.sources.arxiv import ArXiv
from mme.web.averageScrap.sources.openalex import OpenAlex
from mme.web.averageScrap.watcher import DOWNLOAD, MAX_TRIES as MAX_WATCH_TRIES, ROUNDS_MINUTES, SEARCH, Watcher, \
    is_refusal, refusal_text
from mme.web.averageScrap.wiley import Wiley

STAGES = ("discover", "fetch", "extract")
# A source that cuts this many searches in a row short with "too many requests" (after the client's own
# pauses) rests while the others are asked (retry.Rests), so that a source blocking this network for an hour
# does not cost minutes per query, query after query.
_RATE_LIMITED_IN_A_ROW = 3
_NOT_ASKED = "not asked: the source kept refusing"  # why a search waits on the watch list though it was not refused


# The steps of the search, in order: (key, what it does).
SEARCH_STEPS = (("dois", "Fetch DOIs: the keywords asked of every search source for DOIs"),
                ("keywords", "Keyword search: the keywords asked of every search source"),
                ("check", "Check the new papers — the DOI list's among them: OpenAlex record, abstract"),
                ("snowball", "Citation snowballing: the references of the papers kept, and the papers citing them"),
                ("screen", "Score each paper on the topic and propose the ones to download"))


def _say_step(step: Optional[str]) -> None:
    for number, (key, what) in enumerate(SEARCH_STEPS, 1):
        if key == step:
            logging.info(f"--- Search, step {number} of {len(SEARCH_STEPS)}: {what}")


def _count_lines(path: str) -> int:
    try:
        with open(path, encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0


class _Lines:
    """A stdout that hands each line it is given to a function."""

    def __init__(self, write_line: Callable[[str], None]):
        self._write_line, self._part = write_line, ""

    def write(self, text: str) -> int:
        self._part += text
        *lines, self._part = self._part.split("\n")
        for line in lines:
            if line.strip():
                self._write_line(line.rstrip())
        return len(text)

    def flush(self) -> None:
        pass


NOT_ENTITLED_ADVICE = (
    "{n} closed paper(s) were refused by Elsevier or Wiley: not entitled from this network. Their keys download "
    "the closed papers your university subscribes to only on its network — on campus, or through a VPN that "
    "sends everything through it — or, for Elsevier, anywhere with the institutional token (ELSEVIER_INSTTOKEN, "
    "from your library). Run “3 · Download” again from there: these papers are tried again.")


# The papers a busy service refused are tried again at the end of a download one after another, at least this many
# seconds apart (more when a service asked for more: Semantic Scholar's 429s, one request every 30 s).
LATER_SPACING = 5.0
# The papers given up on, asked of OpenAlex's own PDFs (Harvest.reopen_held): how that is noted among the searches
# done, and how many DOIs go in one request.
REOPENED = "openalexpdf: papers given up on"
REOPEN_BATCH = 50
# The longest the papers tried again at the end may take, per round: at most this many seconds of spacing. The rest stay
# on the watch list for the next download, which tries them first. (900 papers 30 s apart is 7.5 hours a round.)
LATER_ROUND_SECONDS = 30 * 60
IN_LINE = 32         # papers handed to the download threads at a time: the others wait in the list
FETCHED_NAMED = 20   # papers fetched already that the log names, before it only counts them
# The sites a download asks with a key: asked again when the key they refused is replaced.
_KEY_HOSTS = {"ELSEVIER_API_KEY": ("api.elsevier.com",), "ELSEVIER_INSTTOKEN": ("api.elsevier.com",),
              "WILEY_TDM_TOKEN": ("api.wiley.com",), "OPENALEX_API_KEY": (_host(openalex_files.FILES),)}
# Lookups that only add to what the others find: their "not now" alone does not hold a paper for the rounds at the
# end. Semantic Scholar gives an arXiv version or a repository copy, which the other services mostly know already
# (2 of 30 papers it had refused in a run had a green copy, none an arXiv version), and it refuses often (HTTP 429).
# Such a paper is filed with what the other services answered — the next download asks the lookup again.
# Springer Nature's Open Access API is the same kind of lookup, on a daily quota (Basic plan): once used up, waiting
# minutes changes nothing, so its papers are filed and asked again by the next download.
# OpenAlex's own PDFs have a daily limit too (openalex_files.py), and its record of a paper adds to the search's.
SUPPLEMENTARY_LOOKUPS = frozenset({"Semantic Scholar", "Springer Nature", "OpenAlex", openalex_files.SERVICE})


# The settings that decide whether a paper is proposed (ScreenConfig), and the note of the ledger that says which its papers
# were decided with: changed since, they are decided again (Harvest.decide).
_DECIDING = ("topic_words", "property_words", "exclude_words", "min_score", "propose_closed", "relevance_score",
             "articles_filter")
DECIDED_WITH = "decided with"
# The note of the download sources a paper could be asked of, and of the largest PDF taken: one gained since, the papers
# given up on without it are tried again (Harvest.reopen_gained).
ASKED_WITH = "downloads asked with"


_WITH_TOKEN = "elsevier (institutional token)"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _key_refused(error: Exception) -> bool:
    return isinstance(error, HttpError) and error.status in (401, 403)


def _may_have(source: str, candidate: Candidate) -> bool:
    """Whether a download source is worth asking for this paper: a publisher's service has its own papers only."""
    if source in ("elsevier", _WITH_TOKEN):
        return bool(candidate.doi) and Elsevier.applies(candidate)
    if source == "wiley":
        return bool(candidate.doi) and Wiley.applies(candidate)
    if source == "springeroa":
        return candidate.doi.startswith(SPRINGER_PREFIXES) or "springer" in candidate.publisher.lower()
    return source != "openalexpdf"  # (its own way back: reopen_held)


def refusers(rows: List[Dict[str, str]]) -> str:
    """The services that refused these waiting papers, the most frequent first: "Semantic Scholar, OSTI"."""
    counts = Counter(name.strip() for row in rows for name in (row.get("reason") or "").split(",") if name.strip())
    return ", ".join(name for name, _ in counts.most_common()) or "a busy service"


def worth_waiting(rows: List[Dict[str, str]], down: set) -> List[Dict[str, str]]:
    """The waiting downloads a round of the watcher can bring: those a busy site refused ("too many requests",
    a server error), which a few minutes may clear. A paper refused only by services that did not answer at all
    this run waits for the next run instead: it stays on the watch list, which that run checks first."""
    def services(row: Dict[str, str]) -> set:
        return {name.strip() for name in (row.get("reason") or "").split(",") if name.strip()}
    return [row for row in rows if not services(row) or not services(row) <= down]


def pipeline_counts(ledger: Ledger) -> Dict[str, int]:
    """Where every paper of the ledger stands in the whole pipeline (every run together): found, scored, proposed for
    download, tried, downloaded, extracted — and what is left: to download, to try again, with no legal copy."""
    by = ledger.counts_by_decision()

    def count(*statuses: str, yes: Optional[bool] = None) -> int:
        return sum(n for (status, decision), n in by.items()
                   if status in statuses and (yes is None or (decision == YES) == yes))
    counts = {"found": sum(by.values()), "not_scored": count(NEW),
              "to_download": count(SCREENED, APPROVED, yes=True),
              "turned_down": count(REJECTED) + count(SCREENED, APPROVED, yes=False),
              "downloaded": count(DOWNLOADED, EXTRACTED), "extracted": count(EXTRACTED),
              "no_copy": count(CLOSED), "to_retry": count(FAILED)}
    kept = ledger.kept_rejected()  # "Download the papers the screening rejected" (Webscraping settings)
    counts["kept_rejected"] = sum(kept.values())
    counts["kept_to_download"] = kept.get(APPROVED, 0)
    counts["scored"] = counts["found"] - counts["not_scored"]
    counts["tried"] = counts["downloaded"] + counts["no_copy"] + counts["to_retry"]
    counts["proposed"] = counts["to_download"] + counts["tried"]
    return counts


def pipeline_text(counts: Dict[str, int]) -> str:
    """The whole pipeline in one line: "85,412 papers found → 84,900 scored → 5,100 proposed → … downloaded (61 %)"."""
    c = counts
    if not c.get("found"):
        return "Whole pipeline: no paper found yet — “1 · Fetch DOIs”, then “2 · Search”."
    rate = f" ({100 * c['downloaded'] / c['tried']:.0f} % of those tried)" if c["tried"] else ""
    left = [f"{c[name]:,} {what}" for name, what in (("to_download", "to download"), ("to_retry", "to try again"),
                                                    ("no_copy", "with no legal copy")) if c[name]]
    return (f"Whole pipeline: {c['found']:,} papers found → {c['scored']:,} scored"
            + (f" ({c['not_scored']:,} not yet)" if c["not_scored"] else "")
            + f" → {c['proposed']:,} proposed for download ({c['turned_down']:,} turned down"
            + (f"; {c['kept_rejected']:,} of those proposed were rejected by the screening and kept for download by the "
               "Webscraping settings" if c.get("kept_rejected") else "") + f") → {c['tried']:,} tried"
            + f" → {c['downloaded']:,} downloaded{rate} → {c['extracted']:,} extracted."
            + (f" Left: {', '.join(left)}." if left else ""))


class Harvest:
    def __init__(self, job: Job, output_dir: str, client: Optional[PoliteClient] = None,
                 ledger: Optional[Ledger] = None):
        self.job, self.output_dir = job, output_dir
        self.folder = job.fetch.folder
        os.makedirs(self.folder, exist_ok=True)
        self.gather_pdfs()
        self.client = client or PoliteClient(job.email())
        self.email_problem = ""  # set by fetch(): why Unpaywall could not be asked (resolve.email_advice)
        self.blocks: Optional[SiteBlocks] = None  # set by fetch(): the sites refusing programs during this run
        self.ledger = ledger or Ledger(os.path.join(self.folder, "ledger.sqlite"))
        self.review_path = os.path.join(self.folder, "candidates.csv")
        self.by_hand_folder = by_hand.inbox(self.folder)  # where the PDFs saved by hand in a browser are put
        self.taken_in = 0  # the PDFs of the by_hand folder the last download took in
        # What a download says of the papers a busy service refused (a line of the window; also logged).
        self.on_notice: Optional[Callable[[str], None]] = None
        self.elsevier = Elsevier.from_env() if "elsevier" in job.fetch.sources else None
        self.wiley = Wiley.from_env() if "wiley" in job.fetch.sources else None
        self._resolver: Optional[Resolver] = None  # the resolver of the download under way (its sources follow)
        self._pipeline = None  # the extraction under way (its wished properties follow)
        # Told the settings that changed when the job file is saved during a step (follow): the window says it.
        self.on_settings: Optional[Callable[[List[str]], None]] = None
        # The searches handled by the keyword search of this run: (source, _search_key) -> how deep.
        self._searched: Dict[Tuple[str, str], int] = {}
        self._new_search()
        # The download under way: the papers it took, those approved during it and not taken yet, and how many started.
        self._tried: set = set()
        self._joining = 0
        self._started_papers = 0
        self._retry_failed: Callable[[], bool] = lambda: True  # whether the papers missed earlier are tried again (fetch)
        self._decided_for: object = None  # the settings the papers were last decided with (_decision_settings)
        # What a site refused, checked again later; and the count of what was checked (watcher.py).
        self.watcher = Watcher(self.ledger, sleep=self.client.pause)
        # The steps of the search, as they begin (SEARCH_STEPS keys; None: the search is over): the window
        # shows them, the terminal prints them. And where the lines Fetch DOIs prints go (None: stdout).
        self.on_step: Callable[[Optional[str]], None] = _say_step
        self.on_line: Optional[Callable[[str], None]] = None
        # How far the step under way is: (phase, done, total, what is being done, new papers so far). Phases:
        # "keywords" (each keyword asked of each source), "records" (OpenAlex records of the new papers),
        # "abstracts" (the abstracts the records lacked), "snowball" (the papers kept, one by one). The window
        # shows it as its progress bar and status line; nothing is done with it in the terminal.
        self.on_progress: Callable[[str, int, int, str, int], None] = lambda *args: None
        self._keyword_tally: Optional[List[int]] = None  # [done, total, new] while the keywords are searched
        self._keys_refused: set = set()  # the search sources that refused their key this run (HTTP 401/403)
        self._made: Dict[str, object] = {}  # the search sources of this run, each made once (None: its key is missing)
        self._keys = KeysWatch()  # the API keys saved during a step (follow_keys)
        self._deciding = threading.RLock()  # held while papers are decided again, or filed, during a download
        self._withdrawn: set = set()  # the papers rejected during the download under way (a setting changed)
        self._copies: Dict[str, set] = {}  # paper → its other copies in line in the download under way
        self._settled = False  # whether that download set copies aside (_settle_copies): the review list is written again
        if self.ledger.note(DECIDED_WITH) is None:  # a new ledger, or one written before this was noted
            self.keep_decisions()
        self._replaced: set = set()  # the download sources whose key was replaced during the step
        self._new_keys: List[str] = []  # the same, one after another, never emptied (_started_with)
        self._started_with: Dict[str, Tuple[set, float, int]] = {}  # paper under way → what it could be asked with
        if self.ledger.note(ASKED_WITH) is None:
            self.ledger.set_note(ASKED_WITH, json.dumps({**self._ways(), "lost": {}}))

    @property
    def pdfs(self) -> str:
        """The folder of the downloaded PDFs, in the papers folder (pdf_folder.py)."""
        return pdf_folder(self.folder)

    def gather_pdfs(self) -> None:
        """The PDFs in the papers folder itself (put there by an earlier version, or by hand) go into the folder of the
        downloaded papers, and extraction_status.csv says where they are now."""
        from mme.extraction import filestatus
        try:
            if gather(self.folder) and self.output_dir and os.path.exists(filestatus.path_of(self.output_dir)):
                filestatus.ExtractionStatus(self.output_dir, self.pdfs).save()
        except OSError as error:  # found where they are (pdf_at): it must not stop a step
            logging.warning(f"The PDFs of {self.folder} could not be put in their folder: {error}")

    # ------------------------------------------------------------------
    # Settings changed during a step (mme/extraction/livesettings.py)
    # ------------------------------------------------------------------
    def apply_settings(self, new: Job) -> List[str]:
        """The job's settings changed (its file saved again during a step): they are copied into the job this harvest
        reads, so the step follows them from its next checkpoint — a keyword or a source taken away is not asked, one
        added is asked, a filter turned off filters no more, the downloads at once and the largest PDF hold for the
        next papers. What was done before stays. The folder of the PDFs is not changed during a step. Returns the
        settings that changed."""
        # The folder of the PDFs, and — while an extraction runs — its domain (one database holds one domain): kept as
        # they are for the step, taken up by the next one.
        extracting = getattr(self, "_pipeline", None) is not None
        kept = ("fetch.folder",) + (("extract.domain",) if extracting else ())
        if extracting and new.extract.domain != self.job.extract.domain:
            logging.warning(f"The domain was changed to {new.extract.domain!r} during the extraction: one database holds "
                            f"one domain, so this extraction stays {self.job.extract.domain!r}; the next one follows it.")
            self._domain_later = new.extract.domain
        changed = livesettings.update_in_place(self.job, new, keep=kept)
        if not changed:
            return changed
        self._follow_sources()
        logging.info(f"Settings changed during the step — followed from now on: {livesettings.said(changed)}.")
        if getattr(self, "on_settings", None) is not None:
            try:
                self.on_settings(changed)
            except Exception as error:  # what tells it must not stop the step
                logging.debug(f"on_settings raised: {error}")
        return changed

    def follow(self, path: str, control: Optional[threading.Event],
               adjust: Optional[Callable[[Job], None]] = None) -> Callable[[], None]:
        """While the step that `control` controls runs, the job file at `path` is followed: saved again, its settings
        hold for the step (apply_settings), and so do the API keys saved meanwhile (follow_keys). `adjust(job)`: what the
        window sets on top of the file (its own ticks). Returns the function that stops following them."""
        from mme.web.averageScrap.job import load_job
        if not isinstance(control, runcontrol.RunControl):
            return lambda: None
        self.follow_keys()  # those saved since the last step
        forget_keys = control.watch(self.follow_keys)
        if not path:
            return forget_keys

        def apply(new: Job) -> None:
            if adjust is not None:
                adjust(new)
            self.apply_settings(new)
        forget_job = control.watch(livesettings.FileWatch(path, load_job, apply, "settings of the job"))
        return lambda: (forget_keys(), forget_job()) and None

    def follow_keys(self) -> None:
        """The API keys and the contact address saved during a step hold for it: a publisher whose key was added or
        replaced is asked from the next paper, a search source left out for want of its key, or that refused it, is asked
        its searches. Only the names of the keys are ever said."""
        changed = self._keys()
        if not changed:
            return
        on, contact = self.job.fetch.sources, self.job.email()
        if changed & {"ELSEVIER_API_KEY", "ELSEVIER_INSTTOKEN"}:
            self.elsevier = Elsevier.from_env() if "elsevier" in on else None
        if "WILEY_TDM_TOKEN" in changed:
            self.wiley = Wiley.from_env() if "wiley" in on else None
        replaced = {source for source, key in NEEDS.items() if key in changed and os.environ.get(key)}
        self._replaced |= replaced
        self._new_keys += sorted(replaced)
        self._follow_contact()
        if self._resolver is not None:
            self._resolver.elsevier, self._resolver.wiley = self.elsevier, self.wiley
            self._resolver.follow_keys(contact, changed)
        if self.blocks is not None:
            for name in changed:
                for host in _KEY_HOSTS.get(name, ()):
                    self.blocks.let_in(host)
        self._ask_again({name for name, source in sources.CLASSES.items()
                         if getattr(source, "key_name", "") in changed or (name == "scopus" and "ELSEVIER_INSTTOKEN" in changed)
                         or (name == "openalex" and "OPENALEX_API_KEY" in changed)})
        said = [f"{name} ({'set' if os.environ.get(name) else 'removed'})" for name in sorted(changed)]
        logging.info(f"API keys changed — followed from now on: {', '.join(said)}.")
        if self.on_settings is not None:
            try:
                self.on_settings([f"API keys: {', '.join(said)}"])
            except Exception as error:  # what tells it must not stop the step
                logging.debug(f"on_settings raised: {error}")

    def _follow_contact(self) -> None:
        """The contact address as it is now, for every request that sends it."""
        if self.client is not None and hasattr(self.client, "set_contact"):
            self.client.set_contact(self.job.email())

    def _ask_again(self, names: set) -> None:
        """These search sources are made again (their key changed), and asked what they have not answered: also what they
        had refused, or been given up on for refusing."""
        if not names:
            return
        for name in names:
            self._made.pop(name, None)
        self._keys_refused -= names
        self._answering -= names
        self._next_run = {(name, query) for name, query in self._next_run if name not in names}
        for name in names:
            self._rests.answered(name)  # another key has its own limit
        self._searched = {(name, search): depth for (name, search), depth in self._searched.items()
                          if name not in names or self.ledger.searched(search, depth)}

    def _follow_sources(self) -> None:
        """The Elsevier and Wiley sources turned on or off: made, or let go (the download under way asks them, or not,
        from its next paper)."""
        on = self.job.fetch.sources
        if ("elsevier" in on) != (self.elsevier is not None):
            self.elsevier = Elsevier.from_env() if "elsevier" in on else None
        if ("wiley" in on) != (self.wiley is not None):
            self.wiley = Wiley.from_env() if "wiley" in on else None
        self._follow_contact()  # (contact_email)
        if getattr(self, "_resolver", None) is not None:
            self._resolver.elsevier, self._resolver.wiley = self.elsevier, self.wiley
            self._resolver.follow_keys(self.job.email(), ())
        if getattr(self, "_pipeline", None) is not None:
            self._pipeline.set_options(self.job.extract.properties or None)

    def _progress(self, phase: str, done: int, total: int, detail: str = "", new: int = 0) -> None:
        try:
            self.on_progress(phase, done, total, detail, new)
        except Exception as error:  # what shows the progress must never stop the search
            logging.debug(f"on_progress raised: {error}")

    def _complete_abstracts(self) -> Optional[int]:
        """The OpenAlex records and the abstracts the new papers lack, with their progress shown."""
        s = self.job.search
        # The articles filter off: the OpenAlex records still (open copies, retractions), no service asked for abstracts.
        # It is read when the abstracts begin, and between two papers — so unticking it during a search holds too.
        return abstracts.complete(self.ledger, self.client, s.abstract_sources, self.job.email(),
                                  records_progress=lambda done, total: self._progress("records", done, total),
                                  abstracts_progress=lambda done, total, found: self._progress(
                                      "abstracts", done, total, f"{found:,} found", 0),
                                  # unticked meanwhile: lookups end; the relevance score off, no abstract is needed
                                  wanted=lambda: self.job.screen.articles_filter and self.job.screen.relevance_score)

    # ------------------------------------------------------------------
    # 1. Discover
    # ------------------------------------------------------------------
    def _ids(self) -> Iterator[Candidate]:
        """The papers named in the job's ids_file: one DOI, DOI link or arXiv id per line."""
        path = self.job.search.ids_file
        if not path:
            return
        openalex, arxiv = OpenAlex(self.client, self.job.email()), ArXiv(self.client)
        try:
            text = safefile.text_of(path)
        except OSError as error:  # not there, or not to be read: the keywords are searched all the same
            logging.warning(f"The job's list of papers (ids_file) cannot be read: {path} — {error.strerror or error}. "
                            "The search goes on without it.")
            return
        lines = [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        for line in lines:
            doi, identifier = normalize_doi(line), arxiv_id(line)
            known = candidate_key(doi, identifier)
            if known and self.ledger.get(known) is not None:  # looked up by an earlier run
                logging.info(f"ids_file: {line} is already in the ledger — skipped.")
                yield Candidate(key=known, found_by=["list"])
                continue
            found = (openalex.lookup(doi) if doi and not identifier else None) \
                or (arxiv.lookup(identifier) if identifier else None) \
                or (openalex.lookup(doi) if doi and identifier else None)
            if found is None:  # unknown to both: keep it anyway, Unpaywall or Elsevier may still have it
                key = candidate_key(doi, identifier)
                if not key:
                    logging.warning(f"ids_file: cannot read an identifier from {line!r}")
                    continue
                found = Candidate(key=key, doi=doi, arxiv_id=identifier, found_by=["list"])
            found.found_by = [*found.found_by, "list"] if "list" not in found.found_by else found.found_by
            yield found

    def add_dois(self, csv_path: str, txt_path: str = "") -> Tuple[int, int]:
        """The DOIs of a DOI list (Fetch DOIs' dois.csv, with each DOI's title, year, authors and journal;
        else the bare DOIs of dois.txt) as new candidates, checked like the papers the keywords found:
        `check_new` (or the search) gets each one's OpenAlex record and abstract, then screening scores
        it. A DOI the ledger knows already is left as it is. Returns (DOIs in the list, new candidates)."""
        rows: List[Dict[str, str]] = []
        try:
            rows = [row for row in safefile.rows_of(csv_path) if (row.get("doi") or "").strip()]
        except OSError:
            pass
        if not rows and txt_path:
            try:
                rows = [{"doi": line.strip()} for line in safefile.text_of(txt_path).splitlines() if line.strip()]
            except OSError:
                pass
        def known(value: Optional[str]) -> str:  # "not listed by OpenAlex or Crossref" and the like: unknown
            value = (value or "").strip()
            return "" if value.lower().startswith("not ") else value

        candidates = []
        for row in rows:
            doi = normalize_doi(row["doi"])
            key = candidate_key(doi, "") if doi else ""
            if not key:
                continue
            year = known(row.get("year"))
            candidates.append(Candidate(
                key=key, doi=doi, title=known(row.get("title")), year=int(year) if year.isdigit() else 0,
                journal=known(row.get("venue")),
                authors=[known(a) for a in (row.get("authors") or "").split(";") if known(a)],
                found_by=[DOI_LIST]))
        added = self.ledger.add_new(candidates)
        logging.info(f"DOI list: {len(candidates):,} DOIs, {added:,} new — checked like the papers the keywords "
                     f"found (OpenAlex record, abstract, topic score); {len(candidates) - added:,} were candidates "
                     "already.")
        return len(candidates), added

    def check_new(self) -> int:
        """The papers not checked yet (new: a DOI list just taken in): each one's OpenAlex record and
        abstract, then its topic score. Returns how many are proposed for download now. Stopped while
        it looks them up, they stay new and the next search goes on with them."""
        found = self._complete_abstracts()
        if found is not None:
            logging.info(f"Abstracts: {found} found for papers whose record had none.")
        self.screen(approve=False)
        return sum(n for (status, decision), n in self.ledger.counts_by_decision().items()
                   if status in (SCREENED, APPROVED) and decision == YES)

    def collect_dois(self, job_path: str = "") -> int:
        """Fetch DOIs, the first step of the search (search.collect_dois): the job's keywords asked of
        every search source of the job (search.sources); the DOIs they give go to the DOI list
        (search.doi_list), which the search then takes in. Returns how many DOIs were new to the list."""
        import contextlib
        from mme.web.Fetch_DOIs import get_dois
        s = self.job.search
        txt = os.path.splitext(s.doi_list)[0] + ".txt"
        before = _count_lines(txt)
        argv = ["--out", s.doi_list] + (["--job", job_path] if job_path and os.path.exists(job_path) else [])
        writer = contextlib.redirect_stdout(_Lines(self.on_line)) if self.on_line else contextlib.nullcontext()
        with writer:
            try:
                get_dois.main(argv)
            except SystemExit as error:  # its own way to say it cannot run (no keywords, ...)
                if error.code not in (None, 0):
                    logging.warning(f"Fetch DOIs could not run: {error.code}")
        new = _count_lines(txt) - before
        logging.info(f"Fetch DOIs: {new:,} new DOI(s) in the list ({_count_lines(txt):,} in all).")
        return new

    def discover(self, refresh: bool = False, job_path: str = "", collect_dois: Optional[bool] = None) -> int:
        """Asks every source every query, then completes what was found (OpenAlex's record of a paper
        another source found, the abstracts the records lacked). Returns how many papers were new to
        the ledger. A query a source already answered in full (as deep, for the same years) less than
        SEARCH_KEPT_DAYS ago is skipped, unless `refresh`."""
        s = self.job.search
        added = 0
        self.watcher.start(SEARCH)
        try:
            # Fetch DOIs first (mme-web, search.collect_dois); the window has its own button for it, and
            # its search uses the DOIs saved (collect_dois=False).
            if (s.collect_dois if collect_dois is None else collect_dois) and s.doi_list:
                self.on_step("dois")
                self.collect_dois(job_path)
                runcontrol.check()  # stopped during Fetch DOIs: the search ends here
            self.on_step("keywords")
            added = self._search_all(refresh)
            if s.fulltext_queries:  # the papers whose full text holds the data, from OpenAlex's full-text index
                added += self._search_fulltext(refresh)
            listed = new = 0
            for candidate in self._ids():
                runcontrol.check()
                listed += 1
                new += self.ledger.add(candidate)
            if listed:
                logging.info(f"ids_file: {listed} listed, {new} new")
            added += new
            self.on_step("check")
            if s.doi_list:  # the DOIs Fetch DOIs collected: checked like the papers the keywords found
                if os.path.exists(s.doi_list) or os.path.exists(os.path.splitext(s.doi_list)[0] + ".txt"):
                    added += self.add_dois(s.doi_list, os.path.splitext(s.doi_list)[0] + ".txt")[1]
                else:
                    logging.info(f"doi_list: there is no {s.doi_list} yet — Fetch DOIs (mme-dois) collects it.")
            if s.snowball:  # the papers kept so far bring the papers they cite and those citing them
                self.on_step("snowball")
                added += self.snowball(refresh)
            while True:
                found = self._complete_abstracts()
                if found is not None:
                    logging.info(f"Abstracts: {found} found for papers whose record had none.")
                if not (self._searched and self._unasked()):
                    break
                self.on_step("keywords")  # a keyword, a source, ... added since the keywords were asked: asked now
                added += self._ask_all(refresh)
                self.on_step("check")
        except runcontrol.StepStopped:
            logging.info("Search stopped — the papers found so far are kept; a search cut short is run again "
                         "next time.")
        self.log_report()
        return added

    def found_after(self, row: int) -> Dict[str, object]:
        """What a search brought, from the ledger itself (a search stopped half-way too): the papers added after `row`
        (Ledger.last_row before it) — found, accepted, refused and why (`reasons`), not judged yet, and those of the
        accepted that the screening refused but a setting kept (`kept`), or that score 0 while the relevance score is off
        (`off_topic`)."""
        cfg = self.job.screen
        by_words = cfg.relevance_score and not cfg.approve_rejected  # the score decides (screening._judge)
        counts: Counter = Counter()
        reasons: Counter = Counter()
        for group in self.ledger.decided_after(row, cfg.min_score):
            n = group["n"]
            counts["found"] += n
            if group["status"] == NEW:
                counts["not_judged"] += n
            elif group["decision"] == YES:
                counts["accepted"] += n
                counts["kept"] += n if group["decided_by"] == APPROVED_BY_SETTING else 0
                counts["off_topic"] += n if group["none"] and not cfg.relevance_score else 0
            else:
                counts["refused"] += n
                reasons["refused by hand" if group["decided_by"] == "hand" else
                        "already in the list under another DOI" if group["duplicate"] else
                        "retracted" if group["retracted"] else
                        "no free copy known" if group["closed"] and not cfg.propose_closed and not (by_words and group["low"])
                        else "off the topic"] += n
        return {**{name: counts[name] for name in ("found", "accepted", "refused", "not_judged", "kept", "off_topic")},
                "reasons": dict(reasons.most_common())}

    def snowball(self, refresh: bool = False) -> int:
        """Citation snowballing on OpenAlex. Each paper kept so far (decision "yes") that has an OpenAlex record
        gives the papers it cites and, the most cited first, up to search.snowball_citing papers citing it —
        within the job's years and kinds of work. What is new goes into the ledger and is screened like the papers
        the keywords found. A paper snowballed less than SEARCH_KEPT_DAYS ago is not asked again, unless
        `refresh`. Returns how many papers were new."""
        from .sources.openalex import OpenAlex
        s = self.job.search

        def search(seed: str) -> str:
            return f"snowball|{seed}|{s.years}|{s.include_preprints}"

        seeds = sorted({c.openalex_id for c in self.ledger.listed() if c.decision == "yes" and c.openalex_id})
        todo = [seed for seed in seeds if refresh or not self.ledger.searched(search(seed), s.snowball_citing)]
        if not todo:
            logging.info(f"Snowballing: nothing new to ask ({len(seeds)} paper(s) kept, all snowballed in the last "
                         f"{SEARCH_KEPT_DAYS} days).")
            return 0
        source = OpenAlex(self.client, self.job.email())
        cited = citing = 0
        try:
            for _, candidate in source.references(todo, s.years, s.include_preprints):
                cited += self.ledger.add(candidate)
            for done, seed in enumerate(todo, 1):
                runcontrol.check()  # between two papers: Pause holds here, Stop ends it
                if not s.snowball:  # turned off during the snowballing: what it found is kept, the rest not asked
                    logging.info("Snowballing turned off in the settings — the papers not yet snowballed are not asked.")
                    break
                for candidate in source.citing(seed, s.years, s.snowball_citing, s.include_preprints):
                    citing += self.ledger.add(candidate)
                self.ledger.mark_searched(search(seed), s.snowball_citing)
                self._progress("snowball", done, len(todo), "the papers citing the papers kept", cited + citing)
        except (HttpError, requests.RequestException, ValueError) as error:
            logging.warning(f"Snowballing stopped early: {error}. What it found is kept; the papers not done are "
                            "asked next time.")
        logging.info(f"Snowballing {len(todo)} kept paper(s): {cited} new paper(s) among their references, {citing} "
                     "among the papers citing them — screened like the others.")
        return cited + citing

    def _new_search(self) -> None:
        """What a keyword search keeps while it runs, empty."""
        self._keys_refused = set()
        self._made = {}
        self._searched = {}
        self._rests = retry.Rests()  # the sources that refuse for now
        self._missed: Dict[str, set] = {}  # source -> its searches that an earlier run missed: asked first
        self._refused: set = set()  # (source, query) refused in this run: answered now, it is "on a later try"
        self._answering: set = set()  # the sources that answered in this run
        self._done: set = set()       # (source, _search_key) answered in this run
        self._next_run: set = set()   # (source, query) left for the next run: an answer that could not be read, ...

    def _search_all(self, refresh: bool) -> int:
        """Every source asked every query (discover's first part) — the searches an earlier run missed first, every
        source's — then, when a site refused some of them, the watcher's rounds. Returns how many papers were new. The
        progress starts at the searches an earlier run finished (they are skipped), so a search stopped at 78 % and
        started again shows 78 %, not 0 %."""
        s = self.job.search
        self._new_search()
        # What waits from an earlier run and no longer belongs to the job is forgotten.
        self.watcher.forget(SEARCH, lambda row: row["item"] in s.queries and row["service"] in s.sources)
        for row in self.watcher.pending(SEARCH):
            self._missed.setdefault(row["service"], set()).add(row["item"])
        if self._missed:
            logging.info(f"{sum(map(len, self._missed.values())):,} searches missed by an earlier run are asked first: "
                         + ", ".join(f"{name} {len(queries):,}" for name, queries in
                                     sorted(self._missed.items(), key=lambda item: -len(item[1]))) + ".")
        added = self._ask_all(refresh)
        while True:
            added += self._recheck_searches(refresh)
            if not self._unasked():
                return added
            added += self._ask_all(refresh)  # a setting or a key changed during the last round

    def _waiting(self, name: str) -> List[str]:
        """The queries the source `name` was not asked yet in this run — with the years, the kinds of work and the number of
        results of now: changed during the search, the queries already asked are asked again."""
        depth = self.job.search.max_per_query
        return [q for q in self.job.search.queries if self._searched.get((name, self._search_key(name, q)), 0) < depth]

    def _missed_of(self, name: str) -> List[str]:
        """Those of them that an earlier run missed."""
        missed_before = self._missed.get(name)
        return [q for q in self._waiting(name) if q in missed_before] if missed_before else []

    def _handled(self, name: str, query: str) -> None:
        self._searched[name, self._search_key(name, query)] = self.job.search.max_per_query

    def _to_ask_again(self, name: str, query: str) -> None:
        self._searched.pop((name, self._search_key(name, query)), None)

    def _scope(self) -> Tuple:
        """What every search asks for besides its words."""
        s = self.job.search
        return str(s.years), s.include_preprints, s.max_per_query

    def _source_of(self, name: str):
        """The search source of that name, made once per run (one whose key is missing says so once, and is None)."""
        if name not in self._made:
            self._made[name] = self._source(name)
        return self._made[name]

    def _unasked(self) -> Optional[str]:
        """The next source with something to ask, or None. A source back from its rest comes first (one search says
        whether it answers again), then those with searches an earlier run missed, then the others in the job's order.
        One that rests has its turn later."""
        ready = [n for n in self.job.search.sources
                 if not self._rests.resting(n) and self._waiting(n) and self._source_of(n) is not None]
        self._rests.keep_back(ready)  # (one with nothing left to ask takes no turn from the others)
        return next((n for n in ready if self._rests.back(n)), None) or next((n for n in ready if self._missed_of(n)), None) \
            or (ready[0] if ready else None)

    def _ask_all(self, refresh: bool) -> int:
        """Every source asked the queries it was not asked yet in this run, until the only ones left are those of sources
        that rest. Returns how many papers were new."""
        s, made = self.job.search, self._made
        added = 0

        def total() -> int:  # read again as it goes: a keyword or a source added or taken away changes it
            return sum(1 for name in s.sources if made.get(name, True) is not None) * len(s.queries)

        counted = self._scope()
        finished = len(self._done) if refresh else sum(self._finished_in(name) for name in s.sources)
        self._keyword_tally = [finished, total(), 0]
        if self._keyword_tally[0]:
            logging.info(f"Search: {self._keyword_tally[0]:,} of the {total():,} searches are finished and are skipped; the "
                         "others are asked now.")
            self._progress("keywords", self._keyword_tally[0], total(), "the searches finished already: skipped", 0)
        try:
            # The sources and keywords are read again after each search: a source or a keyword added during the search
            # is asked by it, one taken away is not asked any more.
            while True:
                runcontrol.check()
                name = self._unasked()
                if name is None:
                    break
                source, scope = self._source_of(name), self._scope()
                if scope != counted:  # other years, ...: what was answered is counted again
                    counted, self._keyword_tally[0] = scope, sum(self._finished_in(name) for name in s.sources)
                if not refresh:
                    self._pass_over(name)
                # The searches this source missed, then the turn goes to the next source that missed some.
                asks = self._missed_of if self._missed_of(name) else self._waiting
                added += self._search_queries(source, name, lambda n=name, ask=asks: ask(n), refresh,
                                              still=lambda n=name, one=source, asked=scope: n in s.sources
                                              and made.get(n) is one and self._scope() == asked)
                # (not when its key, or the years, ... changed meanwhile: it is asked again, with the new ones)
                if name in self._keys_refused and made.get(name) is source and self._scope() == scope:
                    left = self._waiting(name)
                    self.watcher.keep(SEARCH, left, name, "not asked: the source refused its key")
                    for query in left:  # handled for this run
                        self._handled(name, query)
                self._progress("keywords", min(self._keyword_tally[0], total()), total(), name, added)
            # Handled is not answered: a search refused, cut short or whose source refused the key is asked again next
            # run, so the next search starts from the answered ones — said now rather than discovered then.
            asked = [name for name in s.sources if made.get(name) is not None]
            unanswered = total() - sum(self._finished_in(name) for name in asked)
            if unanswered > 0:
                self._progress("keywords", total(), total(), f"{unanswered:,} not answered (refused, key refused or cut "
                               "short) — asked again next run", added)
                logging.info(f"Search: {total() - unanswered:,} of the {total():,} searches answered; {unanswered:,} were "
                             "not answered: the next search asks them first.")
            else:
                self._progress("keywords", total(), total(), "every search answered", added)
        finally:
            self._keyword_tally = None
        return added

    def _pass_over(self, name: str) -> None:
        """The searches the source answered in the last SEARCH_KEPT_DAYS days, not asked again: all at once, for a search
        started again has tens of thousands of them."""
        depth, listed = self.job.search.max_per_query, self._missed.get(name, ())
        finished = [q for q in self._waiting(name) if self.ledger.searched(self._search_key(name, q), depth)]
        for query in finished:
            self._handled(name, query)
            if query in listed:
                self.watcher.done(SEARCH, query, name)
        self.watcher.tally.searches_skipped += len(finished)
        if finished:
            logging.info(f"{name}: {len(finished):,} searches answered in the last {SEARCH_KEPT_DAYS} days are skipped (asked "
                         "again after that, or with --refresh).")

    def _finished_in(self, name: str) -> int:
        """How many of the job's queries the source `name` answered in full in the last SEARCH_KEPT_DAYS days (they are
        skipped)."""
        depth = self.job.search.max_per_query
        return sum(1 for query in self.job.search.queries if self.ledger.searched(self._search_key(name, query), depth))

    def searches_planned(self) -> Tuple[int, int]:
        """(finished by an earlier run, in all) of the keyword searches the next search makes, over the sources that
        can be asked (a source whose key is missing is not counted): what its progress starts from."""
        s = self.job.search
        names = [name for name in s.sources if sources.make(name, self.client, self.job.email(), s.arxiv_categories).available()]
        return sum(self._finished_in(name) for name in names), len(names) * len(s.queries)

    def _search_fulltext(self, refresh: bool) -> int:
        """Each full-text search of the job asked of OpenAlex, every match taken (up to search.fulltext_max). A paper
        the ledger knew already, turned down only because its title and abstract lacked the property words, is scored
        again: its full text holds them. Returns how many papers were new."""
        from .sources.openalex import FULLTEXT
        s = self.job.search
        source = OpenAlex(self.client, self.job.email())
        added = 0
        handled: set = set()
        while True:  # the full-text searches read again after each one: added during the step, asked; taken away, not
            runcontrol.check()
            def asks(query: str) -> str:
                return f"openalex_fulltext|{query.strip().lower()}|{s.years}|{s.include_preprints}|{s.fulltext_open_only}"
            query = next((q for q in s.fulltext_queries if (asks(q), s.fulltext_max) not in handled), None)
            if query is None:
                break
            search, depth = asks(query), s.fulltext_max  # as it is asked: it may change meanwhile
            handled.add((search, depth))
            number = s.fulltext_queries.index(query) + 1
            when = None if refresh else self.ledger.searched(search, depth)
            if when:
                logging.info(f"OpenAlex full text: {query!r} already searched on {when} — skipped (searched again "
                             f"after {SEARCH_KEPT_DAYS} days, or with --refresh).")
                continue
            runcontrol.check()
            total = [0]
            found = new = again = 0
            label = f"{number} of {len(s.fulltext_queries)}: {query}"

            def told(count: int) -> None:
                total[0] = count
                logging.info(f"OpenAlex full text: {query!r} matches {count:,} work(s).")

            try:
                for candidate in source.fulltext_search(query, s.years, depth, s.include_preprints,
                                                        s.fulltext_open_only, on_total=told):
                    found += 1
                    if self.ledger.add(candidate):
                        new += 1
                    else:
                        known = self.ledger.get(candidate.key)
                        if (known is not None and known.status in (SCREENED, REJECTED) and known.decision == "no"
                                and known.decided_by != "hand"
                                and not any(f.startswith("duplicate-of") for f in known.flags)):
                            self.ledger.update(candidate.key, status=NEW)  # scored again, with its full text known
                            again += 1
                    if found % 200 == 0:
                        runcontrol.check()  # Pause holds here, Stop ends it
                        self._progress("fulltext", found, max(total[0], found), label, added + new)
                        if query not in s.fulltext_queries:  # taken off the job during it: asked no further
                            logging.info(f"OpenAlex full text: {query!r} was taken off the settings — not asked further.")
                            break
                        if found >= s.fulltext_max:  # the most taken lowered during it
                            break
                else:
                    self.ledger.mark_searched(search, depth)
            except (HttpError, requests.RequestException, ValueError) as error:
                logging.warning(f"OpenAlex full text: the search for {query!r} stopped early: {error}. What it found "
                                "is kept; it is asked again next time.")
            self._progress("fulltext", found, max(total[0], found), label, added + new)
            added += new
            logging.info(f"OpenAlex full text: {query!r} -> {found:,} found, {new:,} new"
                         + (f", {again:,} known paper(s) scored again with their full text" if again else ""))
        return added

    def _source(self, name: str):
        """The search source of that name, or None (said why) when its key is missing."""
        s = self.job.search
        source = sources.make(name, self.client, self.job.email(), s.arxiv_categories)
        if not source.available():
            signup = KEY_SIGNUP.get(source.key_name, "")
            logging.info(f"{name}: skipped — {source.key_name} is not set in ~/MoukhlijMatExtract/.env"
                         + (f" ({signup})" if signup else ""))
            return None
        return source

    def _search_queries(self, source, name: str, queries: Callable[[], List[str]], refresh: bool,
                        still: Callable[[], bool] = lambda: True) -> int:
        """One source asked its queries, until they are done or the turn goes to another. `queries()`: the ones still to
        ask (read again after each search, so that the keywords changed during the step hold); `still()`: False once the
        source is taken off the job — it is asked no more. A source that refuses _RATE_LIMITED_IN_A_ROW in a row (one, when
        it was back on trial, or when it says its limit is used up) goes to rest: its searches wait for its return, and are
        on the watch list meanwhile. Between two searches, a source whose rest is over takes the turn."""
        added, asked, refused = 0, 0, []  # `refused`: the last searches, refused in a row
        limit = 1 if self._rests.back(name) else _RATE_LIMITED_IN_A_ROW
        while True:
            query = next(iter(queries()), None)
            if query is None or not still() or (asked and self._rests.any_back(but=name)):
                break
            self._handled(name, query)
            state, new = self._search_one(source, name, query, refresh)
            added += new
            asked += state != "skipped"
            tally = self._keyword_tally
            if tally is not None and state != "skipped":  # (those were counted at the start)
                tally[0] += state == "done"
                tally[2] += new
                self._progress("keywords", min(tally[0], tally[1]), tally[1], f"{name}: “{query}”", tally[2])
            if state == "key":
                break
            if state == "refused":
                refused.append(query)
                if len(refused) >= limit or self._rests.used_up(name):
                    self._rest(name, refused, refresh)
                    break
            elif state != "skipped":
                refused = []
                limit = _RATE_LIMITED_IN_A_ROW
                self._rests.answered(name)
        return added

    def _rest(self, name: str, refused: List[str], refresh: bool) -> None:
        """A source goes to rest: the searches it refused, and those it was not asked yet, are asked on its return — by the
        next run when it does not answer again in this one: they are on the watch list, so that nothing is lost."""
        depth = self.job.search.max_per_query
        others = [q for q in self._waiting(name) if refresh or not self.ledger.searched(self._search_key(name, q), depth)]
        for query in refused:
            self._to_ask_again(name, query)
        self.watcher.keep(SEARCH, others, name, _NOT_ASKED)
        used_up = self._rests.used_up(name)
        minutes = self._rests.refused(name) / 60
        how_long = f"{minutes / 60:.1f} hours" if minutes >= 120 else f"{minutes:.0f} minutes"
        why = "says its limit is used up" if used_up else "keeps refusing (too many requests, or no answer)"
        logging.warning(f"{name}: it {why}, so it is left alone for {how_long} while the other sources are asked. Its "
                        f"{len(refused) + len(others):,} searches are kept: asked again after that, or first by the next search.")

    def _search_key(self, name: str, query: str) -> str:
        s = self.job.search
        return f"{name}|{query.strip().lower()}|{s.years}|{s.include_preprints}"

    def _search_one(self, source, name: str, query: str, refresh: bool) -> Tuple[str, int]:
        """One query asked of one source: "done", "skipped" (answered by an earlier run), "refused" (on
        the watch list), "broken" (an answer that could not be read) or "key" (the key was refused).
        Also how many papers were new."""
        s = self.job.search
        search, depth = self._search_key(name, query), s.max_per_query  # as it is asked: it may change meanwhile
        when = None if refresh else self.ledger.searched(search, depth)
        if when:
            logging.info(f"{name}: {query!r} already searched on {when} — skipped "
                         f"(searched again after {SEARCH_KEPT_DAYS} days, or with --refresh).")
            self.watcher.done(SEARCH, query, name)
            self.watcher.tally.searches_skipped += 1
            return "skipped", 0
        runcontrol.check()  # between two searches: Pause holds here, Stop ends the search
        found = new = 0
        state, unread = "done", None  # `unread`: why the answer could not be read
        try:
            for candidate in source.search(query, s.years, depth, s.include_preprints):
                found += 1
                new += self.ledger.add(candidate)
            self.ledger.mark_searched(search, depth)  # answered in full: not asked again
            self.watcher.done(SEARCH, query, name)
            self._answering.add(name)
            self._done.add((name, search))
        except (HttpError, requests.RequestException) as error:
            if is_refusal(error) or (_key_refused(error) and name in self._answering):
                # (a key that worked a moment ago is a right one: its limit is used up, though the site does not say so)
                said = refusal_text(error) if is_refusal(error) else f"its limit is used up, it seems (HTTP {error.status})"
                self.watcher.defer(SEARCH, query, name, said)
                self._refused.add((name, query))
                self._rests.said(name, getattr(error, "rest", 0.0))
                logging.warning(f"{name}: {said} — the search for {query!r} was cut short. What it found is kept; it is "
                                "asked again later.")
                state = "refused"
            elif _key_refused(error):
                key = getattr(source, "key_name", "")  # OpenAlex and arXiv have none
                before = " It answered before: its limit of the day may be used up." if self.ledger.answered_before(name) else ""
                said = (f"the key was refused (HTTP {error.status}) — is {key} right?{before}" if key
                        else f"it refused the search (HTTP {error.status}).")
                logging.warning(f"{name}: {said} This source is skipped for the rest of the run; the next search asks it first.")
                self.watcher.defer(SEARCH, query, name, f"key refused (HTTP {error.status})")
                self._keys_refused.add(name)
                return "key", new
            else:
                unread = error
        except (ET.ParseError, ValueError) as error:
            unread = error
        if unread is not None:
            state = "broken"
            logging.warning(f"{name}: the search for {query!r} stopped early: {unread}")
            self.watcher.defer(SEARCH, query, name, f"stopped early ({refusal_text(unread)})")
            self._next_run.add((name, query))
        self.watcher.searched(query, answered=state == "done", later=(name, query) in self._refused)
        logging.info(f"{name}: {query!r} -> {found} found, {new} new")
        return state, new

    def _recheck_searches(self, refresh: bool) -> int:
        """The watcher's rounds for the searches a site refused, once every source was asked: a pause, then the sources
        that rest are asked again. One that says its limit is used up for longer than the rounds is not waited for. What
        is still refused after the last round is left for the next run."""
        added = 0
        for number, minutes in enumerate(ROUNDS_MINUTES, 1):
            # Only what can be asked in this run is waited for: a source whose key is missing, or whose key it refused
            # this run, would refuse again however long the wait — its searches stay listed for the next run.
            rounds_last = 60 * sum(ROUNDS_MINUTES[number - 1:])
            waiting = [(row["service"], row["item"]) for row in self._worth_a_round(rounds_last)]
            if not waiting:
                break
            self.watcher.wait(minutes, f"{len(waiting)} search(es)", number)
            for name, query in waiting:
                self._rests.end(name)
                if query in self.job.search.queries:  # (taken off the job during the wait: not asked)
                    self._to_ask_again(name, query)
            added += self._ask_all(refresh)
        left = self.watcher.pending(SEARCH)
        for row in left:
            self._handled(row["service"], row["item"])
            self._next_run.add((row["service"], row["item"]))
        used_up = sorted({row["service"] for row in left if self._rests.used_up(row["service"])})
        for name in used_up:
            logging.info(f"{name} says its limit is used up for {self._rests.used_up(name) / 3600:.1f} hours more: the next "
                         "search asks what is left of it first.")
        return added

    def _worth_a_round(self, seconds: float) -> List[Dict[str, str]]:
        """The searches of the watch list that may be answered within so many seconds."""
        s = self.job.search
        asked = {name for name in s.sources if name not in self._keys_refused and self._source_of(name) is not None
                 and self._rests.used_up(name) <= seconds}
        return [row for row in self.watcher.pending(SEARCH) if row["service"] in asked and row["item"] in s.queries
                and (row["service"], row["item"]) not in self._next_run]

    # ------------------------------------------------------------------
    # 2. Screen
    # ------------------------------------------------------------------
    def screen(self, approve: bool = False) -> int:
        """Scores what is new, proposes a decision for each paper and writes the review list.
        Returns how many papers wait for a decision."""
        before, listed = self.ledger.counts(), os.path.exists(self.review_path)
        decided_with = self._screening_settings()
        screening.screen(self.ledger, self.job.screen, elsevier_ok=self.elsevier is not None,
                         approve=approve or not self.job.screen.review, wiley_ok=self.wiley is not None,
                         progress=lambda done, total: self._progress("screen", done, total))
        if self.ledger.note(DECIDED_WITH) == decided_with != self._screening_settings():
            self.ledger.set_note(DECIDED_WITH, "")  # changed while they were scored: some were with the old ones
        # The search ends: the papers decided with other settings are decided again, and those the screening rejected
        # approved for download when the job says so, or left.
        self.decide(final=approve or not self.job.screen.review)
        after = self.ledger.counts()
        if after == before and listed and os.path.exists(self.review_path):
            self.log_pipeline()
            return after.get(SCREENED, 0)  # nothing new was scored: the review list (and edits not read yet) kept
        learn.refresh(self.ledger)  # the papers waiting ordered by the model of the decisions by hand
        waiting = self.ledger.write_review(self.review_path)
        self.log_pipeline()
        return waiting

    def approve_rejected(self) -> int:
        """"Download the papers the screening rejected" (screen.approve_rejected, Webscraping settings): every paper the
        screening left out and not downloaded yet is approved for download — those rejected by an earlier search too.
        A no set by hand, a duplicate, a retracted paper and (unless propose_closed) one no free copy is known for stay
        out. The decisions typed in the review list are read first, so a no written there by a person stays. Returns
        how many papers were approved; whoever calls it writes the review list again when there are any."""
        if not self.job.screen.approve_rejected:
            return 0
        if os.path.exists(self.review_path):
            self.ledger.take_decisions(self.review_path)  # a no typed in the list (not yet read) is a person's no
        approved = self.ledger.approve_rejected(self.job.screen.propose_closed, screening.REJECTED_BUT_KEPT)
        if approved:
            logging.info(f"Webscraping settings: {approved:,} paper(s) the screening rejected approved for download "
                         "(“Download the papers the screening rejected”).")
        return approved

    def withdraw_rejected(self) -> int:
        """That setting is off: the papers it had approved and that are not downloaded yet are rejected again (a yes set
        by hand stays). Turned on again, it approves them again. Returns how many; whoever calls it writes the review
        list again when there are any."""
        if self.job.screen.approve_rejected or not self.ledger.kept_waiting(screening.REJECTED_BUT_KEPT):
            return 0
        if os.path.exists(self.review_path):
            self.ledger.take_decisions(self.review_path)  # a yes typed in the list (not yet read) is a person's yes
        withdrawn = self.ledger.withdraw_rejected(screening.REJECTED_BUT_KEPT)
        if withdrawn:
            self.ledger.set_note(DECIDED_WITH, "")  # decided again (decide): some may pass on their own by now
            logging.info(f"Webscraping settings: {withdrawn:,} paper(s) the screening rejected are not downloaded any more "
                         "(“Download the papers the screening rejected” is off).")
        return withdrawn

    def _left_out(self, candidate: Paper) -> bool:
        """Whether a paper in line for the download under way is no longer wanted: a setting changed since."""
        return candidate.key in self._withdrawn or (candidate.decided_by == APPROVED_BY_SETTING
                                                    and not self.job.screen.approve_rejected)

    def _screening_settings(self) -> str:
        """The settings that decide which papers are proposed, as they are now (and the publishers' keys: a closed paper
        is proposed when its publisher can be asked)."""
        cfg = self.job.screen
        return json.dumps([*(getattr(cfg, name) for name in _DECIDING), self.elsevier is not None, self.wiley is not None],
                          ensure_ascii=False)

    def _decision_settings(self) -> object:
        """The settings that decide which papers are downloaded, as they are now: compared, to see a change."""
        return self.job.screen.approve_rejected, self._screening_settings(), self._ways(), frozenset(self._replaced)

    def _ways(self) -> Dict[str, object]:
        """The download sources that can be asked now (their key set, when they need one), and the largest PDF taken, MB."""
        def ready(source: str) -> bool:
            if source == "unpaywall":  # its address: the job's, or MME_EMAIL
                return bool(self.job.email())
            return source not in NEEDS or bool(os.environ.get(NEEDS[source], "").strip())
        names = sorted(source for source in self.job.fetch.sources if ready(source))
        if "elsevier" in names and os.environ.get("ELSEVIER_INSTTOKEN", "").strip():
            names.append(_WITH_TOKEN)
        return {"sources": names, "mb": self.job.fetch.max_pdf_mb}

    def ways_gained(self) -> bool:
        """Whether a download source, a key or a larger size since the last download may get papers given up on."""
        try:
            was = json.loads(self.ledger.note(ASKED_WITH) or "")
            now = self._ways()
            return bool(set(now["sources"]) - set(was["sources"])) or now["mb"] > was["mb"]
        except (ValueError, KeyError, TypeError):
            return False

    def reopen_gained(self) -> int:
        """A download source turned on, or whose key was set, or a larger PDF allowed, since the papers were asked for:
        those given up on without it are approved again — and, during a download, those it already missed. Only the ones
        the source can have (a publisher's own, for its key), and, for a source that was off for a time, only those
        given up on meanwhile. Returns how many."""
        now = self._ways()
        try:
            was = json.loads(self.ledger.note(ASKED_WITH) or "")
            had, most, lost = set(was["sources"]), was["mb"], dict(was["lost"])
        except (ValueError, KeyError, TypeError):
            had, most, lost = set(now["sources"]), now["mb"], {}
        gained, replaced = set(now["sources"]) - had, self._replaced & set(now["sources"])
        self._replaced = set()
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        since = {source: self.ledger.updated_since(lost[source], CLOSED, FAILED) for source in gained if source in lost}
        lost = {**{source: when for source, when in lost.items() if source not in gained},
                **{source: at for source in had - set(now["sources"])}}
        again: List[str] = []
        if gained or replaced or now["mb"] > most:
            for batch in self.ledger.batches(CLOSED, FAILED):
                for c in batch:
                    if c.status == FAILED and c.key not in self._tried:
                        continue  # in line already: the next download tries it again
                    if (now["mb"] > most and "larger than" in c.error) or any(
                            _may_have(source, c) and (source not in since or c.key in since[source]) for source in gained) \
                            or (c.key in self._tried and any(_may_have(source, c) for source in replaced)):
                        again.append(c.key)
            self.ledger.update_many([(key, BACK_IN_LINE) for key in again])
            self._tried.difference_update(again)
        note = json.dumps({**now, "lost": lost})
        if note != self.ledger.note(ASKED_WITH):
            self.ledger.set_note(ASKED_WITH, note)
        if again:
            what = [LABELS.get(source, source) for source in sorted((gained | replaced) - {_WITH_TOKEN})] \
                + (["Elsevier's institutional token"] if _WITH_TOKEN in gained else []) \
                + ([f"PDFs up to {now['mb']} MB"] if now["mb"] > most else [])
            logging.info(f"{len(again):,} paper(s) not found before are tried again, now with: {', '.join(what)}.")
        return len(again)

    def _starts(self, candidate: Candidate) -> None:
        """Keeps the download sources and the largest PDF as they are when a paper starts (its first start counts)."""
        now = self._ways()
        self._started_with.setdefault(candidate.key, (set(now["sources"]), now["mb"], len(self._new_keys)))

    def _missed_a_way(self, candidate: Candidate, error: str) -> bool:
        """Whether a paper that ends without a PDF started before a source, a key or a larger size that may get it: it may
        not have been asked with it, and reopen_gained has passed already."""
        if candidate.key not in self._started_with:
            return False
        had, most, keys = self._started_with[candidate.key]
        now = self._ways()
        gained = (set(now["sources"]) - had) | (set(self._new_keys[keys:]) & set(now["sources"]))
        return (now["mb"] > most and "larger than" in error) or any(_may_have(source, candidate) for source in gained)

    def keep_decisions(self) -> None:
        """The papers stay decided as they are, whatever the settings are now (a person said so, or a first run)."""
        self.ledger.set_note(DECIDED_WITH, self._screening_settings())

    def decisions_outdated(self) -> bool:
        """Whether the settings that decide which papers are proposed changed since the papers were decided."""
        return self.ledger.note(DECIDED_WITH) != self._screening_settings()

    def decide(self, final: bool) -> Tuple[int, int]:
        """Brings the papers not downloaded yet in line with the settings of now. Those decided with other settings are
        decided again: a filter turned off, a word taken away or a lower score lets in the papers it had left out, and
        the other way round. Then "Download the papers the screening rejected" lets in the others, or leaves them again.
        A yes or no set by hand stays. `final`: the proposals are made final, as the download needs them. The review
        list is written again when anything changed. Returns (papers let in, papers left out)."""
        cfg, note = self.job.screen, screening.REJECTED_BUT_KEPT
        outdated = self.decisions_outdated()
        if not (outdated or cfg.approve_rejected or self.ledger.kept_waiting(note)):
            return 0, 0
        if os.path.exists(self.review_path):
            self.ledger.take_decisions(self.review_path)  # what a person typed in the list, not read yet, is theirs
        let_in = left_out = withdrawn = 0
        try:
            if not cfg.approve_rejected:
                withdrawn = self.ledger.withdraw_rejected(note)
                if withdrawn:  # decided again below: some may pass on their own by now (the relevance score off, ...)
                    self.ledger.set_note(DECIDED_WITH, "")
                    outdated = True
            while self.decisions_outdated():
                settings = self._screening_settings()
                self.notice("The screening settings changed: the papers not downloaded yet are decided again (up to a "
                            "minute for tens of thousands) …")
                counts = screening.rescreen(self.ledger, cfg, elsevier_ok=self.elsevier is not None,
                                            wiley_ok=self.wiley is not None, keep_hand=True, final=final)
                self.ledger.set_note(DECIDED_WITH, settings)
                let_in, left_out = let_in + counts["proposed"], left_out + counts["dropped"]
                logging.info(f"The screening settings changed: {counts['rescored']:,} paper(s) not downloaded yet decided "
                             f"again — {counts['proposed']:,} let in, {counts['dropped']:,} left out.")
            if withdrawn:
                back = min(withdrawn, let_in)
                let_in, left_out = let_in - back, left_out + withdrawn - back
                logging.info(f"Webscraping settings: “Download the papers the screening rejected” is off — of the "
                             f"{withdrawn:,} it had kept, {withdrawn - back:,} are not downloaded any more.")
            if cfg.approve_rejected:
                kept = self.ledger.approve_rejected(cfg.propose_closed, note)
                let_in += kept
                if kept:
                    logging.info(f"Webscraping settings: {kept:,} paper(s) the screening rejected approved for download "
                                 "(“Download the papers the screening rejected”).")
        finally:  # stopped halfway too: the list's old decisions would otherwise be taken for a person's
            if outdated or let_in or withdrawn:
                self.ledger.write_review(self.review_path)
        return let_in, left_out

    def follow_decisions(self) -> bool:
        """During a download: when a setting that decides which papers are downloaded changed since it was last looked
        at, the papers are decided with it now and the review list is written again. Those approved join the download
        under way (fetch), those rejected leave it (_left_out). True when the setting had changed."""
        if self._decision_settings() == self._decided_for:
            return False
        with self._deciding:  # one thread decides; the papers that start meanwhile, and those being filed, wait for it
            now = self._decision_settings()
            if now == self._decided_for:
                return False
            let_in, left_out = self.decide(final=True)
            let_in += self.reopen_gained()
            self._withdrawn = set(self.ledger.keys(REJECTED))
            self._joining = len(set(self.ledger.keys(APPROVED)) - self._tried)
            self._decided_for = (*now[:-1], frozenset())  # (the keys replaced were taken up by reopen_gained)
            news = [f"{let_in:,} paper(s) join this download, after those already in line"] if let_in else []
            news += [f"{left_out:,} paper(s) leave it (those under way end)"] if left_out else []
            if news:
                self.notice(f"Settings changed: {'; '.join(news)}.")
        return True

    def _copies_to_try(self) -> List[str]:
        """The second copies worth trying: rejected, their paper failed or closed (or gone), no other copy of it in line
        or downloaded. One for each paper, an open one first."""
        copies = self.ledger.second_copies()
        served = {c["first"] for c in copies if c["status"] in (APPROVED, DOWNLOADED, EXTRACTED)}
        best: Dict[str, Dict[str, object]] = {}
        for c in sorted(copies, key=lambda c: (c["access"] == "closed", -(c["score"] or 0), -(c["year"] or 0), c["key"])):
            if c["status"] == REJECTED and c["decided_by"] != "hand" and not c["retracted"] and c["first"] not in served \
                    and c["first_status"] in (FAILED, CLOSED, "") and (c["access"] != "closed" or self.job.screen.propose_closed):
                best.setdefault(c["first"], c)
        return [str(c["key"]) for c in best.values()]

    def to_put_back(self) -> Dict[str, int]:
        """How many papers put_back can take: failed, closed, rejected, and of these the second `copies` it would try and
        those a person said no to (`hand`)."""
        counts = self.ledger.counts()
        return {**{status: counts.get(status, 0) for status in (FAILED, CLOSED, REJECTED)},
                "copies": len(self._copies_to_try()), "hand": self.ledger.no_by_hand()}

    def put_back(self, kinds: Iterable[str], hand: bool = False) -> Dict[str, int]:
        """Papers given up on are tested again, those of the `kinds` asked: failed and closed ones are approved, their
        tries counted afresh; rejected ones are decided again with the settings of now — with `hand`, those a person said
        no to as well — and a second copy of a paper that could not be had is approved in its place (tried after it:
        _fetch_batch). A retracted paper, and a copy of a paper that is there or in line, stay out. Nothing is downloaded:
        the next download takes them. Returns how many are back in line, by kind, with "copies" and "rejected_left"."""
        kinds = set(kinds)
        back = {FAILED: 0, CLOSED: 0, REJECTED: 0, "copies": 0, "rejected_left": 0}
        if os.path.exists(self.review_path):
            self.ledger.take_decisions(self.review_path)  # what a person typed in the list, not read yet, is theirs
        try:
            if REJECTED in kinds and hand:
                self.ledger.forget_no_by_hand()
            copies = self._copies_to_try() if REJECTED in kinds else []  # (before their papers are approved again)
            for status in (FAILED, CLOSED):
                if status in kinds:
                    back[status] = self.ledger.put_back(status)
            if REJECTED in kinds:
                rejected = set(self.ledger.keys(REJECTED))
                self.ledger.update_many([(key, {**BACK_IN_LINE, "decision": YES, "decided_by": ""}) for key in copies])
                back["copies"] = len(copies)
                screening.rescreen(self.ledger, self.job.screen, elsevier_ok=self.elsevier is not None,
                                   wiley_ok=self.wiley is not None, keep_hand=True, final=True, statuses=(REJECTED,),
                                   progress=lambda done, total: self._progress("screen", done, total))
                if self.job.screen.approve_rejected:
                    self.ledger.approve_rejected(self.job.screen.propose_closed, screening.REJECTED_BUT_KEPT)
                left = set(self.ledger.keys(REJECTED))
                back[REJECTED] = len(rejected - left - set(copies))
                back["rejected_left"] = len(rejected & left)
        finally:  # stopped halfway too: the list's old decisions would otherwise be taken for a person's
            self.ledger.write_review(self.review_path)
        logging.info(f"Back in line for the next download: {back[FAILED]:,} failed, {back[CLOSED]:,} closed and "
                     f"{back[REJECTED]:,} rejected paper(s), and {back['copies']:,} second cop(ies) of papers that could not "
                     f"be had. {back['rejected_left']:,} rejected paper(s) stay out.")
        self.write_hand_list()
        self.write_status()
        return back

    @staticmethod
    def _is_copy(candidate: Paper) -> bool:
        """A second copy, tried only when its paper cannot be had (one a person said yes to is a paper like another)."""
        return bool(copy_of(candidate.flags)) and candidate.decided_by != "hand"

    def _settle_copies(self, candidate: Candidate) -> None:
        """A paper downloaded: its other copies in line — or the paper it is a copy of — are not wanted any more, and are
        filed as copies of this one."""
        first = copy_of(candidate.flags) or candidate.key
        if first not in self._copies:
            return
        rest = lambda c: [flag for flag in c.flags if not flag.startswith("duplicate-of:")]  # noqa: E731
        others = [c for c in map(self.ledger.get, ({first} | self._copies[first]) - {candidate.key})
                  if c is not None and c.decided_by != "hand" and c.status in (SCREENED, APPROVED, FAILED, CLOSED)]
        for other in others:
            self.watcher.done(DOWNLOAD, other.key)
            self.ledger.update(other.key, status=REJECTED, decision=NO, decided_by="", error="",
                               flags=[*rest(other), f"duplicate-of:{candidate.key}"])
            self._tried.discard(other.key)
        if copy_of(candidate.flags):
            self.ledger.update(candidate.key, flags=rest(candidate))
        self._settled = self._settled or bool(others)
        self._withdrawn = self._withdrawn | {other.key for other in others}  # (a new set: total_now counts again)

    def rescreen(self, keep_hand: bool = False) -> Dict[str, int]:
        """Decides again, with the job's screening settings of now, the papers not downloaded yet (screening.rescreen),
        and writes the review list the download reads. `keep_hand`: a yes or no set by hand stays. Returns the counts
        of screening.rescreen."""
        counts = screening.rescreen(self.ledger, self.job.screen, elsevier_ok=self.elsevier is not None,
                                    wiley_ok=self.wiley is not None,
                                    progress=lambda done, total: self._progress("screen", done, total),
                                    keep_hand=keep_hand)
        self.keep_decisions()  # decided with the settings of now
        learn.refresh(self.ledger)
        self.ledger.write_review(self.review_path)
        logging.info(f"Re-screened {counts['rescored']:,} paper(s) not downloaded yet with the job's settings: "
                     f"{counts['proposed']:,} newly proposed, {counts['dropped']:,} no longer proposed.")
        self.log_pipeline()
        return counts

    # ------------------------------------------------------------------
    # 3. Fetch
    # ------------------------------------------------------------------
    def _record(self, candidate: Candidate, outcome: Outcome, later: bool = False) -> str:
        """Files how a paper's download ended; returns its status ("waiting" when a site refused). When it was tried, and
        how many tries in a row brought nothing, order the missed papers of the next download (retry.py)."""
        cut = bool(outcome.later) and outcome.status != DOWNLOADED  # stopped before a site's turn: not a whole try
        self.ledger.update(candidate.key, tried_at=_utc_now(),
                           misses=0 if outcome.status == DOWNLOADED else candidate.misses + (not cut and not later))
        if outcome.later and outcome.status != DOWNLOADED:
            # Set aside for a site that asked for time, and the download stopped before that site's turn: kept on the
            # watcher's list, so the next download asks that site first. The try does not count against the paper.
            hosts = ", ".join(sorted({_host(option.url) for option in outcome.later}))
            self.watcher.defer(DOWNLOAD, candidate.key, "", hosts)
            self.ledger.update(candidate.key, status=FAILED, error=(
                f"waiting: the download was stopped before {hosts} (which asked for time) was asked — the next "
                f"download asks it first. Tried before: {', '.join(outcome.tried) or 'nothing else'}")[:500])
            self.watcher.fetched(candidate.key, FAILED, refused=True, later=later)
            return "waiting"
        if outcome.refused and outcome.status != DOWNLOADED and set(outcome.refused) <= SUPPLEMENTARY_LOOKUPS:
            # Only a supplementary lookup said "not now": the paper is filed with what the others answered (on the
            # hand list with its real reason), not held for the rounds. The try does not count against it, and the
            # next download asks the lookup again.
            self.watcher.done(DOWNLOAD, candidate.key)
            others = [name for name in outcome.refused if name != openalex_files.SERVICE]
            note = f"not checked: {', '.join(others)} refused (too many requests) — asked again next download" if others else ""
            if len(others) < len(outcome.refused):  # said first: it is what the paper waits for
                error = "; ".join(part for part in (openalex_files.HELD_MARK, outcome.error, note) if part)
            else:
                error = f"{outcome.error}; {note}" if outcome.error else note
            self.ledger.update(candidate.key, status=FAILED, error=error[:500])
            self.watcher.fetched(candidate.key, FAILED, refused=False, later=later)
            return FAILED
        if outcome.skipped and not outcome.refused and outcome.status != DOWNLOADED:
            # Lookups left alone for a few minutes (they kept failing) were not asked: the paper was not checked
            # everywhere, yet nothing is to be had from waiting minutes for them. It is filed with what the others
            # answered (on the hand list with its real reason); the try does not count, and the next download asks.
            self.watcher.done(DOWNLOAD, candidate.key)
            note = f"not checked: {', '.join(outcome.skipped)} (left alone for a few minutes) — asked again next download"
            self.ledger.update(candidate.key, status=FAILED,
                               error=(f"{outcome.error}; {note}" if outcome.error else note)[:500])
            self.watcher.fetched(candidate.key, FAILED, refused=False, later=later)
            return FAILED
        if outcome.refused and outcome.status != DOWNLOADED:
            services = ", ".join(outcome.refused)
            tries = self.watcher.defer(DOWNLOAD, candidate.key, "", services)
            if tries <= MAX_WATCH_TRIES:  # not an answer: the try does not count against the paper
                self.ledger.update(candidate.key, status=FAILED, error=(
                    f"waiting: {services} refused (too many requests, busy or no answer) — the watcher checks it "
                    f"again later. {outcome.error}")[:500])
                self.watcher.fetched(candidate.key, FAILED, refused=True, later=later)
                return "waiting"
            logging.info(f"{candidate.key}: refused {tries} times by {services} — counted as a failed try.")
        self.watcher.done(DOWNLOAD, candidate.key)
        attempts = candidate.attempts + 1
        if outcome.status == DOWNLOADED:
            self.ledger.update(candidate.key, status=DOWNLOADED, file=outcome.file, sha256=outcome.sha256,
                               source_used=outcome.service, source_url=outcome.url,
                               license=outcome.license or candidate.license, error="", attempts=attempts,
                               retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            status = DOWNLOADED
        elif outcome.status == FAILED and (NOT_ENTITLED_MARK in outcome.error or outcome.not_asked):
            # Refused for where the request came from, not for the paper — or not asked at all, its sites being
            # blocked for the run: the try does not count, and the paper is tried again by the next download
            # (from the university's network, or once the site lets programs through again, it may come).
            status = FAILED
            self.ledger.update(candidate.key, status=status, error=outcome.error)
        else:
            gave_up = outcome.status == CLOSED or attempts >= MAX_ATTEMPTS
            status = CLOSED if gave_up else FAILED
            self.ledger.update(candidate.key, status=status, error=outcome.error, attempts=attempts)
        self.watcher.fetched(candidate.key, status, refused=False, later=later)
        return status

    def fetch(self, limit: "Optional[int] | Callable[[], Optional[int]]" = None, stop_event: Optional[threading.Event] = None,
              retry_failed: "bool | Callable[[], bool]" = True,
              progress_callback: Optional[Callable[[Candidate, Outcome, int, int], None]] = None) -> Dict[str, int]:
        """Takes the review list's decisions, then fetches the papers earlier downloads missed — those the watcher was
        waiting for first — and every approved paper never tried (retry.line). The papers a site refused are
        checked again in the watcher's rounds. Returns how the fetched papers ended — downloaded,
        closed (no legal copy), failed, waiting (still refused). `progress_callback` (optional) is
        called after each paper as `callback(candidate, outcome, done, total)`. `limit`: the most papers downloaded, or
        a function read as each paper starts (the window's “Download at most”, changed during the download).
        `retry_failed`: whether the papers missed earlier (failed, or without a copy) are tried again, or a function read
        as each paper starts (the window's box, ticked or unticked during the download)."""
        self._retry_failed = retry_failed if callable(retry_failed) else lambda: retry_failed
        safefile.try_writing(self.pdfs)  # before the first paper is asked for: none could be saved
        self.watcher.start(DOWNLOAD)
        self.run_id = datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # the run each line of download_log.csv belongs to
        decided = self.ledger.apply_decisions(self.review_path)
        logging.info(f"Review list: {decided['approved']} approved, {decided['rejected']} rejected, "
                     f"{decided['waiting']} still waiting for a decision.")
        self._tried = set()
        self._started_with = {}
        self._copies, self._settled = {}, False
        self._withdrawn = set()
        self.follow_keys()
        self._decided_for = (*self._decision_settings()[:-1], frozenset())
        self.decide(final=True)  # the settings changed since the last search hold: papers are let in, or left out
        self.reopen_gained()
        self.gather_pdfs()
        taken = self.taken_in = by_hand.take_in(self.folder, self.ledger, self.hand_list_path)
        if taken:
            logging.info(f"By hand: {taken} PDF(s) of {self.by_hand_folder} taken in, with their source recorded.")
        self._mark_extracted()  # a PDF extracted already is never downloaded again, even once deleted
        self._delete_damaged()
        self.deleted_pdfs()
        self.reopen_held()
        had = self.ledger.listed(DOWNLOADED, EXTRACTED)
        for candidate in had[:FETCHED_NAMED]:
            logging.info(f"Already fetched: {candidate.key} ({candidate.file or 'in the folder'}) — skipped.")
        if len(had) > FETCHED_NAMED:  # tens of thousands of lines said no more, in the log and in the window
            logging.info(f"{len(had) - FETCHED_NAMED:,} more paper(s) fetched already are skipped.")
        del had
        cap = limit if callable(limit) else None
        todo = self._line(cap() if cap is not None else limit)
        if limit is not None and cap is None:
            todo = todo[:limit]
        self.elsewhere = self._elsewhere(todo)
        self.email_problem = ""
        self.not_entitled = 0  # papers a publisher refused: the subscription is not reached from here
        self.blocks = SiteBlocks()  # the sites that refuse programs (HTTP 403), left alone for the rest of this run
        self.down: set = set()  # the services that did not answer at all this run
        self.waiting_keys: set = set()  # the papers of this download still refused by a busy site at its end
        if not todo:
            logging.info("Nothing to fetch.")
            self.fetch_xml(stop_event)
            self.write_hand_list()
            self.write_status()
            return {DOWNLOADED: 0, CLOSED: 0, FAILED: 0, "waiting": 0}
        logging.info(f"Fetching {len(todo)} paper(s) into {self.pdfs} ...")
        tried = self._tried = {c.key for c in todo}
        self._joining = self._started_papers = 0
        rounds = 0

        def fetch_joined() -> None:
            """The papers approved during the download, or missed earlier and wanted now (a setting changed): downloaded
            too, until none is left."""
            while not (stop_event is not None and stop_event.is_set()):
                if isinstance(stop_event, runcontrol.RunControl):
                    stop_event.look(force=True)  # settings saved as the last papers ended hold too
                self.follow_decisions()
                more = [c for c in self._in_line() if c.key not in tried
                        and (c.status == APPROVED or not self._left_out(c))]
                if limit is not None and cap is None:
                    more = more[:max(0, limit - len(tried))]
                self._joining = 0
                if not more:
                    return
                before = len(tried)  # (a paper passed over, then let in again, is in `more`)
                tried.update(c.key for c in more)
                self.elsewhere = self._elsewhere(more)
                self._fetch_batch(more, stop_event, progress_callback, cap=cap, before=before)
        try:
            self._fetch_batch(todo, stop_event, progress_callback, cap=cap)
            fetch_joined()
            # The papers a busy service refused ("too many requests"): tried again at the end, after a pause that
            # grows round by round, one after another and spaced, at the pace the services asked for.
            for number, minutes in enumerate(ROUNDS_MINUTES, 1):
                if stop_event is not None and stop_event.is_set():
                    break
                pending = [row for row in self.watcher.pending(DOWNLOAD) if row["item"] in tried]
                worth = worth_waiting(pending, self.down)
                waiting = [row["item"] for row in worth]
                if not waiting:
                    if pending:
                        self.notice(f"{len(pending)} paper(s) wait only on services that did not answer at all "
                                    f"({', '.join(sorted(self.down))}): the next “3 · Download” tries them first.")
                    break
                spacing = self.later_spacing()
                room = max(1, int(LATER_ROUND_SECONDS // spacing))
                if len(waiting) > room:  # a round never runs for hours: the least-tried first, the rest next download
                    tries = {row["item"]: int(row.get("tries") or 0) for row in worth}
                    waiting = sorted(waiting, key=lambda key: tries.get(key, 0))[:room]
                    self.notice(f"{len(worth) - room} paper(s) left for the next “3 · Download”: at {spacing:g} s apart, "
                                f"only {room} fit in this round's {LATER_ROUND_SECONDS // 60} minutes.")
                slowed = self.client.slowed()
                asked = ("Asked to slow down: " + ", ".join(f"{host} (one request every {seconds:g} s)"
                                                             for host, seconds in sorted(slowed.items())) + ". "
                         if slowed else "")
                self.notice(f"{len(waiting)} paper(s) not downloaded yet: {refusers(worth)} refused them (too many "
                            f"requests, or busy). {asked}They are tried again at the end of this download, one after "
                            f"another, {spacing:g} s apart — round {number} of {len(ROUNDS_MINUTES)}, in {minutes:g} min.")
                self.watcher.wait(minutes, f"{len(waiting)} DOI(s)", number)
                again = [c for c in (self.ledger.get(key) for key in waiting) if c is not None and c.status != REJECTED]
                self._fetch_batch(again, stop_event, progress_callback, later=True, spacing=spacing)
                fetch_joined()  # a setting changed during the wait
                rounds = number
            still = [row for row in self.watcher.pending(DOWNLOAD) if row["item"] in tried]
            if rounds and still:
                self.notice(f"{len(still)} paper(s) still refused by {refusers(still)} after {rounds} round(s) at the end "
                            "of this download: they are among the papers not downloaded (“Site busy or not answering”), "
                            "and the next “3 · Download” tries them first.")
            elif rounds:
                self.notice("The papers a busy service refused were tried again at the end of this download: none is "
                            "left waiting.")
        except runcontrol.StepStopped:
            logging.info("Stopped — every paper that ended is saved in the ledger (what was downloaded is kept); the "
                         "papers set aside for a busy site, and those the watcher was waiting for, stay on its list "
                         "and the next “3 · Download” asks them first; the papers not started yet are next.")
        if self._settled:  # its old yes for the copies set aside would be taken for a person's by the next download
            self.ledger.write_review(self.review_path)
        self.fetch_xml(stop_event)
        t = self.watcher.tally
        self.waiting_keys = {row["item"] for row in self.watcher.pending(DOWNLOAD)} & tried
        results = {DOWNLOADED: len(t.downloaded & tried), CLOSED: len(t.no_copy & tried), FAILED: len(t.failed & tried),
                   "waiting": len(self.waiting_keys)}
        missed = results[CLOSED] + results[FAILED]
        if self.email_problem:
            logging.warning(email_advice(self.job.email(), self.email_problem, bool(self.job.contact_email))
                            .replace("\n\n", " "))
        elif missed:
            logging.info(f"{missed} paper(s) without a legal copy found. " + NOT_FOUND_ADVICE.replace("\n", " "))
        if self.not_entitled:
            logging.warning(NOT_ENTITLED_ADVICE.format(n=self.not_entitled))
        self.write_hand_list()
        self.write_status()
        self.log_report()
        self.log_pipeline()
        return results

    def _in_line(self) -> List[Listed]:
        """The papers a download takes now: those approved and, unless the user leaves them alone, those missed earlier."""
        statuses = (APPROVED, FAILED, CLOSED) if self._retry_failed() else (APPROVED,)
        return [c for c in self.ledger.listed(*statuses) if retry.wanted(c)]

    def _line(self, most: Optional[int]) -> List[Listed]:
        """The papers of the download that starts, in the order it takes them (retry.line): those earlier downloads
        missed first. `most`: how many papers it may take."""
        papers = self._without_copies_had(self._in_line())
        waiting = {row["item"] for row in self.watcher.pending(DOWNLOAD)}
        line = retry.line(papers, waiting, most)
        if line["first"]:
            busy = sum(c.key in waiting for c in line["first"])
            self.notice(f"{len(line['first']):,} paper(s) missed by earlier downloads are tried again first"
                        + (f" ({busy:,} of them were waiting for a busy site)" if busy else "")
                        + (f", then {len(line['new']):,} never tried" if line["new"] else "")
                        + (f", then {len(line['after']):,} missed again and again lately, or without a legal copy so far"
                           if line["after"] else "") + ".")
        return line["first"] + line["new"] + line["after"]

    def _without_copies_had(self, todo: List[Listed]) -> List[Listed]:
        """The papers to fetch, without the second copies whose paper came in meanwhile (by hand, say)."""
        had = set(self.ledger.keys(DOWNLOADED, EXTRACTED)) if any(map(self._is_copy, todo)) else set()
        out = {c.key for c in todo if self._is_copy(c) and copy_of(c.flags) in had}
        self.ledger.update_many([(key, {"status": REJECTED, "decision": NO, "error": ""}) for key in out])
        if out:
            self.ledger.write_review(self.review_path)
        return [c for c in todo if c.key not in out]

    def _elsewhere(self, todo: List[Listed]):
        """What the other jobs and databases of the main folder know of the papers to fetch (elsewhere.py), said in
        the log: those another job has a PDF of are copied, not downloaded; those another job extracted whose PDF is
        gone are downloaded for this job. None when it cannot be read (every paper is then downloaded)."""
        if not todo:
            return None
        from mme.web.averageScrap.elsewhere import Elsewhere
        try:
            elsewhere = Elsewhere(self.folder, self.output_dir)
        except Exception as error:  # what the other jobs know must never stop a download
            logging.info(f"What the other jobs of the main folder hold could not be read: {error}")
            return None
        copies = [c for c in todo if elsewhere.copy_of(c.key)]
        copied = {c.key for c in copies}
        gone = [c for c in todo if c.key not in copied and elsewhere.extracted_by(c.key)]
        if copies:
            folders = sorted({elsewhere.copy_of(c.key).where for c in copies})
            self.notice(f"{len(copies)} of the papers to fetch are in the folder of another job "
                        f"({', '.join(folders)}): copied from there with their source, not downloaded again.")
        if gone:
            where = sorted({w for c in gone for w in elsewhere.extracted_by(c.key)})
            self.notice(f"{len(gone)} of the papers to fetch were extracted already by {', '.join(where)}, but no PDF "
                        "of them is left there: downloaded again for this job's database.")
        return elsewhere

    def fetch_xml(self, stop_event: Optional[threading.Event] = None) -> int:
        """The publisher's XML of the open-access papers (fulltext_xml.py), when the job wants it: those whose PDF is in
        the folder and, with fetch.xml_database, those of the database whose PDF was deleted. A paper with values
        checked by hand is left out: it is not read again."""
        def wanted() -> bool:
            return self.job.fetch.xml
        if not wanted() or (stop_event is not None and stop_event.is_set()):
            return 0
        from mme.extraction.fulltext import checked_by_hand
        try:
            papers = {download_log.file_of(c): c.doi for c in self.ledger.listed(DOWNLOADED, EXTRACTED) if c.doi}
            path, checked = os.path.join(self.output_dir, "papers.csv"), set()
            if self.output_dir and os.path.exists(path):
                known, by_hand_checked = read_table(path), checked_by_hand(self.output_dir)
                if {"filename", "doi", "paper_id"} <= set(known.columns):
                    papers.update({f: d for f, d in zip(known["filename"], known["doi"]) if str(d).startswith("10.")})
                    checked = set(known.loc[known["paper_id"].isin(by_hand_checked), "filename"])
            there = set(os.listdir(self.pdfs))
            papers = {f: d for f, d in papers.items()
                      if f not in checked and (f in there or (self.job.fetch.xml_database and f.lower().endswith(".pdf")))}
            return fulltext_xml.fetch(self.client, self.folder, papers, stop_event, wanted, self.notice)
        except Exception as error:  # an extra: it never fails the download
            logging.warning(f"The publisher's XML could not be fetched: {type(error).__name__}: {error}")
            return 0

    def notice(self, text: str) -> None:
        """What the download says of the papers a busy service refused: in the log, and in a line of the window."""
        logging.info(text)
        if self.on_notice is not None:
            try:
                self.on_notice(text)
            except Exception as error:  # what shows it must not stop the download
                logging.debug(f"on_notice raised: {error}")

    def later_spacing(self) -> float:
        """The seconds between two papers tried again at the end: the slowest pace a service asked for this run."""
        return max([LATER_SPACING, *self.client.slowed().values()])

    @property
    def hand_list_path(self) -> str:
        return os.path.join(self.folder, HAND_LIST)

    def reopen_held(self) -> int:
        """The papers given up on (no legal copy found) that OpenAlex has a PDF of go back to approved: they were filed
        before it was a download source, or before it had their file. Asked REOPEN_BATCH DOIs at a time, once in 30
        days (as a keyword search), when today's free budget covers it. Returns how many go back."""
        if "openalexpdf" not in self.job.fetch.sources or not openalex_files.key() or self.ledger.searched(REOPENED, 1):
            return 0
        closed = {c.doi: c.key for c in self.ledger.listed(CLOSED) if c.doi and not set(c.doi) & set(",|")}
        if not closed:
            return 0
        dois = list(closed)
        batches = [dois[i:i + REOPEN_BATCH] for i in range(0, len(dois), REOPEN_BATCH)]
        if not openalex_files.FreeBudget(self.client, openalex_files.key()).covers(len(batches) * openalex_files.LIST_COST):
            return 0  # the next download asks
        again = 0
        for batch in batches:
            runcontrol.check()
            try:
                answer = self.client.get_json(OPENALEX_WORKS, params={
                    "filter": f"doi:{'|'.join(batch)},has_content.pdf:true,open_access.is_oa:true", "select": "doi",
                    "per-page": 100, "api_key": openalex_files.key()})
                held = {normalize_doi(work.get("doi") or "") for work in answer.get("results") or []}
            except (HttpError, requests.RequestException, ValueError, AttributeError) as error:
                logging.info(f"OpenAlex could not be asked which of the papers given up on it holds: {type(error).__name__}.")
                return again
            for doi in held & set(batch):
                self.ledger.update(closed[doi], **BACK_IN_LINE)
                again += 1
        self.ledger.mark_searched(REOPENED, 1)
        if again:
            logging.info(f"{again:,} of the {len(closed):,} paper(s) no copy was found of are among OpenAlex's own PDFs: "
                         "they are tried again.")
        return again

    def _delete_damaged(self) -> None:
        """The damaged PDFs this job downloaded go (mme/extraction/filestatus.py), so that they are downloaded again."""
        from mme.extraction import filestatus
        try:
            filestatus.delete_damaged(self.output_dir, self.pdfs)
        except Exception as error:  # a file that cannot go must never stop a download
            logging.warning(f"The damaged PDFs could not be deleted: {error}")

    def deleted_pdfs(self) -> int:
        """The downloaded papers whose PDF was deleted from the papers folder before it was extracted (a damaged one,
        say, that extraction_status.csv pointed out) are downloaded again: back to approved, their tries counted
        afresh. The papers already extracted are not: their values are in the database. Returns how many go back."""
        again = 0
        for c in self.ledger.listed(DOWNLOADED):
            if os.path.isfile(pdf_at(self.folder, download_log.file_of(c))):
                continue
            self.ledger.update(c.key, **BACK_IN_LINE, file="", sha256="", source_used="", source_url="", retrieved_at="",
                               tried_at=_utc_now())
            again += 1
        if again:
            logging.info(f"{again} downloaded paper(s) whose PDF was deleted from {self.pdfs} before it was "
                         "extracted (damaged, say): they are downloaded again.")
        gone = sum(not os.path.isfile(pdf_at(self.folder, download_log.file_of(c)))
                   for c in self.ledger.listed(EXTRACTED))
        if gone:
            logging.info(f"{gone} extracted paper(s) whose PDF was deleted: their values are in the database — not "
                         "downloaded again.")
        return again

    @property
    def status_path(self) -> str:
        return os.path.join(self.folder, download_log.STATUS_NAME)

    def write_status(self) -> Dict[str, int]:
        """Writes download_status.csv in the papers folder: where every paper to download stands now
        (download_log.write_status). A file that cannot be written is said, not fatal."""
        try:
            counts = download_log.write_status(self.folder, self.ledger, self.output_dir)
        except Exception as error:
            logging.warning(f"The download status could not be written to {self.status_path}: {error}")
            return {}
        if counts:
            logging.info("Every paper's download: " + ", ".join(
                f"{counts[s]} {s}" for s in download_log.STATUS_ORDER if counts.get(s)) + f" — in {self.status_path}.")
        return counts

    def write_hand_list(self) -> int:
        """Writes every paper the downloads could not get (HAND_LIST, in the papers folder): its link, why it was
        missed and what can be done (by_hand.missed_rows). A PDF saved from the link into the by_hand folder,
        under any name, is taken in by the next download with its source recorded. A paper whose PDF is in the
        folder already is left out, so the list shrinks as the PDFs come in. Returns how many papers it lists
        (0: the file is removed)."""
        rows = by_hand.missed_rows(self.folder, self.ledger)
        try:
            by_hand.write_hand_list(self.hand_list_path, rows)
        except OSError as error:  # open in Excel (Windows), a full disk: said, the downloads are not lost for it
            logging.warning(f"The list of the papers to get by hand could not be written: {error}")
            return len(rows)
        if rows:
            counts = Counter(row["reason"] for row in rows)
            logging.info(f"{len(rows)} paper(s) not downloaded automatically — "
                         + ", ".join(f"{n} {reason.lower()}" for reason, n in counts.most_common())
                         + f". The list, with each paper's link and what to do: {self.hand_list_path}. A PDF saved "
                         f"into {self.by_hand_folder} (any name) is taken in by the next “3 · Download”, its source recorded.")
        return len(rows)

    def log_report(self) -> None:
        """The watcher's report, in the log: what was checked this run and in total, what still waits."""
        for line in self.watcher.report():
            logging.info(line)

    def pipeline(self) -> str:
        """Where the whole pipeline stands (every run together), in one line (pipeline_text)."""
        return pipeline_text(pipeline_counts(self.ledger))

    def log_pipeline(self) -> None:
        try:
            logging.info(self.pipeline())
        except Exception as error:  # a count must not stop a step
            logging.debug(f"The pipeline could not be counted: {error}")

    def _fetch_batch(self, todo: List[Paper], stop_event: Optional[threading.Event],
                     progress_callback: Optional[Callable[[Candidate, Outcome, int, int], None]],
                     later: bool = False, spacing: float = 0.0,
                     cap: Optional[Callable[[], Optional[int]]] = None, before: int = 0) -> int:
        """Downloads these papers with a new resolver (a service left alone in an earlier round is asked again):
        in parallel, or — `spacing` given, for the papers tried again at the end — one after another, `spacing`
        seconds apart (a Pause holds the wait, a Stop ends it). `before`: the papers this download took before these.
        The line holds the papers as a list needs them; each is read whole from the ledger as its turn comes, and
        IN_LINE at most are handed to the threads. Returns how many ended without a copy."""
        # The sources, the largest PDF and the downloads at once are read for each paper: changed during the download,
        # they hold for the next papers (the job's list itself is handed on, so a source ticked or not is followed).
        resolver = Resolver(self.client, self.job.fetch.sources, self.job.email(), self.elsevier, self.wiley)
        self._resolver = resolver
        if self.blocks is None:
            self.blocks = SiteBlocks()
        downloader = Downloader(self.pdfs, self.client, resolver, lambda: self.job.fetch.max_pdf_mb, blocks=self.blocks,
                                elsewhere=getattr(self, "elsewhere", None))
        missed = 0
        for c in filter(self._is_copy, todo):
            self._copies.setdefault(copy_of(c.flags), set()).add(c.key)

        def ask_ahead(papers: List[Paper]) -> None:
            """Semantic Scholar asked about these papers at once (500 a request), not paper by paper."""
            try:
                resolver.prefetch(papers)
            except runcontrol.StepStopped:
                raise
            except Exception as error:  # a prefetch that fails leaves the lookups to be made one by one
                logging.info(f"Semantic Scholar could not be asked ahead: {error}")

        count_lock = threading.Lock()
        line = {c.key: c for c in todo}  # the papers not filed yet
        passed = 0  # those left out, as their turn came or while they were under way
        done = 0    # those filed
        leaving: set = set()  # those of the line that will be left out, with the settings `leaving_with`
        leaving_with: object = None

        def total_now() -> int:
            """The papers this batch takes, with the settings of now: those of the line that they leave out are not
            counted, though their turn has not come, or their download has not ended (either may come after the last
            paper downloaded)."""
            nonlocal leaving, leaving_with
            if not (stop_event is not None and stop_event.is_set()):
                self.follow_decisions()
            with count_lock:
                now = (self._withdrawn, self.job.screen.approve_rejected)
                if leaving_with is None or leaving_with[0] is not now[0] or leaving_with[1] != now[1]:
                    leaving, leaving_with = {key for key, c in line.items() if self._left_out(c)}, now
                return len(todo) - passed - len(leaving)

        def leaves_line(key: str, out: bool) -> None:
            nonlocal passed
            with count_lock:
                line.pop(key, None)
                leaving.discard(key)
                passed += out

        def finish(paper: Paper, outcome: Optional[Outcome]) -> None:
            nonlocal missed, done
            if outcome is None:
                return
            if outcome.status != DOWNLOADED and NOT_ENTITLED_MARK in outcome.error:
                self.not_entitled = getattr(self, "not_entitled", 0) + 1
            with self._deciding:
                candidate = self.ledger.get(paper.key) or paper
                if outcome.status != DOWNLOADED and candidate.status == REJECTED:
                    # Rejected while it was under way (a setting changed): not a failed download, and not counted.
                    leaves_line(paper.key, True)
                    self._tried.discard(paper.key)  # let in again during this download, it is taken then
                    return
                leaves_line(paper.key, False)
                done += 1
                status = self._record(candidate, outcome, later)
                if status == DOWNLOADED:
                    self._settle_copies(candidate)
                if status in (CLOSED, FAILED) and self._missed_a_way(candidate, outcome.error):
                    self.ledger.update(candidate.key, **BACK_IN_LINE)
                    self._tried.discard(candidate.key)  # joins the download under way again (fetch_joined)
                    self._joining += 1
                self._started_with.pop(candidate.key, None)
            missed += status in (CLOSED, FAILED)
            try:  # the paper's line in download_log.csv: what came of it, from where or why not, what to do
                recorded = self.ledger.get(candidate.key) or candidate
                download_log.add(self.folder, download_log.entry(recorded, getattr(self, "run_id", "")))
            except Exception as error:  # the record must not stop the download
                logging.warning(f"download_log.csv could not be written: {error}")
            detail = (f"copied from {outcome.copied_from} (downloaded there via {outcome.service or 'a known source'})"
                      if outcome.status == DOWNLOADED and outcome.copied_from else
                      f"via {outcome.service}" if outcome.status == DOWNLOADED else
                      "set aside for a site that asked for time — stopped before its turn, asked first next download"
                      if outcome.later else
                      f"refused by {', '.join(outcome.refused)} — tried again at the end of this download"
                      if status == "waiting" else outcome.error[:120])
            total = before + total_now() + (0 if later else self._joining)
            logging.info(f"[{before + done}/{total}] {status}: {candidate.key} {detail}")
            if progress_callback is not None:
                try:
                    most = cap() if cap is not None else None  # “Download at most” as it is now
                    progress_callback(candidate, outcome, before + done, total if most is None else min(most, total))
                except Exception as error:  # what shows the progress must not stop the run
                    logging.warning(f"progress_callback raised for {candidate.key}: {error}")

        throttle = livesettings.Throttle(lambda: self.job.fetch.workers, wait=lambda: runcontrol.check(stop_event))

        def take(candidate: Paper, *resume: Outcome) -> Optional[Outcome]:
            runcontrol.check(stop_event)  # its turn came: the settings as they are now
            self.follow_decisions()
            left_alone = (candidate.status in (FAILED, CLOSED) and not later and not resume and not self._retry_failed())
            if left_alone or self._left_out(candidate):
                leaves_line(candidate.key, True)
                with count_lock:
                    self._started_papers -= cap is not None and not resume
                    self._tried.discard(candidate.key)  # let in again during this download, it is taken then
                return None
            self._starts(candidate)
            return downloader.fetch(self.ledger.get(candidate.key) or candidate, *resume)

        def run(candidate: Paper, resume: Optional[Outcome] = None) -> Optional[Outcome]:
            if cap is not None and resume is None:  # “Download at most”, read as each paper starts
                with count_lock:
                    most = cap()
                    if most is not None and self._started_papers >= most:
                        return None  # over the most asked for now: left for the next download
                    self._started_papers += 1
            try:
                return runcontrol.task(stop_event, livesettings.wrap(throttle, take), candidate,
                                       *([resume] if resume is not None else []))()
            except runcontrol.StepStopped:  # stopped while it was under way: tried again next run
                raise
            except Exception as error:  # one bad paper must not stop a long run
                if crashlog.disk_full(error):  # every other paper would fail the same way: said once, none is given up
                    raise
                return Outcome(candidate.key, FAILED, error=f"{type(error).__name__}: {error}")

        stopped = lambda: stop_event is not None and stop_event.is_set()  # noqa: E731
        if spacing:
            ask_ahead([] if stopped() else todo)
            for number, candidate in enumerate(todo):
                if number:
                    self.client.pause(spacing)
                if stopped():
                    break
                outcome = run(candidate)
                if outcome is not None and outcome.later:  # one paper at a time already: its site's turn is waited
                    try:
                        outcome = run(candidate, outcome)
                    except runcontrol.StepStopped:  # stopped before the site's turn: kept for the next download
                        finish(candidate, outcome)
                        raise
                finish(candidate, outcome)
        else:
            aside: List[Tuple[Paper, Outcome]] = []  # papers whose sites wanted time: taken up at the end

            def in_turn(papers: List[Paper]) -> Iterator[Tuple[Paper, None]]:
                """The papers of the line, Semantic Scholar asked about the next ones as their turn comes: not about a
                hundred thousand before the first is downloaded, nor about those over “Download at most”."""
                for start in range(0, len(papers), S2_BATCH_SIZE):
                    some = papers[start:start + S2_BATCH_SIZE]
                    most = cap() if cap is not None else None
                    if most is not None and self._started_papers >= most:
                        return  # the others are left for the next download
                    ask_ahead(some if most is None else some[:most - self._started_papers])
                    yield from ((c, None) for c in some)

            def drain(papers: Iterable[Tuple[Paper, Optional[Outcome]]]) -> bool:
                """Downloads these papers and files them as they end; False when a stop was asked. On a stop, the papers not started are
                cancelled, and those under way are still waited for (moments: they stop at their next check), so
                that a PDF that came in meanwhile is filed as downloaded. A paper set aside for a site that asked for
                time is filed as waiting — on the watcher's list, asked first by the next download — not lost."""
                futures: Dict[Future, Tuple[Paper, Optional[Outcome]]] = {}
                try:
                    return filed(iter(papers), futures)
                except BaseException:
                    # Filing a paper failed (the ledger could not be written) or another error: the papers not started
                    # are dropped at once. Left queued, every one of them was downloaded before the error was said.
                    for queued in futures:
                        queued.cancel()
                    raise

            def ended(papers: Iterator, futures: Dict[Future, Tuple[Paper, Optional[Outcome]]]) -> Iterator[Future]:
                """The papers as they end, IN_LINE of them at most handed to the threads at a time."""
                while True:
                    while len(futures) < IN_LINE and not stopped():
                        try:
                            paper = next(papers, None)
                        except runcontrol.StepStopped:  # stopped while asking ahead: those under way are still filed
                            paper = None
                        if paper is None:
                            break
                        futures[pool.submit(run, *paper)] = paper
                    if not futures:
                        return
                    yield from wait(futures, return_when=FIRST_COMPLETED).done

            def filed(papers: Iterator, futures: Dict[Future, Tuple[Paper, Optional[Outcome]]]) -> bool:
                stop_said = False
                for future in ended(papers, futures):
                    candidate, earlier = futures.pop(future)  # earlier: the outcome a resumed paper was set aside with
                    try:
                        outcome = future.result()
                    except (runcontrol.StepStopped, CancelledError):  # stopped under way or before it started
                        outcome = earlier  # a resumed paper keeps its place; a new one is tried again next run
                    if outcome is None:
                        pass  # not taken: over the most asked for, or left out by a setting changed meanwhile
                    elif outcome.later and earlier is None and not stopped():
                        aside.append((candidate, outcome))
                    else:
                        finish(candidate, outcome)
                    if stopped() and not stop_said:
                        stop_said = True
                        for pending in futures:
                            pending.cancel()
                        logging.info("Stop requested — the papers not yet started were cancelled (the next download "
                                     "goes on with them); the papers under way are filed as they end.")
                return not (stop_said or stopped())

            # As many threads as the most downloads at once allowed; the throttle lets `workers` of them work.
            with ThreadPoolExecutor(max_workers=LIMITS["workers"][1]) as pool:
                # A second copy is tried once every paper has had its turn, and only if its own was not had.
                for papers in ([c for c in todo if not self._is_copy(c)], [c for c in todo if self._is_copy(c)]):
                    if not papers or stopped():
                        continue
                    if drain(in_turn(papers)) and aside:
                        sites = Counter(_host(option.url) for _, outcome in aside for option in outcome.later)
                        logging.info(f"{len(aside)} paper(s) were left for the end of this batch: "
                                     + ", ".join(f"{host} ({n})" for host, n in sites.most_common(5))
                                     + " asked for time, so the other papers and sources went first. They are taken up "
                                     "now, each site at its own pace.")
                        # The site ready soonest first, so that no worker waits while another site could be asked.
                        resumed, aside[:] = sorted(aside, key=lambda item: min(
                            self.client.wait_for(_host(option.url)) for option in item[1].later)), []
                        line_again = iter(resumed)
                        drain(line_again)
                        aside.extend(line_again)  # stopped before their turn
                    for candidate, outcome in aside:  # set aside, and the step stopped before their sites' turn
                        finish(candidate, outcome)
                    aside.clear()
        self._resolver = None
        self.email_problem = self.email_problem or resolver.email_problem
        self.down = getattr(self, "down", set()) | resolver.down
        return missed

    # ------------------------------------------------------------------
    # 4. Extract
    # ------------------------------------------------------------------
    def extract(self, max_workers: "int | Callable[[], int]" = 4, stop_event: Optional[threading.Event] = None,
                progress_callback: Optional[Callable] = None) -> int:
        """Runs the Project 1 pipeline over the fetched PDFs, with the metadata the sources gave."""
        from mme.extraction.pipeline import NaLiXPipeline  # spaCy and the PDF models: loaded when needed, not
        # when the web window opens
        self.gather_pdfs()
        pipeline = NaLiXPipeline(
            self.pdfs, self.output_dir, provenance=read_provenance(self.pdfs),
            properties=self.job.extract.properties or None,
            origin="web", lookup=True, domain=self.job.extract.domain)
        self._pipeline = pipeline  # its properties follow the settings changed during the step (_follow_sources)
        try:
            added = pipeline.execute(max_workers=max_workers, stop_event=stop_event, progress_callback=progress_callback)
        finally:
            self._pipeline = None
            later, self._domain_later = getattr(self, "_domain_later", None), None
            if later is not None:  # changed during the extraction: the next step follows it
                self.job.extract.domain = later
        self._mark_extracted()
        self.write_status()
        return added

    def _mark_extracted(self) -> None:
        """The downloaded papers the database holds are extracted, and so are those whose PDF is a copy of one of its
        papers (read once, under the other name: deleted, the copy is not downloaded again) — unless the extraction
        found their PDF damaged (mme/extraction/filestatus.py): a damaged paper is not extracted, so that once its PDF
        is deleted the next download gets it again. A paper marked extracted before its PDF was found damaged goes back to downloaded."""
        from mme.extraction import filestatus
        path = os.path.join(self.output_dir, "papers.csv")
        try:
            known = read_table(path) if os.path.exists(path) else None
        except Exception as error:
            logging.debug(f"Could not read {path} to mark extracted papers: {error}")
            return
        done = set(known["filename"]) if known is not None and "filename" in known.columns else set()
        if done:
            try:  # the files of the database checked again: an error page saved under .pdf is damaged
                filestatus.ExtractionStatus(self.output_dir, self.pdfs).save(known)
            except Exception as error:
                logging.debug(f"The extraction status could not be brought up to date: {error}")
            ids = set(known["paper_id"]) if "paper_id" in known.columns else set()
            done |= filestatus.copies(self.output_dir, self.pdfs, done | ids, deleted=True)
        damaged = {row["file"] for row in filestatus.read(self.output_dir) if row.get("result") == filestatus.DAMAGED}
        self.ledger.update_many([(c.key, {"status": EXTRACTED}) for c in self.ledger.listed(DOWNLOADED)
                                 if c.file in done and c.file not in damaged])
        extracted = self.ledger.listed(EXTRACTED)
        back = [c.key for c in extracted if c.file in damaged]
        # A paper marked extracted that the database no longer holds (the database deleted, or emptied of it) is not
        # extracted any more: back to downloaded — extracted again while its PDF is there, downloaded again (by
        # deleted_pdfs) once it is gone. Else its values would be lost for good.
        lost = [c.key for c in extracted if c.file not in done and c.file not in damaged] if self.output_dir else []
        self.ledger.update_many([(key, {"status": DOWNLOADED}) for key in back + lost])
        if lost:
            logging.info(f"{len(lost)} paper(s) marked extracted are not in the database {path} (it was deleted, or "
                         "they were taken out of it): they count as not extracted now — extracted again while their PDF "
                         f"is in {self.pdfs}, downloaded again if it is gone.")
        if back:
            logging.info(f"{len(back)} paper(s) were taken for extracted though their PDF is damaged: they count as not "
                         f"extracted now (listed first in {filestatus.STATUS_NAME}). Once their PDF is deleted, the "
                         "next “3 · Download” gets it again.")

    # ------------------------------------------------------------------
    # The whole run
    # ------------------------------------------------------------------
    def summary(self) -> str:
        counts = self.ledger.counts()
        order = ("new", "screened", "approved", "rejected", "downloaded", "extracted", "closed", "failed")
        return ", ".join(f"{counts[s]} {s}" for s in order if counts.get(s)) or "empty"

    def run(self, start: str = "discover", approve: bool = False, limit: Optional[int] = None, workers: int = 4,
            job_path: str = "", stop_event: Optional[threading.Event] = None, refresh: bool = False) -> int:
        """See _run. The computer is kept from going to sleep while it runs (runcontrol.stay_awake)."""
        with runcontrol.stay_awake("MoukhlijMatExtract is searching, downloading and extracting papers"):
            return self._run(start, approve, limit, workers, job_path, stop_event, refresh)

    def _run(self, start: str = "discover", approve: bool = False, limit: Optional[int] = None, workers: int = 4,
             job_path: str = "", stop_event: Optional[threading.Event] = None, refresh: bool = False) -> int:
        """`start` is the first stage to run: "discover" (everything, up to the review if the job asks
        for one), "fetch" (after the review: fetch the approved papers, then extract) or "extract"."""
        if start not in STAGES:
            raise ValueError(f"unknown stage {start!r}; choose from {STAGES}")
        stopped = lambda: stop_event is not None and stop_event.is_set()  # noqa: E731
        if start == "discover":
            added = self.discover(refresh=refresh, job_path=job_path)
            self.on_step("screen")
            waiting = self.screen(approve=approve)  # what was found before a stop is scored too
            self.on_step(None)
            logging.info(f"Ledger: {self.summary()} ({added} new this run).")
            if stopped():
                return 0
            if self.job.screen.review and not approve:
                print(f"\nReview the candidates in {self.review_path} ({waiting} waiting for a decision).\n"
                      "Set the `decision` column to yes or no, save the file, then fetch what you approved:\n"
                      f"    python -m mme.web --job {job_path or '<job file>'} --stage fetch\n"
                      "(or add --yes to approve every proposal without looking).")
                return 0
        if start in ("discover", "fetch"):
            self.fetch(limit=limit, stop_event=stop_event)
            if stopped():
                return 0
        self.extract(max_workers=workers, stop_event=stop_event)
        logging.info(f"Ledger: {self.summary()}.")
        return 0
