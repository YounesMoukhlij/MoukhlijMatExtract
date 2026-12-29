# mme/web/averageScrap/ledger.py
"""The ledger: one row per paper the web project has heard of, in a small SQLite file next to the
PDFs (WebScraping/papers/ledger.sqlite). It is what makes a long run resumable — a crash, a Ctrl-C or a
second run picks up where the last one stopped and never downloads a paper twice — and what answers
"where did this file come from?". The review list (candidates.csv) is a view of it that can be
edited in a spreadsheet; `apply_decisions` reads the edits back."""

import codecs
import csv
import json
import os
import sqlite3
import threading
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Iterator, List, NamedTuple, Optional, Tuple, Union

from mme.extraction import safefile

# Lifecycle of a candidate: found -> scored -> (approved | rejected) -> (downloaded | closed | failed) -> extracted.
NEW, SCREENED, APPROVED, REJECTED, DOWNLOADED, CLOSED, FAILED, EXTRACTED = (
    "new", "screened", "approved", "rejected", "downloaded", "closed", "failed", "extracted")

YES, NO = "yes", "no"
# decided_by of a paper the screening rejected and "Download the papers the screening rejected" approved.
APPROVED_BY_SETTING = "setting"
DOI_LIST = "doi list"  # found_by of a paper taken in from the DOI list of Fetch DOIs (it has a DOI and a title only)
# A search already run in full is not run again for this many days (new papers come out; after that,
# or with --refresh, it is run again).
SEARCH_KEPT_DAYS = 30
# What a person may write in the `decision` column of the review list.
_YES_WORDS = {"yes", "y", "1", "true", "ok", "x", "approve", "approved"}
_NO_WORDS = {"no", "n", "0", "false", "reject", "rejected"}


def read_answer(text: str) -> Optional[str]:
    """A decision cell as yes, no or "" (still waiting); None when it cannot be read."""
    answer = (text or "").strip().lower()
    return YES if answer in _YES_WORDS else NO if answer in _NO_WORDS else "" if not answer else None


def copy_of(flags: List[str]) -> str:
    """The key of the paper this one is another copy of, from its flags; "" when it is none."""
    return next((flag.split(":", 1)[1] for flag in flags if flag.startswith("duplicate-of:")), "")


@dataclass
class Candidate:
    key: str
    # What the sources told us.
    doi: str = ""
    arxiv_id: str = ""
    openalex_id: str = ""
    title: str = ""
    abstract: str = ""
    abstract_from: str = ""  # the service that gave the abstract: openalex | arxiv | crossref | openaire | ...
    year: int = 0
    journal: str = ""
    publisher: str = ""
    authors: List[str] = field(default_factory=list)
    work_type: str = ""      # article | review | preprint | ...
    is_preprint: bool = False
    is_retracted: bool = False
    oa_status: str = ""      # gold | green | hybrid | bronze | diamond | closed
    oa_urls: List[str] = field(default_factory=list)  # direct links to legal copies, best first
    # Pages of repositories that hold a legal copy (the page links its PDF): a university archive, HAL,
    # a national network. Every source's are kept, also when another source found the paper first.
    copy_pages: List[str] = field(default_factory=list)
    landing_url: str = ""
    license: str = ""
    cited_by: int = 0
    found_by: List[str] = field(default_factory=list)  # "openalex: <query>"
    # The services already asked for the abstract the search record lacked (each one is asked once).
    abstract_asked: List[str] = field(default_factory=list)
    # What screening decided.
    score: float = 0.0
    why: str = ""
    flags: List[str] = field(default_factory=list)
    access: str = ""         # open | elsevier | closed: how a copy is expected to be had
    decision: str = ""       # yes | no | "" (not screened yet)
    decided_by: str = ""     # "hand": a person decided (in the window, or against the proposal in the review list)
    model_yes: float = -1.0  # learn.py: the chance of a yes a model of the decisions by hand gives (-1: none)
    status: str = NEW
    # What fetching did.
    file: str = ""
    sha256: str = ""
    source_used: str = ""    # openalex | unpaywall | arxiv | elsevier
    source_url: str = ""
    retrieved_at: str = ""
    error: str = ""
    attempts: int = 0        # the failed tries that count (retry.MAX_ATTEMPTS of them close the paper)
    # What orders the missed papers of the next download (retry.py): when a download was last tried, and how many in a
    # row ended without a PDF — those that do not count as failed tries too.
    tried_at: str = ""
    misses: int = 0


_LIST_FIELDS = {"authors", "oa_urls", "copy_pages", "found_by", "flags", "abstract_asked"}
# Set by screening and fetching, never by a source: a source finding the same paper again must not undo them.
_STATE_FIELDS = {"abstract_asked", "score", "why", "flags", "access", "decision", "decided_by", "model_yes", "status",
                 "file", "sha256",
                 "source_used", "source_url", "retrieved_at", "error", "attempts", "tried_at", "misses"}
