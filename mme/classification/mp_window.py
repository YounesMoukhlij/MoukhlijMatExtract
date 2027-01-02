# mme/classification/mp_window.py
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

from mme.extraction.gui import layout, theme
from mme.extraction.gui.dialogs import Dialog
from mme.extraction.gui.widgets import Table, WrapLabel, open_path

from . import materials_project as mp

TITLE = "Materials Project check"
START = "▶  Start the check"
# How far a check is, by its phase: (where the phase starts, where it ends) on the bar.
PHASES = {"references": (0.0, 0.05), "entries": (0.05, 0.25), "parents": (0.25, 0.40), "structures": (0.40, 0.70),
          "comparing": (0.70, 0.80), "others": (0.80, 1.0)}
WORDS = {"references": "Materials Project: the reference structures",
         "entries": "Materials Project: the entries of each composition",
         "parents": "Materials Project: the parent compounds of the doped compositions",
         "structures": "Materials Project: their observed structures", "comparing": "comparing the structures",
         "others": "your CIF files, ICSD, MPDS, COD: what Materials Project left without a family"}
# The checks that need a look first in the table: those that say the classification may be wrong.
ORDER = {mp.DIFFERS: 0, mp.MP_ONLY: 1, mp.STATED_STATE: 2, mp.AGREES: 3}
COLUMNS = [("material", "Material", 170), ("crystal_structure", "Family (papers)", 150),
           ("mp_family", "Family (databases)", 130), ("mp_check", "Check", 210), ("parent", "Parent compound", 130),
           ("source", "Database", 130), ("mp_id", "Entry", 110), ("structure_type", "Structure type", 200),
           ("mp_space_group", "Space group", 90)]
README = """Your own CIF files, for the Materials Project check of 3 · Classification.

Put here CIF files of measured structures you are allowed to use: exported from a database your institution has a
licence for (ICSD Web, SpringerMaterials, Pearson's Crystal Data …) or from anywhere else. One folder per database,
named after it — ICSD/, SpringerMaterials/, Pearson/ … —: that name is the source each structure is said to come from.

The check reads them for the materials Materials Project leaves without a crystal family. They stay on this computer.
"""


