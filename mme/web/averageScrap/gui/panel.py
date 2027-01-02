# mme/web/averageScrap/gui/panel.py
"""The articles from the web. The steps of `python -m mme.web` as buttons — search, (review in
the table,) download, extract — run by the same mme.web.averageScrap.harvest.Harvest, on the same ledger and
review list, so a run started in the terminal goes on here and the other way round."""

import logging
import os
import re
import threading
import time
from collections import Counter
import tkinter as tk
import webbrowser
from tkinter import messagebox, simpledialog, ttk
from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Tuple

from mme.home import JOB_FOLDERS
from mme.extraction import crashlog, outputs, runcontrol, safefile
from mme.extraction.outputs import Group
from mme.extraction.gui.delete_outputs import delete_outputs_button
from mme.extraction.gui.dialogs import DetailsDialog
from mme.extraction.gui.delete_pdfs import BUTTON_TEXT as DELETE_TEXT, offer_deletion
from mme.extraction.gui.logpane import LogPane
from mme.extraction.gui.outcomes import extraction_outcome, snapshot
from mme.extraction.gui.result_card import BAD, FAILED as CARD_FAILED, GOOD, GREY, NOTHING, WARNING, Outcome as Card, ResultCard, Stat, number
from mme.extraction.gui.results import ResultsLine, pending_pdfs
from mme.extraction.gui.summary import Tally, final_line, final_summary, paper_line, summarize_paper
from mme.extraction.gui import busy, layout, theme
from mme.extraction.gui.progress import (Tracker, details_button, show_fraction, show_stop_note, still, stop_note, turn,
                                         style_running)
from mme.extraction.gui.progress_text import Pace
from mme.extraction.gui.remember import Remembered
from mme.extraction.gui.widgets import FolderRow, LongTable, Pausable, Row, Stopped, WrapLabel, open_path, short_path
from mme.extraction.models import PaperData

from ..about import DEFAULT_OUTPUT, output_for
from ..fetch import HAND_LIST, Outcome
from ..harvest import MAX_ATTEMPTS, SEARCH_STEPS, Harvest
from ..job import Job, load_job
from ..resolve import REFUSED_EMAIL, email_advice
from ..pdf_folder import pdf_folder
from ..ledger import (APPROVED, APPROVED_BY_SETTING, CLOSED, DOWNLOADED, EXTRACTED, FAILED, NO, REJECTED, SCREENED, YES,
                      Listed, abstract_basis, listed)
from .. import by_hand, retry
from ..screening import REJECTED_BUT_KEPT
from .check_dialog import CheckDialog
from .dialogs import MissedDialog, OPTIONS_TEXT, RetryDialog, tip_wanted, want_tip
from .job_dialog import JobDialog, open_job_settings, when_saved

WARNING_COLOUR = "#d97706"  # the tile of the papers to get by hand

if TYPE_CHECKING:
    from mme.extraction.gui.window import Window

_QUIET, _NOW, _DONE = "#8c8c8c", "#0a66c2", "#1a7f37"  # a step to come, under way, done
_EMPTY = "#b3261e"  # no DOI saved yet
_TABS_KEEP, _TABS_KEEP_OPTIONS = 0.5, 0.25  # of the height, for the tabs: less while the options are open
# The steps "2 · Search" shows: Fetch DOIs is its own button, "1 · Fetch DOIs", in the window.
_GUI_STEPS = tuple(step for step in SEARCH_STEPS if step[0] != "dois")
_NORMAL_FONT, _BOLD_FONT = ("TkDefaultFont", 11), ("TkDefaultFont", 11, "bold")
_FILTERS = ("Proposed (yes)", "Not proposed (no)", "Rejected, kept for download", "Downloaded", "Failed or closed", "All")
_COLUMNS = (("decision", "✓", 30), ("score", "score", 46), ("model", "model", 50), ("access", "access", 60),
            ("state", "state", 300),
            ("year", "year", 46), ("title", "title", 330), ("journal", "journal", 150), ("flags", "flags", 150))
CANDIDATES_INFO = (f"{theme.INFO}  Every paper the searches found for this job, with its score and its state: to review, "
                   "downloaded (and from where), not downloaded (and why), waiting. Select papers and press ✓ Yes or "
                   "✗ No (or the y and n keys); double-click one for everything known about it.")
_REVIEWABLE = (SCREENED, APPROVED, REJECTED)  # not fetched yet: its decision can still change
_FETCHED = (DOWNLOADED, EXTRACTED)
_PIPELINE_EVERY = 3.0  # seconds between two counts of the whole pipeline while a step runs
_MARK = {YES: "✓", NO: "✗"}


def _state(c: Listed) -> str:
    """Where a candidate stands, in a few words."""
    if c.status in _FETCHED:
        return f"{c.status} ({c.source_used})" if c.source_used else c.status
    if c.status == FAILED and (c.error or "").startswith("waiting"):
        return "waiting — a busy site, tried again"
    if c.status in (FAILED, CLOSED):  # why, in plain words (the details of a row keep the full error)
        tries = f" ({c.attempts}/{MAX_ATTEMPTS} tries)" if c.status == FAILED and c.attempts else ""
        return f"not downloaded{tries} — {by_hand.reason_of(c).lower()}"
    if c.status == APPROVED and c.decided_by == APPROVED_BY_SETTING:
        return "approved — rejected by the screening, kept for download (Webscraping settings)"
    return {SCREENED: "to review", APPROVED: "approved", REJECTED: "rejected"}.get(c.status, c.status)


def _row(c: Listed) -> Row:
    tags = ("done",) if c.status in _FETCHED else ("failed",) if c.status in (FAILED, CLOSED) else \
        ("no",) if c.decision == NO else ()
    guess = f"{c.model_yes:.2f}" if c.model_yes >= 0 and c.status == SCREENED else ""  # learn.py: its chance of a yes
    return (c.key, [_MARK.get(c.decision, "?"), f"{c.score:g}", guess, c.access, _state(c), str(c.year or ""),
                    c.title, c.journal, " ".join(c.flags)], tags)


def _shown(c: Listed, wanted: str, text: str) -> bool:
    if text and text not in f"{c.title} {c.journal} {c.doi} {' '.join(c.flags)} {c.publisher}".lower():
        return False
    if wanted == "Downloaded":
        return c.status in _FETCHED
    if wanted == "Failed or closed":
        return c.status in (FAILED, CLOSED)
    if wanted == "Proposed (yes)":
        return c.decision == YES
    if wanted == "Not proposed (no)":
        return c.decision == NO
    if wanted == "Rejected, kept for download":  # "Download the papers the screening rejected" (Webscraping settings)
        return c.decided_by == APPROVED_BY_SETTING
    return True


# The phases of a search, as the progress line names them: (what is done, the things counted).
_SEARCH_PHASES = {"keywords": ("Searching the keywords", "searches (each keyword in each source)"),
                  "fulltext": ("Searching the full texts (OpenAlex)", "papers"),
                  "records": ("Completing the new papers' records on OpenAlex", "papers"),
                  "abstracts": ("Looking for the abstracts the records lack", "papers"),
                  "snowball": ("Snowballing", "papers kept"),
                  "screen": ("Scoring the papers against the topic", "papers")}
_KEYWORD_LINE = re.compile(r"^(?:=== \[(?:extra )?(\d+)/(\d+)\]|still asking) .*?"
                           r"\((?:searches done: (\d+) of (\d+); keyword (\d+) of (\d+); )?new DOIs so far: ([^)]*)\)")
# Its keywords all asked, Fetch DOIs waits for the slower sources: how many of their searches are done, what is left.
_WAITING_LINE = re.compile(r"^Waiting for the slower sources to end their searches: (\d+) of (\d+) done, left: (.*?)"
                           r"\s*\(new DOIs so far: ([^)]*)\)")
_MISSED_LINE = re.compile(r"^Missed searches: ([\d,]+), asked again by the next run — (.*)\. (?:Listed|Their list) ")
_REFUSED_LINE = re.compile(r"^Watcher: (\d+) keyword search\(es\) refused .* asked again in (\d+) min")


def _dois_csv() -> str:
    from mme.web.Fetch_DOIs.get_dois import OUTPUT
    return str(OUTPUT)


def _dois_txt() -> str:
    return os.path.splitext(_dois_csv())[0] + ".txt"