_COLUMNS = [f.name for f in fields(Candidate)]


class Listed(NamedTuple):
    """A paper as a list of them needs it: what a table shows, what a step chooses by, without the abstract, the authors
    and the links. A list of 220,000 papers takes 0.15 GB so, and 1.6 GB as candidates: a window that keeps one, or a
    download that goes through one, keeps these, and reads the whole paper (Ledger.get) when its turn comes."""
    key: str
    doi: str = ""
    openalex_id: str = ""
    title: str = ""
    year: int = 0
    journal: str = ""
    publisher: str = ""
    is_preprint: bool = False
    is_retracted: bool = False
    score: float = 0.0
    flags: Tuple[str, ...] = ()
    access: str = ""
    decision: str = ""
    decided_by: str = ""
    model_yes: float = -1.0
    status: str = NEW
    file: str = ""
    source_used: str = ""
    error: str = ""
    attempts: int = 0
    tried_at: str = ""
    misses: int = 0


# A missed paper back in line: its tries counted afresh, and (tried_at kept) taken before the papers never tried.
BACK_IN_LINE = {"status": APPROVED, "error": "", "attempts": 0, "misses": 0}
Paper = Union[Candidate, Listed]  # for what reads only what both have
_TITLE, _FLAGS, _PREPRINT, _RETRACTED = map(Listed._fields.index, ("title", "flags", "is_preprint", "is_retracted"))


def listed(candidate: Candidate) -> Listed:
    """A candidate as a list of papers keeps it."""
    return Listed(*(tuple(value) if isinstance(value, list) else value
                    for value in (getattr(candidate, name) for name in Listed._fields)))


def _sql_type(value: Any) -> str:
    return "REAL" if isinstance(value, float) else "INTEGER" if isinstance(value, (bool, int)) else "TEXT"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _to_row(candidate: Candidate) -> Dict[str, Any]:
    row = {}
    for name in _COLUMNS:
        value = getattr(candidate, name)
        row[name] = json.dumps(value, ensure_ascii=False) if name in _LIST_FIELDS else \
            int(value) if isinstance(value, bool) else value
    return row


_KINDS: Dict[str, type] = {}  # column -> the type of its default (filled on first use)


def _from_row(row: sqlite3.Row) -> Candidate:
    if not _KINDS:
        defaults = Candidate(key="")
        _KINDS.update({name: type(getattr(defaults, name)) for name in _COLUMNS})
    values: Dict[str, Any] = {}
    for name, value in zip(row.keys(), row):
        kind = _KINDS.get(name)
        if kind is None:  # first_seen, updated: not fields of a candidate
            continue
        if value is None:
            continue  # the field's default
        if name in _LIST_FIELDS:
            values[name] = json.loads(value) if value else []
        elif kind is bool:
            values[name] = bool(value)
        elif type(value) is not kind:
            values[name] = kind(value)
        else:
            values[name] = value
    return Candidate(**values)


def abstract_basis(candidate: Candidate) -> str:
    """Where the abstract came from, in words for the review list: the service that gave it; for a
    paper filed before this was recorded, the first source that found it (the one whose record
    was kept), marked as inferred; for a paper without one, who was asked."""
    if candidate.abstract:
        if candidate.abstract_from:
            return candidate.abstract_from
        first = (candidate.found_by[0].split(":", 1)[0].strip() if candidate.found_by else "") or "the search record"
        return f"{'openalex' if first == 'list' else first} (inferred: the first source that found it)"
    if candidate.abstract_asked:
        return f"none found (asked: {', '.join(candidate.abstract_asked)})"
    return "none in the search record (not asked yet)"


# The review list shows the beginning of an abstract: some repository records give a whole text as their abstract
# (a Zenodo record: 465,682 characters), which made the list too large to open in a spreadsheet and, past the CSV
# reader's limit of 131,072 characters a cell, impossible to read back (the download stopped before its first paper).
# The ledger keeps every character, and screening reads them all.
SHOWN_ABSTRACT = 10_000


def _shown(abstract: str) -> str:
    if len(abstract) <= SHOWN_ABSTRACT:
        return abstract
    return f"{abstract[:SHOWN_ABSTRACT]} … [cut: {len(abstract):,} characters in all]"


def _no_cell_limit() -> None:
    """Lets the CSV reader take a cell of any length (LocalExtraction lifts the limit when it is loaded; said again
    here for a ledger used on its own)."""
    from mme.extraction import _no_csv_cell_limit
    _no_csv_cell_limit()


