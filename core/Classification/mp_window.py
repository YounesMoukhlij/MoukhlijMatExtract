# Classification/mp_window.py
"""The window of the Materials Project check (🔎 Materials Project check of the classification): what the checks done
before found — when, how many materials, how each stands beside the family the papers give, which are new since and
not asked yet — and the button that starts a check. The check itself runs in the classification window
(App.check_materials_project), which tells this window how far it is and when it is done.

What a check finds stays in the classification folder (materials_project.csv, and the answers of Materials Project in
.materials_project_cache.json.gz): classifying again keeps it (merge), and a new check asks Materials Project only
for the materials it was not asked about."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk
from typing import Callable, Optional

from LocalExtraction.gui.dialogs import Dialog
from LocalExtraction.gui.widgets import Table, WrapLabel, open_path

from . import materials_project as mp

TITLE = "Materials Project check"
START = "▶  Start the check with Materials Project"
# How far a check is, by its phase: (where the phase starts, where it ends) on the bar.
PHASES = {"references": (0.0, 0.10), "entries": (0.10, 0.40), "structures": (0.40, 0.85), "comparing": (0.85, 1.0)}
WORDS = {"references": "the reference structures", "entries": "the entries of each composition",
         "structures": "their observed structures", "comparing": "comparing the structures"}
# The checks that need a look first in the table: those that say the classification may be wrong.
ORDER = {mp.DIFFERS: 0, mp.MP_ONLY: 1, mp.STATED_STATE: 2, mp.AGREES: 3}
COLUMNS = [("material", "Material", 170), ("crystal_structure", "Family (papers)", 170),
           ("mp_family", "Family (Materials Project)", 170), ("mp_check", "Check", 230), ("mp_id", "MP id", 110),
           ("mp_space_group", "Space group", 90)]


class MaterialsProjectWindow(Dialog):
    """The checks done before, and the button that starts one. `folder()` gives the classification folder the main
    window shows; `start()` starts a check (False: it did not start); `busy()` says whether the classification
    window is running something (a classification or a check)."""

    def __init__(self, parent: tk.Misc, folder: Callable[[], Path], start: Callable[[], bool],
                 busy: Callable[[], bool]):
        super().__init__(parent, f"MoukhlijMatExtract (MME) · {TITLE}", "980x640")
        self._folder, self._start, self._busy = folder, start, busy
        self.running = False
        self._urls: dict[str, str] = {}
        body = self.body
        # The buttons and the bar first, at the bottom: the table above takes what room is left, never theirs.
        buttons = ttk.Frame(body)
        buttons.pack(side="bottom", fill="x", pady=(8, 0))
        self.start_button = ttk.Button(buttons, text=START, command=self.start, style="Next.TButton")
        self.start_button.pack(side="left")
        self.open_button = ttk.Button(buttons, text=f"Open {mp.FILE}", command=self._open_file)
        self.open_button.pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        progress = ttk.Frame(body)
        progress.pack(side="bottom", fill="x", pady=(8, 0))
        self.bar = ttk.Progressbar(progress, mode="determinate", maximum=1.0)
        self.bar.pack(fill="x")
        self.step = ttk.Label(progress, text="")
        self.step.pack(anchor="w", pady=(2, 0))
        WrapLabel(body, text="The family of each material from its experimentally observed structure in Materials "
                             "Project, beside the family the papers give (that one is kept). Only compounds with a "
                             "plain whole-number formula can be looked up.", foreground="#8c8c8c").pack(fill="x")

        last = ttk.LabelFrame(body, text="The checks done before", padding=(10, 6))
        last.pack(fill="both", expand=True, pady=(8, 0))
        self.when = ttk.Label(last, font=("TkDefaultFont", 12, "bold"))
        self.when.pack(anchor="w")
        self.since = WrapLabel(last)
        self.since.pack(fill="x", pady=(2, 6))
        self.counts = ttk.Frame(last)  # how many materials say what: the number, right-aligned, then the words
        self.counts.pack(anchor="w", pady=(0, 6))
        ttk.Label(last, text="Double-click a material to open its page in Materials Project.",
                  foreground="#8c8c8c").pack(side="bottom", anchor="w", pady=(4, 0))
        self.table = Table(last, COLUMNS, on_open=self._open_row, stretch="mp_check", height=8)
        self.table.pack(fill="both", expand=True)
        self.refresh()

    # ------------------------------------------------------------------ what was found before
    def refresh(self) -> None:
        """Reads the folder again: the checks done before, as the classification stands now."""
        folder = self._folder()
        found = mp.history(folder)
        self.found = found
        if found.when is None:
            self.when.configure(text="No check yet" + ("" if found.total else ": classify first"))
            self.since.configure(text=(f"{found.total:,} materials in the classification ({folder}); none asked yet."
                                       if found.total else f"There is no classification in {folder} "
                                       "(all_materials.csv): press “Classify everything” first."))
        else:
            self.when.configure(text=f"Last check: {found.when:%Y-%m-%d %H:%M} · {len(found.rows):,} materials · "
                                     f"{found.with_family:,} with a family in Materials Project")
            parts = [f"{found.new:,} material{'s' if found.new != 1 else ''} classified since, not asked yet"
                     if found.new else "Every material of the classification was asked"]
            if found.gone:
                parts.append(f"{found.gone:,} checked no longer in the classification")
            kept = (" What Materials Project said is kept: a new check asks it only for what it was not asked."
                    if found.cached else "")
            self.since.configure(text="; ".join(parts) + "." + kept)
        for child in self.counts.winfo_children():
            child.destroy()
        for line, (said, n) in enumerate(sorted(found.counts.items(), key=lambda kv: -kv[1])):
            ttk.Label(self.counts, text=f"{n:,}", anchor="e", width=7).grid(row=line, column=0, sticky="e")
            ttk.Label(self.counts, text=said).grid(row=line, column=1, sticky="w", padx=(10, 0))
        self._urls = {}
        rows = []
        for index, row in enumerate(sorted(found.rows, key=lambda r: (ORDER.get(r.get("mp_check", ""), 9),
                                                                       r.get("material", "").casefold()))):
            identifier = f"r{index}"
            if row.get("mp_url"):
                self._urls[identifier] = row["mp_url"]
            rows.append((identifier, [row.get(name, "") for name, _, _ in COLUMNS], ()))
        self.table.fill(rows)
        self._buttons()

    def _buttons(self) -> None:
        can = not self.running and not self._busy() and self.found.total > 0
        self.start_button.configure(state="normal" if can else "disabled")
        self.open_button.configure(state="normal" if (self._folder() / mp.FILE).exists() else "disabled")
        if not self.running:
            self.step.configure(text="A classification is running: the check can start once it is done."
                                if self._busy() else "")

    def _open_row(self, identifier: str) -> None:
        if identifier in self._urls:
            webbrowser.open(self._urls[identifier])

    def _open_file(self) -> None:
        path = self._folder() / mp.FILE
        if path.exists():
            open_path(str(path))

    # ------------------------------------------------------------------ a new check
    def start(self) -> None:
        if self.running or self._busy():
            return
        if self._start():
            self.started()

    def started(self) -> None:
        self.running = True
        self.bar.configure(value=0.0)
        self.step.configure(text="Materials Project: reading the observed structures …")
        self._buttons()

    def progress(self, phase: str, done: int, total: int) -> None:
        start, end = PHASES.get(phase, (0.0, 1.0))
        self.bar.configure(value=start + (end - start) * (done / total if total else 0.0))
        self.step.configure(text=f"Materials Project: {WORDS.get(phase, phase)} — {done:,} of {total:,} …")

    def finished(self, counts: Optional[dict], why: str = "") -> None:
        """The check is over: done (counts), or not (why)."""
        self.running = False
        if counts is None:
            self.bar.configure(value=0.0)
            self.refresh()
            self.step.configure(text=f"The check was not done: {why}")
            return
        self.bar.configure(value=1.0)
        self.refresh()
        self.step.configure(text=f"Done: {sum(counts.values()):,} materials checked, saved in {mp.FILE} and the "
                                 "columns mp_family, mp_check … of all_materials.csv. Classifying again keeps them.")
