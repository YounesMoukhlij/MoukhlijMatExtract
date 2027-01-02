# mme/extraction/gui/panel.py
"""The articles on this computer. A folder of PDFs is read with mme.extraction.cli.run_extraction —
what `python -m mme.extraction` runs — and its values are checked against their pages in the Verify tab."""

import logging
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Optional

from .progress import Tracker, details_button, show_stop_note, stop_note, style_running
from .progress_text import Pace
from .. import outputs
from .. import runcontrol
from ..runcontrol import RunControl
from ..models import PaperData
from .delete_outputs import delete_outputs_button
from .logpane import LogPane
from .outcomes import extraction_outcome, snapshot
from .delete_pdfs import BUTTON_TEXT as DELETE_TEXT, offer_deletion
from .result_card import DONE, FAILED, Outcome, ResultCard, Stat, number
from .results import ResultsLine, pending_pdfs
from .summary import Tally, final_line, final_summary, paper_line, summarize_paper
from . import busy, layout, theme
from .widgets import Pausable, Stopped, WrapLabel, open_path


def run_extraction(*args, **kwargs) -> int:
    """mme.extraction.cli.run_extraction, imported on the run's own thread: the PDF reader and the language
    model take seconds to load, and the window must open (and stay responsive) at once."""
    from ..cli import run_extraction as run
    return run(*args, **kwargs)


if TYPE_CHECKING:
    from .window import Window


