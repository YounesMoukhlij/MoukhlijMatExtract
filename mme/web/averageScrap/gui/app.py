# mme/web/averageScrap/gui/app.py
"""The window of Project 2: a job, its candidates to review, the downloads and the extraction into
a folder of results — in the frame of the window of Project 1 (mme/extraction/gui/window.py).

    python -m mme.web gui"""

import os
import tkinter as tk
from tkinter import ttk
from typing import Optional

from mme.extraction.gui import layout
from mme.extraction.gui.window import Window

from ..about import DEFAULT_JOB
from ..job import load_env
from .dialogs import SettingsDialog
from .panel import WebPanel


class App(Window):
    NAME = "web"

    def __init__(self, root: tk.Tk, job_path: str = "", output_dir: str = "", workers: Optional[int] = None):
        """`output_dir` "": the results folder of the job chosen (about.output_for), following it when another is."""
        self._job_path, self._output_dir = job_path, output_dir
        super().__init__(root, "MoukhlijMatExtract (MME) · Web scraping",
                         "search the literature, download the legal copies, extract them", workers,
                         size="1400x940", minsize=(960, 760))  # at 600 high the tabs had no room left
        # The steps, Evaluate…, Stop, Pause and the Options: none cut. Beside them: the margins and borders of the
        # window and of the panel, and the scroll bar of the controls.
        layout.holds(root, self.panel._steps_row, around=44 + self.panel.stack.upper.bar.winfo_reqwidth())

    def header_buttons(self, bar: ttk.Frame) -> None:
        from mme.extraction.gui.csv_browser import results_buttons
        # The keys that are set are checked as the window opens: a red badge counts those their service refused.
        from .keys_button import KeyChecker, add_keys_button
        self.key_checker = KeyChecker(self.root)
        self.keys_button = add_keys_button(bar, self.key_checker, self._settings)
        self.keys_button.pack(side="right")
        self.key_checker.check_and_watch()
        ttk.Button(bar, text="Coverage…", command=self._coverage).pack(side="right", padx=(0, 6))
        results_buttons(bar, "2 · Web scraping", lambda: self.panel.output.get(), extra=lambda: self.panel.results_extra(),
                        statistics=self._statistics, tracking=self._tracking, summary=self._summary)

    def _summary(self):
        """How many papers of the job chosen in the window stand where (📋 Summary…): its downloads (downloaded,
        damaged, to download by hand, missed …), then their extraction."""
        from ..totals import web_sections
        job = self.panel.job
        if job is None:
            raise ValueError("choose a job file first")
        ledger, output = self.panel._harvest().ledger, self.panel.output.get()  # as the Tracking window reads it
        return f"web-{job.name}", lambda: web_sections(job.fetch.folder, ledger, output)

    def _tracking(self):
        """What the job chosen in the window tracks (🕘 Tracking…): its downloads, its extractions, its runs."""
        from ..tracking import web_source
        job = self.panel.job
        if job is None:
            raise ValueError("choose a job file first")
        harvest = self.panel._harvest()  # its ledger (opened once, read from the working thread: it has a lock)
        return web_source(job.name, job.fetch.folder, harvest.ledger, self.panel.output.get())

    def _statistics(self):
        """The charts of the job chosen in the window: its ledger, its downloads, its database (📊 Statistics…)."""
        from ..stats import web_charts
        job, output = self.panel.job, self.panel.output.get()
        if job is None:
            raise ValueError("choose a job file first")
        return f"web-{job.name}", lambda: web_charts(job.name, job.fetch.folder, output)

    def build_panel(self, parent: tk.Misc) -> ttk.Frame:
        return WebPanel(parent, self, self._job_path, self._output_dir)

    def _coverage(self) -> None:
        from .dialogs import CoverageDialog  # every job's ledger read, the report written
        CoverageDialog(self.root)

    def _settings(self) -> None:
        from mme.extraction.gui.single import open_once  # one API keys window: asked again, it comes back
        open_once("api-keys", "The API keys window", self.root,
                  lambda: SettingsDialog(self.root, on_saved=self.panel.settings_changed,
                                         checker=self.key_checker))

    def open_keys(self) -> None:
        """The "API keys…" window (the contact e-mail is its first card)."""
        self._settings()


def main(job_path: Optional[str] = None, output_dir: str = "", workers: Optional[int] = None) -> None:
    load_env()  # the keys and the contact address, from ~/MoukhlijMatExtract/.env
    if job_path is None:
        job_path = DEFAULT_JOB if os.path.exists(DEFAULT_JOB) else ""
    root = tk.Tk()
    from mme.extraction.crashlog import watch
    watch(root)  # a window's own errors: written to a crash file, and said
    with layout.complete(root):
        App(root, job_path, output_dir, workers)
    from mme.extraction.crashlog import run
    run(root)  # the loop, then the window closed cleanly