def _count_lines(path: str) -> int:
    try:
        with open(path, encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0


class _LinesTo:
    """A stdout that hands each line it is given to `write_line` (what a command prints, in the log)."""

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


class WebPanel(Pausable, ttk.Frame):
    def __init__(self, parent: tk.Misc, app: "Window", job_path: str, output_dir: str):
        super().__init__(parent, padding=(layout.EDGE, 2, layout.EDGE, 2))
        # The controls above (they scroll when short), the tabs below, a line to drag between them.
        from mme.extraction.gui.layout import Stack
        # The tabs (the papers, the values to check) keep half of the height at the least: on a short screen
        # (1024 × 768, a laptop at 150 %) the many controls above scroll instead of crushing the lists.
        self.stack = Stack(self, keep=_TABS_KEEP)
        host = self.stack.host
        self.app = app
        self.remember = Remembered("web")  # its settings, from one time to the next
        self._opened_on = os.path.abspath(job_path) if job_path else ""  # until another job file is chosen (_keep_job)
        self.job: Optional[Job] = None
        self.harvest: Optional[Harvest] = None
        self.stop_event = runcontrol.RunControl()  # Stop, and Pause / Resume
        self._last_count = ""  # the last answer to "how many new DOIs?", offered again
        self._thread: Optional[threading.Thread] = None
        # A step is under way: set by _run, cleared by _finished on the window's thread — after everything the step posted
        # before it (its card, its table) is shown, so that "not running" means its results are on the screen.
        self._working = False
        self._built = False  # until all of it is there: the window reads the results once it is drawn
        self._candidates: Dict[str, Listed] = {}  # every paper of the job, without what only its details show
        self._papers = Tally()  # the papers of the run, counted for its summary (not kept: they are in the database)
        self._done = self._total = 0
        self._pace = Pace()  # the time left of the step under way (made again as each step starts)

        row = ttk.Frame(host)
        row.pack(fill="x")
        self.job_file = FolderRow(row, "Job file:", job_path, pick="file", file_types=[("Job file", "*.yaml *.yml")],
                                  on_change=self.load_job, label_width=15, folders=JOB_FOLDERS)
        self.job_file.pack(side="left", fill="x", expand=True)
        self.edit_button = ttk.Button(row, text="Search settings…", command=self._edit_job)
        self.edit_button.pack(side="left", padx=(6, 0))
        when_saved(self._settings_saved)
        self.job_summary = tk.StringVar()
        WrapLabel(host, textvariable=self.job_summary, foreground="#8c8c8c").pack(fill="x", pady=(2, 6))

        # What is used every time is in view: the job, the four steps, what they are at. The rest is under “Options”.
        steps = ttk.Frame(host)
        steps.pack(fill="x")
        self.fetch_dois_button = ttk.Button(steps, text="1 · Fetch DOIs", style=theme.MAIN, command=self.fetch_dois)
        self.fetch_dois_button.pack(side="left")
        self.search_button = ttk.Button(steps, text="2 · Search", style=theme.MAIN, command=self.search)
        self.search_button.pack(side="left", padx=(6, 0))
        self.download_button = ttk.Button(steps, text="3 · Download", style=theme.MAIN, command=self.download)
        self.download_button.pack(side="left", padx=(6, 0))
        self.extract_button = ttk.Button(steps, text="4 · Extract", style=theme.MAIN, command=self.extract)
        self.extract_button.pack(side="left", padx=(6, 0))
        from mme.evaluation.gui import evaluate_button  # how accurate the extraction in the results folder is
        self.evaluate_button = evaluate_button(steps, lambda: self.output.get(), "web", "web articles")
        self.evaluate_button.pack(side="left", padx=(6, 0))  # next to the extraction, as in the Local window
        self.stop_button = ttk.Button(steps, text="Stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=(18, 0))
        self.pause_button(steps).pack(side="left", padx=(6, 0))
        self.options_button = ttk.Button(steps, style=theme.MUST_SEE, command=self.toggle_options)
        self.options_button.pack(side="right")
        self._steps_row = steps
        layout.wraps(steps)  # on a screen too narrow for the window this row asks for (app.py)
        # Which options are on, while they are folded away: a slow one (the articles filter) is never out of sight.
        self.options_note = tk.StringVar()
        self._options_line = WrapLabel(host, textvariable=self.options_note, foreground=_QUIET)
        self._build_options(host, output_dir)
        self._show_options(False)
        outputs.register("web", self.running, "a step of the web scraping is running")
        outputs.register("web", self.holds_ledger, "the “Search and download” window has the ledger open: "
                                                   "close it, or delete from that window", groups=("papers",))
        # What "2 · Search" searches with: the DOIs "1 · Fetch DOIs" saved, and the keywords of the job.
        uses = ttk.Frame(host)
        uses.pack(fill="x", pady=(4, 0))
        self.dois_note = tk.StringVar()
        self._dois_label = ttk.Label(uses, textvariable=self.dois_note, font=_BOLD_FONT)
        self._dois_label.pack(side="left")
        self.keywords_note = tk.StringVar()
        WrapLabel(uses, textvariable=self.keywords_note, foreground=_QUIET).pack(side="left", fill="x", expand=True,
                                                                                padx=(6, 0))
        # What "2 · Search" does, step by step: the step under way is marked, the ones done ticked. Shown from the
        # first search on (_show_step).
        self._uses_row = uses
        self._search_flow = flow = ttk.Frame(host)
        ttk.Label(flow, text="2 · Search does:", foreground=_QUIET).pack(side="left")
        self._step_labels: Dict[str, ttk.Label] = {}
        for index, (key, _) in enumerate(_GUI_STEPS):
            if index:
                ttk.Label(flow, text="→", foreground=_QUIET).pack(side="left", padx=(6, 0))
            label = ttk.Label(flow, foreground=_QUIET)
            label.pack(side="left", padx=(6, 0))
            self._step_labels[key] = label
        self._step_texts: Dict[str, str] = {"keywords": "① Keyword search", "check": "② Check the new papers",
                                            "snowball": "③ Citations", "screen": "④ Score and propose"}
        self._show_step(None, done=False)
        # The whole pipeline, every run together: found → scored → proposed → tried → downloaded → extracted, and what
        # is left. Kept up to date while a step runs, so the step under way is seen within the whole.
        self.pipeline_note = tk.StringVar()
        self._pipeline_label = WrapLabel(host, textvariable=self.pipeline_note, font=_BOLD_FONT)
        self._pipeline_at = 0.0  # when it was last counted (a running step counts it at most every few seconds)

        progress = ttk.Frame(host)
        progress.pack(fill="x", pady=(8, 6))
        self.pipeline_note.trace_add("write", lambda *_: self._show_pipeline_line(progress))
        # The bar is there while a step runs, the details from the first step on (_show_progress).
        self.progress = ttk.Progressbar(progress, mode="determinate", length=170)
        # The whole step followed in a window of its own: its phases, what is searched or fetched when, the time left.
        self.tracker: Optional[Tracker] = None
        self._details_button = details_button(progress, lambda: self.tracker, "Web scraping")
        self.status = tk.StringVar()
        self.status_label = WrapLabel(progress, textvariable=self.status)  # dark yellow while a step runs
        self._progress_row = progress
        self.status.trace_add("write", lambda *_: self._fit_progress_row())
        self._fit_progress_row()
        # What the download says of the papers a busy service refused ("too many requests"): they are tried again
        # at the end, one after another and spaced. Shown under the status while it holds, until the next step.
        self.notice = tk.StringVar()
        self._notice_label = WrapLabel(host, textvariable=self.notice, foreground=WARNING_COLOUR)
        self._notice_after = progress
        self.stop_note = stop_note(host)  # while a step runs: what stopping now keeps
        self.results = ResultsLine(host, app, self.output.get)  # what the results folder holds, and its files
        self.results.pack(fill="x", pady=(0, 2))

        self.book = ttk.Notebook(self)
        self.card = ResultCard(host, tracker=lambda: self.tracker)  # what the last step did, above the tabs
        self._result_due = False  # a step runs, and has not said its result yet
        self.stack.below(self.book, cards=[self.card])
        self.review = ttk.Frame(self.book, padding=(0, 6, 0, 0))
        WrapLabel(self.review, foreground="#6b7280", justify="left", text=CANDIDATES_INFO).pack(fill="x", pady=(0, 6))
        bar = ttk.Frame(self.review)
        bar.pack(fill="x", pady=(0, 4))
        ttk.Label(bar, text="Show").pack(side="left")
        self.filter_var = tk.StringVar(value=_FILTERS[0])
        self.remember.follow("candidates_shown", self.filter_var, among=_FILTERS)
        choice = ttk.Combobox(bar, values=_FILTERS, textvariable=self.filter_var, state="readonly", width=17)
        choice.pack(side="left", padx=4)
        choice.bind("<<ComboboxSelected>>", lambda event: self.show_candidates(reload=False))
        ttk.Label(bar, text="containing").pack(side="left", padx=(8, 0))
        self.search_var = tk.StringVar()
        contains = ttk.Entry(bar, textvariable=self.search_var, width=16)
        contains.pack(side="left", padx=4)
        contains.bind("<KeyRelease>", lambda event: self.show_candidates(reload=False))
        decide = ttk.Frame(self.review)
        decide.pack(fill="x", pady=(0, 4))
        ttk.Button(decide, text="✓ Yes", command=lambda: self._decide(YES), width=6).pack(side="left")
        ttk.Button(decide, text="✗ No", command=lambda: self._decide(NO), width=6).pack(side="left", padx=4)
        # The papers screened before, decided again with the settings of now (a box ticked, a word changed).
        self.rescreen_button = ttk.Button(decide, text="Re-screen with the settings…", command=self.rescreen)
        self.rescreen_button.pack(side="right")
        # The papers given up on (failed, closed, rejected), put back in line.
        self.again_button = ttk.Button(decide, text="Test again…", command=self.test_again)
        self.again_button.pack(side="right", padx=(0, 4))
        self.counts = tk.StringVar()
        WrapLabel(decide, textvariable=self.counts).pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.table = LongTable(self.review, _COLUMNS, on_open=self._details, stretch="title")
        self.table.tag("no", foreground="#9a9a9a")
        self.table.tag("done", foreground="#1a7f37")
        self.table.tag("failed", foreground="#b3261e")
        self.table.pack(fill="both", expand=True)
        # A long list is reviewed faster from the keyboard: arrows to move, y or n to decide.
        self.table.tree.bind("<KeyPress-y>", lambda event: self._decide(YES))
        self.table.tree.bind("<KeyPress-n>", lambda event: self._decide(NO))
        self.book.add(self.review, text="Candidates")
        from .downloads_view import DownloadsView  # every paper of the last download: got, missed and why, waiting
        self.downloads = DownloadsView(self.book, lambda: self.job.fetch.folder if getattr(self, "job", None) else None,
                                       self._papers_to_get, self._tried_so_far)
        self.book.add(self.downloads, text="Downloads")
        from mme.extraction.gui.verify import verify_tab  # a person checks each value against its page
        self.verify = verify_tab(self.book, self.output.get,
                                 lambda: [pdf_folder(self.job.fetch.folder)] if self.job is not None else [],
                                 window="verify-web")
        self.activity = LogPane(self.book, height=14)
        self.book.add(self.activity, text="Activity")

        self.load_job()
        self._built = True

    # ------------------------------------------------------------------
    # The options: folded away until they are asked for
    # ------------------------------------------------------------------
    def _build_options(self, host: tk.Misc, output_dir: str) -> None:
        """What is set once or seldom: how the steps follow one another, how the papers are chosen, the results
        folder, the tools. Built whole and hidden: folded or not, every setting holds."""
        self.options = box = ttk.LabelFrame(host, text=" Options ", padding=(10, 6))
        box.columnconfigure(1, weight=1)

        def line(row: int, name: str) -> ttk.Frame:
            ttk.Label(box, text=name, font=_BOLD_FONT).grid(row=row, column=0, sticky="nw", padx=(0, 14), pady=4)
            frame = ttk.Frame(box)
            frame.grid(row=row, column=1, sticky="ew", pady=3)
            return frame

        # 1 · Fetch DOIs can go on by itself into 2 · Search, 2 · Search into 3 · Download, and 3 · Download into
        # 4 · Extract. Each box is read when its step ends: ticked or unticked during the step, it holds.
        chain = line(0, "One after another")
        self.fetch_then_search = tk.BooleanVar(value=False)
        self.remember.follow("fetch_then_search", self.fetch_then_search)
        self.fetch_then_search_box = ttk.Checkbutton(
            chain, text="After 1 · Fetch DOIs, search the articles (2 · Search)", variable=self.fetch_then_search)
        self.fetch_then_search_box.pack(anchor="w")
        self._search_next = False  # the fetch that just ended goes on into the search
        self.search_then_download = tk.BooleanVar(value=False)
        self.remember.follow("search_then_download", self.search_then_download)
        self.search_then_download_box = ttk.Checkbutton(
            chain, text="After 2 · Search, download the papers proposed (3 · Download)",
            variable=self.search_then_download)
        self.search_then_download_box.pack(anchor="w", pady=(3, 0))
        self._chain_download = False  # the search under way goes on into the download (the box above)
        self.then_extract = tk.BooleanVar(value=True)
        self.remember.follow("then_extract", self.then_extract)
        # Plain copies of the window's settings, for the step's thread (Tk is read on the window's thread only):
        # a step reads them as it goes, so that a box ticked or a number changed during it holds.
        self._then_extract_on, self._articles_on, self._limit_now = self.then_extract.get(), True, None
        self.then_extract.trace_add("write", lambda *_: setattr(self, "_then_extract_on", self.then_extract.get()))
        ttk.Checkbutton(chain, text="After 3 · Download, extract the papers (4 · Extract)",
                        variable=self.then_extract).pack(anchor="w", pady=(3, 0))

        papers = line(1, "Papers")
        most = ttk.Frame(papers)
        most.pack(anchor="w")
        ttk.Label(most, text="Download at most").pack(side="left")
        self.limit_var = tk.StringVar()
        self.limit_var.trace_add("write", lambda *_: self._limit_changed())
        ttk.Entry(most, textvariable=self.limit_var, width=6).pack(side="left", padx=4)
        ttk.Label(most, text="papers (empty: all)", foreground=_QUIET).pack(side="left")
        self.retry_failed = tk.BooleanVar(value=True)
        self.remember.follow("retry_failed", self.retry_failed)
        self._retry_on = self.retry_failed.get()
        self.retry_failed.trace_add("write", lambda *_: setattr(self, "_retry_on", self.retry_failed.get()))
        ttk.Checkbutton(most, text="Retry the failed downloads (off: new papers only)",
                        variable=self.retry_failed).pack(side="left", padx=(16, 0))
        # The articles filter (screen.articles_filter): the box starts as the job file says, then the window's choice
        # holds for the job, the next times too (_filter_of), until another job file is chosen.
        self.articles_filter = tk.BooleanVar(value=True)
        self._filter_job_path: Optional[str] = None
        ttk.Checkbutton(papers, text="Articles filter: look up the missing abstracts, then score every paper",
                        variable=self.articles_filter, command=self._articles_filter_changed).pack(anchor="w", pady=(3, 0))
        WrapLabel(papers, foreground=_QUIET,
                  text="Slow (hours to days). Off: papers without an abstract are proposed as they are, "
                       "and the extraction sorts them out.").pack(fill="x", padx=(24, 0))

        folders = line(2, "Folders")
        # No folder named (here or with --output): the job's own database, which changes with the job (output_for).
        chosen = "" if output_dir else self.remember.get("output", "")  # the one chosen in the window the last time
        self._output_by_hand = isinstance(chosen, str) and bool(chosen)
        output_dir = output_dir or (short_path(chosen) if self._output_by_hand else "")
        self._output_follows_job = not output_dir
        self.output = FolderRow(folders, "Results folder:", output_dir or DEFAULT_OUTPUT, label_width=13,
                                on_change=self._output_chosen)
        self.output.pack(fill="x")
        self.folders_note = tk.StringVar()
        WrapLabel(folders, textvariable=self.folders_note, foreground=_QUIET).pack(fill="x", pady=(2, 0))

        tools = line(3, "Tools")
        # How the papers found are chosen: the selection criterion (the relevance score) on or off.
        self.webscraping_settings_button = ttk.Button(tools, text="Webscraping settings…",
                                                      command=self._webscraping_settings)
        self.webscraping_settings_button.pack(side="left")
        self.check_button = ttk.Button(tools, text="Check setup", command=self._check)
        self.check_button.pack(side="left", padx=(6, 0))
        # The papers left on the hand list, fetched with the user's own browser (browser_helper.py).
        self.browser_button = ttk.Button(tools, text="Get the rest with my browser…", command=self.open_browser_helper)
        self.browser_button.pack(side="left", padx=(6, 0))
        # The ledger is let go of while the dialog is open (it may be deleted), and opened again after.
        self.delete_button = delete_outputs_button(tools, "web", before=self.close, after=self._outputs_deleted,
                                                   groups=self.output_groups)
        self.delete_button.pack(side="right")
        # The window shown as this one opens, that points to the Options: turned off there, brought back here.
        self.show_tip = tk.BooleanVar(value=tip_wanted())
        self.show_tip.trace_add("write", lambda *_: want_tip(self.show_tip.get()))
        ttk.Checkbutton(line(4, "Message"), text="Show “Look at the Options first” each time this window opens",
                        variable=self.show_tip).pack(anchor="w")
        self.remember.follow("limit", self.limit_var, valid=lambda text: not text.strip() or text.strip().isdigit())
        for setting in (self.fetch_then_search, self.search_then_download, self.then_extract,
                        self.retry_failed, self.articles_filter):
            setting.trace_add("write", lambda *_: self._note_options())

    def toggle_options(self) -> None:
        """“Options”: opens them under the steps, or folds them away."""
        self._show_options(not self.options.winfo_manager())
        opened = bool(self.options.winfo_manager())
        self.stack.keep = _TABS_KEEP_OPTIONS if opened else _TABS_KEEP
        self.stack.short_keep = _TABS_KEEP_OPTIONS if opened else self.stack.SHORT_KEEP  # on a small screen too
        self.stack.host.update_idletasks()
        self.stack.fit()  # the tabs make room, or take it back

    def open_options(self) -> None:
        """The options open (nothing changes if they are already)."""
        if not self.options.winfo_manager():
            self.toggle_options()

    def _show_options(self, shown: bool) -> None:
        self.options_button.configure(text="Options ▴" if shown else OPTIONS_TEXT)
        if shown:
            self._options_line.pack_forget()
            self.options.pack(fill="x", pady=(8, 2), after=self._steps_row)
        else:
            self.options.pack_forget()
            self._options_line.pack(fill="x", pady=(4, 0), after=self._steps_row)
        self._note_options()

    def _note_options(self) -> None:
        """The line that stands for the options while they are folded away: those that are on."""
        on = [text for text, yes in (
            ("search after the DOIs", self.fetch_then_search.get()),
            ("download after the search", self.search_then_download.get()),
            ("extract after the download", self.then_extract.get()),
            (f"at most {self._limit_now:,} papers" if self._limit_now is not None else "", self._limit_now is not None),
            ("retry failed downloads", self.retry_failed.get()),
            ("articles filter (slow)", self.articles_filter.get()),
            (f"results in {os.path.basename(self.output.get())}", self._output_by_hand)) if yes]
        self.options_note.set("Options on: " + (" · ".join(on) if on else "none"))

    def _show_pipeline_line(self, progress: tk.Misc) -> None:
        """The line of the whole pipeline, above the progress; no empty line while there is nothing to count."""
        shown = bool(self._pipeline_label.winfo_manager())
        if self.pipeline_note.get() and not shown:
            self._pipeline_label.pack(fill="x", pady=(4, 0), before=progress)
        elif not self.pipeline_note.get() and shown:
            self._pipeline_label.pack_forget()

    def _show_progress(self, running: bool) -> None:
        """The bar while a step runs; “Progress details” from the first step on (it shows the last one too)."""
        if not running:
            self.progress.pack_forget()
            self._fit_progress_row()
            return
        self._fit_progress_row(needed=True)
        self._details_button.pack_forget()
        self.progress.pack(side="right", padx=(8, 0), before=self.status_label)
        self._details_button.pack(side="right", padx=(8, 0), before=self.status_label)

    def _fit_progress_row(self, needed: bool = False) -> None:
        """The line of the progress takes no room while it says nothing: no step under way, none to look back at."""
        needed = needed or bool(self.status.get() or self._details_button.winfo_manager())
        shown = bool(self.status_label.winfo_manager())
        if needed and not shown:
            self.status_label.pack(side="left", fill="x", expand=True)
            self._progress_row.pack_configure(pady=(8, 6))
        elif not needed:
            self.status_label.pack_forget()
            for height in (2, 1):  # an emptied frame keeps its last height unless told another one
                self._progress_row.configure(height=height)
            self._progress_row.pack_configure(pady=(4, 0))

    def _describe_job(self) -> None:
        """The line under the job file, and the folders named in the options."""
        search = self.job.search
        years = f" · {search.years[0]}–{search.years[1]}" if search.years else ""
        self.job_summary.set(f"{len(search.queries):,} keywords{years} · {len(search.sources)} sources searched")
        self.folders_note.set(f"PDFs: {pdf_folder(self.job.fetch.folder)} ({len(self.job.fetch.sources)} sources of copies) · "
                              f"DOI list: {self._doi_csv()}")

    def _tried_so_far(self) -> List[Dict[str, str]]:
        """“Every paper tried so far” of the Downloads tab: each paper the downloads got or tried, as it stands now
        in the ledger (the log only holds the downloads made since it exists)."""
        if getattr(self, "job", None) is None:
            return []
        if self.harvest is None and not os.path.exists(os.path.join(self.job.fetch.folder, "ledger.sqlite")):
            return []  # nothing tried yet: no ledger is made only to say so
        from .. import download_log
        harvest = self._harvest()
        rows = []
        for c in harvest.ledger.each(DOWNLOADED, EXTRACTED, FAILED, CLOSED):
            row = download_log.entry(c, "so far")
            row["time"] = (c.retrieved_at or "").replace("T", " ")[:19]
            rows.append(row)
        return rows

    def _papers_to_get(self) -> None:
        """“Papers to get by hand…” of the Downloads tab."""
        if self.job is not None:
            self._harvest()
        self.show_missed()

    # ------------------------------------------------------------------
    # The job and its ledger
    # ------------------------------------------------------------------
    def running(self) -> bool:
        """Whether a step is under way. Said by the step itself when it ends — not by its thread being
        alive, which it still is for a moment after it posted that it finished: read then, the buttons
        would stay disabled for good."""
        return self._working

    def show_results(self) -> None:
        self.results.show()

    def open_verify(self) -> None:
        """The Verify tab, with the values the database holds now."""
        from mme.extraction.gui.verify import open_verify
        open_verify(self.book, self.verify)

    def load_job(self) -> None:
        """Reads the job file again and shows what its ledger already holds."""
        if self.running():
            return
        self.close()
        self.job, path = None, self.job_file.get()
        if not path:
            self._no_job("Choose a job file: it says what to search for (configs/electrolyte/sse.yaml is an example), or press Search settings… "
                         "to write one.")
            return
        try:
            self.job = load_job(path)
        except (OSError, ValueError) as error:
            self._no_job(f"This job file cannot be used — {error}")
            return
        if os.path.abspath(path) != self._filter_job_path:  # another job file: its own articles filter
            self._filter_job_path = os.path.abspath(path)
            self.articles_filter.set(self._filter_of(self._filter_job_path))
        self.job.screen.articles_filter = self._articles_on = self.articles_filter.get()
        self._keep_job(os.path.abspath(path))
        self._follow_job()
        self._describe_job()
        search = self.job.search
        self._step_texts = {"keywords": f"① Keywords in {len(search.sources)} sources"
                                        + (" + full texts" if search.fulltext_queries else ""),
                            "check": "② Check the new papers and the saved DOIs",
                            "snowball": "③ Citations of the papers kept" if search.snowball
                            else "③ Citations: off (job settings)",
                            "screen": ("④ Score and propose" if self.job.screen.relevance_score
                                       else "④ Propose (relevance score off)")
                            + (" + download the rejected too (Webscraping settings)"
                               if self.job.screen.approve_rejected else "")}
        self._show_step(None, done=False)
        self._buttons()
        if not os.path.exists(os.path.join(self.job.fetch.folder, "ledger.sqlite")):
            self.show_candidates(papers=[])
            return
        # The window is drawn at once; the decisions of a list reviewed in a spreadsheet, and the list of
        # papers (tens of thousands), are read on a working thread and fill the table when they are in.
        harvest = self._harvest()
        self.counts.set("Reading the list of papers …")
        post = self.app.post

        def read() -> None:
            try:
                harvest.ledger.take_decisions(harvest.review_path)  # a list reviewed in a spreadsheet counts
                papers = harvest.ledger.listed()
            except Exception:  # the table is read again by the window then
                papers = None
            post(self._papers_at_open, harvest, papers)
        thread = threading.Thread(target=read, daemon=True)
        thread.start()
        busy.during(self, thread.is_alive, "Reading the list of papers")

    def _papers_at_open(self, harvest: Harvest, papers: Optional[List[Listed]]) -> None:
        if harvest is not self.harvest or self.running():
            return  # another job since, or a step under way: it fills the table when it ends
        self.show_candidates(papers=papers)

    def _follow_job(self) -> None:
        """The results folder of the job loaded, unless one was chosen: each job its own database."""
        wanted = output_for(self.job)
        if self._output_follows_job and os.path.normpath(self.output.get()) != os.path.normpath(wanted):
            self.output.set(wanted)
            if self._built:  # as it opens, the window asks for them itself: a large folder was read twice at once
                self.show_results()

    def _output_chosen(self) -> None:
        """A results folder chosen by hand: kept whatever job is chosen next, and the next times the window opens.
        Emptied, or the job's own again: it follows the job as before."""
        own = output_for(self.job) if self.job is not None else ""
        folder = self.output.get()
        self._output_follows_job = not folder or bool(own) and os.path.abspath(folder) == os.path.abspath(own)
        self._output_by_hand = not self._output_follows_job
        self.remember.set("output", os.path.abspath(folder) if self._output_by_hand else "")
        if not folder:
            self.output.set(own or DEFAULT_OUTPUT)
        self._note_options()
        self.show_results()

    def _keep_job(self, path: str) -> None:
        """The job file chosen here is the one the window opens on the next time (not one it was only opened with)."""
        if path != self._opened_on:
            self._opened_on = ""
            self.remember.set("job", path)

    def _filter_of(self, path: str) -> bool:
        """The articles filter of a job file: as it was left in the window for that job, unless its file was changed
        since — then as the file says."""
        said = self.job.screen.articles_filter
        kept = self.remember.get("articles_filter")
        last = kept.get(path) if isinstance(kept, dict) else None
        return last.get("on") is True if isinstance(last, dict) and last.get("file") is said else said

    def _keep_filter(self, on: bool) -> None:
        try:
            said = load_job(self._filter_job_path or "").screen.articles_filter
        except (OSError, ValueError):  # no job file: nothing to keep it for
            return
        kept = self.remember.get("articles_filter")
        self.remember.set("articles_filter", {**(kept if isinstance(kept, dict) else {}),
                                              self._filter_job_path: {"on": on, "file": said}})

    def output_groups(self) -> Tuple[Group, ...]:
        """What “Delete outputs…” offers: the DOI list, the PDF folder and the results folder of this job (the
        usual folders when no job is loaded)."""
        if self.job is None:
            return outputs.PARTS["web"][1]
        dois = self._doi_csv()
        stem = os.path.splitext(os.path.basename(dois))[0]
        names = tuple(stem + ending for ending in (".csv", ".txt", ".searched.json", ".missed.csv", ".tmp", ".txt.tmp",
                                                   ".searched.json.tmp", ".missed.csv.tmp"))
        return (Group("dois", f"The DOI list of Fetch DOIs ({stem}.csv, {stem}.txt, the searches done)",
                      os.path.dirname(dois) or ".", names),
                Group("papers", "The downloaded PDFs, their records and the ledger of the search", self.job.fetch.folder),
                Group("database", "The extracted web database (tables, workbook, look-up cache)", self.output.get()))

    def _no_job(self, why: str) -> None:
        self.job_summary.set(why)
        self.folders_note.set("")
        self._buttons()
        self.show_candidates()

    def _limit_changed(self) -> None:
        """“Download at most”, as it is now (a download under way reads it as each paper starts): empty is all; a
        number being typed that is not one yet keeps the last one."""
        text = self.limit_var.get().strip()
        if not text:
            self._limit_now = None
        elif text.isdigit():
            self._limit_now = int(text)
        self._note_options()

    def _window_ticks(self, job: Job) -> None:
        """What the window sets on top of the job file (read on the step's thread: plain values, no Tk)."""
        job.screen.articles_filter = self._articles_on

    def _settings_followed(self, changed: List[str]) -> None:
        """The step under way took up settings saved during it: said in the log and the status line."""
        self.activity.write(f"--- Settings changed during the step, followed from now on: {', '.join(changed)}.")
        self.status.set("Settings changed — the step under way follows them now.")
        if self.job is not None:
            self._describe_job()

    def _articles_filter_changed(self) -> None:
        """The articles filter ticked or unticked. A search under way reads it when it gets to the abstracts and to the
        scoring, so it holds for those phases if they have not begun (an abstract lookup under way goes on to its end)."""
        on = self.articles_filter.get()
        self._articles_on = on  # kept for the step's thread, when the job file is read again during it
        self._keep_filter(on)
        if self.job is not None:
            self.job.screen.articles_filter = on  # the same job the search under way reads
        self.status.set(("Articles filter on: missing abstracts are looked up and every paper is scored."
                         if on else "Articles filter off: no abstract is looked up; papers without one are proposed.")
                        + (" The search under way follows it from its next phase." if self.running() else
                           " Papers scored already follow it at the next search or download."))
        self.activity.write(f"--- Articles filter {'on' if on else 'off'}"
                            + (" (the search under way follows it from its next phase)." if self.running() else "."))

    def _harvest(self) -> Harvest:
        """The engine of the web side for this job (made on first use: it opens the ledger)."""
        assert self.job is not None
        self.job.screen.articles_filter = self.articles_filter.get()
        if self.harvest is None:
            self.harvest = Harvest(self.job, self.output.get())
            self.harvest.watcher.say = lambda text: self.app.post(self.show_status, text)  # its countdown
            self.harvest.on_step = lambda step: self.app.post(self._show_step, step)
            self.harvest.on_line = self._doi_line  # what Fetch DOIs prints, in the log and the status line
            self.harvest.on_notice = lambda text: self.app.post(self.show_notice, text)  # refused for too many requests
            self.harvest.on_progress = lambda *args: self.app.post(self._search_progress, *args)  # how far it is
        self.harvest.output_dir = self.output.get()
        return self.harvest

    def _home_ok(self, what: str) -> bool:
        """The main results folder is there (or was just made again, after it was deleted with this window open):
        the step can go on, with the job and its ledger read again from the new folder."""
        from mme.extraction.gui.home_guard import ensure_home, home_lost
        lost = home_lost()
        if not ensure_home(self, what):
            return False
        if lost and self.harvest is not None:  # its ledger was in the deleted folder: let go of it, a new one is made
            try:
                self.harvest.ledger.close()
            except Exception:
                pass
            self.harvest = None
        if lost:
            self.load_job()
        return self.job is not None

    def close(self) -> None:
        if self.harvest is not None and not self.running():
            self.harvest.ledger.close()
            self.harvest = None

    def settings_changed(self) -> None:
        """New keys or a new contact address: the next step is made with them, and the step under way follows them from
        its next checkpoint (Harvest.follow_keys)."""
        if self.running():
            self.status.set("API keys saved — the step under way follows them from its next checkpoint.")
            return
        self.load_job()

    def _edit_job(self) -> None:
        # Open during a step too: saved, the settings hold for the step under way from its next checkpoint (_run).
        path = self.job_file.get()
        if path and os.path.exists(path):
            open_job_settings(self, path, self._job_saved)
        else:
            JobDialog(self, self.job or Job(), path or os.path.join("configs", "my_job.yaml"), self._job_saved)

    def _webscraping_settings(self) -> None:
        path = self.job_file.get()
        if not path or not os.path.exists(path):
            messagebox.showinfo("MoukhlijMatExtract", "Choose a job file first, or write one with “Search settings…”: "
                                "the webscraping settings are saved in it.", parent=self)
            return
        from .webscraping_settings import open_webscraping_settings
        open_webscraping_settings(self, path, self._webscraping_saved)

    def _webscraping_saved(self, path: str) -> None:
        if self.running():  # the step under way reads the file again at its next checkpoint (_settings_followed says it)
            self.status.set("Webscraping settings saved — the step under way follows them from its next checkpoint.")
            return
        was = self.job.screen.relevance_score if self.job is not None else None
        approving_before = self.job is not None and self.job.screen.approve_rejected
        self.load_job()
        on = self.job is not None and self.job.screen.relevance_score
        approving = self.job is not None and self.job.screen.approve_rejected
        self.status.set(("Relevance score on: papers are proposed by their score." if on else
                         "Relevance score off: every paper found is proposed.")
                        + " Papers scored already follow it at the next search or download."
                        + (" " + self._approving_text() if approving and not approving_before else "")
                        + (" The papers the screening rejected are left again when the next search or download starts."
                           if approving_before and not approving else ""))
        self.activity.write(f"--- Selection criterion (relevance score) {'on' if on else 'off'}.")
        if approving != approving_before:
            self.activity.write(f"--- Download the papers the screening rejected: {'on' if approving else 'off'}.")
        if was is not None and was != on:  # once the settings window is closed: the question over this one
            self.after_idle(self._offer_rescreen)

    def _approving_text(self) -> str:
        """What “Download the papers the screening rejected”, just turned on, will approve: how many, and when."""
        try:
            rejected = self.harvest.ledger.waiting_on_the_score(NO, self.job.screen.propose_closed) \
                if self.harvest is not None else 0
        except Exception:  # the list cannot be read now: said without the number
            rejected = 0
        many = f"{rejected:,} paper(s) the screening rejected are" if rejected else "The papers the screening rejected are"
        return f"{many} approved at the end of the next search, or when “3 · Download” starts, and then downloaded."

    def _offer_rescreen(self) -> None:
        """The relevance score just turned off (or on): the papers scored before it, and not downloaded yet, still
        carry the old decision. Asked whether to decide them again now — a yes or no set by hand stays."""
        if self.job is None or self.running() or self.harvest is None \
                or not os.path.exists(os.path.join(self.job.fetch.folder, "ledger.sqlite")):
            return
        screen, ledger = self.job.screen, self.harvest.ledger
        try:
            if screen.relevance_score:
                changing = ledger.waiting_on_the_score(YES, screen.propose_closed)
            else:
                changing = ledger.waiting_on_the_score(NO, screen.propose_closed)
            waiting = sum(n for status, n in ledger.counts().items() if status in _REVIEWABLE)
        except Exception:  # the list cannot be read: “Re-screen with the settings…” is still there
            return
        if not changing:
            return
        kept = "Retracted articles, duplicates, " + ("" if screen.propose_closed else
                                                     "articles no free copy is known for, ") + \
               "and the yes or no you set by hand stay as they are."
        if screen.relevance_score:
            question = (f"The relevance score is now on.\n\n{changing:,} article(s) proposed and not downloaded yet "
                        "were chosen without it. Check them against the score now? Those below the minimum score "
                        f"({screen.min_score:g}) are no longer proposed.\n\nThe yes or no you set by hand stays as it is.")
        else:
            question = (f"The relevance score is now off.\n\n{changing:,} article(s) were skipped by their score and are "
                        "not downloaded. Check all the skipped articles again now? With the score off, they are "
                        f"proposed for download.\n\n{kept}")
        answer = self._ask_yes_no("Check the skipped articles" if not screen.relevance_score else
                                  "Check the proposed articles",
                                  question + "\n\nAnswered No, nothing changes: “Re-screen with the settings…” does "
                                  "it later.")
        if answer is None:
            self.activity.write("--- The question about the articles scored before could not be shown: nothing "
                                "changed. “Re-screen with the settings…” checks them again.")
        if not answer:
            if answer is not None:
                self.harvest.keep_decisions()  # said No: the next search or download does not decide them again either
            return
        if self._home_ok("The re-screen"):
            self._start_rescreen(self._harvest(), waiting, keep_hand=True)

    def _ask_yes_no(self, title: str, message: str) -> Optional[bool]:
        """A yes-or-no question over this window. On macOS, Tk can fail to show it attached to the window (a TclError
        with no message): it is then asked on its own. None when it cannot be shown at all — taken as a No."""
        for options in ({"parent": self}, {}):
            try:
                return bool(messagebox.askyesno(title, message, **options))
            except tk.TclError:
                continue
        return None

    def _settings_saved(self, path: str) -> None:
        """Settings saved (from this window's "Search settings…" or another one): this job file reloaded."""
        mine = self.job_file.get()
        if mine and not self.running() and os.path.abspath(mine) == os.path.abspath(path):
            self.load_job()

    def _job_saved(self, path: str) -> None:
        if self.running():  # the step under way reads the file again at its next checkpoint (_settings_followed says it)
            self.status.set("Settings saved — the step under way follows them from its next checkpoint.")
            return
        from mme.extraction.gui.widgets import short_path
        self.job_file.set(short_path(path))  # on another drive (Windows): as it is
        self.load_job()

    def _check(self) -> None:
        if self.job is None:
            messagebox.showinfo("MoukhlijMatExtract", "Choose a job file first: the check tries the sources it lists.", parent=self)
            return
        from mme.extraction.gui.single import existing, open_once
        shown = existing("setup-check")  # one check at a time: asked again, its window comes back, …
        if shown is not None and shown.job is not self.job:
            shown.destroy()  # … unless it is the check of another job file
        open_once("setup-check", "The check of the setup", self,
                  lambda: CheckDialog(self, self.job, self.output.get(), getattr(self.app, "open_keys", None)))

    # ------------------------------------------------------------------
    # The candidates and their review
    # ------------------------------------------------------------------
    def show_candidates(self, reload: bool = True, papers: Optional[List[Listed]] = None) -> None:
        """The Candidates tab. `reload`: read the ledger again (after a step or a decision); without it, a
        filter or a word typed works on the papers already read — tens of thousands of them. `papers`:
        the list a step read on its own thread (the window then reads nothing)."""
        if hasattr(self, "downloads") and (reload or papers is not None):
            self.downloads.show(force=True)  # after a step, or another job: the Downloads tab follows (not per keystroke)
        if papers is not None:
            candidates = papers
            self._candidates = {c.key: c for c in candidates}
        elif reload or not self._candidates:
            candidates = self.harvest.ledger.listed() if self.harvest is not None else []
            self._candidates = {c.key: c for c in candidates}
        else:
            candidates = list(self._candidates.values())
        wanted, text = self.filter_var.get(), self.search_var.get().strip().lower()
        papers_shown = self._candidates
        self.table.fill_from([c.key for c in candidates if _shown(c, wanted, text)], lambda key: _row(papers_shown[key]))
        if not candidates:
            self.counts.set("the selected rows. Nothing searched yet: press “2 · Search”." if self.job is not None else "")
        else:
            waiting = [c for c in candidates if c.status in _REVIEWABLE]
            self.counts.set(
                f"the selected rows · {sum(c.decision == YES for c in waiting)} yes, {sum(c.decision == NO for c in waiting)} no"
                f" · {sum(c.status in _FETCHED for c in candidates)} downloaded · "
                f"{sum(c.status in (FAILED, CLOSED) for c in candidates)} failed/closed · {len(self.table)} of {len(candidates)} shown")
        if reload or papers is not None:
            self.show_pipeline(force=True)
        if not self.running():
            self.status.set(f"Ledger: {self.harvest.summary()}." if self.harvest is not None else "")

    def _decide(self, answer: str, keys: Optional[List[str]] = None) -> None:
        """Marks the selected papers yes or no. A paper already fetched keeps its state."""
        if self.harvest is None or self.running():
            return
        changed = 0
        for key in keys if keys is not None else self.table.selected():
            candidate = self._candidates.get(key)
            # A yes or no given here is a person's, also when it confirms the proposal (learn.py learns from it).
            if candidate is not None and candidate.status in _REVIEWABLE and (
                    candidate.decision != answer or candidate.decided_by != "hand"):
                self.harvest.ledger.update(key, decision=answer, decided_by="hand")
                changed += 1
        if changed:
            # The review list is the same list: what was decided here is what the terminal will read.
            self._write_review(self.harvest)
            self.show_candidates()

    def _write_review(self, harvest) -> bool:
        """The review list written again; said when it cannot be (on Windows, it is open in Excel). The answers are in
        the job's list either way."""
        try:
            harvest.ledger.write_review(harvest.review_path, safefile.MOMENT)
            return True
        except OSError as error:
            messagebox.showerror("MoukhlijMatExtract", f"The review list could not be saved; your answers are kept.\n\n{error}",
                                 parent=self)
            return False

    def _details(self, key: str) -> None:
        c = self.harvest.ledger.get(key) if self.harvest is not None else None
        if c is None:
            return
        link = f"https://doi.org/{c.doi}" if c.doi else (f"https://arxiv.org/abs/{c.arxiv_id}" if c.arxiv_id else c.landing_url)
        pairs = [("Title", c.title), ("Authors", ", ".join(c.authors) or "NONE"),
                 ("Journal, year", f"{c.journal or 'NONE'}, {c.year or 'NONE'} ({c.publisher or 'publisher unknown'})"),
                 ("Link", link or "NONE"),
                 ("Decision", (c.decision or "none yet") + (" (yours)" if c.decided_by == "hand" else "")),
                 ("Model of your decisions", f"{c.model_yes:.2f} chance of a yes (it decides nothing)"
                  if c.model_yes >= 0 and c.status == SCREENED else "no guess"),
                 ("State", _state(c)),
                 ("Score and why", f"{c.score:g} — {c.why}"), ("Access", f"{c.access} (open-access status: {c.oa_status or 'unknown'})"),
                 ("Flags", " ".join(c.flags) or "none"), ("Found by", "; ".join(c.found_by) or "NONE"),
                 ("Abstract", c.abstract or "NONE"),
                 ("Abstract from", abstract_basis(c))]
        actions: List[Tuple[str, Callable[[], None]]] = []
        if link:
            actions.append(("Open its page", lambda: webbrowser.open(link)))
        if c.status in _REVIEWABLE and not self.running():
            actions += [("✓ Yes", lambda: self._decide(YES, [key])), ("✗ No", lambda: self._decide(NO, [key]))]
        DetailsDialog(self, c.title[:80] or key, pairs, actions)

    # ------------------------------------------------------------------
    # The steps
    # ------------------------------------------------------------------
    def _buttons(self) -> None:
        busy = self.running()
        ready = "normal" if self.job is not None and not busy else "disabled"
        for button in (self.fetch_dois_button, self.search_button, self.download_button, self.extract_button,
                       self.rescreen_button, self.again_button):
            button.configure(state=ready)
        self._show_dois_note()
        self.stop_button.configure(state="normal" if busy else "disabled")
        self.set_pause_button(busy)
        self.edit_button.configure(state="disabled" if busy else "normal")
        self.webscraping_settings_button.configure(state=ready)  # saved in the job file: one is needed
        self.delete_button.configure(state="disabled" if busy else "normal")
        self.evaluate_button.configure(state="disabled" if busy else "normal")

    def holds_ledger(self) -> bool:
        return self.harvest is not None

    def _outputs_deleted(self, deleted: bool) -> None:
        if deleted:
            self._papers = Tally()
            self.activity.write("--- Outputs deleted.")
        self.load_job()  # the ledger again (a new one if it was deleted), and what it holds
        self.app.database_changed()

    def _steps(self) -> Tuple[ttk.Button, ...]:
        return self.fetch_dois_button, self.search_button, self.download_button, self.extract_button

    def _current(self, button: ttk.Button) -> None:
        """The button of the step that runs now is green."""
        theme.mark(button, self._steps())

    def show_notice(self, text: str) -> None:
        """The line of the papers a busy service refused (empty: no line)."""
        self.notice.set(f"⏳ {text}" if text else "")
        if text and not self._notice_label.winfo_manager():
            self._notice_label.pack(fill="x", pady=(0, 6), after=self._notice_after)
        elif not text and self._notice_label.winfo_manager():
            self._notice_label.pack_forget()

    def show_pipeline(self, force: bool = False) -> None:
        """The line of the whole pipeline (Harvest.pipeline): counted again at once when `force`, else at most every
        _PIPELINE_EVERY seconds (a running step calls it after each paper or search)."""
        note = getattr(self, "pipeline_note", None)
        now = time.monotonic()
        if note is None or (not force and now - getattr(self, "_pipeline_at", 0.0) < _PIPELINE_EVERY):
            return
        self._pipeline_at = now
        if self.harvest is None:
            note.set("")
            return
        try:
            text = self.harvest.pipeline()
            if text != note.get():
                note.set(text)
        except Exception as error:  # a ledger closed meanwhile (another job): the line waits for the next count
            logging.debug(f"The pipeline could not be counted: {error}")

    def _pipeline_lines(self) -> List[str]:
        """The whole pipeline, for a card: the step just done seen within every run together."""
        if self.harvest is None:
            return []
        try:
            return [self.harvest.pipeline()]
        except Exception as error:
            logging.debug(f"The pipeline could not be counted: {error}")
            return []

    def _run(self, work: Callable[..., None], *arguments: object) -> None:
        """Starts a step on its own thread; `_finished` puts the buttons back whatever happens."""
        self.stop_event.clear()
        self.card.hide()
        self.card.outcome, self._result_due = None, True  # none yet: a step that ends without one gets it in _finished
        self.show_notice("")
        self._started, self._services, self._fetched_titles = time.time(), Counter(), []
        self._pace = Pace()  # the time left of the phase under way
        self._missed: List[Tuple[str, str]] = []  # (key, status) of the papers the download did not get
        # The job file is followed while the step runs: saved again (a settings window, by hand), what changed holds
        # for the step from its next checkpoint. The window's own ticks are kept on top of the file.
        job_path, harvest = self.job_file.get(), self.harvest
        if harvest is not None:
            harvest.on_settings = lambda changed: self.app.post(self._settings_followed, changed)

        def guarded() -> None:
            unfollow = harvest.follow(job_path, self.stop_event, self._window_ticks) if harvest is not None else None
            try:
                with runcontrol.bound(self.stop_event):  # its web requests pause with the step
                    work(*arguments)
            except Stopped:
                self.app.post(self.activity.write, "Stopped before it started.")
            except runcontrol.StepStopped:
                self.app.post(self.activity.write, "Stopped — what was finished is kept.")
            except Exception as error:  # the window must survive a failed step
                self._step_failed = True
                said = crashlog.step_failed("This step of the web scraping", error)
                self.app.post(self.activity.write, f"This step failed: {said}")
                self.app.post(self.card.show, Card(f"{self._step_name()} failed", CARD_FAILED, said,
                                                   self._progress_stats(), self._pipeline_lines(),
                                                   [("Show the log", lambda: self.book.select(self.activity))],
                                                   self._started, step=self._step_name()))
            finally:
                if unfollow is not None:
                    try:  # a last look: settings saved in the step's last second hold for what comes next
                        self.stop_event.look(force=True)
                    except BaseException:  # stopped meanwhile: nothing to look at any more
                        pass
                    unfollow()
                # The list of papers for the table, read here — tens of thousands of them: read by the window,
                # it would freeze it for seconds after each step (and after Stop).
                papers = None
                if self.harvest is not None:
                    try:
                        papers = self._papers_read or self.harvest.ledger.listed()
                    except Exception:
                        papers = None
                self._papers_read = None
                self.app.post(self._finished, papers)

        self._working = True
        self._show_progress(True)
        self._step_failed = False
        self._papers_read = None  # the list of papers a step already read for its card (handed on to the table)
        self._thread = threading.Thread(target=guarded, daemon=True)
        self._thread.start()
        self._buttons()

    def _progress_stats(self) -> List[Stat]:
        """How far the step went, from its progress: for a step stopped or failed before it had a result of its own."""
        if self.tracker is None:
            return []
        stats = [Stat(number(p.done), p.unit or p.title.lower(), hint=f"of {number(p.total)} · {p.title}")
                 for p in self.tracker.phases.values() if p.started is not None and p.total]
        return stats + [Stat(number(n) if isinstance(n, int) else str(n), name) for name, n in self.tracker.counters.items()]

    def _step_name(self) -> str:
        """The step under way, as its button says it."""
        return self.tracker.title.removeprefix("Web scraping · ") if self.tracker is not None else "This step"

    def _finished(self, papers: Optional[List[Listed]] = None) -> None:
        self._working = False  # here, after what the step posted before (running(): its results are shown)
        if self.tracker is not None and self.tracker.ended is None:
            self.tracker.finish("failed" if getattr(self, "_step_failed", False) else
                                "stopped" if self.stop_event.is_set() else "done")
        style_running(self.status_label, False)
        show_stop_note(self.stop_note, self.tracker, False)
        still(self.progress)
        self.progress.configure(mode="determinate", value=0)
        self._show_progress(False)
        for button in self._steps():
            theme.unmark(button)
        self._buttons()
        self.show_candidates(papers=papers)
        due, self._result_due = self._result_due, False
        if due and self.card.outcome is None:  # stopped before it had anything to say
            self.card.show(Card(f"{self._step_name()} stopped", WARNING, "What was finished is saved; the next run goes on "
                                "from there.", self._progress_stats(), self._pipeline_lines(), started=self._started,
                                step=self._step_name()))
        search_next, self._search_next = self._search_next and not self.stop_event.is_set(), False
        if search_next:
            self.after(50, lambda: self.search(chained=True))
        if getattr(self, "_download_next", False):
            self._download_next = False
            self.after(50, lambda: self.download(chained=True))
        self.app.database_changed()

    def stop(self) -> None:
        if self.running():
            self.stop_event.set()
            self.status.set("Stopping — what was found is scored and saved, then the buttons come back (a few seconds) …")
            self.stop_button.configure(state="disabled")
            self._pause.configure(text="Pause", state="disabled", style="TButton")
            thread = self._thread  # tied to this step: a step started next is not "stopping"
            busy.stopping(self, lambda: self.running() and self._thread is thread)

    # 2 · Search -----------------------------------------------------------
    def search(self, chained: bool = False) -> None:
        """2 · Search: the keywords saved in the job, and the DOIs "1 · Fetch DOIs" saved — it fetches none. Pressed,
        or by itself after 1 · Fetch DOIs (`chained`: the box "After 1 · Fetch DOIs, search the articles")."""
        if self.job is None or self.running() or not self._home_ok("The search"):
            return
        s = self.job.search
        saved = _count_lines(self._doi_txt())
        if not saved and not chained:  # (chained: nobody may be there to answer; the keywords are searched)
            go_on = messagebox.askyesno(
                "No DOIs saved yet",
                f"The DOI list is empty ({self._doi_csv()}): no DOI has been fetched yet.\n\n"
                "Press “1 · Fetch DOIs” first to collect the DOIs of the topic, then “2 · Search”.\n\n"
                f"Search now with the {len(s.queries)} saved keywords only?", parent=self)
            if not go_on:
                return
        harvest = self._harvest()
        self.status.set(f"Searching with {saved:,} saved DOIs and {len(s.queries)} saved keywords …" if saved else
                        f"Searching with the {len(s.queries)} saved keywords only (no DOI saved) …")
        turn(self.progress)
        self.activity.write(f"--- Search: {len(s.queries)} saved keywords in {', '.join(s.sources)}; "
                            + (f"{saved:,} saved DOIs ({self._doi_csv()})" if saved else "no DOI saved"))
        self._current(self.search_button)
        self._show_step(None, done=False)  # no step ticked yet
        self._chain_download = self.search_then_download.get()
        if self._chain_download:
            self.activity.write("--- Then the papers proposed are downloaded"
                                + (", then extracted." if self.then_extract.get() else "."))
        phases = [("keywords", "Searching the keywords", "searches")]
        if s.fulltext_queries:
            phases.append(("fulltext", "Searching the full texts (OpenAlex)", "papers"))
        phases.append(("records", "Completing the new papers' records (OpenAlex)", "papers"))
        if not self.job.screen.relevance_score:
            self.activity.write("--- Relevance score off: no abstract is looked up; every paper found is proposed.")
        elif self.articles_filter.get():
            phases.append(("abstracts", "Looking for the missing abstracts", "papers"))
        else:
            self.activity.write("--- Articles filter off: no abstract is looked up; papers without one are proposed.")
        if s.snowball:
            phases.append(("snowball", "Snowballing", "papers kept"))
        phases.append(("screen", "Scoring the papers against the topic", "papers"))
        finished, planned = harvest.searches_planned()  # a search stopped and started again goes on from there
        self._track("2 · Search", phases, {"keywords": planned},
                    f"Searching with {saved:,} saved DOIs and {len(s.queries)} saved keywords" if saved else
                    f"Searching with the {len(s.queries)} saved keywords only (no DOI saved)",
                    "the papers found so far are saved and scored, and the next search goes on from there",
                    before={"keywords": finished})
        self._run(self._search_work, harvest, self.job_file.get())

    def _search_work(self, harvest: Harvest, job_path: str) -> None:
        before = harvest.ledger.last_row()
        try:
            harvest.discover(job_path=job_path, collect_dois=False)  # the DOIs: those "1 · Fetch DOIs" saved
            harvest.on_step("screen")
            harvest.screen(approve=False)  # the decisions stay proposals: the review is made in the table
        except runcontrol.StepStopped:  # stopped in the middle: what was found is kept, and said below
            pass
        harvest.on_step(None)
        self._papers_read = harvest.ledger.listed()  # read here, once: the card and the table use it
        self.app.post(self._searched, harvest.found_after(before), self._papers_read)

    def _track(self, title: str, phases, totals, what: str, saved: str = "",
               before: Optional[Dict[str, int]] = None) -> Tracker:
        """A step followed from its start: its estimate in the line (dark yellow until it ends), and the details window
        on it."""
        self.tracker = Tracker("web", f"Web scraping · {title}", phases,
                               controls={"pause": self.toggle_pause, "stop": self.stop,
                                         "paused": lambda: bool(getattr(self.stop_event, "paused", False))},
                               saved_on_stop=saved)
        self.tracker.start(totals, before)
        self.status.set(self.tracker.start_text(what))
        style_running(self.status_label, True)
        show_stop_note(self.stop_note, self.tracker, True, fill="x", pady=(0, 6), after=self._notice_after)
        from mme.extraction.gui.single import existing  # an open details window follows the new step
        open_one = existing("progress:Web scraping")
        if open_one is not None:
            open_one.follow(self.tracker)
        return self.tracker

    def _search_progress(self, phase: str, done: int, total: int, detail: str, new: int) -> None:
        """How far the search is, in the status line and the progress bar: the phase, how many of how many, what it
        is asking now, the new papers so far, the time left."""
        if total <= 0 or phase not in _SEARCH_PHASES or not self._working or self.stop_event.is_set():
            return  # (a line that arrives after the step, or once Stop is pressed, does not hide what is said then)
        self.show_pipeline()
        title, things = _SEARCH_PHASES[phase]
        tracker = self.tracker
        if tracker is not None and phase in tracker.phases:
            tracker.update(phase, done, total, detail,
                           {"new papers": new} if phase in ("keywords", "fulltext", "snowball") else None)
            self.show_progress(self.progress, tracker)  # the whole step: the number the details window shows too  # (a pause or a lost network stays said)
            return
        still(self.progress)
        self.progress.configure(mode="determinate", maximum=total, value=min(done, total))
        text = f"{title} — {done:,} of {total:,} {things}"
        if detail:
            text += f" · {detail}"
        if phase in ("keywords", "fulltext", "snowball"):
            text += f" · {new:,} new paper{'' if new == 1 else 's'} so far"
        self.show_status(text + self._pace.left(phase, done, total))

    def _show_step(self, step: Optional[str], done: bool = True) -> None:
        """The step of the search under way (▶, blue) and those done before it (✓, green); `step` None:
        the search is over (every step ticked when `done`, else none)."""
        keys = [key for key, _ in _GUI_STEPS]
        if step is not None and step not in keys:
            return  # a step the window does not show (Fetch DOIs: its own button here)
        if (step is not None or done) and not self._search_flow.winfo_manager():
            self._search_flow.pack(fill="x", pady=(4, 0), after=self._uses_row)
        elif step is None and not done:
            self._search_flow.pack_forget()
        current = keys.index(step) if step in keys else (len(keys) if done else -1)
        for index, key in enumerate(keys):
            text = self._step_texts.get(key, key)
            if index < current:
                self._step_labels[key].configure(text="✓ " + text, foreground=_DONE, font=_NORMAL_FONT)
            elif index == current:
                self._step_labels[key].configure(text="▶ " + text, foreground=_NOW, font=_BOLD_FONT)
            else:
                self._step_labels[key].configure(text=text, foreground=_QUIET, font=_NORMAL_FONT)

    def _searched(self, found: Dict[str, object], everything: List[Listed]) -> None:
        """`found`: what this search brought (Harvest.found_after)."""
        # Searched to the end: the download follows, when asked for, once the buttons are back.
        # The box as it is now: ticked or unticked during the search, it holds.
        self._download_next, self._chain_download = self.search_then_download.get() and not self.stop_event.is_set(), False
        # Proposed: marked yes and not fetched yet, whatever screening left them as (screened or approved).
        proposed = sum(1 for c in everything if c.status in _REVIEWABLE and c.decision == YES)
        self.activity.write(f"Search {'stopped' if self.stop_event.is_set() else 'finished'}: {found['found']:,} papers "
                            f"new to the ledger, {found['accepted']:,} accepted, {found['refused']:,} refused; "
                            f"{proposed:,} proposed for download by the screening. “3 · Download” takes "
                            "them as they are; changing a decision in the Candidates tab first is optional.")
        self.filter_var.set(_FILTERS[0])
        self.book.select(self.review)
        self.card.show(self._search_card(found, everything))

    def _search_card(self, found: Dict[str, object], everything: List[Listed]) -> Card:
        """The result of a search, ended or stopped: how many articles it found, accepted and refused, and why."""
        waiting = [c for c in everything if c.status in _REVIEWABLE and c.decision == YES]
        closed = sum(1 for c in everything if c.status in _REVIEWABLE and "no-open-copy-known" in (c.flags or []))
        added, refused = found["found"], found["refused"]
        if added:
            stats = [Stat(number(added), "new articles found", hint=f"{number(len(everything))} in the list"),
                     Stat(number(found["accepted"]), "accepted", GOOD, "of the new ones"),
                     Stat(number(refused), "refused", BAD if refused else GREY, "of the new ones")]
            if found["not_judged"]:
                stats.append(Stat(number(found["not_judged"]), "not judged yet", GREY, "the next search judges them"))
        else:  # nothing new: what the list holds
            no = sum(1 for c in everything if c.status in _REVIEWABLE and c.decision != YES)
            judged = sum(1 for c in everything if c.status != "new")
            stats = [Stat("0", "new articles found", GREY, f"{number(len(everything))} in the list"),
                     Stat(number(judged - no), "accepted", GOOD, "in the whole list"),
                     Stat(number(no), "refused", BAD if no else GREY, "in the whole list")]
        stats.append(Stat(number(len(waiting)), "waiting to be downloaded", GOOD, "in the whole list"))
        lines = []
        if found["reasons"]:
            lines.append("Refused: " + " · ".join(f"{number(n)} {why}" for why, n in found["reasons"].items()))
        if found["off_topic"]:
            lines.append(f"The relevance score is off (Webscraping settings): {number(found['off_topic'])} of the accepted ones "
                         "have a score of 0, off the topic most likely. Turned on, it refuses them.")
        if found["kept"]:
            lines.append(f"{number(found['kept'])} of the accepted ones were refused by the screening, then kept: “Download the "
                         "papers the screening rejected” is on (Webscraping settings).")
        # The screening has decided already: the download takes its proposals as they are. Checking them is optional.
        actions = [(f"Download the {number(len(waiting))} proposed", self.download)] if waiting else []
        actions.append(("Check the list first (optional)" if waiting else "Review the candidates",
                        lambda: self.book.select(self.review)))
        if self.stop_event.is_set():
            return Card("Search stopped", WARNING,
                        "What was found is kept. Press “2 · Search” again to go on: the searches already answered are "
                        "skipped, the one cut short is run again.",
                        stats, lines + self._pipeline_lines(), [("Search again", self.search), *actions], self._started,
                        step="2 · Search")
        stats += [Stat(number(closed), "no open copy known", GREY, "in the whole list"),
                  Stat(number(_count_lines(self._doi_txt())), "DOIs searched with", hint="saved by “1 · Fetch DOIs”"),
                  *self._watch_stats("search")]
        if not added:
            return Card("Search finished — nothing new", NOTHING,
                        f"The searches gave no paper the list did not have ({number(len(everything))} in it). Change "
                        "or add searches in “Search settings…”.", stats, self._pipeline_lines(), actions, self._started,
                        step="2 · Search")
        best = max(waiting, key=lambda c: c.score, default=None)
        if best is not None:
            lines.append(f"Best match: {best.title or best.key} ({best.year or 'year ?'}, score {best.score:g})")
        return Card("Search finished", "done",
                    "The accepted articles are ready: download them now — checking or changing the list in the Candidates "
                    "tab first is optional.",
                    stats, lines + self._pipeline_lines() + self._watch_lines(), actions, self._started, step="2 · Search")

    # Re-screen ------------------------------------------------------------
    def rescreen(self) -> None:
        """The papers screened before and not downloaded yet, decided again with the job's settings of now."""
        if self.job is None or self.running() or not self._home_ok("The re-screen"):
            return
        harvest = self._harvest()
        waiting = sum(1 for c in self._candidates.values() if c.status in _REVIEWABLE)
        if not waiting:
            messagebox.showinfo("MoukhlijMatExtract", "No paper to re-screen: every paper of the list is downloaded, "
                                "or was tried already.", parent=self)
            return
        closed = ("Papers no free copy is known for are kept: the repositories and the publishers' services are "
                  "asked, and what none of them has goes to the list of papers to download by hand."
                  if self.job.screen.propose_closed else
                  "Papers no free copy is known for are left out. To keep them, tick “Also keep papers no free copy is "
                  "known for” in “Search settings…” → “3 · Which papers” first.")
        if not messagebox.askyesno(
                "Re-screen the papers",
                f"Decide again, with the settings of the job file now, the {waiting:,} paper(s) not downloaded yet?\n\n"
                f"{closed}\n\nA yes or no you set by hand in this table is decided again too. Papers downloaded, "
                "failed or closed are not touched.", parent=self):
            return
        self._start_rescreen(harvest, waiting)

    def _start_rescreen(self, harvest: Harvest, waiting: int, keep_hand: bool = False) -> None:
        self.status.set(f"Re-screening {waiting:,} paper(s) …")
        turn(self.progress)
        self.activity.write(f"--- Re-screen of {waiting:,} paper(s) with the settings of {self.job_file.get()}"
                            + (" (the yes or no set by hand kept)" if keep_hand else ""))
        self._track("Re-screen", [("screen", "Scoring the papers again", "papers")], {"screen": waiting},
                    f"Re-screening {waiting:,} paper(s)")
        self._run(self._rescreen_work, harvest, keep_hand)

    def _rescreen_work(self, harvest: Harvest, keep_hand: bool = False) -> None:
        counts = harvest.rescreen(keep_hand=keep_hand)
        self._papers_read = harvest.ledger.listed()
        self.app.post(self._rescreened, counts, self._papers_read)

    def _rescreened(self, counts: Dict[str, int], everything: List[Listed]) -> None:
        waiting = [c for c in everything if c.status in _REVIEWABLE and c.decision == YES]
        changed = counts["proposed"] or counts["dropped"]
        actions = [("Review the candidates", lambda: self.book.select(self.review))]
        if waiting:
            actions.insert(0, (f"Download the {number(len(waiting))} proposed", self.download))
        self.filter_var.set(_FILTERS[0])
        self.book.select(self.review)
        self.card.show(Card(
            "Re-screened", "done" if changed else NOTHING,
            f"{number(counts['rescored'])} paper(s) not downloaded yet decided again with the settings of "
            f"{self.job_file.get()}." + (" Press “3 · Download” to fetch the proposed ones." if waiting else ""),
            [Stat(number(counts["proposed"]), "newly proposed", GOOD),
             Stat(number(counts["dropped"]), "no longer proposed", GREY),
             Stat(number(len(waiting)), "proposed in all", GOOD, "waiting to be downloaded"),
             Stat(number(sum(1 for c in everything if c.status in _REVIEWABLE and c.decision != YES)), "refused in all", GREY)],
            self._pipeline_lines(), actions, self._started, step="Re-screen"))

    # Test again -------------------------------------------------------------
    def test_again(self) -> None:
        """“Test again…”: the papers given up on — failed, closed, rejected — put back in line for the next download."""
        if self.job is None or self.running() or not self._home_ok("Testing papers again"):
            return
        counts = self._harvest().to_put_back()
        if not any(counts[kind] for kind in (FAILED, CLOSED, REJECTED, "hand")):
            messagebox.showinfo("MoukhlijMatExtract", "No paper to test again: none failed, was closed or was rejected.",
                                parent=self)
            return
        from mme.extraction.gui.single import open_once
        open_once("test-again", "Test papers again", self, lambda: RetryDialog(self, counts, self._start_test_again))

    def _start_test_again(self, kinds: List[str], hand: bool) -> None:
        if self.job is None or self.running():  # a step started while the question was open
            return
        harvest = self._harvest()
        self.status.set("Putting the papers back in line …")
        turn(self.progress)
        self.activity.write(f"--- Test again: the {', '.join(kinds)} papers put back in line"
                            + (", those answered No included" if hand else ""))
        self._track("Test again", [("screen", "Checking the papers again", "papers")], {},
                    "Putting the papers back in line")
        self._run(self._test_again_work, harvest, kinds, hand)

    def _test_again_work(self, harvest: Harvest, kinds: List[str], hand: bool) -> None:
        back = harvest.put_back(kinds, hand)
        self._papers_read = harvest.ledger.listed()
        self.app.post(self._tested_again, back, kinds)

    def _tested_again(self, back: Dict[str, int], kinds: List[str]) -> None:
        total = back[FAILED] + back[CLOSED] + back[REJECTED] + back["copies"]
        names = ((FAILED, "failed"), (CLOSED, "closed"), (REJECTED, "rejected"))
        stats = [Stat(number(back[kind]), f"{name}, back in line", GOOD if back[kind] else GREY)
                 for kind, name in names if kind in kinds]
        if REJECTED in kinds:
            stats += [Stat(number(back["copies"]), "second copies to try", GOOD if back["copies"] else GREY,
                           "their paper could not be had"),
                      Stat(number(back["rejected_left"]), "still rejected", GREY, "copies, retracted, off topic")]
        self.card.show(Card(
            "Papers to test again", "done" if total else NOTHING,
            f"{number(total)} paper(s) are back in line." + (" Press “3 · Download” to try them." if total else ""),
            stats, self._pipeline_lines(), [("Download the papers in line", self.download)] if total else [], self._started,
            step="Test again"))

    # With DOIs --------------------------------------------------------------
    def results_extra(self) -> List[Tuple[str, str]]:
        """The files of the web scraping kept beside its results folder, for "Browse the CSV files…"."""
        files = [("DOI list of 1 · Fetch DOIs", self._doi_csv())]
        if self.job is not None:
            files.insert(0, ("Candidates of 2 · Search (the review list)",
                             os.path.join(self.job.fetch.folder, "candidates.csv")))
            files.append(("Papers to download by hand", os.path.join(self.job.fetch.folder, HAND_LIST)))
        return files

    def _doi_csv(self) -> str:
        """Where "1 · Fetch DOIs" saves the DOIs and "2 · Search" reads them: the job's doi_list."""
        return self.job.search.doi_list if self.job is not None and self.job.search.doi_list else _dois_csv()

    def _doi_txt(self) -> str:
        return os.path.splitext(self._doi_csv())[0] + ".txt"

    def _show_dois_note(self) -> None:
        """How many DOIs are saved (and when they were fetched), and how many keywords."""
        total = _count_lines(self._doi_txt())
        keywords = f"{len(self.job.search.queries) if self.job is not None else 0:,} keywords"
        if total:
            try:
                when = time.strftime("fetched %d %b %Y %H:%M · ", time.localtime(os.path.getmtime(self._doi_txt())))
            except OSError:
                when = ""
            self.dois_note.set(f"{total:,} DOIs saved")
            self._dois_label.configure(foreground=_DONE)
            self.keywords_note.set(f"· {when}2 · Search uses them with the {keywords}")
        else:
            self.dois_note.set("No DOI saved yet")
            self._dois_label.configure(foreground=_EMPTY)
            self.keywords_note.set("— press “1 · Fetch DOIs” to collect them; 2 · Search then uses them with the "
                                   f"{keywords}")

    def fetch_dois(self) -> None:
        """1 · Fetch DOIs (mme-dois): the job's keywords asked of OpenAlex, Crossref, Semantic Scholar and
        arXiv; the DOIs they give are saved in the DOI list, which "2 · Search" then searches with."""
        if self.job is None or self.running() or not self._home_ok("Fetch DOIs"):
            return
        from mme.extraction.gui.progress import Timings
        from mme.extraction.gui.progress_text import duration
        searches = len(self.job.search.queries)
        resumed = os.path.exists(os.path.splitext(self._doi_csv())[0] + ".searched.json")
        pace, measured = Timings().seconds("dois")
        estimate = (f"\n\nTime: about {duration(pace * searches)} for the {searches:,} keywords of the job "
                    f"({'from your earlier runs' if measured else 'a first guess, made better by each run'}); "
                    "a number of DOIs asked for can end it sooner.") if searches and not resumed else ""
        if resumed:
            estimate = "\n\nIt goes on from where the last one ended: the searches already answered are not asked again."
        answer = simpledialog.askstring(
            "MoukhlijMatExtract · Fetch DOIs",
            "How many NEW DOIs should be added to the list?\n\nLeave it empty for no limit: the search goes on "
            "until you press Stop (every DOI found is kept). They come from OpenAlex, Crossref, Semantic Scholar "
            "and arXiv, for the searches of the job file." + estimate, initialvalue=self._last_count, parent=self)
        if answer is None:
            return
        answer = answer.strip()
        if answer and not (answer.isdigit() and int(answer) >= 1):
            messagebox.showerror("MoukhlijMatExtract", f"“{answer}” is not a whole number from 1 up (or leave it "
                                 "empty for no limit).", parent=self)
            return
        self._last_count = answer
        count = int(answer) if answer else None
        harvest = self._harvest()
        self.status.set(f"Fetching {count:,} new DOIs …" if count else
                        "Fetching DOIs with no limit — press Stop to end; every DOI found is kept …")
        turn(self.progress)
        self.activity.write("--- Fetch DOIs" + (f": {count:,} new" if count else ": no limit (until Stop)"))
        self.book.select(self.activity)
        self._current(self.fetch_dois_button)
        self._track("1 · Fetch DOIs", [("dois", "Fetch DOIs", "searches"),
                                       ("late", "Keywords done, waiting for the slower sites", "searches")],
                    {} if resumed else {"dois": searches},  # (how many are done is said once the list is read)
                    f"Fetching {count:,} new DOIs" if count else "Fetching DOIs with no limit — Stop ends it",
                    "every DOI found so far is saved in the DOI list")
        self._run(self._fetch_dois_work, harvest, count, self.job_file.get())

    def _fetch_dois_work(self, harvest: Harvest, count: Optional[int], job_path: str) -> None:
        import contextlib
        from mme.web.Fetch_DOIs import get_dois
        before, failed = _count_lines(self._doi_txt()), False
        self._missed = None  # (how many searches this run missed, by which sites): said at its end
        argv = (["--count", str(count)] if count else []) + ["--out", self._doi_csv()]
        if job_path and os.path.exists(job_path):
            argv += ["--job", job_path]
        with contextlib.redirect_stdout(_LinesTo(self._doi_line)):
            try:
                get_dois.main(argv)
            except SystemExit as error:  # the command's own way to say it cannot run
                if error.code not in (None, 0):
                    failed = True
                    print(f"Fetch DOIs could not run: {error.code}")
        total = _count_lines(self._doi_txt())
        self.app.post(self._dois_fetched, total - before, total, count, failed)

    def _doi_line(self, line: str) -> None:
        self.app.post(self.activity.write, line)
        match = _KEYWORD_LINE.match(line.strip())
        if match:
            self.app.post(self._doi_progress, *match.groups())
            return
        match = _WAITING_LINE.match(line.strip())
        if match:
            self.app.post(self._doi_waiting, *match.groups())
            return
        match = _MISSED_LINE.match(line.strip())
        if match:
            self._missed = (int(match[1].replace(",", "")), match[2].split("; "))
            return
        match = _REFUSED_LINE.match(line.strip())
        if match:
            self.app.post(self._doi_refused, *match.groups())

    def _doi_waiting(self, done: str, total: str, left: str, so_far: str) -> None:
        """Fetch DOIs, its keywords all asked: how far the slower sources are, and what each has left."""
        if not self._working or self.stop_event.is_set():
            return
        done_n, total_n = int(done), max(int(total), 1)
        if self.tracker is not None and "late" in self.tracker.phases:
            self.tracker.update("late", done_n, total_n, f"left: {left}", {"new DOIs so far": so_far})
            self.show_progress(self.progress, self.tracker)
            return
        self.show_status(f"Fetch DOIs — keywords done, waiting for the slower sites: {done_n:,} of {total_n:,} searches · "
                         f"left: {left} · new DOIs so far: {so_far}")

    def _doi_refused(self, searches: str, minutes: str) -> None:
        """Fetch DOIs, at its end: the watcher waits before it asks again what a source refused."""
        if self._working and not self.stop_event.is_set():
            self.show_status(f"Fetch DOIs — {int(searches):,} searches refused by busy sites · asked again after a pause "
                             f"of {minutes} min")

    def _doi_progress(self, place: Optional[str], places: Optional[str], done: Optional[str], total: Optional[str], at: Optional[str],
                      to_go: Optional[str], so_far: str) -> None:
        """Fetch DOIs: the searches done (keyword × source, those of the earlier runs too: a search stopped at 63 % and
        started again shows 63 %, not 0 %), the new DOIs so far (of how many asked), the time left."""
        if not self._working or self.stop_event.is_set():
            return
        done_n, total_n = int(done or place or 0), max(int(total or places or 1), 1)
        # (`so_far` is Fetch DOIs' own: “230”, or “230 of 500” when a number of DOIs was asked for)
        if self.tracker is not None and "dois" in self.tracker.phases:
            if self.tracker.phases["dois"].started is None:
                self.tracker.before["dois"] = done_n  # the earlier runs': not this run's pace
            # The time is reckoned on the keywords: a slow source leaves thousands of searches for the next run.
            self.tracker.update("dois", done_n, total_n, "", {"new DOIs so far": so_far},
                                timed=(int(at) - 1, int(to_go)) if at and to_go else None)
            self.show_progress(self.progress, self.tracker)
            return
        still(self.progress)
        self.progress.configure(mode="determinate", maximum=total_n, value=min(done_n, total_n))
        self.show_status(f"Fetch DOIs — {done_n:,} of {total_n:,} searches · new DOIs so far: {so_far}"
                         + self._pace.left("dois", done_n, total_n))

    def _dois_fetched(self, new: int, total: int, asked: Optional[int], failed: bool = False) -> None:
        stopped = self.stop_event.is_set()
        # The box as it is now; the search starts once the buttons are back (_finished).
        self._search_next = self.fetch_then_search.get() and not stopped and not failed
        if self._search_next:
            self.activity.write("--- Then the articles are searched (2 · Search).")
        self._show_dois_note()
        status = WARNING if stopped else "done" if new else NOTHING
        stats = [Stat(number(new), "new DOIs", GOOD if new else GREY), Stat(number(total), "DOIs saved")]
        said, actions = [], [("2 · Search with them", self.search),
                             ("Show the log", lambda: self.book.select(self.activity))]
        missed = getattr(self, "_missed", None)
        if missed:
            count, sites = missed
            stats.append(Stat(number(count), "searches missed", BAD, hint="asked again by the next run"))
            shown = sites if len(sites) <= 4 else sites[:3]  # (the card has room for four lines)
            said = [f"Missed — {site}" for site in shown]
            if len(sites) > len(shown):
                said.append(f"… and {len(sites) - len(shown)} more sites: see the list")
            listed = os.path.splitext(self._doi_csv())[0] + ".missed.csv"
            if os.path.exists(listed):
                actions.append(("Show the missed searches", lambda: open_path(listed)))
        if failed:
            self.card.show(Card("Fetch DOIs failed", CARD_FAILED, "The DOIs could not be fetched: the log says why. The DOIs "
                                f"already saved ({number(total)}) are kept.", stats, said, actions[1:], self._started,
                                step="1 · Fetch DOIs"))
            return
        self.card.show(Card(
            "Fetch DOIs stopped" if stopped else "DOIs fetched", status,
            f"{number(new)} new DOI(s) saved" + (f" (you asked for {number(asked)})" if asked else "")
            + f"; {number(total)} DOIs saved in all, in {self._doi_csv()}. "
            + ("“2 · Search” starts now" if self._search_next else "Press “2 · Search”") + ": it searches with them "
              "and the saved keywords, and checks each DOI like the keyword results (OpenAlex record, abstract, "
              "topic score).",
            stats, said, actions, self._started, step="1 · Fetch DOIs"))

    # 3 · Download ---------------------------------------------------------
    def download(self, chained: bool = False) -> None:
        """3 · Download — pressed, or by itself after 2 · Search (`chained`: the box "After 2 · Search, download
        the papers proposed")."""
        if self.job is None or self.running() or not self._home_ok("The download"):
            return
        harvest = self._harvest()
        kept_now = 0
        if self.job.screen.approve_rejected:  # Webscraping settings: the rejected papers are downloaded too
            self.status.set("Approving the papers the screening rejected (Webscraping settings) …")
            self.update_idletasks()
            # The review list is written from the ledger just below: a decision typed in it was read when the job
            # was opened, so it is not read again here (tens of megabytes).
            kept_now = harvest.ledger.approve_rejected(self.job.screen.propose_closed, REJECTED_BUT_KEPT)
            if kept_now:
                self.activity.write(f"--- Webscraping settings: {kept_now:,} paper(s) the screening rejected approved "
                                    "for download (“Download the papers the screening rejected”).")
                chained = False  # the table no longer shows them as they are now
        elif harvest.withdraw_rejected():  # turned off since: they are not downloaded any more
            chained = False
        candidates = list(self._candidates.values()) if chained and self._candidates else harvest.ledger.listed()
        # What the fetch will take: every paper marked yes that is not fetched yet, and those earlier downloads missed.
        wanted = [c for c in candidates if (c.status in _REVIEWABLE and c.decision == YES)
                  or (self._retry_on and retry.wanted(c))]
        hand = by_hand.waiting(harvest.folder)  # PDFs saved by hand: the download is what takes them in
        again = harvest.decisions_outdated()  # a filter changed: the download first decides the papers again
        if again:
            self.activity.write("--- The screening settings changed: the papers not downloaded yet are decided again first.")
        if harvest.ways_gained():  # a source ticked, a key set: papers given up on may come now
            again = True
            self.activity.write("--- A download source, a key or a larger size since the last download: the papers given up "
                                "on that it may get are tried again.")
        if not wanted and not hand and not again:
            if chained:  # after a search: said in the log and the status line, no window to close
                waiting = pending_pdfs(harvest.pdfs, self.output.get()) if self.then_extract.get() else 0
                self.activity.write("Nothing to download after the search: no paper is proposed."
                                    + (f" {waiting} downloaded PDF(s) not extracted yet: extracting them." if waiting else ""))
                self.status.set("Search finished — nothing to download.")
                if waiting:
                    self.extract()
                return
            messagebox.showinfo("MoukhlijMatExtract", "There is nothing to download: no paper is marked yes (search first, "
                                                  "or mark some in the Candidates tab).", parent=self)
            return
        limit: Optional[int] = None
        if self.limit_var.get().strip():
            try:
                limit = max(0, int(self.limit_var.get()))
            except ValueError:
                messagebox.showerror("MoukhlijMatExtract", "“papers at most” is a whole number, or empty for all.", parent=self)
                return
        then_extract = self.then_extract.get()
        if then_extract and not self.app.ready_to_extract(self.output.get()):
            return
        # What the table shows is what gets fetched: the review list is written from it first.
        if not self._write_review(harvest):
            return
        self._total, self._done = (min(limit, len(wanted)) if limit is not None else len(wanted)), 0
        self.progress.configure(mode="determinate", maximum=max(self._total, 1), value=0)
        kept = sum(1 for c in wanted if c.decided_by == APPROVED_BY_SETTING)
        what = f"{self._total:,} paper(s)" + (f" ({kept:,} of them rejected by the screening, kept for download by the "
                                             "Webscraping settings)" if kept else "") \
            + (f" and the {hand} PDF(s) of the by_hand folder" if hand else "")
        self.status.set(f"Downloading {what} …")
        self.activity.write(f"--- Download of {what} into {pdf_folder(self.job.fetch.folder)}")
        self.book.select(self.activity)
        self._current(self.download_button)
        phases = [("download", "Downloading the legal copies", "papers")]
        if then_extract:
            phases.append(("extract", "Extracting the PDFs", "PDFs"))
        self._track("3 · Download", phases, {"download": self._total}, f"Downloading {what}",
                    "every PDF downloaded so far is saved, and the next download goes on with the rest"
                    + (" (and what was already extracted stays in the database)" if then_extract else ""))
        self._limit_now = limit
        self._run(self._download_work, harvest, lambda: self._limit_now, then_extract, self.output.get(),
                  self.app.workers)

    def _download_work(self, harvest: Harvest, limit: Optional[int], then_extract: bool, output: str, workers: int) -> None:
        results = harvest.fetch(limit=limit, stop_event=self.stop_event,
                                retry_failed=lambda: self._retry_on,
                                progress_callback=lambda c, outcome, done, total: self.app.post(
                                    self._paper_fetched, c.key, outcome, done, total))
        self.app.post(self.activity.write,
                      f"Download finished: {results.get(DOWNLOADED, 0)} downloaded, {results.get(FAILED, 0)} failed "
                      f"(tried again next time), {results.get(CLOSED, 0)} with no copy to be had, "
                      f"{results.get('waiting', 0)} still refused by a site (the watcher checks them again next time).")
        if not self.stop_event.is_set():
            self.app.post(self._tell_missed, dict(results), harvest.email_problem)
        self._downloads = dict(results)
        # Then extract: what this download brought, and any PDF downloaded before and not extracted yet.
        then_extract = self._then_extract_on  # as it is now: ticked or unticked during the download
        if then_extract and not self.stop_event.is_set() and (results.get(DOWNLOADED, 0)
                                                              or pending_pdfs(harvest.pdfs, output)):
            self.app.post(self._show_download_card, dict(results), True)
            self.app.post(self._current, self.extract_button)  # the download goes on into the extraction
            self._extract_work(harvest, output, workers)
        else:  # nothing new to extract: the card says how the download went
            self._downloads = None
            self.app.post(self._show_download_card, dict(results))

    def _show_download_card(self, results: Dict[str, int], extracting: bool = False) -> None:
        """`extracting`: the extraction follows by itself — the result opens in its window only; the card is the
        extraction's, once it ends."""
        got, failed, closed = results.get(DOWNLOADED, 0), results.get(FAILED, 0), results.get(CLOSED, 0)
        taken = getattr(self.harvest, "taken_in", 0) or 0  # PDFs of the by_hand folder taken in first
        stopped = self.stop_event.is_set()
        status = WARNING if stopped or (failed and got) else CARD_FAILED if failed and not got else \
            NOTHING if not got and not taken else "done"
        folder = pdf_folder(self.job.fetch.folder) if self.job else ""
        by_hand_rows = self._hand_rows()
        by_hand_count = len(by_hand_rows)
        missed = {key for key, _ in getattr(self, "_missed", None) or ()}
        why = Counter(row["reason"] for row in by_hand_rows if row["key"] in missed)  # of this download only
        phase = self.tracker.phases.get("download") if self.tracker is not None else None
        left = max(phase.total - phase.done, 0) if stopped and phase is not None else 0
        actions = [*([] if extracting else [("Extract them", self.extract)]), ("See every paper of this download",
                                                    lambda: (self.downloads.show(force=True), self.book.select(self.downloads))),
                   ("Open the downloaded papers", lambda: open_path(folder)), ("Show the log", lambda: self.book.select(self.activity))]
        if by_hand_count:
            actions.insert(0 if extracting else 1, (f"Papers not downloaded ({number(by_hand_count)})…", self.show_missed))
        (self.card.announce if extracting else self.card.show)(Card(
            "Download stopped" if stopped else "Download finished",
            status, f"{number(got)} PDF(s) saved in {folder}."
            + (f" {number(taken)} PDF(s) of the by_hand folder taken in, their source recorded." if taken else "")
            + (" They are being extracted now." if extracting else " Extract them next (“4 · Extract”)." if got or taken else ""),
            [Stat(number(got), "downloaded", GOOD), Stat(number(failed), "failed", BAD, "tried again next time"),
             *([Stat(number(taken), "taken in by hand", GOOD, "from the by_hand folder")] if taken else []),
             Stat(number(closed), "no copy to be had", GREY),
             *([Stat(number(left), "not tried yet", GREY, "the next download goes on with them")] if left else []),
             *([Stat(number(by_hand_count), "to get by hand", WARNING_COLOUR, "all downloads: see the list")]
               if by_hand_count else []), *self._watch_stats("download")],
            (["Not downloaded: " + " · ".join(f"{number(n)} {reason[:1].lower() + reason[1:]}" for reason, n in why.most_common())]
             if why else [])
            + ([self.notice.get()[2:]] if self.notice.get() else [])
            + [f"From {service}: {number(n)}" for service, n in self._services.most_common(3)]
            + [f"Saved: {title}" for title in self._fetched_titles[:2]] + self._watch_lines() + self._pipeline_lines(),
            actions, self._started, step="3 · Download"))

    def _hand_rows(self, keys: Optional[set] = None) -> List[Dict[str, str]]:
        """The papers the downloads could not get (by_hand.missed_rows): those `keys` only when given."""
        if self.harvest is None:
            return []
        try:
            return by_hand.missed_rows(self.harvest.folder, self.harvest.ledger, keys)
        except Exception as error:  # what shows the list must not stop the window
            logging.warning(f"The papers not downloaded could not be listed: {error}")
            return []

    def show_missed(self, keys: Optional[set] = None, asked: Optional[int] = None) -> None:
        """The window of the papers not downloaded: those of the last download (`keys`), or all of them."""
        rows = self._hand_rows(keys)
        if not rows or self.harvest is None:
            messagebox.showinfo("MoukhlijMatExtract", "Every paper marked yes is downloaded: nothing to get by hand.",
                                parent=self)
            return
        MissedDialog(self, rows, asked, self.harvest.hand_list_path, self.harvest.by_hand_folder,
                     helper=self.open_browser_helper)

    def open_browser_helper(self) -> None:
        """“Get the rest with my browser…”: the papers left on the hand list, opened in the user's browser, their
        PDFs taken in as they arrive in the Downloads folder."""
        if self.job is None:
            messagebox.showinfo("MoukhlijMatExtract", "Choose a job file first.", parent=self)
            return
        self._harvest()
        rows = self._hand_rows()
        if not rows:
            messagebox.showinfo("MoukhlijMatExtract", "Every paper marked yes is downloaded: nothing left to get.",
                                parent=self)
            return
        from mme.extraction.gui.single import open_once  # one browser helper: asked again, it comes back
        from .browser_helper import BrowserHelperDialog
        open_once("browser-helper", "The browser helper", self, lambda: BrowserHelperDialog(self, self, rows))

    def _paper_fetched(self, key: str, outcome: Outcome, done: int, total: int) -> None:
        candidate = self.harvest.ledger.get(key) if self.harvest is not None else None
        if self.tracker is not None and "download" in self.tracker.phases:
            got = "downloaded" if outcome.status == DOWNLOADED else outcome.status
            kept = candidate is not None and candidate.decided_by == APPROVED_BY_SETTING
            self.tracker.update("download", done, total, f"{key}: {got}" + (f" via {outcome.service}" if
                                                                           outcome.service and got == "downloaded" else "")
                                + (" · rejected by the screening, kept (Webscraping settings)" if kept else ""))
            self.show_progress(self.progress, self.tracker)
        else:
            self.progress.configure(maximum=max(total, 1), value=done)
            self.show_status(f"Downloading — {done:,} of {total:,} papers" + self._pace.left("download", done, total))
        refused = bool(outcome.refused) and outcome.status != DOWNLOADED
        # The line of the paper is the engine's own ("[3/40] downloaded: … via osti"), shown in the Activity tab.
        if refused:
            pass  # not an answer: neither got nor missed
        elif outcome.status == DOWNLOADED:
            self._services[outcome.service] += 1
            if candidate is not None and candidate.title:
                self._fetched_titles.append(candidate.title)
        else:
            self._missed.append((key, outcome.status))
        if candidate is not None:
            self._candidates[key] = listed(candidate)
            self.table.update_row(_row(self._candidates[key]))
        self.downloads.show()  # its line in the Downloads tab (the log is read at most every 1.5 s)
        self.show_pipeline()

    def _watch_stats(self, kind: str) -> List[Stat]:
        """The watcher's numbers for a card: what was checked, and what a site refused and still waits."""
        if self.harvest is None:
            return []
        t = self.harvest.watcher.tally
        waiting = len(self.harvest.watcher.pending(kind))
        if kind == "search":
            stats = [Stat(number(len(t.keywords)), "keywords checked",
                          hint=f"{number(t.searches_answered)} of {number(t.searches_asked)} searches answered")]
        else:
            stats = [Stat(number(len(t.dois)), "DOIs checked", hint=f"{number(len(t.later))} got on a later try")]
        if waiting:
            stats.append(Stat(number(waiting), "waiting", GREY, "refused by a busy site — checked again later"))
        return stats

    def _watch_lines(self) -> List[str]:
        """The watcher's report in total (every run), for a card."""
        if self.harvest is None:
            return []
        return [line for line in self.harvest.watcher.report() if line.startswith("In total")]

    def _tell_missed(self, results: Dict[str, int], email_problem: str) -> None:
        """A question when the download did not get every paper because Unpaywall refused the e-mail. (How many papers are
        missing, and the button to their list, are in the result of the download.)"""
        # The papers still waiting on a busy site are counted and listed too ("Site busy or not answering"): the
        # window and the download's own message then speak of the same papers.
        waiting = set(getattr(self.harvest, "waiting_keys", None) or ())
        missed = self._missed + [(key, FAILED) for key in sorted(waiting - {key for key, _ in self._missed})]
        if not missed or not email_problem:
            return
        asked = sum(results.get(status, 0) for status in (DOWNLOADED, FAILED, CLOSED, "waiting")) or len(missed)
        email = self.job.email() if self.job is not None else ""
        in_job_file = bool(self.job is not None and self.job.contact_email)
        if messagebox.askyesno(
                "Your e-mail was refused" if email_problem == REFUSED_EMAIL else "No contact e-mail",
                f"{len(missed):,} of the {asked:,} paper(s) could not be downloaded.\n\n"
                f"{email_advice(email, email_problem, in_job_file)}\n\n"
                + ("Open the job file now?" if in_job_file else "Open “API keys…” now?"), parent=self):
            open_path(self.job_file.get()) if in_job_file else self.app.open_keys()

    # 4 · Extract ----------------------------------------------------------
    def extract(self) -> None:
        if self.job is None or self.running() or not self._home_ok("The extraction") \
                or not self.app.ready_to_extract(self.output.get()):
            return
        self.book.select(self.activity)
        self._current(self.extract_button)
        self._track("4 · Extract", [("extract", "Extracting the PDFs", "PDFs")], {}, "Extracting the downloaded PDFs",
                    "every PDF already extracted stays in the database, and the next extraction reads only the rest")
        self._run(self._extract_work, self._harvest(), self.output.get(), self.app.workers)

    def _extract_work(self, harvest: Harvest, output: str, workers: int) -> None:
        harvest.output_dir = output
        before = snapshot(output)
        harvest.gather_pdfs()
        total = pending_pdfs(harvest.pdfs, output)
        self.app.post(self._extraction_started, total, harvest.pdfs, output)
        with self.app.writing("Web scraping", output, self.stop_event):
            harvest.extract(max_workers=workers, stop_event=self.stop_event,
                            progress_callback=lambda name, paper: self.app.post(self._paper_extracted, name, paper))
        self.app.post(self._extraction_finished, total, output, before)

    def _extraction_started(self, total: int, folder: str, output: str) -> None:
        self._total, self._done, self._papers, self._failed = total, 0, Tally(), 0
        if self.tracker is not None and "extract" in self.tracker.phases:
            self.tracker.update("extract", 0, total)
            show_fraction(self.progress, self.tracker)
        else:
            self.progress.configure(mode="determinate", maximum=max(total, 1), value=0)
        self.status.set(f"Extracting {total} downloaded article(s) …" if total else "Every downloaded article is in the database already.")
        self.activity.write(f"--- Extraction of {folder} into {output}: {total} new PDF(s)")

    def _paper_extracted(self, filename: str, paper: Optional[PaperData]) -> None:
        self._done += 1
        if self.tracker is not None and "extract" in self.tracker.phases:
            self.tracker.update("extract", self._done, self._total, filename)
            self.show_progress(self.progress, self.tracker)
        else:
            self.progress.configure(value=self._done)
            self.show_status(f"Extracting — {self._done:,} of {self._total:,} PDFs · {filename}"
                             + self._pace.left("extract", self._done, self._total))
        if paper is None:
            self._failed += 1
            self.activity.write(f"[FAILED] {filename}")
            return
        self._papers.append(paper)
        self.activity.write(f"[DONE] {filename}\n{summarize_paper(paper)}", short=paper_line(filename, paper))

    def _extraction_finished(self, total: int, output: str = "", before=None) -> None:
        if total:
            self.activity.write(final_summary(self._papers), short=final_line(self._papers))
        else:
            self.activity.write("Nothing new to extract.")
        if self._papers:
            self.open_verify()  # the values just read, each against its page
        if before is None:
            return
        downloads = getattr(self, "_downloads", None)
        prefix = (f"Downloaded {number(downloads.get(DOWNLOADED, 0))} PDF(s), then extracted them: "
                  if downloads else "")
        self._downloads = None
        workbook = os.path.join(output, "database.xlsx")
        stopped = self.stop_event.is_set()
        self.card.show(extraction_outcome(
            output, before, failed=getattr(self, "_failed", 0), stopped=stopped, started=self._started, prefix=prefix, step="4 · Extract",
            pdfs_pending=pending_pdfs(pdf_folder(self.job.fetch.folder), output) if stopped and self.job else None,
            actions=[("Check the values (Verify)", self.open_verify),
                     ("Browse every table", self.results.browse),
                     ("Open the workbook", lambda: open_path(workbook) if os.path.exists(workbook) else None),
                     ("Open the results folder", lambda: open_path(output)),
                     (DELETE_TEXT, lambda folder=pdf_folder(self.job.fetch.folder) if self.job else "":
                      offer_deletion(self, output, folder, web=True))]))
