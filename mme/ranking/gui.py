# mme/ranking/gui.py
"""The window of the selection: the options of the command line as fields, the ranked materials in
a table, and the files it writes one click away.

    python -m mme.ranking gui

It reads the results folders and writes into its own results/ (which "Delete outputs…" empties)."""

from __future__ import annotations

import argparse
import os
import re
import threading
import time
import tkinter as tk
from collections.abc import Sequence
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from mme.extraction import crashlog
from mme.extraction.gui import layout, logline, theme
from mme.extraction.gui.delete_outputs import delete_outputs_button
from mme.extraction.gui.logpane import Activity
from mme.extraction.gui.result_card import FAILED, NOTHING, Outcome, ResultCard, Stat, number
from mme.extraction.gui.widgets import open_path
from mme.extraction.identity import ELEMENTS

from . import loader
from mme.extraction.about import command_name, enter_project_home

from .about import DEFAULT_RESULTS, NAME, PROJECT_ROOT, results_folder
from .cli import (ENERGY_KINDS, FORMATS, RANK_BY, ranking_run, ranking_settings, ranking_stamp, record_ranking,
                  source_folder, write_rankings)
from .console import origin_summary
from .exporters import NOT_CLASSIFIED, rank_interval, tally
from .criteria import (DOMAIN_CRITERIA, POLICIES, QUANTITIES, Criteria, CriteriaError, Quantity, criteria_file)
from .models import COMPONENTS, Filters, RankedMaterial, Selection, component_word, ranking_key
from .palette import REJECTED, class_colours
from .selection import select_from_each

_ANY = "any"
_NO_FOLDER = ("Tick at least one results folder above. (None yet? Run the extraction first: python -m mme.extraction or "
              "python -m mme.web.)")
# (column, heading, width, anchor)
_COLUMNS = (("rank", "#", 44, "e"), ("material", "material", 230, "w"), ("class", "class", 104, "w"),
            ("family", "crystal family", 130, "w"), ("ea", "Ea (eV)", 70, "e"), ("range", "range (eV)", 110, "w"), ("values", "values", 58, "e"),
            ("papers", "papers", 58, "e"), ("interval", "rank 95 %", 80, "w"), ("evidence", "evidence", 70, "w"),
            ("origin", "origin", 130, "w"), ("checks", "checks", 300, "w"))


def _shown(path: Path) -> str:
    """A folder as the window names it: from the project root, when it is under it."""
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT.resolve()))
    except ValueError:
        return str(path)


def elements(text: str) -> tuple[str, ...]:
    """The element symbols of a field — "Li, na" → ("Li", "Na"). Raises ValueError on one that is not."""
    symbols = [part.strip().capitalize() for part in re.split(r"[\s,;+]+", text) if part.strip()]
    for symbol in symbols:
        if symbol not in ELEMENTS:
            raise ValueError(f"Elements: {symbol!r} is not the symbol of an element (Li, Na, ...)")
    return tuple(dict.fromkeys(symbols))



def _stamp(path: Path) -> "tuple | None":
    """When a file was last written, and its size (None: no file)."""
    try:
        info = path.stat()
    except OSError:
        return None
    return info.st_mtime_ns, info.st_size