class LocalPanel(Pausable, ttk.LabelFrame):
    def __init__(self, parent: tk.Misc, app: "Window", input_dir: str, output_dir: str):
        super().__init__(parent, text=" Local articles — the PDFs on this computer ", padding=10)
        # The controls above (they scroll when short), the tabs below, a line to drag between them.
        from mme.extraction.gui.layout import Stack
        self.stack = Stack(self)
        host = self.stack.host
        self.app = app
        self.stop_event = RunControl()  # Stop, and Pause / Resume
        self._thread: Optional[threading.Thread] = None
        self._working = False  # the extraction is under way (set when it starts, cleared by it when it ends)
        self._papers = Tally()  # the papers of the run, counted for its summary (not kept: they are in the database)
        self._done = self._total = 0
        self._pace = Pace()  # the time left of the step under way (made again as each step starts)

        self.input_dir, self.output_dir = os.path.abspath(input_dir), os.path.abspath(output_dir)
        folders = ttk.Frame(host)
        folders.pack(fill="x")
        ttk.Label(folders, text="Folder of PDFs:", width=15).grid(row=0, column=0, sticky="w")
        ttk.Label(folders, text=self.input_dir).grid(row=0, column=1, sticky="w", padx=4)
        ttk.Button(folders, text="Open", width=6, command=lambda: open_path(self.input_dir)).grid(row=0, column=2)
        ttk.Label(folders, text="Results folder:", width=15).grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Label(folders, text=self.output_dir).grid(row=1, column=1, sticky="w", padx=4, pady=(4, 0))
        folders.columnconfigure(1, weight=1)
        WrapLabel(host, text="Put your PDFs in the first folder. Reads the ones the results do not hold yet "
                             "(not its sub-folders).", foreground="#8c8c8c").pack(fill="x", pady=(2, 8))

        buttons = ttk.Frame(host)
        buttons.pack(fill="x")
        self.start_button = ttk.Button(buttons, text="Start extraction", style=theme.MAIN, command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(buttons, text="Stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=6)
        self.pause_button(buttons).pack(side="left", padx=(0, 6))
        self.delete_button = delete_outputs_button(buttons, "local", after=self._outputs_deleted)
        self.delete_button.pack(side="left")
        from mme.evaluation.gui import evaluate_button  # how accurate the extraction in the results folder is
        self.evaluate_button = evaluate_button(buttons, lambda: self.output_dir, "local", "local articles")
        self.evaluate_button.pack(side="left", padx=(6, 0), after=self.start_button)  # next to the extraction
        outputs.register("local", self.running, "an extraction is running")
        self.progress = ttk.Progressbar(buttons, mode="determinate", length=150)
        self.progress.pack(side="right", padx=(8, 0))
        # The extraction followed in a window of its own: its PDFs one by one, when, the time left.
        self.tracker: Optional[Tracker] = None
        details_button(buttons, lambda: self.tracker, "Local extraction").pack(side="right", padx=(8, 0))
        self.status = tk.StringVar(value="Idle.")
        self.status_label = WrapLabel(buttons, textvariable=self.status, wraplength=220)  # dark yellow while it runs
        self.status_label.pack(side="left", fill="x", expand=True, padx=8)
        layout.wraps(buttons)
        self._buttons_row = buttons
        self.stop_note = stop_note(host)  # while it extracts: what stopping now keeps
        self.results = ResultsLine(host, app, lambda: self.output_dir)  # what the results folder holds, and its files
        self.results.pack(fill="x", pady=(8, 6))

        self.book = ttk.Notebook(self)
        self.card = ResultCard(host, tracker=lambda: self.tracker)  # what the last run did, above the tables
        self._run_shown = False  # the card shows what a run did, not only what the folder holds
        self.stack.below(self.book, cards=[self.card])
        from .verify import verify_tab  # a person checks each value against its page
        self.verify = verify_tab(self.book, lambda: self.output_dir, lambda: [self.input_dir],
                                 window="verify-local")
        self.activity = LogPane(self.book, height=14, clearable=True, also_clear=lambda: self.app.log.clear())
        self.book.add(self.activity, text="Activity")

    def running(self) -> bool:
        """Whether the extraction is under way — said by it when it ends (its thread is still alive for a
        moment after it posted that it finished)."""
        return self._working

    def show_results(self) -> None:
        def holdings() -> None:  # once the folder is read: its card, unless a run's card or a run is there
            if not self.running() and not self._run_shown:
                self.show_holdings()
        self.results.show(then=holdings)

    def show_holdings(self) -> None:
        """The card of what the results folder already holds, with the same ways on as after a run (checking
        the values among them): shown when the window opens, so they need no run first; none when it is empty."""
        summary = self.results.summary
        articles = summary.get("articles", 0)
        if not articles:
            self.card.hide()
            return
        energies, giving = summary.get("energies", 0), summary.get("giving", 0)
        detail = (f"{number(energies)} activation energ{'ies' if energies != 1 else 'y'} from {number(giving)} of them."
                  if energies else "No activation energy among them yet.")
        stats = [Stat(number(articles), "articles read"), Stat(number(energies), "activation energies"),
                 Stat(number(summary.get("flagged", 0)), "to look at", "#d97706", "check them in the Verify tab"),
                 Stat(number(summary.get("verified", 0)), "checked by hand")]
        self.card.show(Outcome("Results in this folder", DONE, detail, stats, actions=self._actions(),
                               when="already extracted"), bell=False)

    # ------------------------------------------------------------------
    # Start / Stop
    # ------------------------------------------------------------------
    def start(self) -> None:
        from .home_guard import ensure_home
        if self.running() or not ensure_home(self, "The extraction"):
            return
        folder, output = self.input_dir, self.output_dir
        if not os.path.isdir(folder):
            messagebox.showerror("MoukhlijMatExtract", f"This folder does not exist:\n{folder}", parent=self)
            return
        if not self.app.ready_to_extract(output, new_pdfs=pending_pdfs(folder, output)):
            return
        self._total, self._done, self._papers = pending_pdfs(folder, output), 0, Tally()
        self._failed, self._started, self._before = 0, time.time(), snapshot(output)
        self.card.hide()
        self._run_shown = False
        self.stop_event.clear()
        theme.mark(self.start_button)  # the step that runs: its button is green
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.delete_button.configure(state="disabled")
        self.evaluate_button.configure(state="disabled")
        self.progress.configure(maximum=max(self._total, 1), value=0)
        self._pace = Pace()  # the time left, once a few PDFs set the pace
        self._step_failed = ""
        self.tracker = Tracker("local", "Local extraction", [("extract", "Extracting the PDFs", "PDFs")],
                               controls={"pause": self.toggle_pause, "stop": self.stop,
                                         "paused": lambda: bool(getattr(self.stop_event, "paused", False))},
                               saved_on_stop="every PDF already extracted stays in the database, and the next "
                                             "extraction reads only the rest")
        self.tracker.start({"extract": self._total})
        self.status.set(self.tracker.start_text(f"Reading {self._total} new PDF(s)") if self._total
                        else "Nothing new in this folder.")
        style_running(self.status_label, bool(self._total))
        show_stop_note(self.stop_note, self.tracker, bool(self._total), fill="x", padx=8, pady=(2, 0),
                       after=self._buttons_row)
        from .single import existing
        open_one = existing("progress:Local extraction")
        if open_one is not None:  # an open details window follows the new extraction
            open_one.follow(self.tracker)
        self.activity.write(f"--- Extraction of {folder} into {output}: {self._total} new PDF(s)")
        self.book.select(self.activity)
        self._working = True
        self._thread = threading.Thread(target=self._work, args=(folder, output, self.app.workers), daemon=True)
        self._thread.start()
        self.set_pause_button(True)

    def _work(self, folder: str, output: str, workers: int) -> None:
        """On its own thread: everything it wants shown goes through app.post."""
        try:
            with self.app.writing("Local extraction", output, self.stop_event), runcontrol.bound(self.stop_event):
                code = run_extraction(folder, output, max_workers=workers, stop_event=self.stop_event,
                                      lookup=getattr(self.app, "lookup", True),
                                      domain=getattr(self.app, "domain", "electrolyte"),
                                      progress_callback=lambda name, paper: self.app.post(self._paper_done, name, paper))
            self.app.post(self._summed_up, code)
        except Stopped:
            self.app.post(self.activity.write, "Stopped before it started.")
        except runcontrol.StepStopped:
            self.app.post(self.activity.write, "Stopped — what was finished is saved.")
        except Exception as error:  # the window must survive a failed run
            self._step_failed = f"{type(error).__name__}: {error}"
            logging.getLogger(__name__).exception("The local extraction failed")
            self.app.post(self.activity.write, f"The extraction failed: {type(error).__name__}: {error}")
        finally:
            self._working = False
            self.app.post(self._finished)

    def _paper_done(self, filename: str, paper: Optional[PaperData]) -> None:
        self._done += 1
        if self.tracker is not None:
            self.tracker.update("extract", self._done, self._total, filename)
            self.show_progress(self.progress, self.tracker)  # the number the details window shows too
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

    def _summed_up(self, code: int) -> None:
        if code == 0 and self._total:
            self.activity.write(final_summary(self._papers), short=final_line(self._papers))
        else:
            self.activity.write("Nothing new to read." if code == 0 else "The extraction did not run: see the log below.")

    def _outputs_deleted(self, deleted: bool) -> None:
        if deleted:
            self._papers = Tally()
            self._run_shown = False  # what the run did is gone with its outputs
            self.activity.write("--- Outputs deleted: the database is empty; the next extraction reads every PDF.")
            self.app.database_changed()

    def _finished(self) -> None:
        if self.tracker is not None and self.tracker.ended is None:
            self.tracker.finish("failed" if getattr(self, "_step_failed", "") else
                                "stopped" if self.stop_event.is_set() else "done")
        style_running(self.status_label, False)
        show_stop_note(self.stop_note, self.tracker, False)
        theme.unmark(self.start_button)
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.set_pause_button(False)
        self.delete_button.configure(state="normal")
        self.evaluate_button.configure(state="normal")
        self.status.set("Stopped." if self.stop_event.is_set() else "Idle.")
        self.app.database_changed()
        if self._papers:
            self.open_verify()
        self.show_outcome()

    def show_outcome(self) -> None:
        """The card of the run that just ended: what it added to the database, and where to go next."""
        output = self.output_dir
        self._run_shown = True
        stopped = self.stop_event.is_set()
        if getattr(self, "_step_failed", ""):
            self.card.show(Outcome("Extraction failed", FAILED, f"{self._step_failed}. The articles read before it are saved.",
                                   actions=[("Show the log", lambda: self.book.select(self.activity))],
                                   started=getattr(self, "_started", None), step="Extraction"))
            return
        self.card.show(extraction_outcome(output, getattr(self, "_before", set()), failed=getattr(self, "_failed", 0),
                                          stopped=stopped, started=getattr(self, "_started", None),
                                          pdfs_pending=pending_pdfs(self.input_dir, output) if stopped else None,
                                          actions=self._actions()))

    def _actions(self):
        """The ways on from the card: to the values, the files, the log."""
        output = self.output_dir
        workbook = os.path.join(output, "database.xlsx")
        return [("Check the values (Verify)", self.open_verify),
                ("Browse every table", self.results.browse),
                ("Open the workbook", lambda: open_path(workbook) if os.path.exists(workbook) else None),
                ("Open the results folder", lambda: open_path(output)),
                ("Show the log", lambda: self.book.select(self.activity)),
                (DELETE_TEXT, lambda: offer_deletion(self, output, self.input_dir))]

    def open_verify(self) -> None:
        """The Verify tab, with the values the database holds now."""
        from .verify import open_verify
        open_verify(self.book, self.verify)

    def close(self) -> None:
        """Nothing is held open between two extractions."""

    def stop(self) -> None:
        if self.running():
            # The PDFs being read are finished (their work is not thrown away); the queued ones are dropped.
            self.stop_event.set()
            self.status.set("Stopping — the PDFs being read are finished first …")
            self.stop_button.configure(state="disabled")
            self._pause.configure(text="Pause", state="disabled", style="TButton")
            # The last save can take a while on a large database. Tied to this run: the next one is not "stopping".
            thread = self._thread
            busy.stopping(self, lambda: self.running() and self._thread is thread)