class MaterialsProjectWindow(Dialog):
    """The checks done before, and the button that starts one. `folder()` gives the classification folder the main
    window shows; `start()` starts a check (False: it did not start); `busy()` says whether the classification
    window is running something (a classification or a check)."""

    def __init__(self, parent: tk.Misc, folder: Callable[[], Path], start: Callable[[], bool],
                 busy: Callable[[], bool], checker=None):
        super().__init__(parent, f"MoukhlijMatExtract (MME) · {TITLE}", "980x640")
        layout.minimum(self, 820, 480)
        self._folder, self._start, self._busy, self._checker = folder, start, busy, checker
        self.running = False
        self._urls: dict[str, str] = {}
        body = self.body
        # The buttons and the bar first, at the bottom: the table above takes what room is left, never theirs.
        buttons = ttk.Frame(body)
        buttons.pack(side="bottom", fill="x", pady=(4, 0))
        self.start_button = ttk.Button(buttons, text=START, command=self.start, style=theme.MAIN)
        self.start_button.pack(side="left")
        self.open_button = ttk.Button(buttons, text=f"Open {mp.FILE}", command=self._open_file)
        self.open_button.pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Your CIF files…", command=self._open_structures).pack(side="left", padx=(6, 0))
        if checker is None:
            ttk.Button(buttons, text="API keys…", command=self.open_keys).pack(side="left", padx=(6, 0))
        else:  # with the red badge of the keys refused, as in the Classification window
            from mme.web.averageScrap.gui.keys_button import add_keys_button
            add_keys_button(buttons, checker, self.open_keys).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        progress = ttk.Frame(body)
        progress.pack(side="bottom", fill="x", pady=(4, 0))
        self.bar = ttk.Progressbar(progress, mode="determinate", maximum=1.0)
        self.bar.pack(fill="x")
        self.step = ttk.Label(progress, text="")
        self.step.pack(anchor="w", pady=(2, 0))
        WrapLabel(body, text="The family of each material from its experimentally observed structure: in Materials "
                             "Project — its own entry, or that of its parent compound for a doped composition "
                             "(Li6.4La3Zr1.4Ta0.6O12 → Li7La3Zr2O12) — else in your CIF files, ICSD and MPDS (with "
                             "your licence) and COD. A material its papers give no family is classified with it; a "
                             "family the papers give is kept. What is of none of the families gets the name of its "
                             "structure type.", foreground="#8c8c8c").pack(fill="x")

        self.sources_line = WrapLabel(body)
        self.sources_line.pack(fill="x", pady=(4, 0))
        last = ttk.LabelFrame(body, text="The checks done before", padding=layout.BOX)
        last.pack(fill="both", expand=True, pady=(4, 0))
        self.when = ttk.Label(last, font=("TkDefaultFont", 12, "bold"))
        self.when.pack(anchor="w")
        self.since = WrapLabel(last)
        self.since.pack(fill="x", pady=(2, 6))
        self.counts = ttk.Frame(last)  # how many materials say what: the number, right-aligned, then the words
        self.counts.pack(anchor="w", pady=(0, 6))
        ttk.Label(last, text="Double-click a material to open its entry in its database.",
                  foreground="#8c8c8c").pack(side="bottom", anchor="w", pady=(4, 0))
        self.table = Table(last, COLUMNS, on_open=self._open_row, stretch="mp_check", height=8)
        self.table.tree.column("mp_check", minwidth=210)  # what the check said is read whole: the others scroll
        self.table.pack(fill="both", expand=True)
        layout.holds(self, buttons, around=2 * layout.MARGIN)
        self.refresh()

    # ------------------------------------------------------------------ what was found before
    def refresh(self) -> None:
        """Reads the folder again: the checks done before, as the classification stands now."""
        folder = self._folder()
        found = mp.history(folder)
        self.found = found
        try:
            self.sources_line.configure(text=self._databases())
        except Exception as error:  # what the window says of the databases never keeps it from opening
            self.sources_line.configure(text=f"(The databases could not be listed: {error})")
        if found.when is None:
            self.when.configure(text="No check yet" + ("" if found.total else ": classify first"))
            self.since.configure(text=(f"{found.total:,} materials in the classification ({folder}); none asked yet."
                                       if found.total else f"There is no classification in {folder} "
                                       "(all_materials.csv): press “Classify everything” first."))
        else:
            self.when.configure(text=f"Last check: {found.when:%Y-%m-%d %H:%M} · {len(found.rows):,} materials · "
                                     f"{found.with_family:,} with a family in an observed structure")
            parts = [f"{found.new:,} material{'s' if found.new != 1 else ''} classified since, not asked yet"
                     if found.new else "Every material of the classification was asked"]
            if found.gone:
                parts.append(f"{found.gone:,} checked no longer in the classification")
            kept = (" What the databases said is kept: a new check asks them only for what they were not asked."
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
        (theme.mark if self.running else theme.unmark)(self.start_button)  # green while it checks
        self.start_button.configure(state="normal" if can else "disabled")
        self.open_button.configure(state="normal" if (self._folder() / mp.FILE).exists() else "disabled")
        if not self.running:
            self.step.configure(text="A classification is running: the check can start once it is done."
                                if self._busy() else "")

    def _open_row(self, identifier: str) -> None:
        if identifier in self._urls:
            webbrowser.open(self._urls[identifier])

    def _databases(self) -> str:
        """Which databases a check asks, and what the others need."""
        import os
        from mme.web.averageScrap.job import load_env
        from .sources import STRUCTURES_FOLDER, CifFolder, Icsd, Mpds
        load_env()
        asked, waiting = ["Materials Project" if os.environ.get(mp.KEY, "").strip() else None], []
        if asked[0] is None:
            asked, waiting = [], ["Materials Project (its free key: API keys… here)"]
        cifs = CifFolder({}, self._folder() / STRUCTURES_FOLDER).count()
        (asked if cifs else waiting).append(f"your CIF files ({cifs:,})" if cifs else
                                            "your CIF files (none in Classification/structures/)")
        for source in (Icsd({}, None), Mpds({}, None)):
            (asked if source.ready() else waiting).append(source.name if source.ready() else
                                                          f"{source.name} ({source.needs})")
        from .optimade import PROVIDERS
        asked += list(PROVIDERS)
        return "Asked: " + ", ".join(asked) + "." + (" Not asked: " + "; ".join(waiting) + "." if waiting else "")

    def open_keys(self):
        """The API keys of Materials Project, MPDS and ICSD (the cards of the Web scraping window's “API keys…”, in
        the same ~/MoukhlijMatExtract/.env); saved, the list of the databases asked is said again."""
        from mme.web.averageScrap.gui.dialogs import open_structure_keys
        return open_structure_keys(self, on_saved=self.refresh, checker=self._checker)

    def _open_structures(self) -> None:
        """The folder of your own CIF files, made with a note on what to put in it."""
        from .sources import STRUCTURES_FOLDER
        folder = self._folder() / STRUCTURES_FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        note = folder / "README.txt"
        if not note.exists():
            note.write_text(README, encoding="utf-8")
        open_path(str(folder))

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
        self.step.configure(text="Reading the observed structures …")
        self._buttons()

    def progress(self, phase: str, done: int, total: int) -> None:
        start, end = PHASES.get(phase, (0.0, 1.0))
        self.bar.configure(value=start + (end - start) * (done / total if total else 0.0))
        self.step.configure(text=f"{WORDS.get(phase, phase)} — {done:,} of {total:,} …")

    def finished(self, counts: Optional[dict], why: str = "", again: bool = False) -> None:
        """The check is over: done (counts), or not (why). `again`: the classification runs again with the families
        found (the window is read again when it is done)."""
        self.running = False
        if counts is None:
            self.bar.configure(value=0.0)
            self.refresh()
            self.step.configure(text=f"The check was not done: {why}")
            return
        self.bar.configure(value=1.0)
        self.refresh()
        if again:
            self.step.configure(text=f"Done: {sum(counts.values()):,} materials checked. Classifying again: the families "
                                     "found go into their classes, then to the ranking of a class and the ML export …")
            return
        self.step.configure(text=f"Done: {sum(counts.values()):,} materials checked, saved in {mp.FILE} and the "
                                 "columns mp_family, mp_check … of all_materials.csv. Classifying again keeps them.")