class App:
    def __init__(self, root: tk.Tk, sources: Sequence[Path] | None = None, out_dir: Path | None = None,
                 criteria_path: str | None = None, quantity: str | None = None, strict: bool | None = None):
        """What is None is as it was left in the window the last time (remember.py)."""
        self.root = root
        from mme.extraction.gui.remember import Remembered
        keep = self.remember = Remembered("ranking")
        self.strict_var = tk.BooleanVar(master=root, value=strict is not False)
        keep.follow("strict", self.strict_var, given=strict is not None)
        # What the materials are ranked by: activation energy (the lowest first) or ionic conductivity at room
        # temperature (the highest first), as mme-rank --rank-by.
        self.rank_by_var = tk.StringVar(master=root, value=quantity or "activation_energy")
        # A criteria file ranks by its own quantity: the one kept from another time is not put against it.
        keep.follow("rank_by", self.rank_by_var, given=quantity is not None or criteria_path is not None, among=QUANTITIES)
        quantity = self.rank_by_var.get()
        ion = keep.get("ion", "")
        self.ion_var = tk.StringVar(master=root, value=ion if isinstance(ion, str) else "")  # the mobile ion whose
        # rankings the tabs show: the one chosen the last time, if it is still ranked (_ranked)
        out_given = out_dir is not None
        out_dir = out_dir or results_folder(quantity)
        theme.apply(root)  # buttons that light up under the mouse
        root.title(f"MoukhlijMatExtract (MME) · {NAME} · Ranking the materials")
        # Fitted to the screen it opens on and centred; at least the settings, the Materials Project line and a table
        # of a few rows (as far as the screen allows: the settings then scroll).
        # As wide as the settings need (two frames side by side, measured: about 1,270 px); a smaller screen gets
        # what it can show (layout.minimum), and the settings scroll.
        layout.place(root, (1400, 920), (1280, 720))
        self.criteria_path = criteria_path
        self.selections: dict[str, Selection] = {}   # one ranking per mobile ion and component, by ranking_key
        self.written: list[Path] = []
        self.written_by: dict[str, list[Path]] = {}
        self.tabs: dict[str, dict] = {}                # component → its tab: frame, table, materials shown
        self._top: int | None = None
        self._ranking = False  # a ranking runs on its thread
        known = [PROJECT_ROOT / name for name in loader.KNOWN_DATABASES]
        # The databases of the other web jobs (WebScraping/web_output_<job>) are offered, not ticked: each is a
        # corpus of its own, ranked with the others only when asked.
        self._other_jobs = [] if sources else loader.job_databases(PROJECT_ROOT)
        # An option changed while a ranking runs: ranked again with it once that ranking ends (mme/extraction/gui/live.py).
        from mme.extraction.gui.live import RerunOnChange
        self._last_write: bool | None = False
        self._asked = False  # the ranking under way was asked for with the button: its result opens in a window
        self.live = RerunOnChange(root, lambda: self._ranking, lambda: self.rank(write=self._last_write, asked=self._asked),
                                  say=lambda text: self.summary.set(text))
        self._keep_sources = not sources  # folders named on the command line hold for this opening only
        added = [Path(f) for f in keep.get("folders", []) if Path(f).is_dir()] if self._keep_sources else []
        offered = list(sources) if sources else known + self._other_jobs
        self._build(offered + [f for f in added if f not in offered], out_dir, ticked_missing=bool(sources))
        self._keep_options(out_given)
        self.live.watch(*(getattr(self, name) for name in (
            "rank_by_var", "policy_var", "origin_var", "attribution_var", "component_var", "elements_var",
            "confidence_var", "by_phase_var", "top_var", "rejected_var", "domain_var", "kind_var", "flagged_var",
            "verified_var", "strict_var", "stated_var", "definite_var", "family_var", "write_var", "out_var", "mp_var", "mp_key_var")))
        self._wait_for_rank()  # nothing is ranked until the person presses Rank

    def _keep_options(self, out_given: bool) -> None:
        """The options as they were left the last time; each change is kept from now on."""
        from mme.classification.classify import KNOWN_FAMILIES, NO_FAMILY
        keep, q = self.remember, self.quantity
        for name, among in (("origin", (_ANY, "experimental", "simulation")), ("attribution", (_ANY, "this work", "cited")),
                            ("domain", tuple(DOMAIN_CRITERIA)), ("kind", (_ANY, *ENERGY_KINDS)),
                            ("family", (_ANY, *KNOWN_FAMILIES, NO_FAMILY))):
            keep.follow(name, getattr(self, f"{name}_var"), among=among)
        for name in ("by_phase", "rejected", "flagged", "verified", "stated", "definite", "write", "mp", "component"):
            keep.follow(name, getattr(self, f"{name}_var"))
        keep.follow("elements", self.elements_var, valid=lambda text: elements(text) is not None)  # a ValueError: not one
        keep.follow("confidence", self.confidence_var,
                    valid=lambda text: 0 <= float(text.replace(",", ".") or 0) <= 1)
        keep.follow("top", self.top_var, valid=lambda text: not text.strip() or text.strip().isdigit() and int(text) > 0)
        # Each quantity has its own folder and its own policy: those of the other one are not taken.
        out = keep.get(f"out:{q.key}")
        if isinstance(out, str) and out and not out_given:
            self.out_var.set(out)
        self._out_given = self.out_var.get() if out_given else None
        self.out_var.trace_add("write", lambda *_: self._keep_out())
        policy = keep.get(f"policy:{q.key}")
        if policy in POLICIES and not self.criteria_path:
            self.policy_var.set(policy)
            self._policy_changed()

    def _keep_out(self) -> None:
        out = self.out_var.get().strip()
        if out and out != self._out_given:  # the folder named on the command line holds for this opening only
            self.remember.set(f"out:{self.quantity.key}", out)

    def _keep_policy(self) -> None:
        if not self.criteria_path:  # else it is one of the criteria file the window was given
            self.remember.set(f"policy:{self.quantity.key}", self.policy_var.get())

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build(self, folders: list[Path], out_dir: Path, ticked_missing: bool) -> None:
        from mme.extraction.gui import design
        from mme.extraction.gui.about_window import open_about
        design.header(self.root, "Ranking the materials",
                      "by activation energy or ionic conductivity, one ranking per mobile ion and transport component")
        # “‹ Back” during a ranking (seconds, its files written in one go): it goes back once the ranking is done.
        self.root._mme_busy = lambda: getattr(self, "_ranking", False)
        self.root._mme_finish_first = True
        design.footer(self.root, about=lambda: open_about(self.root)).pack(side="bottom", fill="x")

        # The settings and the card of the last ranking above; Rank and the ranked materials below, with a divider
        # between: the tables keep their room in a short window (_fit_split), and the divider can be dragged.
        split = ttk.PanedWindow(self.root, orient="vertical")
        split.pack(fill="both", expand=True)
        from mme.extraction.gui.widgets import Scrolled
        holder = Scrolled(split)  # the settings scroll when the divider (or a small screen) leaves them short
        top = holder.inner
        split.add(holder, weight=0)
        self._split, self._upper = split, top
        settings = ttk.Frame(top, padding=(layout.EDGE, 2, layout.EDGE, 2))
        settings.pack(fill="x")
        self._settings = settings
        by = ttk.Frame(settings)
        by.pack(fill="x", pady=(0, 2))
        ttk.Label(by, text="Rank by").pack(side="left")
        for key, text in (("activation_energy", "activation energy (the lowest first)"),
                          ("ionic_conductivity", "ionic conductivity at room temperature (the highest first)")):
            ttk.Radiobutton(by, text=text, value=key, variable=self.rank_by_var,
                            command=self._rank_by_changed).pack(side="left", padx=(10, 0))
        # Each conducting ion is ranked apart (a Li+ conductor is never compared with a Na+ one): the tabs show one.
        ion = ttk.Frame(by)
        ion.pack(side="right")
        ttk.Label(ion, text="Show the rankings of the mobile ion").pack(side="left", padx=(0, 6))
        self.ion_box = ttk.Combobox(ion, textvariable=self.ion_var, values=(), state="readonly", width=7)
        self.ion_box.pack(side="left")
        self.ion_box.bind("<<ComboboxSelected>>", lambda event: self._ion_changed())
        layout.wraps(by)
        # The two columns side by side, with a line to drag between them: widen the one you are reading.
        columns = ttk.PanedWindow(settings, orient="horizontal")
        columns.pack(fill="x")

        # Where the values come from
        sources = ttk.LabelFrame(columns, text=" Results folders — the most trusted first ", padding=layout.BOX)
        columns.add(sources, weight=1)
        self._sources_frame = sources
        self.sources: list[tuple[Path, tk.BooleanVar, tk.StringVar]] = []
        for folder in folders:
            self._add_source(folder, ticked=ticked_missing or ((folder / self.quantity.table).is_file()
                                                               and folder not in self._other_jobs))
        ttk.Button(sources, text="Add a folder…", command=self._pick_source).grid(
            row=999, column=0, sticky="w", pady=(6, 0))

        # Which values take part, and how one stands for a material
        options = ttk.LabelFrame(settings, text=" Which values, and which one stands for a material ",
                                 padding=layout.BOX)
        columns.add(options, weight=1)
        self.policy_var = tk.StringVar()
        self.origin_var = tk.StringVar(value=_ANY)
        self.attribution_var = tk.StringVar(value=_ANY)
        self.component_var = tk.StringVar()
        self.elements_var = tk.StringVar()
        self.confidence_var = tk.StringVar(value="0")
        self.by_phase_var = tk.BooleanVar(value=False)
        self.top_var = tk.StringVar()
        self.rejected_var = tk.BooleanVar(value=True)
        # As mme-rank --domain, --kind and --include-flagged, with the same defaults.
        self.domain_var = tk.StringVar(value="electrolyte")
        self.kind_var = tk.StringVar(value=_ANY)
        self.flagged_var = tk.BooleanVar(value=False)
        self.verified_var = tk.BooleanVar(value=False)

        ttk.Checkbutton(options, variable=self.strict_var,
                        text="Strict (advised): materials that hold the ion, 3 values or more\n"
                             "from 2 papers, one kind of Ea, stated temperature").grid(row=12, column=0, columnspan=5, sticky="w", pady=(6, 0))
        self.policy_label = tk.StringVar(value="Ea of a material")
        ttk.Label(options, textvariable=self.policy_label).grid(row=0, column=0, sticky="w")
        policy = ttk.Combobox(options, values=tuple(POLICIES), textvariable=self.policy_var, state="readonly", width=13)
        policy.grid(row=0, column=1, sticky="w", padx=4)
        self.policy_meaning = tk.StringVar()
        ttk.Label(options, textvariable=self.policy_meaning, foreground="#8c8c8c").grid(
            row=0, column=2, columnspan=3, sticky="w")
        policy.bind("<<ComboboxSelected>>", lambda event: (self._policy_changed(), self._keep_policy()))

        ttk.Label(options, text="Origin").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(options, values=(_ANY, "experimental", "simulation"), textvariable=self.origin_var,
                     state="readonly", width=13).grid(row=1, column=1, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(options, text="Result of").grid(row=1, column=2, sticky="e", pady=(6, 0))
        ttk.Combobox(options, values=(_ANY, "this work", "cited"), textvariable=self.attribution_var,
                     state="readonly", width=11).grid(row=1, column=3, sticky="w", padx=4, pady=(6, 0))

        ttk.Label(options, text="Component").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(options, textvariable=self.component_var, width=15).grid(row=2, column=1, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(options, text="Elements").grid(row=2, column=2, sticky="e", pady=(6, 0))
        ttk.Entry(options, textvariable=self.elements_var, width=13).grid(row=2, column=3, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(options, text="(bulk, total, … · Li Na)", foreground="#8c8c8c").grid(
            row=2, column=4, sticky="w", pady=(6, 0))

        ttk.Label(options, text="Confidence ≥").grid(row=3, column=0, sticky="w", pady=(6, 0))
        ttk.Spinbox(options, from_=0, to=1, increment=0.05, textvariable=self.confidence_var, width=6).grid(
            row=3, column=1, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(options, text="Show the first").grid(row=3, column=2, sticky="e", pady=(6, 0))
        ttk.Entry(options, textvariable=self.top_var, width=6).grid(row=3, column=3, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(options, text="(empty: all that pass)", foreground="#8c8c8c").grid(
            row=3, column=4, sticky="w", pady=(6, 0))

        ttk.Checkbutton(options, text="Rank the phases of a composition apart (cubic / tetragonal, β / γ)",
                        variable=self.by_phase_var).grid(row=4, column=0, columnspan=5, sticky="w", pady=(6, 0))
        ttk.Checkbutton(options, text="Show the rejected materials too", variable=self.rejected_var,
                        command=self._fill_tables).grid(row=5, column=0, columnspan=5, sticky="w", pady=(2, 0))

        ttk.Label(options, text="Kind of Ea").grid(row=6, column=0, sticky="w", pady=(6, 0))
        self.kind_box = ttk.Combobox(options, values=(_ANY, *ENERGY_KINDS), textvariable=self.kind_var,
                                     state="readonly", width=17)
        self.kind_box.grid(row=6, column=1, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(options, text="Classes of").grid(row=6, column=2, sticky="e", pady=(6, 0))
        self.domain_box = ttk.Combobox(options, values=tuple(DOMAIN_CRITERIA), textvariable=self.domain_var,
                                       state="readonly", width=11)
        self.domain_box.grid(row=6, column=3, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(options, text="(arrhenius = measured)", foreground="#8c8c8c").grid(
            row=6, column=4, sticky="w", pady=(6, 0))
        # One per line: side by side they made the frame wider than the window (its right was cut off).
        ttk.Checkbutton(options, text="Include the values the extraction flagged (out of range, not an electrolyte, …)",
                        variable=self.flagged_var).grid(row=7, column=0, columnspan=5, sticky="w", pady=(2, 0))
        self.verified_box = ttk.Checkbutton(options, text="Verified values only (the Verify tab)",
                                            variable=self.verified_var)
        self.verified_box.grid(row=8, column=0, columnspan=5, sticky="w", pady=(2, 0))
        # A conductivity quoted without a temperature is taken to be at room temperature (and marked so): a value of a
        # high-temperature phase can be among them.
        self.stated_var = tk.BooleanVar(value=False)
        self.stated_box = ttk.Checkbutton(
            options, text="Only conductivities whose temperature the paper states (not those quoted without one)",
            variable=self.stated_var)
        self.stated_box.grid(row=9, column=0, columnspan=5, sticky="w", pady=(2, 0))
        # The crystal families of 3 · Classification: the extraction knows the family of some materials only.
        from mme.classification.classify import KNOWN_FAMILIES, NO_FAMILY
        ttk.Label(options, text="Crystal family").grid(row=10, column=0, sticky="w", pady=(6, 0))
        self.family_var = tk.StringVar(value=_ANY)
        ttk.Combobox(options, values=(_ANY, *sorted(KNOWN_FAMILIES, key=str.lower), NO_FAMILY),
                     textvariable=self.family_var, state="readonly", width=17).grid(
            row=10, column=1, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(options, text="(the families of 3 · Classification)", foreground="#8c8c8c").grid(
            row=10, column=2, columnspan=3, sticky="w", pady=(6, 0))
        self.definite_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(options, text="Only definite compositions (no doped sample without its amount, no series without its x)",
                        variable=self.definite_var).grid(row=11, column=0, columnspan=5, sticky="w", pady=(2, 0))

        def side_by_side(event) -> None:  # a window too narrow for both: one under the other, nothing cut
            room = options.winfo_reqwidth() + min(sources.winfo_reqwidth(), 560) <= event.width
            if room != (str(options) in map(str, columns.panes())):
                if room:
                    options.pack_forget()
                    columns.add(options, weight=1)
                else:
                    columns.forget(options)
                    options.pack(in_=settings, fill="x", pady=(6, 0))
        settings.bind("<Configure>", side_by_side)

        # Rank, where the ranking is written, and what is going on: right above the tables, outside the part that
        # scrolls. Nothing is ranked until Rank is pressed: it is never out of sight.
        lower = ttk.Frame(split)
        split.add(lower, weight=1)
        actions = ttk.Frame(lower, padding=(layout.EDGE, 4, layout.EDGE, 2))
        actions.pack(fill="x")
        self._actions = actions
        # The files of the ranking on a line of their own: on one line with the rest, a narrow window cut them.
        files = ttk.Frame(top, padding=(layout.EDGE, 0, layout.EDGE, 2))
        files.pack(fill="x")
        self._files_row = files
        self._materials_project_row(top)
        # Whether the families are those of an up-to-date classification (3 · Classification).
        self.classes_status = tk.StringVar(value="")
        from mme.extraction.gui.widgets import WrapLabel as _Wrap
        self.classes_label = _Wrap(top, textvariable=self.classes_status, wraplength=900,
                                   padding=(layout.EDGE, 0, layout.EDGE, 2))
        self.classes_label.pack(fill="x")
        self.rank_button = ttk.Button(actions, text="Rank", style=theme.MAIN, command=self.rank)
        self.rank_button.pack(side="left")
        # How accurate the values ranked are: the evaluation of the database ticked, as its own window opens it.
        from mme.evaluation.gui import evaluate_databases_button
        self.evaluate_button = evaluate_databases_button(
            actions, lambda: [folder for folder, var, _ in self.sources if var.get()], _shown)
        self.evaluate_button.pack(side="left", padx=(6, 0))
        # How far a ranking is (shown while it runs): reading and ranking, writing the files, Materials Project.
        self.rank_progress = ttk.Progressbar(actions, mode="indeterminate", length=140, maximum=1000)
        from mme.extraction.gui.progress import details_button
        self.tracker = None  # the ranking followed in “⏱ Progress details”
        details_button(actions, lambda: self.tracker, "Ranking").pack(side="right", padx=(8, 0))
        self.write_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(actions, text="and write the files into", variable=self.write_var).pack(side="left", padx=(10, 4))
        self.out_var = tk.StringVar(value=str(out_dir))
        ttk.Entry(actions, textvariable=self.out_var, width=8).pack(side="left", fill="x", expand=True)  # it widens with the window
        ttk.Button(actions, text="Browse…", command=self._pick_out).pack(side="left", padx=4)
        self.open_report_button = ttk.Button(files, text="Open the report", command=lambda: self._open(".html"))
        self.open_report_button.pack(side="left")
        self.open_workbook_button = ttk.Button(files, text="Open the workbook", command=lambda: self._open(".xlsx"))
        self.open_workbook_button.pack(side="left", padx=4)
        delete_outputs_button(files, "rank", after=self._outputs_deleted).pack(side="right", padx=(4, 0))
        from mme.extraction.gui.csv_browser import results_buttons
        self.open_folder_button, self.browse_button = results_buttons(files, "4 · Ranking",
                                                                      lambda: self.out_var.get(),
                                                                      statistics=self._statistics)
        for row in (actions, files):
            layout.wraps(row)

        self.summary = tk.StringVar(value="")
        from mme.extraction.gui.widgets import WrapLabel  # wraps at the window's width, whatever it is
        self.summary_label = WrapLabel(lower, textvariable=self.summary, wraplength=900,
                                       padding=(layout.EDGE, 0, layout.EDGE, 2))
        self.summary_label.pack(fill="x")

        self.book = ttk.Notebook(lower, padding=layout.BOOK)
        self.book.pack(fill="both", expand=True)
        self.card = ResultCard(top, padx=layout.EDGE)  # what the last ranking found
        for event in ("<Map>", "<Unmap>"):  # the card shown or closed: the divider follows
            self.card.bind(event, lambda e: self.root.after_idle(self._fit_split), add="+")
        split.bind("<Configure>", lambda e: self._fit_split(), add="+")
        self.about = tk.Text(self.book, wrap="word", relief="flat", padx=10, pady=8, state="disabled")
        self.book.add(self.about, text="Rule and data")
        # What each ranking read, found and wrote, line by line, as in the other windows.
        self.activity = Activity(self.book, ("ranking", "classification"),
                                 empty="Nothing yet: what a ranking reads, finds and writes is said here once you press Rank.")
        self.book.add(self.activity, text="Activity")
        for component in COMPONENTS:  # bulk, grain boundary, total: each ranked on its own
            self._ranking_tab(component)
        self.book.select(0)
        self.book.bind("<<NotebookTabChanged>>", lambda event: self._buttons())
        self._fields_for_quantity()
        self._show_classes([folder for folder, var, _ in self.sources if var.get()])

    def _show_classes(self, folders: Sequence[Path]):
        """The classes of 3 · Classification for the folders ranked, and a line that says whether they are there and
        up to date: without them a material takes only the family its papers or its composition give."""
        from mme.classification.link import OK, Link
        classes = Link()
        level, text = classes.status(folders)
        self.classes_status.set(("✓ " if level == OK else "⚠ ") + text)
        self.classes_label.configure(foreground="#2e7d32" if level == OK else "#c45f00")
        return classes if classes.available else None

    def _materials_project_row(self, parent: ttk.Frame) -> None:
        """The button of the person's own Materials Project key (a window of its own; the key is with the others in
        ~/MoukhlijMatExtract/.env) and whether a ranking also writes each material's entry (materials_project.py)."""
        from mme.web.averageScrap.gui.keys_button import KeyChecker, add_keys_button
        from mme.web.averageScrap.job import load_env
        load_env()  # a key saved before (here or in the “API keys…” of another window)
        row = ttk.Frame(parent, padding=(layout.EDGE, 0, layout.EDGE, 2))
        row.pack(fill="x")
        self._mp_row = row
        self.mp_key_var = tk.StringVar(value=os.environ.get("MP_API_KEY", ""))  # never shown in this window
        # Checked as the window opens, and when it is changed in any window: a red badge says it was refused.
        self.key_checker = KeyChecker(self.root, names=["MP_API_KEY"])
        self.mp_key_button = add_keys_button(row, self.key_checker, self.open_mp_key, text="Materials Project key…")
        self.mp_key_button.pack(side="left")
        self.mp_status = tk.StringVar()
        ttk.Label(row, textvariable=self.mp_status, foreground="#8c8c8c").pack(side="left", padx=(8, 0))
        self.mp_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="write each material's entry", variable=self.mp_var).pack(side="left", padx=(14, 0))
        ttk.Label(row, text="(optional: stability, band gap, space group; the ranks do not depend on it)",
                  foreground="#8c8c8c").pack(side="left", padx=(6, 0))
        self.key_checker.listen(self._mp_read)
        self.key_checker.check_and_watch()
        self._mp_read()

    def _mp_read(self) -> None:
        """The key as it is now, whichever window saved it, and whether there is one — never the key itself."""
        key = os.environ.get("MP_API_KEY", "").strip()
        if key != self.mp_key_var.get():
            self.mp_key_var.set(key)  # a ranking under way is made again with it (live)
        self.mp_status.set("✓ key set" if key else "no key yet")

    def open_mp_key(self):
        """“Materials Project key…”: the window where the key is typed and saved."""
        from mme.web.averageScrap.gui.dialogs import open_materials_project_key
        return open_materials_project_key(self.root, on_saved=self._mp_read, checker=self.key_checker)

    def _fit_split(self) -> None:
        """The divider below the settings and the card, but never so low that the tables keep less than half of the
        window (they are what a ranking is for), nor above the settings and their buttons — unless the screen
        is so short (1024 × 768, a laptop at 150 %) that the settings would leave the tables a few rows: then the
        tables keep their share and the settings scroll."""
        try:
            self._upper.update_idletasks()
            total = self._split.winfo_height()
            if total > 1:
                settings = (self._settings.winfo_reqheight() + self._files_row.winfo_reqheight()
                            + self._mp_row.winfo_reqheight())
                wanted = max(settings, min(self._upper.winfo_reqheight(), int(total * 0.5)))
                wanted = min(wanted, max(total - total // 2, 120))  # the tables keep half, at the least
                if abs(self._split.sashpos(0) - wanted) > 1:  # moved only when its place changed
                    self._split.sashpos(0, wanted)
        except tk.TclError:  # the window is closing
            pass

    def _ranking_tab(self, component: str) -> dict:
        """The tab of one component's ranking: its own table, before the "Rule and data" tab."""
        frame = ttk.Frame(self.book, padding=(0, 2, 0, 0))
        caption = tk.StringVar()
        ttk.Label(frame, textvariable=caption, foreground="#8c8c8c").pack(anchor="w", pady=(0, 2))
        box = ttk.Frame(frame)
        box.pack(fill="both", expand=True)
        table = ttk.Treeview(box, columns=[c for c, _, _, _ in _COLUMNS], show="headings", selectmode="browse")
        for column, heading, width, anchor in _COLUMNS:
            table.heading(column, text=heading)
            table.column(column, width=width, anchor=anchor, stretch=column == "checks")
        bar = ttk.Scrollbar(box, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=bar.set)
        table.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        table.bind("<Double-1>", self._opened)
        table.bind("<Return>", self._opened)
        from mme.extraction.gui.design import stripes
        stripes(table)
        self.book.insert(self.about, frame, text=component_word(component).capitalize())
        self.tabs[component] = {"frame": frame, "table": table, "caption": caption, "shown": []}
        return self.tabs[component]

    # ------------------------------------------------------------------
    # What is ranked: activation energy or ionic conductivity
    # ------------------------------------------------------------------
    @property
    def quantity(self) -> Quantity:
        return QUANTITIES[self.rank_by_var.get()]

    def _fields_for_quantity(self) -> None:
        """The fields that hold for what is ranked: the kind of energy and the classes of a kind of material are of
        activation energies; the temperature stated, of conductivities."""
        q = self.quantity
        energy = not q.higher_is_better
        self.policy_label.set(f"{q.symbol} of a material")
        for box, on in ((self.kind_box, energy), (self.domain_box, energy)):
            box.configure(state="readonly" if on else "disabled")
        self.stated_box.configure(state="disabled" if energy else "normal")
        for tab in self.tabs.values():
            tab["table"].heading("ea", text=f"{q.symbol} ({q.unit})")
            tab["table"].heading("range", text=f"range ({q.unit})")
        for folder, _, status in self.sources:
            status.set(self._source_status(folder))
        self._show_policy()

    def _show_policy(self) -> None:
        """The policy “Rank” will use, seen before it is pressed: that of the classes, until another is chosen."""
        if not self.policy_var.get():
            try:
                self.policy_var.set(self.criteria().policy)
            except CriteriaError:  # said when Rank is pressed
                return
            self._policy_changed()

    def _rank_by_changed(self) -> None:
        """Another quantity: its fields and its default folder (unless another was chosen). It is ranked on “Rank”."""
        q = self.quantity
        other = next(k for k in QUANTITIES if k != q.key)
        if Path(self.out_var.get()).expanduser() == results_folder(other):
            self.out_var.set(str(results_folder(q.key)))
        self._keep_out()
        self.policy_var.set("")  # the default policy of the new criteria
        self._keep_policy()
        self._fields_for_quantity()
        self.selections, self.written, self.written_by = {}, [], {}
        if not self._ranking:  # else the ranking under way is made again by this quantity (live)
            self._wait_for_rank()

    def _show_summary(self) -> None:
        """The line under Rank (the card of a ranking done took its place): above the tables, where it was."""
        if not self.summary_label.winfo_manager():
            self.summary_label.pack(fill="x", before=self.book)

    def _wait_for_rank(self) -> None:
        """No ranking is shown: what to do to have one."""
        self.card.hide()
        self._show_summary()
        self.ion_box.configure(values=())
        self._fill_tables()
        self._buttons()
        self.about.configure(state="normal")
        self.about.delete("1.0", "end")
        self.about.configure(state="disabled")
        self.summary.set(f"Nothing is ranked yet: choose the results folders and the options, then press Rank to rank by "
                         f"{self.quantity.name}." if any(var.get() for _, var, _ in self.sources) else _NO_FOLDER)

    def _source_status(self, folder: Path) -> str:
        if not (folder / self.quantity.table).is_file():
            return f"no {self.quantity.table} in it yet"
        if folder in getattr(self, "_other_jobs", ()):
            return "another job's database: tick it to rank it"
        return ""

    # The component of the tab in front, and its ranking (of the mobile ion shown).
    @property
    def component(self) -> str:
        current = self.book.select()
        return next((c for c, tab in self.tabs.items() if str(tab["frame"]) == current),
                    next(iter(self.tabs)))

    def _key(self, component: str) -> str:
        """The ranking of a component for the mobile ion shown: "Li/bulk"."""
        return ranking_key(self.ion_var.get(), component)

    @property
    def ions(self) -> list[str]:
        """The mobile ions ranked, in their order (Li+, Na+, …)."""
        return list(dict.fromkeys(s.mobile_ion for s in self.selections.values()))

    def _of_ion(self, ion: str | None = None) -> dict[str, Selection]:
        """The rankings of one mobile ion (the one shown by default), by component."""
        ion = self.ion_var.get() if ion is None else ion
        return {s.component: s for s in self.selections.values() if s.mobile_ion == ion}

    @property
    def selection(self) -> Selection | None:
        return self.selections.get(self._key(self.component)) or next(
            (s for s in self._of_ion().values() if s.materials),
            next((s for s in self.selections.values() if s.materials), None))

    def _ion_changed(self) -> None:
        """Another mobile ion: its rankings in the tabs, the tab in front one that has materials."""
        self.remember.set("ion", self.ion_var.get())
        self._fill_tables()
        self._fill_about()
        self._front()
        self._buttons()
        self.show_outcome()

    def _front(self) -> None:
        """The tab in front: the one it was on if it has a ranking of the ion shown, else the first that has one."""
        mine = self._of_ion()
        here = mine.get(self.component)
        if here is None or not here.materials:
            best = next((c for c, s in mine.items() if s.materials and c in self.tabs), None)
            if best:
                self.book.select(self.tabs[best]["frame"])

    @property
    def table(self) -> ttk.Treeview:
        return self.tabs[self.component]["table"]

    @property
    def _shown_materials(self) -> list[RankedMaterial]:
        return self.tabs[self.component]["shown"]

    def _add_source(self, folder: Path, ticked: bool) -> None:
        row = len(self.sources)
        ticked_var, status = tk.BooleanVar(value=ticked), tk.StringVar()
        ttk.Checkbutton(self._sources_frame, text=_shown(folder), variable=ticked_var).grid(row=row, column=0, sticky="w")
        ttk.Label(self._sources_frame, textvariable=status, foreground="#8c8c8c").grid(row=row, column=1, sticky="w", padx=8)
        status.set(self._source_status(folder))
        self.sources.append((folder, ticked_var, status))
        if self._keep_sources:  # one whose table is gone is unticked for now, not for good
            name = f"source:{folder}"
            if (folder / self.quantity.table).is_file():
                self.remember.follow(name, ticked_var)
            else:
                ticked_var.trace_add("write", lambda *_: self.remember.set(name, ticked_var.get()))
        if hasattr(self, "live"):
            self.live.watch(ticked_var)

    def _pick_source(self) -> None:
        chosen = filedialog.askdirectory(parent=self.root, title=f"A results folder (it holds {self.quantity.table})",
                                         initialdir=str(PROJECT_ROOT), mustexist=True)
        if chosen and Path(chosen) not in [folder for folder, _, _ in self.sources]:
            if self._keep_sources:
                self.remember.set("folders", [*self.remember.get("folders", []), chosen])
                self.remember.set(f"source:{Path(chosen)}", True)
            self._add_source(Path(chosen), ticked=True)

    def _pick_out(self) -> None:
        chosen = filedialog.askdirectory(parent=self.root, title="Where to write the ranking",
                                         initialdir=self.out_var.get() or str(PROJECT_ROOT))
        if chosen:
            self.out_var.set(chosen)

    def _policy_changed(self) -> None:
        self.policy_meaning.set(POLICIES.get(self.policy_var.get(), ""))

    # ------------------------------------------------------------------
    # Reading the fields
    # ------------------------------------------------------------------
    def filters(self) -> Filters:
        """The filters the fields describe. Raises ValueError with what is wrong in them."""
        try:
            confidence = float(self.confidence_var.get().replace(",", ".") or 0)
        except ValueError:
            confidence = -1.0
        if not 0 <= confidence <= 1:
            raise ValueError("Confidence: a number between 0 and 1")
        origin, attribution = self.origin_var.get(), self.attribution_var.get()
        energy = not self.quantity.higher_is_better
        kind = self.kind_var.get() if energy else _ANY  # of activation energies only
        filters = Filters(min_confidence=confidence, origin="" if origin == _ANY else origin,
                       attribution="" if attribution == _ANY else attribution,
                       component=self.component_var.get().strip(), elements=elements(self.elements_var.get()),
                       kind="" if kind == _ANY else kind, include_flagged=self.flagged_var.get(),
                       verified_only=self.verified_var.get(),
                       stated_temperature=self.stated_var.get() and not energy,
                       crystal_family="" if self.family_var.get() == _ANY else self.family_var.get(),
                       stated_composition=self.definite_var.get())
        if not self.strict_var.get():
            return filters
        return filters.strict(self.quantity, electrode=energy and self.domain_var.get() != "electrolyte")

    def criteria(self) -> Criteria:
        """The classes of what is ranked — by activation energy, those of the domain chosen (as mme-rank --domain) —
        or of the criteria file the window was given (it must rank by the same). Raises CriteriaError."""
        q = self.quantity
        criteria = Criteria.load(self.criteria_path or criteria_file(q.key, self.domain_var.get()))
        if criteria.quantity != q.key:
            raise CriteriaError(f"{criteria.source} ranks by {criteria.q.name}, not by {q.name}: choose “Rank by "
                                f"{criteria.q.name}”, or open the window without --criteria.")
        return criteria

    def top(self) -> int | None:
        text = self.top_var.get().strip()
        if not text:
            return None
        if not text.isdigit() or int(text) < 1:
            raise ValueError("Show the first: a number of materials (1 or more), or empty for all")
        return int(text)

    # ------------------------------------------------------------------
    # The ranking
    # ------------------------------------------------------------------
    def rank(self, write: bool | None = None, asked: bool | None = None) -> None:
        """Ranks what the ticked folders hold; writes the files when asked (by default: as the box says). `asked`: by the
        button (by default: `write` not given), whose result opens in a window."""
        asked = write is None if asked is None else asked
        try:
            criteria = self.criteria()
        except CriteriaError as error:
            messagebox.showerror(NAME, str(error), parent=self.root)
            return
        self._show_policy()
        try:
            filters, top = self.filters(), self.top()
        except ValueError as error:
            messagebox.showerror(NAME, str(error), parent=self.root)
            return
        ticked = [(folder, status) for folder, var, status in self.sources if var.get()]
        self._mp_read()
        self.card.hide()
        self._show_summary()
        if not ticked:
            self.summary.set(_NO_FOLDER)
            return
        out_dir = Path(self.out_var.get()).expanduser()
        write = self.write_var.get() if write is None else write
        if write and loader.is_database(out_dir):
            messagebox.showerror(NAME, f"{out_dir} is a database of MoukhlijMatExtract: the ranking is not written "
                                       "into a folder it reads. Choose another folder.", parent=self.root)
            return

        if self._ranking:
            return  # a ranking is under way: its result comes in a moment
        from mme.extraction.gui.home_guard import ensure_home
        if not ensure_home(self.root, "The ranking"):  # the main folder deleted meanwhile: made again, or nothing done
            return
        self._ranking = True
        self._last_write, self._asked, self._started = write, asked, time.time()
        # The criteria file is a setting too: saved again while it ranks, ranked again with it (finish).
        criteria_source = Path(self.criteria_path or criteria_file(self.quantity.key, self.domain_var.get()))
        criteria_stamp = _stamp(criteria_source)
        self.root.configure(cursor="watch")
        theme.mark(self.rank_button)  # green while it ranks
        self.rank_button.configure(state="disabled")
        steps: list = []  # (phase, done, total, what it does), said by the working thread
        self.rank_progress.pack(side="left", padx=(8, 0), after=self.rank_button)
        from mme.extraction.gui.progress import Tracker, show_fraction, still, style_running, turn
        turn(self.rank_progress)
        will_write = self.write_var.get() if write is None else write
        phases = [("rank", "Reading the databases and ranking", "")]
        if will_write:
            phases.append(("rank-write", "Writing the files (CSV, workbook, report)", ""))
        if self.mp_var.get() and will_write and self.mp_key_var.get().strip():
            phases.append(("mp", "Materials Project entries", "compositions"))
        tracker = self.tracker = Tracker("rank", "Ranking · Rank", phases)
        tracker.start()
        tracker.update("rank", 0, 0)
        self.activity.begin(f"Ranking by {self.quantity.name}", f"{len(ticked)} results folder{'s' if len(ticked) != 1 else ''} · "
                            + (f"files written into {_shown(out_dir)}" if will_write else "no file written"))
        said_phases = {"rank"}
        self.summary.set(tracker.start_text("Reading the databases and ranking the materials"))
        style_running(self.summary_label, True)
        from mme.extraction.gui.single import existing
        open_one = existing("progress:Ranking")
        if open_one is not None:
            open_one.follow(tracker)
        folders, policy, by_phase = [folder for folder, _ in ticked], self.policy_var.get(), self.by_phase_var.get()
        # The Materials Project entries too, when ticked.
        mp_key = self.mp_key_var.get().strip() if self.mp_var.get() and write else ""
        if self.mp_var.get() and write and not mp_key:
            messagebox.showinfo(NAME, "No Materials Project key yet: save yours (free) with “Materials Project key…”. "
                                      "This ranking is made without the entries.",
                                parent=self.root)
        # The families of the last classification (3 · Classification), said above the ranking.
        classes = self._show_classes(folders)
        done: list = []

        def work() -> None:
            """On another thread: reading the databases and writing the files take seconds for a large
            database, and the window must answer meanwhile. No Tk call here."""
            try:
                # Recorded as the command records it (its fingerprint and its run): see cli.record_ranking.
                settings = ranking_settings(folders, criteria, policy, by_phase, filters, top, FORMATS)
                run = ranking_run(out_dir, settings, filters)
                selections = select_from_each(folders, criteria, root=PROJECT_ROOT, policy=policy,
                                              by_phase=by_phase, filters=filters, classes=classes)
                written_by, problem, entries = {}, "", None
                if write and any(s.materials for s in selections.values()):
                    steps.append(("rank-write", 0, 0, ""))
                    try:
                        written_by = write_rankings(selections, out_dir, FORMATS, top)
                        record_ranking(out_dir, ranking_stamp(folders, settings), run, selections, written_by)
                    except OSError as error:
                        problem = f"The files could not be written:\n{crashlog.plainly(error)}"
                    if mp_key and not problem:  # beside the ranking, not part of it
                        from . import materials_project
                        entries = materials_project.link(
                            selections, out_dir, key=mp_key,
                            progress=lambda done, total, name: steps.append(("mp", done, total, name)))
                done.append((selections, written_by, problem, entries))
            except Exception as error:  # said in the window, never lost on the thread
                done.append((None, {}, f"The ranking failed: {crashlog.step_failed('The ranking', error)}", None))

        def finish() -> None:
            if not done:
                if steps:
                    phase, step_done, total, name = steps[-1]
                    try:
                        if phase not in said_phases:
                            said_phases.add(phase)
                            self.activity.say(dict((key, what) for key, what, _ in phases).get(phase, phase))
                        tracker.update(phase, step_done, total, name)
                        if total:  # the whole ranking: the number the details window shows too
                            show_fraction(self.rank_progress, tracker)
                        self.summary.set(tracker.line())
                    except tk.TclError:
                        return  # the window was closed meanwhile
                self.root.after(200, finish)
                return
            self._ranking = False
            still(self.rank_progress)
            self.rank_progress.pack_forget()
            tracker.finish("done" if done[0][0] is not None and not done[0][2] else "failed")
            style_running(self.summary_label, False)
            self.root.configure(cursor="")
            theme.unmark(self.rank_button)
            self.rank_button.configure(state="normal")
            selections, written_by, problem, entries = done[0]
            if criteria_stamp != _stamp(criteria_source):
                self.live.pending = True  # the criteria file changed during it
            if self.live.finished():  # an option changed during it: ranked again with the options as they are now
                self.activity.end("An option changed during the ranking", "ranked again with it", logline.INFO)
                return
            if problem:
                messagebox.showerror(NAME, problem, parent=self.root)
            self._mp_entries = entries
            if selections is not None:
                self._ranked(ticked, selections, written_by, top, out_dir)
                self._say_ranked(ticked, problem)
            else:  # failed: the line says so, not the step it was at (“Reading the databases …”)
                self.summary.set((problem or "The ranking failed.").split("\n")[0] + "  Press Rank to try again.")
                tracker.give_result(Outcome("Ranking failed", FAILED, self.summary.get(), step="Ranking"))
                self.activity.end("Ranking failed", (problem or "").split(": ", 1)[-1], logline.ERROR)

        threading.Thread(target=work, name="ranking", daemon=True).start()
        self.root.after(50, finish)

    def _say_ranked(self, ticked, problem: str) -> None:
        """The ranking just made, in the log: what each folder gave, the best material of each ranking, the files."""
        reports = next(iter(self.selections.values())).databases
        for (folder, _), report in zip(ticked, reports):
            self.activity.say(f"Read {_shown(folder)}", loader.describe(report), logline.WARNING if report.problem else logline.INFO)
        ranked = [s for s in self.selections.values() if s.materials]
        for s in ranked:
            best = s.materials[0]
            self.activity.say(f"{s.mobile_ion} {component_word(s.component)}: {number(len(s.materials))} "
                              f"material{'s' if len(s.materials) != 1 else ''}",
                              f"best {best.material}, {s.quantity.text(best.energy_eV)}", logline.DONE)
        if problem:
            self.activity.end(*problem.replace("\n", " ").split(": ", 1), kind=logline.ERROR)
        elif not ranked:
            self.activity.end("Nothing to rank", "no value of these folders passes the options"
                              + (" (Strict is ticked: 3 values or more, from 2 papers)" if self.strict_var.get() else ""),
                              logline.WARNING)
        else:
            self.activity.end(f"Ranking done: {len(ranked)} ranking{'s' if len(ranked) != 1 else ''}",
                              f"{len(self.written)} files in {_shown(self._out_dir)}" if self.written else "no file written")

    def wait_ranked(self, timeout: float = 60.0) -> bool:
        """Turns the window's loop until the ranking under way is shown (for the tests)."""
        end = time.monotonic() + timeout
        while self._ranking and time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        return not self._ranking

    def _ranked(self, ticked, selections: dict[str, Selection], written_by: dict[str, list[Path]],
                top: int | None, out_dir: Path) -> None:
        """Shows a ranking made on the ranking thread."""
        first = next(iter(selections.values()))
        for (_, status), report in zip(ticked, first.databases):
            # Beside the folder, the counts in short (a long line made the window too wide for its smallest size);
            # the whole of it is in the “Rule and data” tab.
            parts = loader.describe(report).split(" · ")
            status.set(" · ".join(parts[:2]) + (" …" if len(parts) > 2 else ""))
        for selection in selections.values():
            if selection.component not in self.tabs:  # surface, or a component the paper does not state
                self._ranking_tab(selection.component)
        self.selections, self.written_by, self._top = selections, written_by, top
        self.written = [p for paths in written_by.values() for p in paths]
        self._out_dir = out_dir
        # The mobile ion shown: the one it was, if it is still ranked; else the first that has materials.
        ions = self.ions
        self.ion_box.configure(values=ions)
        if self.ion_var.get() not in ions or not any(s.materials for s in self._of_ion().values()):
            self.ion_var.set(next((ion for ion in ions if any(s.materials for s in self._of_ion(ion).values())),
                                  ions[0] if ions else ""))
        self._fill_tables()
        self._fill_about()
        self._front()
        self._buttons()
        self.show_outcome(ended=self._asked)

    def show_outcome(self, ended: bool = False) -> None:
        """The card of the ranking: each component's ranking in a tile — how many materials, how many
        superionic — and the best materials of each, with their articles. `ended`: a ranking asked for has just ended."""
        if not self.selections:
            return
        stats, highlights = [], []
        ion = self.ion_var.get()
        for component, selection in self._of_ion().items():
            word = f"{ion} {component_word(component)}"
            superionic = next((selection.count(c) for c in selection.criteria.classes if c.accepted), 0)
            best = selection.materials[0] if selection.materials else None
            first_class = selection.criteria.classes[0].name
            q = selection.quantity
            stats.append(Stat(number(len(selection.materials)), f"{word} materials",
                              class_colours(1)[0] if selection.materials else REJECTED,
                              f"{superionic} {first_class} · best {best.material} {q.text(best.energy_eV)}"
                              if best else "no value of this component"))
            for m in selection.top[:2]:
                highlights.append(f"{word} #{m.rank}: {m.material} — {q.text(m.energy_eV)} "
                                  f"({m.energy_class.name}), from {len(m.papers)} paper{'s' if len(m.papers) != 1 else ''}: "
                                  f"{m.evidence.paper_title}")
            first = selection.materials[:selection.top_n]
            if selection.bootstrap and first:
                stable = sum(1 for m in first if (m.p_top or 0) >= 0.9)
                single = sum(1 for m in first if m.evidence_tier == "C")
                highlights.insert(0, f"{word}: {stable} of the first {len(first)} stay in the top "
                                     f"{selection.top_n} in 90 % of the resamplings or more; {single} rest on a single "
                                     "value")
        others = [other for other in self.ions if other != ion
                  and any(s.materials for s in self._of_ion(other).values())]
        if others:
            stats.append(Stat(number(len(others)), "other mobile ions", hint=", ".join(
                f"{other} {max(len(s.materials) for s in self._of_ion(other).values())}" for other in others[:4])
                + (" …" if len(others) > 4 else "") + " materials (largest ranking)"))
        actions = [(f"Show {component_word(c)}", lambda c=c: self.book.select(self.tabs[c]["frame"]))
                   for c, s in self._of_ion().items() if s.materials and c in self.tabs]
        actions += [(f"Show {other}", lambda other=other: (self.ion_var.set(other), self._ion_changed()))
                    for other in others[:2]]
        if self.written:
            actions += [("Open the report", lambda: self._open(".html")), ("Browse the files", self._browse),
                        ("Open the folder", self._open_folder)]
        if getattr(self, "_mp_entries", None):
            actions.append(("Open the Materials Project entries", lambda: open_path(self._mp_entries)))
        ranked = any(s.materials for s in self.selections.values())
        self.summary_label.pack_forget()  # its text is the card's detail
        first = next(iter(self.selections.values()))
        outcome = Outcome(f"Ranking by {first.quantity.name} done — one ranking per mobile ion and component"
                          if ranked else "Nothing to rank",
                          "done" if ranked else NOTHING, self.summary.get(), stats if ranked else [],
                          highlights[:6], actions, self._started if ended else None, step="Ranking")
        self.card.show(outcome, bell=ended)
        # Here, not by the card: a ranking made again by itself rings no bell, and “Progress details” follows it too.
        if self.tracker is not None and self.tracker.ended is not None:
            self.tracker.give_result(outcome)

    def _buttons(self) -> None:
        """The file buttons: on when the ranking of the tab in front was written."""
        mine = self.written_by.get(self._key(self.component), [])
        for button, suffix in ((self.open_report_button, ".html"), (self.open_workbook_button, ".xlsx")):
            button.configure(state="normal" if any(p.suffix == suffix for p in mine) else "disabled")
        # The results folder can be opened and browsed whenever it exists (an earlier ranking's too).

    def _fill_tables(self) -> None:
        for component in self.tabs:
            self._fill_table(component)
        parts = []
        ion = self.ion_var.get()
        for component, selection in self._of_ion().items():
            counts = " · ".join(f"{c.name} {selection.count(c)}" for c in selection.criteria.classes)
            word = f"{ion} {component_word(component)}"
            parts.append(f"{word}: {len(selection.materials)} materials — {counts}" if selection.materials
                         else f"{word}: none")
        others = [f"{other} ({max(len(s.materials) for s in self._of_ion(other).values())})" for other in self.ions
                  if other != ion and any(s.materials for s in self._of_ion(other).values())]
        if others:
            parts.append("also ranked, each apart: " + ", ".join(others) + " materials (the choice above shows them)")
        first = next(iter(self.selections.values()), None)
        if first is None:
            return
        q = first.quantity
        if any(s.materials for s in self.selections.values()):
            text = ("; ".join(parts) + f". From {sum(s.values_used for s in self.selections.values())} of the "
                    f"{first.values_read} values read, {q.symbol} of a material: {first.policy}.")
        elif first.values_read:
            text = f"None of the {first.values_read} values read passes the filters."
        else:
            text = f"No {q.name} to rank in the folders ticked above."
        if self.written:
            text += f"  Written to {_shown(self._out_dir)}: one folder per mobile ion and component, and summary.csv."
        for note in first.notes:
            text += f"  Note: {note}"
        self.summary.set(text)
        self._buttons()

    def _fill_table(self, component: str) -> None:
        tab = self.tabs[component]
        table = tab["table"]
        table.delete(*table.get_children())
        selection = self.selections.get(self._key(component))
        word = component_word(component)
        if selection is None:  # a component another ion has (surface), this one not
            tab["shown"] = []
            tab["caption"].set(f"No {self.ion_var.get()} {word} ranking." if self.ion_var.get() and self.selections else "")
            self.book.tab(tab["frame"], text=f"{word.capitalize()} (0)" if self.selections else word.capitalize())
            return
        accepted = [c for c in selection.criteria.classes if c.accepted]
        for energy_class, colour in zip(accepted, class_colours(len(accepted))):
            table.tag_configure(energy_class.name, foreground=colour)
        table.tag_configure(selection.criteria.rejected.name, foreground=REJECTED)

        shown = list(selection.top[:self._top]) + (list(selection.rejected) if self.rejected_var.get() else [])
        tab["shown"] = shown
        q = selection.quantity
        table.heading("ea", text=f"{q.symbol} ({q.unit})")
        table.heading("range", text=f"range ({q.unit})")
        for index, m in enumerate(shown):
            spread = (f"{q.fmt(m.energy_min_eV)} – {q.fmt(m.energy_max_eV)}"
                      if len(m.values) > 1 else q.fmt(m.energy_min_eV))
            table.insert("", "end", iid=str(index), tags=(m.energy_class.name, *(("stripe",) if index % 2 else ())), values=(
                m.rank, m.material, m.energy_class.name, tally(v.crystal_family or "–" for v in m.values),
                q.fmt(m.energy_eV), spread, len(m.values),
                len(m.papers), rank_interval(m) or "–", m.evidence_tier + (f" ✓{m.verified}" if m.verified else ""),
                origin_summary(m), " | ".join(m.checks) or "ok"))
        self.book.tab(tab["frame"], text=f"{word.capitalize()} ({len(selection.materials)})")
        plain = Filters(component=selection.component, mobile_ion=selection.mobile_ion).describe()
        word = f"{selection.mobile_ion} {word}" if selection.mobile_ion else word
        tab["caption"].set(
            f"The materials ranked by their {word} {q.name} only"
            + (" at room temperature, the highest first" if q.higher_is_better else "")
            + f" — {selection.values_used} values, {selection.papers_used} papers. Double-click a material for its "
              "values." if selection.materials else
            f"No {word} {q.name} in the folders ticked above"
            + ("" if selection.filters.describe() == plain else " with these filters")
            + (". Untick “Strict” to rank the materials with fewer values too." if selection.filters.min_tier else "."))


    def _fill_about(self) -> None:
        selection = self.selection
        if selection is None:
            return
        criteria, q = selection.criteria, selection.quantity
        lines = [f"The rule ({criteria.source}): ranked by {q.name}, "
                 + ("the highest first" if q.higher_is_better else "the lowest first"), ""]
        lines += [f"    {c.name:<12} {c.rule}" for c in criteria.classes]
        if q.higher_is_better:
            lines += ["", f"Temperature: room temperature only ({criteria.room_temperature_text()}), or stated — or, "
                          "with no temperature given, assumed — to be room temperature (marked “room temperature "
                          "assumed”)"]
        margin = f"{criteria.borderline_margin:g} {q.margin_unit}" + ("" if q.margin_unit == "eV" else "s")
        lines += ["", f"{q.symbol} of a material: {selection.policy} — {POLICIES[selection.policy]}",
                  f"Values: {selection.filters.describe()}",
                  f"Checks: within {margin} of a limit is borderline; "
                  f"a confidence under {criteria.low_confidence:g} is low", "", "The data", ""]
        lines += [f"    {report.path:<36} {loader.describe(report)}" for report in selection.databases]
        lines += ["", *selection.notes]
        self.about.configure(state="normal")
        self.about.delete("1.0", "end")
        self.about.insert("1.0", "\n".join(lines))
        self.about.configure(state="disabled")

    # ------------------------------------------------------------------
    # One material, and the files
    # ------------------------------------------------------------------
    def _opened(self, event: "tk.Event") -> None:
        chosen = self.table.focus()
        if chosen:
            self.details(self._shown_materials[int(chosen)])

    def details(self, m: RankedMaterial) -> tk.Toplevel:
        window = tk.Toplevel(self.root)
        q = self.selection.quantity if self.selection else QUANTITIES["activation_energy"]
        window.title(f"{m.material}: {q.text(m.energy_eV)} ({m.energy_class.name})")
        layout.place(window, (820, 560), (520, 320), parent=self.root)
        window.transient(self.root)
        window.bind("<Escape>", lambda event: window.destroy())
        text = tk.Text(window, wrap="word", relief="flat", padx=10, pady=8)
        bar = ttk.Scrollbar(window, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        text.tag_configure("head", font=("TkDefaultFont", 11, "bold"))
        text.tag_configure("dim", foreground="#8c8c8c")
        votes = ", ".join(f"{name} {count}" for name, count in m.votes)
        text.insert("end", f"#{m.rank}  {m.material} — {m.energy_class.name}\n", "head")
        text.insert("end", f"{q.symbol} {q.text(m.energy_eV)} ({self.selection.policy if self.selection else ''}) · "
                           f"its values: {votes} · checks: {' | '.join(m.checks) or 'ok'}\n")
        if len(m.values) == 1:
            text.insert("end", f"Rank {m.rank}: it rests on one value, so how sure this rank is cannot be said · evidence "
                               f"{m.evidence_tier} · {m.verified} of 1 value checked by hand\n", "dim")
        elif m.rank_high:
            text.insert("end", f"Rank {m.rank}, 95 % interval {rank_interval(m)} · in the top 10 in "
                               f"{round(100 * m.p_top)} % of the resamplings · evidence {m.evidence_tier} · "
                               f"{m.verified} of {len(m.values)} values checked by hand\n", "dim")
        text.insert("end", "Crystal family: " + tally(v.crystal_family or NOT_CLASSIFIED for v in m.values)
                    + " · chemical family: " + tally(v.chemical_family or NOT_CLASSIFIED for v in m.values) + "\n", "dim")
        text.insert("end", "\n")
        for v in m.values:
            text.insert("end", f"{q.text(v.energy_eV)} — {v.reported_as}\n", "head")
            text.insert("end", f"{v.data_origin} · {v.transport_component} · {v.attribution} · {v.temperature}"
                               + (" (assumed)" if v.temperature_assumed else "") + f" · confidence {v.confidence:g}\n",
                        "dim")
            text.insert("end", f"{v.paper_title or v.paper_id} ({v.year}) {v.doi} — page {v.page}, {v.extracted_from}, "
                               f"from {v.database}\n", "dim")
            if v.physics:
                text.insert("end", f"Physics: {v.physics}\n", "muted")
            if v.verification or v.arrhenius_text:
                text.insert("end", " · ".join(filter(None, (f"checked by hand: {v.verification}" if v.verification else "",
                                                           f"Arrhenius: {v.arrhenius_text}" if v.arrhenius_text else "")))
                            + "\n", "dim")
            if v.sentence:
                text.insert("end", f"“{v.sentence}”\n")
            text.insert("end", "\n")
        text.configure(state="disabled")
        text.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        from mme.extraction.gui.design import website_line
        website_line(window)
        return window

    def _statistics(self):
        """The charts of the ranking in the results folder (📊 Statistics…)."""
        from .stats import ranking_charts
        folder = Path(self.out_var.get()).expanduser()
        return "ranking", lambda: ranking_charts(folder)

    def _open(self, suffix: str) -> None:
        """A file of the ranking of the tab in front (else of the first component that has one)."""
        mine = self.written_by.get(self._key(self.component), []) + self.written
        path = next((p for p in mine if p.suffix == suffix), None)
        if path is not None and path.exists():
            open_path(path)
        else:
            messagebox.showinfo(NAME, "That file was not written: rank with “write the files” ticked.", parent=self.root)

    def _outputs_deleted(self, deleted: bool) -> None:
        if deleted:
            self.written = [p for p in self.written if p.exists()]
            self.written_by = {c: [p for p in paths if p.exists()] for c, paths in self.written_by.items()}
            self._buttons()
            self.summary.set("The ranking files were deleted. Press Rank to write them again.")
            self.activity.say("The ranking files were deleted", "Rank writes them again")

    def _browse(self) -> None:
        """The files of the ranking, table by table."""
        from mme.extraction.gui.browser import ResultsBrowser, part_tables
        title, _, tables = part_tables("rank")
        folder = getattr(self, "_out_dir", DEFAULT_RESULTS)
        tables = [(label, folder / path.relative_to(part_tables("rank")[1])) for label, path in tables]
        ResultsBrowser(self.root, title, folder, tables)

    def _open_folder(self) -> None:
        if self.written:
            open_path(getattr(self, "_out_dir", self.written[0].parent))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=f"{command_name('mme-rank', 'mme.ranking')} gui", description="The window of the selection.")
    parser.add_argument("--source", "-s", nargs="+", action="extend", metavar="DIR",
                        help="Results folder(s) to offer, the most trusted first (default: "
                             + ", ".join(loader.KNOWN_DATABASES) + ")")
    parser.add_argument("--rank-by", choices=tuple(RANK_BY),
                        help="What the window ranks by first: activation-energy or ionic-conductivity (default: as it "
                             "was left in the window the last time; activation-energy the first time)")
    parser.add_argument("--out", "-o", metavar="DIR",
                        help="Folder to write the ranking into (default: SelectingTopMaterial/results, or "
                             "results_ionic_conductivity for a ranking by conductivity)")
    parser.add_argument("--criteria", metavar="FILE", help="Criteria file to use instead of the one shipped")
    parser.add_argument("--all-values", action="store_true", help="Open with “Strict” unticked: every value in range ranked")
    args = parser.parse_args(argv)
    enter_project_home("rank")  # after the options are read: --help makes no folder
    root = tk.Tk()
    from mme.extraction.crashlog import watch
    watch(root)  # a window's own errors: written to a crash file, and said
    from mme.extraction.gui.layout import complete
    with complete(root):
        App(root, sources=[source_folder(name) for name in args.source] if args.source else None,
            out_dir=Path(args.out).expanduser() if args.out else None, criteria_path=args.criteria,
            quantity=RANK_BY[args.rank_by] if args.rank_by else None, strict=False if args.all_values else None)
    from mme.extraction.crashlog import run
    run(root)  # the loop, then the window closed cleanly
    return 0