def _union(old: List[str], new: Iterable[str]) -> List[str]:
    return list(dict.fromkeys([*old, *new]))


def _merge(old: Candidate, new: Candidate) -> Candidate:
    """What two sources say about one paper, combined: the first source's value wins unless it was
    empty; lists add up; the state of the paper (screening, fetching) is never touched. An abstract
    comes with the name of the service that gave it."""
    for f in fields(Candidate):
        if f.name in _STATE_FIELDS or f.name in ("key", "abstract_from"):
            continue
        current, incoming = getattr(old, f.name), getattr(new, f.name)
        if f.name in _LIST_FIELDS:
            setattr(old, f.name, _union(current, incoming))
        elif f.name == "is_retracted":
            old.is_retracted = old.is_retracted or new.is_retracted
        elif f.name == "is_preprint":
            continue  # a property of the record that was seen first
        elif not current and incoming:
            setattr(old, f.name, incoming)
            if f.name == "abstract":
                old.abstract_from = new.abstract_from
    return old


class Ledger:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path = path
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._create()

    def _create(self) -> None:
        defaults = Candidate(key="")
        columns = ", ".join("key TEXT PRIMARY KEY" if name == "key" else
                            f"{name} {'TEXT' if name in _LIST_FIELDS else _sql_type(getattr(defaults, name))}"
                            for name in _COLUMNS)
        with self._lock, self._db:
            self._db.execute(f"CREATE TABLE IF NOT EXISTS candidates ({columns}, first_seen TEXT, updated TEXT)")
            existing = {row["name"] for row in self._db.execute("PRAGMA table_info(candidates)")}
            for name in _COLUMNS:  # a ledger written by an older version gains the new columns
                if name not in existing:
                    kind = 'TEXT' if name in _LIST_FIELDS else _sql_type(getattr(defaults, name))
                    self._db.execute(f"ALTER TABLE candidates ADD COLUMN {name} {kind}")
            if "tried_at" not in existing:  # the papers missed before it was kept: the last change of their row
                self._db.execute("UPDATE candidates SET tried_at = updated, misses = CASE status WHEN ? THEN attempts ELSE 0 "
                                 "END WHERE status IN (?, ?)", (CLOSED, CLOSED, FAILED))
            # The searches already run in full: (source, query, years, preprints) -> how deep, and when.
            # The counts of the whole pipeline, made every few seconds while a step runs, read this alone: without it each of
            # them went through every paper, abstracts and all (half a gigabyte for 220,000 papers).
            self._db.execute("CREATE INDEX IF NOT EXISTS candidates_state ON candidates (status, decision, decided_by)")
            self._db.execute("CREATE TABLE IF NOT EXISTS searches (search TEXT PRIMARY KEY, depth INTEGER, at TEXT)")
            # What the ledger remembers between runs: the settings its papers were decided with (Harvest.decide), ...
            self._db.execute("CREATE TABLE IF NOT EXISTS notes (name TEXT PRIMARY KEY, value TEXT)")
            # The watch list (mme/web/averageScrap/watcher.py): the checks a website refused — a search of
            # one keyword in one source, or the download of one DOI — to be made again later.
            self._db.execute("CREATE TABLE IF NOT EXISTS watch (kind TEXT, item TEXT, service TEXT, reason TEXT, "
                             "tries INTEGER, first_at TEXT, last_at TEXT, PRIMARY KEY (kind, item, service))")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # ------------------------------------------------------------------
    # Reading and writing candidates
    # ------------------------------------------------------------------
    def get(self, key: str) -> Optional[Candidate]:
        with self._lock:
            row = self._db.execute("SELECT * FROM candidates WHERE key = ?", (key,)).fetchone()
        return _from_row(row) if row else None

    def add(self, candidate: Candidate) -> bool:
        """Files a paper a source found; True if the ledger had not seen it before."""
        with self._lock, self._db:
            row = self._db.execute("SELECT * FROM candidates WHERE key = ?", (candidate.key,)).fetchone()
            if row is None:
                values = {**_to_row(candidate), "first_seen": _now(), "updated": _now()}
                names = ", ".join(values)
                self._db.execute(f"INSERT INTO candidates ({names}) VALUES ({', '.join('?' * len(values))})",
                                 list(values.values()))
                return True
            merged = _to_row(_merge(_from_row(row), candidate))
            self._set(candidate.key, {k: v for k, v in merged.items() if k != "key"})
            return False

    def add_new(self, candidates: List[Candidate]) -> int:
        """Files the papers the ledger has not seen, in one transaction (a list of tens of thousands
        takes seconds); those it knows are left as they are. Returns how many were new."""
        added = 0
        with self._lock, self._db:
            known = {row["key"] for row in self._db.execute("SELECT key FROM candidates")}
            for candidate in candidates:
                if candidate.key in known:
                    continue
                known.add(candidate.key)
                values = {**_to_row(candidate), "first_seen": _now(), "updated": _now()}
                self._db.execute(f"INSERT INTO candidates ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                                 list(values.values()))
                added += 1
        return added

    # ------------------------------------------------------------------
    # The searches already done
    # ------------------------------------------------------------------
    def searched(self, search: str, depth: int, max_age_days: float = SEARCH_KEPT_DAYS) -> Optional[str]:
        """When `search` was last run in full at least `depth` results deep, less than `max_age_days`
        ago ("2026-10-29"); None when it has to be run (never was, not as deep, or too long ago)."""
        with self._lock:
            row = self._db.execute("SELECT depth, at FROM searches WHERE search = ?", (search,)).fetchone()
        if row is None or (row["depth"] or 0) < depth:
            return None
        try:
            at = datetime.fromisoformat(row["at"])
        except (TypeError, ValueError):
            return None
        if (datetime.now(timezone.utc) - at).total_seconds() > max_age_days * 86400:
            return None
        return at.date().isoformat()

    # ------------------------------------------------------------------
    # The watch list
    # ------------------------------------------------------------------
    def watch_add(self, kind: str, item: str, service: str, reason: str) -> int:
        """Puts a refused check on the watch list (or counts one more refusal of it); how many times it
        has been refused so far."""
        with self._lock, self._db:
            row = self._db.execute("SELECT tries FROM watch WHERE kind = ? AND item = ? AND service = ?",
                                   (kind, item, service)).fetchone()
            tries = (row["tries"] if row else 0) + 1
            self._db.execute("INSERT OR REPLACE INTO watch (kind, item, service, reason, tries, first_at, last_at) "
                             "VALUES (?, ?, ?, ?, ?, COALESCE((SELECT first_at FROM watch WHERE kind = ? AND item = ? "
                             "AND service = ?), ?), ?)",
                             (kind, item, service, reason, tries, kind, item, service, _now(), _now()))
        return tries

    def watch_keep(self, kind: str, items: Iterable[str], service: str, reason: str) -> None:
        """Puts checks that were not made on the watch list, in one transaction. One listed already stays as it is."""
        now = _now()
        with self._lock, self._db:
            self._db.executemany("INSERT OR IGNORE INTO watch (kind, item, service, reason, tries, first_at, last_at) "
                                 "VALUES (?, ?, ?, ?, 0, ?, ?)", [(kind, item, service, reason, now, now) for item in items])

    def watch_remove(self, kind: str, item: str, service: Optional[str] = None) -> bool:
        """Takes a check off the watch list (it was made); True if it was on it."""
        with self._lock, self._db:
            if service is None:
                gone = self._db.execute("DELETE FROM watch WHERE kind = ? AND item = ?", (kind, item)).rowcount
            else:
                gone = self._db.execute("DELETE FROM watch WHERE kind = ? AND item = ? AND service = ?",
                                        (kind, item, service)).rowcount
        return gone > 0

    def watch_list(self, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        """What is on the watch list (of one kind), oldest first."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM watch" + (" WHERE kind = ?" if kind else "") + " ORDER BY first_at",
                                    (kind,) if kind else ()).fetchall()
        return [dict(row) for row in rows]

    def searched_queries(self) -> int:
        """How many different keywords some source has answered in full (any run, any source)."""
        with self._lock:
            keys = [row["search"] for row in self._db.execute("SELECT search FROM searches")]
        return len({key.split("|")[1] for key in keys if key.count("|") >= 1})

    def answered_before(self, source: str) -> bool:
        """Whether a search source ever answered a keyword in full."""
        with self._lock:
            return self._db.execute("SELECT 1 FROM searches WHERE search >= ? AND search < ? LIMIT 1",
                                    (f"{source}|", f"{source}}}")).fetchone() is not None

    def last_search(self) -> Optional[str]:
        """The day of the latest keyword search answered in full ("2026-10-29"), snowballing aside; None when the
        job was never searched."""
        with self._lock:
            row = self._db.execute("SELECT MAX(at) AS at FROM searches WHERE search LIKE '%|%' AND "
                                   "search NOT LIKE 'snowball|%'").fetchone()
        return row["at"][:10] if row and row["at"] else None

    def mark_searched(self, search: str, depth: int) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO searches (search, depth, at) VALUES (?, ?, ?)",
                             (search, depth, _now()))

    def _set(self, key: str, values: Dict[str, Any]) -> None:
        values = {**values, "updated": _now()}
        assignments = ", ".join(f"{name} = ?" for name in values)
        self._db.execute(f"UPDATE candidates SET {assignments} WHERE key = ?", [*values.values(), key])

    @staticmethod
    def _stored(changes: Dict[str, Any]) -> Dict[str, Any]:
        unknown = set(changes) - set(_COLUMNS)
        if unknown:
            raise KeyError(f"no such candidate field: {sorted(unknown)}")
        return {name: json.dumps(v, ensure_ascii=False) if name in _LIST_FIELDS else int(v) if isinstance(v, bool) else v
                for name, v in changes.items()}

    def update(self, key: str, **changes: Any) -> None:
        values = self._stored(changes)
        with self._lock, self._db:
            self._set(key, values)

    def update_many(self, changes: List[Tuple[str, Dict[str, Any]]]) -> None:
        """`update` for many papers, in one transaction."""
        self._set_many([(key, self._stored(values)) for key, values in changes])

    def batches(self, *statuses: str, size: int = 500, keys: Optional[List[str]] = None) -> Iterator[List[Candidate]]:
        """The candidates in the given statuses (every one without any), or those of `keys`, `size` at a time and in the
        order of `keys` (best score first): a ledger of any length is gone through without being held in memory. Those
        there when it begins; each batch is read as it comes."""
        keys = self.keys(*statuses) if keys is None else keys
        for start in range(0, len(keys), size):
            some = keys[start:start + size]
            with self._lock:
                rows = self._db.execute(f"SELECT * FROM candidates WHERE key IN ({', '.join('?' * len(some))})",
                                        some).fetchall()
            found = {row["key"]: row for row in rows}
            yield [_from_row(found[key]) for key in some if key in found]

    def each(self, *statuses: str, keys: Optional[List[str]] = None) -> Iterator[Candidate]:
        """The candidates of `batches`, one after another: what `all` gives, for a loop that keeps none of them."""
        for batch in self.batches(*statuses, keys=keys):
            yield from batch

    def note(self, name: str) -> Optional[str]:
        """What was noted under that name (set_note), or None."""
        with self._lock:
            row = self._db.execute("SELECT value FROM notes WHERE name = ?", (name,)).fetchone()
        return row["value"] if row else None

    def set_note(self, name: str, value: str) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO notes (name, value) VALUES (?, ?)", (name, value))

    def all(self, *statuses: str) -> List[Candidate]:
        """Every candidate (or those in the given statuses), best score first, held in memory with all it has: for a
        few of them. A loop over a whole ledger uses `each`, a list that is kept uses `listed`."""
        return list(self.each(*statuses))

    def listed(self, *statuses: str) -> List[Listed]:
        """`all`, each paper with only what a list needs of it (Listed)."""
        where, order = self._in(statuses)
        same: Dict[str, str] = {}  # one text for the thousands of papers of a journal, a status, an error
        flags: Dict[Optional[str], Tuple[str, ...]] = {None: (), "": ()}
        defaults = Listed(key="")
        papers = []
        with self._lock:
            for row in self._db.execute(f"SELECT {', '.join(Listed._fields)} FROM candidates{where}{order}", statuses):
                values = [default if value is None else value for value, default in zip(row, defaults)]
                for index, value in enumerate(values):
                    if type(value) is str and index != _TITLE:
                        values[index] = same.setdefault(value, value)
                text = row[_FLAGS]
                if text not in flags:
                    flags[text] = tuple(json.loads(text))
                values[_FLAGS] = flags[text]
                values[_PREPRINT], values[_RETRACTED] = bool(values[_PREPRINT]), bool(values[_RETRACTED])
                papers.append(Listed._make(values))
        return papers

    @staticmethod
    def _in(statuses: Tuple[str, ...]) -> Tuple[str, str]:
        """The condition and the order of a query for the candidates in these statuses (every one without any)."""
        return (f" WHERE status IN ({', '.join('?' * len(statuses))})" if statuses else "",
                " ORDER BY score DESC, year DESC, key")

    def keys(self, *statuses: str) -> List[str]:
        """The keys of the candidates in the given statuses (of every one without any), best score first (the papers
        themselves are not read)."""
        where, order = self._in(statuses)
        with self._lock:
            return [row["key"] for row in self._db.execute(f"SELECT key FROM candidates{where}{order}", statuses)]

    def without_abstract(self) -> List[str]:
        """The keys of the papers with a DOI and no abstract that are not downloaded yet, best score first."""
        with self._lock:
            return [row["key"] for row in self._db.execute(
                "SELECT key FROM candidates WHERE COALESCE(abstract, '') = '' AND COALESCE(doi, '') != '' "
                f"AND status NOT IN (?, ?){self._in(())[1]}", (DOWNLOADED, EXTRACTED))]

    def updated_since(self, since: str, *statuses: str) -> set:
        """The keys of the candidates in the given statuses changed at `since` (an ISO time) or later."""
        with self._lock:
            return {row["key"] for row in self._db.execute(
                f"SELECT key FROM candidates WHERE status IN ({', '.join('?' * len(statuses))}) AND updated >= ?",
                [*statuses, since])}

    def counts(self) -> Dict[str, int]:
        with self._lock:
            return {row["status"]: row["n"] for row in
                    self._db.execute("SELECT status, COUNT(*) AS n FROM candidates GROUP BY status")}

    def waiting_on_the_score(self, decision: str, propose_closed: bool) -> int:
        """How many papers not downloaded yet carry `decision` and would change with the relevance score turned
        around: left out ("no") or proposed ("yes") by the screening, not by a person, and not a duplicate. A no for
        a retracted paper, or for one no free copy is known for (unless `propose_closed`), stays a no either way.
        One query: the list is not read (tens of thousands of papers)."""
        query = ("SELECT COUNT(*) AS n FROM candidates WHERE status IN (?, ?, ?) AND decision = ? "
                 "AND COALESCE(decided_by, '') != 'hand' AND COALESCE(flags, '') NOT LIKE '%\"duplicate-of%'")
        values: List[Any] = [SCREENED, APPROVED, REJECTED, decision]
        if decision == NO:
            query += " AND COALESCE(is_retracted, 0) = 0"
            if not propose_closed:
                query += " AND COALESCE(access, '') != 'closed'"
        with self._lock:
            return int(self._db.execute(query, values).fetchone()["n"])

    def approve_rejected(self, propose_closed: bool, note: str) -> int:
        """Approves for download every paper not downloaded yet that the screening left out (decision "no"): not one
        a person said no to, not a duplicate of another candidate, not a retracted paper, and — unless
        `propose_closed` — not one no free copy is known for. `note` is added to its why. One query (tens of
        thousands of papers). Returns how many papers were approved."""
        where = ("status IN (?, ?, ?) AND decision = ? AND COALESCE(decided_by, '') != 'hand' "
                 "AND COALESCE(flags, '') NOT LIKE '%\"duplicate-of%' AND COALESCE(is_retracted, 0) = 0")
        values: List[Any] = [SCREENED, APPROVED, REJECTED, NO]
        if not propose_closed:
            where += " AND COALESCE(access, '') != 'closed'"
        with self._lock, self._db:
            done = self._db.execute(
                "UPDATE candidates SET status = ?, decision = ?, decided_by = ?, updated = ?, "
                f"why = CASE WHEN COALESCE(why, '') = '' THEN ? ELSE why || '; ' || ? END WHERE {where}",
                [APPROVED, YES, APPROVED_BY_SETTING, _now(), note, note, *values])
            return int(done.rowcount or 0)

    def put_back(self, status: str) -> int:
        """Every paper of this status (failed or closed) is approved again, its tries counted afresh, and off the watch
        list. Returns how many."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM watch WHERE kind = 'download' AND item IN "
                             "(SELECT key FROM candidates WHERE status = ?)", [status])
            return int(self._db.execute("UPDATE candidates SET status = ?, error = '', attempts = 0, misses = 0, updated = ? "
                                        "WHERE status = ?", [APPROVED, _now(), status]).rowcount or 0)

    _NO_BY_HAND = "status IN (?, ?, ?) AND decision = ? AND decided_by = 'hand'"

    def no_by_hand(self) -> int:
        """How many papers a person said no to."""
        with self._lock:
            return int(self._db.execute(f"SELECT COUNT(*) AS n FROM candidates WHERE {self._NO_BY_HAND}",
                                        [SCREENED, APPROVED, REJECTED, NO]).fetchone()["n"])

    def forget_no_by_hand(self) -> int:
        """The papers a person said no to are rejected ones the screening may decide again. Returns how many."""
        with self._lock, self._db:
            return int(self._db.execute(f"UPDATE candidates SET status = ?, decided_by = '' WHERE {self._NO_BY_HAND}",
                                        [REJECTED, SCREENED, APPROVED, REJECTED, NO]).rowcount or 0)

    def second_copies(self) -> List[Dict[str, Any]]:
        """The papers set aside as another copy of one of the list (a preprint and its article, say): key, status,
        decided_by, access, retracted, score, year, and `first`, the paper they are a copy of, with its `first_status`."""
        with self._lock:
            rows = self._db.execute("SELECT key, status, decided_by, access, COALESCE(is_retracted, 0) AS retracted, score, "
                                    "year, flags FROM candidates WHERE flags LIKE '%\"duplicate-of:%'").fetchall()
            states = {row["key"]: row["status"] for row in self._db.execute("SELECT key, status FROM candidates")} if rows else {}
        copies = [{**dict(row), "first": copy_of(json.loads(row["flags"]))} for row in rows]
        return [{**copy, "first_status": states.get(copy["first"], "")} for copy in copies]

    # The papers not downloaded yet that the screening left out and the setting approved: decided by it, or with its note.
    _KEPT = ("status IN (?, ?, ?) AND decision = ? AND COALESCE(decided_by, '') != 'hand' "
             "AND (decided_by = ? OR INSTR(why, ?) > 0)")

    def _kept_values(self, note: str) -> List[Any]:
        return [SCREENED, APPROVED, FAILED, YES, APPROVED_BY_SETTING, note]

    def kept_waiting(self, note: str) -> int:
        """How many papers withdraw_rejected would reject."""
        with self._lock:
            return int(self._db.execute(f"SELECT COUNT(*) AS n FROM candidates WHERE {self._KEPT}",
                                        self._kept_values(note)).fetchone()["n"])

    def withdraw_rejected(self, note: str) -> int:
        """Undoes approve_rejected: the papers kept for download though the screening left them out (decided by that
        setting, or `note` in their why) and not downloaded yet are rejected again. A yes set by a person stays. One
        query. Returns how many papers were rejected."""
        with self._lock, self._db:
            done = self._db.execute(
                "UPDATE candidates SET status = ?, decision = ?, decided_by = '', updated = ?, "
                f"why = REPLACE(REPLACE(COALESCE(why, ''), '; ' || ?, ''), ?, '') WHERE {self._KEPT}",
                [REJECTED, NO, _now(), note, note, *self._kept_values(note)])
            return int(done.rowcount or 0)

    def kept_rejected(self) -> Dict[str, int]:
        """The papers the screening rejected and "Download the papers the screening rejected" approved, by status: how
        many wait for the download (approved), were downloaded, failed … One query."""
        with self._lock:
            return {row["status"]: row["n"] for row in self._db.execute(
                "SELECT status, COUNT(*) AS n FROM candidates WHERE decided_by = ? GROUP BY status",
                [APPROVED_BY_SETTING])}

    def counts_by_decision(self) -> Dict[Tuple[str, str], int]:
        """How many papers have each (status, decision): one query, for the counts of the whole pipeline."""
        with self._lock:
            return {(row["status"], row["decision"] or ""): row["n"] for row in self._db.execute(
                "SELECT status, decision, COUNT(*) AS n FROM candidates GROUP BY status, decision")}

    def last_row(self) -> int:
        """The place of the last paper added: `decided_after` counts those added after it."""
        with self._lock:
            return int(self._db.execute("SELECT COALESCE(MAX(rowid), 0) AS n FROM candidates").fetchone()["n"])

    def decided_after(self, row: int, min_score: float) -> List[Dict[str, Any]]:
        """How the papers added after `row` (last_row) were decided: how many (n) have each status, decision and
        decided_by, and what may have turned them down (duplicate, retracted, closed, low: under `min_score`; none: a score of 0 or less).
        One query."""
        with self._lock:
            return [dict(group) for group in self._db.execute(
                "SELECT status, COALESCE(decision, '') AS decision, COALESCE(decided_by, '') AS decided_by, "
                "COALESCE(flags, '') LIKE '%\"duplicate-of%' AS duplicate, COALESCE(is_retracted, 0) AS retracted, "
                "COALESCE(access, '') = 'closed' AS closed, COALESCE(score, 0) < ? AS low, "
                "COALESCE(score, 0) <= 0 AS none, COUNT(*) AS n "
                "FROM candidates WHERE rowid > ? GROUP BY 1, 2, 3, 4, 5, 6, 7, 8", [min_score, row])]

    # ------------------------------------------------------------------
    # The review list
    # ------------------------------------------------------------------
    # model_yes last: a spreadsheet or script that reads the columns by position is not thrown off by it.
    _REVIEW_COLUMNS = ["decision", "score", "access", "oa_status", "year", "title", "journal", "flags", "why",
                       "doi", "key", "state", "abstract", "abstract_from", "model_yes"]

    def write_review(self, path: str, wait: float = safefile.UNATTENDED) -> int:
        """Writes the list a person checks before anything is fetched: every candidate, those still
        waiting for a decision first. Edit the `decision` column (yes/no), save, and run the fetch
        stage — `apply_decisions` reads it back. Returns the number of rows waiting. On Windows, a list
        open in Excel is waited for (`wait` seconds): one left as it was would be read back as a person's decisions."""
        # Waiting first; among them, when a model of the decisions by hand guessed (learn.py), the most uncertain first.
        with self._lock:
            order = [((row["status"] or "") != SCREENED, abs(row["guess"] - 0.5) if row["guess"] >= 0 else 1.0, row["key"])
                     for row in self._db.execute("SELECT key, status, COALESCE(model_yes, -1.0) AS guess FROM candidates"
                                                 + self._in(())[1])]
        order.sort(key=lambda paper: paper[:2])  # (those of the same rank stay in the order of the score)
        waiting = 0
        with open(f"{path}.part", "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(self._REVIEW_COLUMNS)
            for c in self.each(keys=[key for _, _, key in order]):
                waiting += c.status == SCREENED
                guess = f"{c.model_yes:.2f}" if c.model_yes >= 0 and c.status == SCREENED else ""
                writer.writerow([c.decision, f"{c.score:g}", c.access, c.oa_status, c.year or "", c.title,
                                 c.journal, " ".join(c.flags), c.why, c.doi, c.key, c.status, _shown(c.abstract),
                                 abstract_basis(c), guess])
        safefile.replace(f"{path}.part", path, wait)
        return waiting

    @staticmethod
    def _read_review(path: str) -> Iterator[Dict[str, str]]:
        """The rows of a review list, one after another: a list of 220,000 papers is 200 MB, and several times that
        once it is held as text and as rows."""
        _no_cell_limit()  # a list written by an earlier version may hold a whole text in one cell
        # A spreadsheet in a French or Moroccan locale saves "CSV" with ';' between the columns, and
        # older Excel versions in Windows-1252 rather than UTF-8: accept what they produce.
        encoding, decoder = "utf-8-sig", codecs.getincrementaldecoder("utf-8")()
        with open(path, "rb") as f:
            try:
                while piece := f.read(1 << 20):
                    decoder.decode(piece)
                decoder.decode(b"", final=True)
            except UnicodeDecodeError:
                encoding = "cp1252"
        # Read as a file, not cut with splitlines(): that also cuts at the signs U+2028, U+0085 and others, which some titles
        # hold. The row was then two halves, and the decision written in it was ignored without a word.
        with open(path, encoding=encoding, newline="") as f:
            header = f.readline()
            f.seek(0)
            yield from csv.DictReader(f, delimiter=max((",", ";", "\t"), key=header.count))

    def _states(self) -> Dict[str, Tuple[str, str]]:
        """key -> (status, decision) of every candidate, in one query (a review list holds tens of
        thousands of rows: one query each would take seconds)."""
        with self._lock:
            return {row["key"]: (row["status"] or "", row["decision"] or "")
                    for row in self._db.execute("SELECT key, status, decision FROM candidates")}

    def _set_many(self, changes: List[Tuple[str, Dict[str, Any]]]) -> None:
        """Many candidates changed in one transaction."""
        if not changes:
            return
        with self._lock, self._db:
            for key, values in changes:
                self._set(key, values)

    def apply_decisions(self, path: str) -> Dict[str, int]:
        """Reads the `decision` column back: yes approves a paper for fetching, no rejects it, an
        empty cell leaves it waiting. Papers already fetched are not changed."""
        outcome = {"approved": 0, "rejected": 0, "waiting": 0, "unreadable": 0}
        if not os.path.exists(path):
            return outcome
        states = self._states()
        changes: List[Tuple[str, Dict[str, Any]]] = []
        for row in self._read_review(path):
            key = (row.get("key") or "").strip()
            status, decision = states.get(key, ("", ""))
            if status not in (SCREENED, APPROVED, REJECTED):
                continue
            answer = read_answer(row.get("decision") or "")
            if answer in (YES, NO):
                wanted = APPROVED if answer == YES else REJECTED
                outcome["approved" if answer == YES else "rejected"] += 1
                if (status, decision) != (wanted, answer):
                    change = {"decision": answer, "status": wanted}
                    if decision != answer:  # against the proposal: a person's decision (learn.py learns from it)
                        change["decided_by"] = "hand"
                    changes.append((key, change))
            elif answer == "":
                outcome["waiting"] += 1
            else:
                outcome["unreadable"] += 1
        self._set_many(changes)
        return outcome

    def take_decisions(self, path: str) -> int:
        """Copies the decisions written in the review list into the ledger without making them
        final — no paper is approved or rejected by it. It is what lets the window show a list
        that was edited in a spreadsheet. Returns how many decisions changed."""
        if not os.path.exists(path):
            return 0
        states = self._states()
        changes: List[Tuple[str, Dict[str, Any]]] = []
        for row in self._read_review(path):
            key = (row.get("key") or "").strip()
            status, decision = states.get(key, ("", ""))
            answer = read_answer(row.get("decision") or "")
            if status in (SCREENED, APPROVED, REJECTED) and answer in (YES, NO) and answer != decision:
                changes.append((key, {"decision": answer, "decided_by": "hand"}))  # changed in a spreadsheet
        self._set_many(changes)
        return len(changes)
