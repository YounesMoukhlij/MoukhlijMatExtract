# mme/extraction/gui/app.py
"""The window of Project 1: the PDFs of a folder read into a folder of results, its activation
energies shown as they land.

    python -m mme.extraction gui"""

import tkinter as tk
from tkinter import ttk
from typing import Optional

from ..about import DEFAULT_INPUT, DEFAULT_OUTPUT
from .panel import LocalPanel
from .window import Window


class App(Window):
    NAME = "local"
    OTHERS = (*Window.OTHERS, "web")

    def __init__(self, root: tk.Tk, input_dir: str = DEFAULT_INPUT, output_dir: str = DEFAULT_OUTPUT,
                 workers: Optional[int] = None, lookup: bool = True, domain: str = "electrolyte"):
        self._folders = (input_dir, output_dir)
        self.lookup = lookup  # False (--offline): the papers' details are not completed from OpenAlex
        self.domain = domain  # electrolyte / cathode / anode (--domain): what the database is about
        super().__init__(root, "MoukhlijMatExtract (MME) · Local extraction",
                         "the PDFs on this computer, read into a folder of results", workers,
                         size="1180x900", minsize=(860, 660))

    def header_buttons(self, bar: ttk.Frame) -> None:
        from .csv_browser import results_buttons  # its folder is read when a button is pressed
        results_buttons(bar, "1 · Local extraction", lambda: self.panel.output_dir, statistics=self._statistics,
                        tracking=self._tracking, summary=self._summary)

    def _summary(self):
        """How many PDFs of the window's folder stand where (📋 Summary…): extracted, damaged, not read yet …"""
        from ..totals import local_sections
        input_dir, output_dir = self.panel.input_dir, self.panel.output_dir
        return "local", lambda: local_sections(input_dir, output_dir)

    def _tracking(self):
        """What the window tracks (🕘 Tracking…): every PDF of its folder read into its database, by time."""
        from ..tracking import local_source
        return local_source(self.panel.input_dir, self.panel.output_dir)

    def _statistics(self):
        """The charts of the database the window extracts into (📊 Statistics…)."""
        from pathlib import Path
        from ..stats import database_charts
        folder = Path(self.panel.output_dir).expanduser()
        return f"local-{folder.name}", lambda: database_charts(folder, f"the local database {folder.name}")

    def build_panel(self, parent: tk.Misc) -> ttk.Frame:
        return LocalPanel(parent, self, *self._folders)


def main(input_dir: str = DEFAULT_INPUT, output_dir: str = DEFAULT_OUTPUT, workers: Optional[int] = None,
         lookup: bool = True, domain: str = "electrolyte") -> None:
    root = tk.Tk()
    from mme.extraction.crashlog import watch
    watch(root)  # a window's own errors: written to a crash file, and said
    from .layout import complete
    with complete(root):
        App(root, input_dir, output_dir, workers, lookup, domain)
    from mme.extraction.crashlog import run
    run(root)  # the loop, then the window closed cleanly
