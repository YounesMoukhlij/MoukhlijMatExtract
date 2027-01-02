# mme/extraction/gui/verify.py
"""The Verify tab: a person checks the extracted values — activation energies, conductivities, diffusion coefficients —
one by one, against the page of the PDF they were read from.

    ┌ values to check ───────────────────┐ ┌ the value ────────────────────────────────┐
    │ ! Li3PS4      0.05 eV  page 4  …   │ │ Li3PS4 — 0.05 eV, page 4 of "…"            │
    │   Li6PS5Cl    0.22 eV  page 3  …   │ │ Arrhenius: inconsistent, the paper gives …  │
    │ ✓ LLZO        0.30 eV  page 6  …   │ │ [✓ Correct] [✗ Wrong] [✎ Correct it…] [↺]  │
    └────────────────────────────────────┘ │ ┌ the page, the sentence marked ─────────┐ │
                                           │ └───────────────────────────────────────┘ │

Which values: every one, the clean set (the paper's own, measured, unflagged, …), or the materials with both a clean
activation energy and a clean conductivity in one paper, or those far from what the other papers report for the same
material (mme.extraction.compare; "Compare papers…" shows them side by side), or those behind the best-ranked materials
(mme.ranking.candidates), in the order of the ranking; of every crystal family or of one (3 · Classification).
Turned on ("AI opinion…"), an AI model of this computer says of each value whether it agrees (mme.extraction.opinion):
an opinion beside the value, never a check.
Among every value, the most worth checking come first: those the Arrhenius cross-check disputes, those the extraction
flagged (needs_check), then the best ones — those that would lead a ranking. The two other sets go paper by paper.
Keys: c correct, w wrong, e correct it, u undo, arrows to move. The checks are kept in
~/MoukhlijMatExtract/Verification/ (mme.extraction.verification); the ranking and the ML datasets read those of the
activation energies: a value marked wrong takes no part, a corrected one takes part as corrected."""

from __future__ import annotations

import base64
import re
import threading
import time
import tkinter as tk
import webbrowser
from collections import Counter
from pathlib import Path
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Callable, Dict, Optional, Sequence
from urllib.parse import quote

from .. import database, digitize, opinion, physics, runcontrol
from ..arrhenius import INCONSISTENT, NOT_CHECKABLE, cross_check
from ..compare import Comparison, Place
from ..conditions import condition, shown
from ..verification import (CORRECT, CORRECTED, ELECTRONIC, ENERGY, IONIC, PROPERTIES, WRONG, Property, Verifications,
                            is_clean, pair, pairs, row_id)
from . import busy, layout, theme
from .remember import Remembered
from .widgets import Table, WrapLabel, open_path

if TYPE_CHECKING:
    from mme.ranking.candidates import Candidates

EVERY, CLEAN, PAIRS = "every value", "the clean set", "Ea and σ of one material"
FAR = "far from other papers"
TOP = "behind the top candidates"
AI_DISAGREES = "the AI disagrees"
EVERY_RANKING = "every ion and component"
EVERY_FAMILY = "every family"
SHOW = ("To check", "Not checked", "Checked", "Marked wrong", "All")
_COLUMNS = (("mark", "", 26), ("material", "material", 170), ("value", "value", 74), ("temperature", "temperature", 126), ("kind", "kind", 100),
            ("component", "component", 92), ("origin", "origin", 92), ("attribution", "result of", 76),
            ("page", "page", 44), ("check", "checked", 80), ("ai", "AI", 74), ("arrhenius", "Arrhenius", 96), ("title", "article", 240),
            ("rank", "rank", 44))  # shown first, for the top candidates only
_MARK = {CORRECT: "✓", CORRECTED: "✎", WRONG: "✗"}
_WRONG, _CHECKED, _DISPUTED, _FAR = "#b3261e", "#1a7f37", "#d97706", "#a05bd6"  # the colours of the list's rows
_LEGEND_FROM = 300  # the tab's height (px) from which the legend of the colours is shown
KINDS = ("", "arrhenius", "migration_barrier", "bvse", "local_hop", "vtf", "unspecified")
COMPONENTS = ("", "bulk", "grain_boundary", "total", "surface")
ORIGINS = ("", "experimental", "simulation")
ATTRIBUTIONS = ("", "this work", "cited")
IONS = ("", "Li+", "Na+", "K+", "Ag+", "Mg2+", "Ca2+", "Zn2+", "Al3+", "H+", "O2-", "F-")
_NUMBER = re.compile(r"[\d.,]*\d(?:\s*[×x·∙*]\s*10\s*[−–-]?\s*\d+)?")  # as printed: "5.12 × 10−3", "0.31"


def _number(text: str) -> float:
    try:
        return float(text)
    except (TypeError, ValueError):
        return float("inf")


class VerifyView(ttk.Frame):
    """The tab. `output_dir()` gives the database folder; `pdf_folders()` the folders its PDFs are in."""

    def __init__(self, parent: tk.Misc, output_dir: Callable[[], str], pdf_folders: Callable[[], Sequence[str]],
                 verifications: Optional[Path] = None, window: str = "verify"):
        """`window`: the name its choices are kept under, from one time to the next (remember.py)."""
        super().__init__(parent, padding=(0, 6, 0, 0))
        self.remember = Remembered(window)
        self._output_dir, self._pdf_folders, self._home = output_dir, pdf_folders, verifications
        self.prop: Property = ENERGY
        self.rows: Dict[str, Dict[str, str]] = {}
        self._scope: list = []             # the values of the set, the family and the words chosen
        self._alike: Counter = Counter()   # paper, page, sentence and number → how many values
        self._pairs: set = set()
        self._followed = 0
        self.store: Optional[Verifications] = None
        self.checks = {}
        self.physics: Dict[str, physics.Verdict] = {}  # what the rest of its paper says of a value (physics.py)
        self._page_image = None
        self._reading: object = None  # the reading under way: an older one, ended, is not shown
        self._loaded = threading.Event()
        self.comparison: Optional[Comparison] = None  # each value among the other papers' values
        self.candidates: Optional["Candidates"] = None  # the ranking, once the top candidates are asked for
        self._behind: dict = {}     # the values behind the materials chosen → (their ranking, their material)
        self._ranking: object = None  # the ranking under way: an older one, ended, is not shown
        self._ranked_with = ""      # the checks it was made with
        self._ranking_problem = ""
        self._comparer = None  # the comparison window, when it is open
        self._digitizer = None  # the plot digitizer, when it is open
        self.ai = opinion.Settings.load(self._home)  # the AI second opinion: off unless turned on
        self.opinions: Optional[opinion.Opinions] = None
        self._asking: Optional[_Asking] = None  # the values being asked about
        self._ai_window = None
        colours = theme.palette(self)

        # Every choice on one line: a second one took its height from the list in the smallest window. In a narrow one
        # the boxes give way, and nothing is pushed out.
        which = ttk.Frame(self)
        which.pack(fill="x", pady=(0, 4))
        self.property_var = tk.StringVar(value=ENERGY.label)
        self.show_var = tk.StringVar(value=SHOW[0])
        self.set_var, self.family_var = tk.StringVar(value=EVERY), tk.StringVar(value=EVERY_FAMILY)
        self.boxes: Dict[str, ttk.Combobox] = {}
        for column, (name, label, var, values, width, action) in enumerate((
                ("property", "Check", self.property_var, [p.label for p in PROPERTIES], 19, self.show),
                ("set", "Values", self.set_var, (EVERY, TOP, FAR, CLEAN, PAIRS), 20, self.fill),
                ("family", "Family", self.family_var, (EVERY_FAMILY,), 12, self.fill),
                ("show", "Show", self.show_var, SHOW, 11, self.fill))):
            ttk.Label(which, text=label).grid(row=0, column=2 * column, padx=(0 if column == 0 else 8, 4))
            box = self.boxes[name] = ttk.Combobox(which, values=values, textvariable=var, state="readonly", width=width)
            box.grid(row=0, column=2 * column + 1, sticky="ew")
            which.columnconfigure(2 * column + 1, weight=width, minsize=70)
            box.bind("<<ComboboxSelected>>", lambda event, a=action: a())
            among = {"property": [p.label for p in PROPERTIES], "show": SHOW,
                     "set": (EVERY, TOP, FAR, CLEAN, PAIRS, AI_DISAGREES)}.get(name)  # the families are those of the data
            self.remember.follow(name, var, among=among, box=box)

        ttk.Label(which, text="Find").grid(row=0, column=8, padx=(8, 4))
        self.search_var = tk.StringVar()
        search = ttk.Entry(which, textvariable=self.search_var, width=8)
        search.grid(row=0, column=9, sticky="ew")
        which.columnconfigure(9, weight=12, minsize=60)
        self.refresh = ttk.Button(which, text="Refresh", command=self.show)
        self.refresh.grid(row=0, column=10, padx=(8, 0))
        self.search = search
        search.bind("<KeyRelease>", lambda event: self.fill())
        self.progress = tk.StringVar(value="")
        # On its own line, across the tab: beside the filters it wrapped into a column that pushed the list out.
        self._progress_line = ttk.Frame(self)
        self._progress_line.pack(fill="x", pady=(0, 2))
        self.ai_button = ttk.Button(self._progress_line, text="AI opinion…", command=self.ai_settings)
        self.ai_button.pack(side="right")
        # Of the paper selected, or of any other: the window lists the plots of the papers that have no value yet. Up
        # here, under a name that says what it is: below the details, as "Digitize a plot…", nobody found it.
        self.digitize_button = ttk.Button(self._progress_line, text="Arrhenius plot…", command=self.digitize)
        self.digitize_button.pack(side="right", padx=(0, 6))
        WrapLabel(self._progress_line, textvariable=self.progress, foreground=colours["muted"]).pack(
            side="left", fill="x", expand=True)
        # Which ranking, and how many of its materials: only for the top candidates (_top_line).
        self.top_line = ttk.Frame(self)
        self.ranking_var, self.first_var = tk.StringVar(), tk.StringVar(value="20")
        ttk.Label(self.top_line, text="Ranking").pack(side="left", padx=(0, 4))
        self.ranking_box = ttk.Combobox(self.top_line, textvariable=self.ranking_var, state="readonly", width=30)
        self.ranking_box.pack(side="left")
        ttk.Label(self.top_line, text="First").pack(side="left", padx=(8, 4))
        first = ttk.Combobox(self.top_line, textvariable=self.first_var, values=("10", "20", "50", "100"),
                             state="readonly", width=4)
        first.pack(side="left")
        ttk.Label(self.top_line, text="materials").pack(side="left", padx=(4, 0))
        for box in (self.ranking_box, first):
            box.bind("<<ComboboxSelected>>", lambda event: self.fill())
        self.remember.follow("ranking", self.ranking_var, box=self.ranking_box)
        self.remember.follow("first", self.first_var, among=("10", "20", "50", "100"), box=first)
        self.rank_button = ttk.Button(self.top_line, text="Rank again", command=self.rank_again)
        self.rank_button.pack(side="left", padx=(8, 0))
        # The AI second opinion: only when it is turned on (_ai_line).
        self.ai_line = ttk.Frame(self)
        self.ask_button = ttk.Button(self.ai_line, text="Ask the AI", command=self.ask_ai)
        self.ask_button.pack(side="left", padx=(0, 8))
        self.ai_said = tk.StringVar()
        WrapLabel(self.ai_line, textvariable=self.ai_said, foreground=colours["muted"]).pack(side="left", fill="x", expand=True)
        self.bind("<Destroy>", lambda event: self.stop_asking() if event.widget is self else None, add="+")
        # What the colours of the list say: one line across the tab, not lines under the list (which needs the room).
        legend = self._legend_line = ttk.Frame(self)
        legend.pack(fill="x", pady=(0, 4))
        self._legend(legend, colours["ink"], "■ not checked yet")
        self.legend_disputed = self._legend(legend, _DISPUTED, self._disputed_text(ENERGY))
        self._legend(legend, _FAR, "■ far from other papers")
        self._legend(legend, _CHECKED, "■ correct")
        self._legend(legend, _WRONG, "■ wrong")
        self._legend(legend, colours["muted"], "! flagged by the extraction")

        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True)

        def room(event) -> None:  # a tab too short: the list keeps the room, the legend goes (and comes back)
            if event.widget is not self:
                return
            if event.height < _LEGEND_FROM and legend.winfo_manager():
                legend.pack_forget()
            elif event.height >= _LEGEND_FROM and not legend.winfo_manager():
                legend.pack(fill="x", pady=(0, 4), before=panes)
        self.bind("<Configure>", room, add="+")

        def share(event) -> None:  # the list asks for all its columns: the page and the buttons get their part
            if event.width > 1:
                panes.sashpos(0, int(event.width * 0.42))
                panes.unbind("<Configure>")
        panes.bind("<Configure>", share)
        left = ttk.Frame(panes)
        panes.add(left, weight=3)
        self.table = Table(left, _COLUMNS, stretch="title", height=14)
        self.table.pack(fill="both", expand=True)
        self.table.tag("wrong", foreground=_WRONG)
        self.table.tag("checked", foreground=_CHECKED)
        self.table.tag("disputed", foreground=_DISPUTED)
        self.table.tag("far", foreground=_FAR)
        self.table.tree.bind("<<TreeviewSelect>>", lambda event: self._selected())
        for key, action in (("c", lambda: self.mark(CORRECT)), ("w", lambda: self.mark(WRONG)),
                            ("e", self.correct_it), ("u", self.undo)):
            self.table.tree.bind(f"<KeyPress-{key}>", lambda event, a=action: a())

        right = ttk.Frame(panes, padding=(10, 0, 0, 0))
        panes.add(right, weight=4)
        # The details above, the buttons and the page below, with a line to drag between them; the buttons head the
        # lower part, so they stay in view wherever the line is.
        stack = ttk.PanedWindow(right, orient="vertical")
        stack.pack(fill="both", expand=True)
        about = ttk.Frame(stack)
        stack.add(about, weight=1)
        lower = ttk.Frame(stack)
        stack.add(lower, weight=3)
        lower.columnconfigure(0, weight=1)
        lower.rowconfigure(2, weight=1)
        self.details = tk.Text(about, height=12, wrap="word", relief="flat", padx=8, pady=6, state="disabled",
                               font=("TkDefaultFont", 11))
        scroll = ttk.Scrollbar(about, orient="vertical", command=self.details.yview)
        self.details.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.details.tag_configure("head", font=("TkDefaultFont", 13, "bold"), foreground=colours["accent"])
        self.details.tag_configure("muted", foreground=colours["muted"])
        self.details.tag_configure("warn", foreground="#d97706")
        self.details.tag_configure("far", foreground=_FAR)
        self.details.tag_configure("number", background="#fff2a8", foreground="#1f2328")
        self.details.pack(side="left", fill="both", expand=True)
        buttons = ttk.Frame(lower)
        buttons.grid(row=0, column=0, sticky="ew", pady=(6, 6))
        # The verdicts on one line, undoing and the PDF on the next: every button stays in view in a narrow pane.
        self.buttons = [ttk.Button(buttons, text="✓ Correct (c)", command=lambda: self.mark(CORRECT)),
                        ttk.Button(buttons, text="✗ Wrong (w)", command=lambda: self.mark(WRONG)),
                        ttk.Button(buttons, text="✎ Correct it… (e)", command=self.correct_it)]
        for index, button in enumerate(self.buttons):
            button.pack(side="left", padx=(0 if index == 0 else 4, 0))
        more = ttk.Frame(lower)
        more.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.buttons += [ttk.Button(more, text="↺ Undo (u)", command=self.undo),
                         ttk.Button(more, text="Open the PDF", command=self.open_pdf)]
        self.buttons[-2].pack(side="left")
        self.buttons[-1].pack(side="left", padx=(4, 0))
        self.compare_button = ttk.Button(more, text="Compare papers…", command=self.compare)
        self.compare_button.pack(side="left", padx=(4, 0))
        ttk.Label(more, text="↑ ↓ to move", foreground=colours["muted"]).pack(side="left", padx=(10, 0))
        for line in (buttons, more):
            layout.wraps(line)
        page = ttk.Frame(lower)
        page.grid(row=2, column=0, sticky="nsew")
        dragged = {"by_hand": False}

        def place_line(event=None) -> None:
            """The details as tall as they ask, but the buttons always whole with some of the page under them; once
            the line is dragged, it stays where it was put."""
            height = stack.winfo_height()
            if dragged["by_hand"] or height <= 1:
                return
            # the buttons, always whole: their two rows, the rows' padding (6 + 6, then 6) and the divider's thickness
            rows = buttons.winfo_reqheight() + more.winfo_reqheight() + 18 + 10
            page_room = 80 if height - rows - 60 >= 80 else 0  # some of the page under them, when there is room
            wanted = max(min(40, height - rows), min(about.winfo_reqheight(), height - rows - page_room), 0)
            if abs(stack.sashpos(0) - wanted) > 1:
                stack.sashpos(0, wanted)
        stack.bind("<Configure>", place_line, add="+")
        stack.bind("<ButtonRelease-1>", lambda event: dragged.update(by_hand=True), add="+")
        self.canvas = tk.Canvas(page, highlightthickness=0, background="#e8e8e8")
        down = ttk.Scrollbar(page, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=down.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        down.pack(side="right", fill="y")
        self._buttons(False)

    @staticmethod
    def _legend(parent: ttk.Frame, colour: str, text: str) -> ttk.Label:
        label = ttk.Label(parent, text=text, foreground=colour)
        label.pack(side="left", padx=(0, 12))
        return label

    @staticmethod
    def _disputed_text(prop: Property) -> str:
        """Only the activation energies have the Arrhenius check: for the other properties, nothing is orange."""
        return "■ disputed by the Arrhenius check" if prop is ENERGY else ""

    # ------------------------------------------------------------------
    def folder(self) -> Path:
        return Path(self._output_dir() or ".")

    def show(self) -> None:
        """Reads the database and its checks again, for the property chosen: on a thread of its own, so the window
        answers while a large database is read; the list follows once it is read. Asked again meanwhile, the
        newer reading is the one shown."""
        folder = self.folder()
        prop = next(p for p in PROPERTIES if p.label == self.property_var.get())
        token = self._reading = object()
        self._loaded.clear()
        self.candidates, self._ranking, self._behind = None, None, {}  # ranked again, once read, when it is asked for
        self._buttons(False)  # no verdict on a value of the list that is being replaced
        self.refresh.configure(state="disabled")
        self.progress.set(f"Reading the {prop.label.lower()} of {folder} …")
        read: list = []

        def run() -> None:
            try:
                read.append(self._read(folder, prop))
            except Exception as error:  # pylint: disable=broad-except  # said in the tab, not lost on a thread
                read.append(error)

        def when_read() -> None:
            if token is not self._reading:
                return
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            if not read:
                self.after(50, when_read)
                return
            self.refresh.configure(state="normal")
            if isinstance(read[0], Exception):
                self.progress.set(f"The values could not be read: {read[0]}")
            else:
                self._apply(prop, read[0])
            self._loaded.set()

        thread = threading.Thread(target=run, name="verify-reader", daemon=True)
        thread.start()
        busy.during(self, thread.is_alive, f"Reading the {prop.label.lower()}")
        self.after(50, when_read)

    def wait_loaded(self, timeout: float = 30.0) -> bool:
        """Turns the window's loop until the values are read and shown (for the tests)."""
        end = time.monotonic() + timeout
        while not self._loaded.is_set() and time.monotonic() < end:
            self.update()
            time.sleep(0.01)
        return self._loaded.is_set()

    def _read(self, folder: Path, prop: Property) -> dict:
        """Everything the list needs, read from the files: no window is touched here (another thread)."""
        tables = {p: database.table(str(folder), p.table).fillna("").astype(str).to_dict("records")
                  for p in {prop, ENERGY, IONIC}}
        if prop is ENERGY:
            tables[ENERGY] += digitize.values(folder, self._home)  # read by hand from the plots
        paired = pairs(tables[ENERGY], tables[IONIC]) if prop in (ENERGY, IONIC) else set()
        family_of = self._families(folder)
        papers = database.table(str(folder), "papers")
        about = {}
        if "paper_id" in papers:
            for paper in papers.fillna("").to_dict("records"):
                about[str(paper.get("paper_id", ""))] = paper
        del papers
        rows = {}
        for row in tables[prop]:
            paper = about.get(row.get("paper_id", ""), {})
            row["title"] = str(paper.get("title", "") or row.get("title", ""))
            row["doi"] = str(paper.get("doi", ""))
            row["filename"] = str(paper.get("filename", "") or row.get("paper_id", ""))
            row["family"] = family_of(row)
            rows[row_id(row, prop)] = row
        store = Verifications.of(folder, self._home, prop)
        followed = store.follow(rows.values())
        return {"rows": rows, "pairs": paired, "store": store, "followed": followed,
                "comparison": Comparison(rows, store.get, prop), "opinions": opinion.Opinions.of(folder, self._home, prop),
                "checks": cross_check(folder) if prop is ENERGY else {}, "physics": physics.verdicts(folder, prop)}

    def _apply(self, prop: Property, read: dict) -> None:
        """The values read, into the list and its boxes (the main thread)."""
        self.prop, self.rows, self._pairs = prop, read["rows"], read["pairs"]
        self.store, self._followed, self.checks = read["store"], read["followed"], read["checks"]
        self.physics = read["physics"]
        self.comparison, self.opinions = read["comparison"], read["opinions"]
        if self._asking is not None and self._asking.opinions.path == self.opinions.path:
            self.opinions = self._asking.opinions  # still being answered: the same ones
        self.ai = opinion.Settings.load(self._home)
        self._sets()
        if prop is not ENERGY and self.set_var.get() == TOP:  # the ranking reads the checks of activation energies only
            self.set_var.set(EVERY)
        if prop not in (ENERGY, IONIC) and self.set_var.get() == PAIRS:
            self.set_var.set(CLEAN)
        self._alike = Counter(self._place(row) for row in self.rows.values())
        families = Counter(row["family"] for row in self.rows.values() if row["family"])
        self.boxes["family"].configure(values=(EVERY_FAMILY, *(name for name, _ in families.most_common())))
        if self.family_var.get() not in families:
            self.family_var.set(EVERY_FAMILY)
        self.table.tree.heading("value", text=f"{prop.short} ({prop.unit})")
        self.legend_disputed.configure(text=self._disputed_text(prop))
        self.fill()
        self._tell_comparer()

    def _sets(self) -> None:
        """The sets of values of this property to choose from."""
        sets = (EVERY, TOP, FAR, CLEAN, PAIRS) if self.prop is ENERGY else (EVERY, FAR, CLEAN, PAIRS) if self.prop is IONIC \
            else (EVERY, FAR, CLEAN)
        self.boxes["set"].configure(values=(*sets, AI_DISAGREES) if self.ai.enabled else sets)
        if not self.ai.enabled and self.set_var.get() == AI_DISAGREES:
            self.set_var.set(EVERY)

    def _families(self, folder: Path) -> Callable[[Dict[str, str]], str]:
        """The crystal family of a value's material: the classification's, else the one the extraction knows."""
        try:
            from mme.classification.link import Link
            link = Link(Path(self._home) / "Classification" if self._home is not None else None)
        except ImportError:
            link = None
        name = folder.resolve().name

        def family(row: Dict[str, str]) -> str:
            classes = link.of(name, row.get("paper_id", ""), row.get("material_id", "")) if link is not None else None
            known = classes.crystal_structure if classes is not None else row.get("structure", "")
            return "" if known.strip().upper() == "NONE" else known.strip()
        return family

    def _place(self, row: Dict[str, str]) -> tuple:
        return (row.get("paper_id", ""), row.get("page", ""), " ".join(row.get("sentence", "").split()),
                row.get(self.prop.column, ""))

    def _state(self, key: str) -> str:
        verdict = self.store.get(key) if self.store is not None else None
        return verdict.verdict if verdict else ""

    def verdict_of(self, key: str) -> str:
        """What a person said of a value ("" when nothing)."""
        return self._state(key)

    def _in_scope(self, row: Dict[str, str]) -> bool:
        """Of the set, the family and the words chosen, checked or not."""
        which, family, text = self.set_var.get(), self.family_var.get(), self.search_var.get().strip().lower()
        if which == TOP:
            if row_id(row, self.prop) not in self._behind:
                return False
        elif which == FAR:
            if self.comparison is None or not self.comparison.far(row_id(row, self.prop)):
                return False
        elif which == AI_DISAGREES:
            if self.opinions is None or self.opinions.get(row_id(row, self.prop)) != opinion.DISAGREES:
                return False
        elif which != EVERY and not is_clean(row, self.prop) or which == PAIRS and pair(row) not in self._pairs:
            return False
        if family != EVERY_FAMILY and row.get("family") != family:
            return False
        return not text or text in f"{row.get('material_formula')} {row.get('title')} {row.get('sentence')}".lower()

    def _shown(self, key: str) -> bool:
        wanted, state = self.show_var.get(), self._state(key)
        return {SHOW[0]: not state, SHOW[1]: not state, SHOW[2]: bool(state), SHOW[3]: state == WRONG}.get(wanted, True)

    def _top_line(self) -> None:
        """The line and the column of the top candidates, there only while they are chosen; ranks the first time."""
        top = self.set_var.get() == TOP
        if top and not self.top_line.winfo_manager():
            self.top_line.pack(fill="x", pady=(0, 4), after=self._progress_line)
        elif not top and self.top_line.winfo_manager():
            self.top_line.pack_forget()
        shown = [c for c in self.table.columns if c != "rank" and (self.prop is ENERGY or c not in ("kind", "arrhenius"))
                 and c != "ai"]
        if self.ai.enabled:
            shown.insert(shown.index("value") + 1, "ai")  # beside the value, in sight in a narrow window
        if top:
            shown.insert(1, "rank")
        if tuple(self.table.tree.cget("displaycolumns")) != tuple(shown):
            self.table.tree.configure(displaycolumns=shown)
        if top and self.candidates is None and self._ranking is None and self.rows:
            self.rank_again()
        self._behind = self.candidates.behind(self.ranking_var.get(), int(self.first_var.get())) \
            if top and self.candidates is not None else {}

    def rank_again(self) -> None:
        """Ranks the materials with the checks made so far, on a thread of its own; the list follows."""
        if self.store is None or not self.rows:
            return
        from mme.ranking import candidates  # the ranking stands above the extraction: only this window reaches up to it
        folder, token, checks = self.folder(), object(), self.store.digest()
        self._ranking, self._ranking_problem = token, ""
        self.rank_button.configure(state="disabled")
        ranked: list = []

        def run() -> None:
            try:
                ranked.append(candidates.rank(folder, self._home))
            except Exception as error:  # pylint: disable=broad-except  # said in the tab, not lost on a thread
                ranked.append(error)

        def when_ranked() -> None:
            if token is not self._ranking:
                return
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            if not ranked:
                self.after(50, when_ranked)
                return
            self.rank_button.configure(state="normal")
            self._ranked_with = checks
            if isinstance(ranked[0], Exception):
                self._ranking_problem, self.candidates = str(ranked[0]), candidates.Candidates()
            else:
                self.candidates = ranked[0]
            self._ranking = None
            names = tuple(self.candidates.rankings)
            self.ranking_box.configure(values=(*names, EVERY_RANKING))
            if self.ranking_var.get() not in (*names, EVERY_RANKING):
                self.ranking_var.set(self.candidates.main())
            self.fill()
        thread = threading.Thread(target=run, name="verify-ranking", daemon=True)
        thread.start()
        busy.during(self, thread.is_alive, "Ranking the materials")
        self._tell()
        self.after(50, when_ranked)

    def wait_ranked(self, timeout: float = 30.0) -> bool:
        """Turns the window's loop until the ranking is made and shown (for the tests)."""
        end = time.monotonic() + timeout
        while self._ranking is not None and time.monotonic() < end:
            self.update()
            time.sleep(0.01)
        return self._ranking is None

    # ------------------------------------------------------------------ the AI second opinion
    def ai_settings(self) -> None:
        """The window of the option: the models this computer can run, and on or off."""
        from .opinion import OpinionWindow
        if self._ai_window is None or not self._ai_window.winfo_exists():
            self._ai_window = OpinionWindow(self, self._ai_changed, self._ai_scored, self._home)
        self._ai_window.lift()

    def _ai_scored(self, tag: str) -> str:
        if self.store is None or self.opinions is None:
            return ""
        return opinion.score(self.store, self.opinions, list(self.rows), tag).said()

    def _ai_changed(self) -> None:
        self.ai = opinion.Settings.load(self._home)
        if not self.ai.enabled:
            self.stop_asking()
        self._sets()
        self.fill()

    def _ai_line(self) -> None:
        """The line of the AI, there only while the option is on."""
        if self.ai.enabled and not self.ai_line.winfo_manager():
            self.ai_line.pack(fill="x", pady=(0, 4), after=self._progress_line)
        elif not self.ai.enabled and self.ai_line.winfo_manager():
            self.ai_line.pack_forget()
        if self.ai.enabled and self._asking is None:
            self._ai_tell()

    def _to_ask(self) -> list:
        """The values of the list the model has no opinion on yet, in the order of the list."""
        if self.opinions is None:
            return []
        return [key for key in self.table.tree.get_children()
                if key in self.rows and self.rows[key].get("extracted_from") != digitize.SOURCE
                and not self.opinions.by(key, self.ai.model)]

    def _ai_tell(self, why: str = "") -> None:
        left = len(self._to_ask())
        self.ask_button.configure(text="Ask the AI", state="normal" if left else "disabled")
        counts = Counter(filter(None, (self.opinions.get(key) for key in self._scope))) if self.opinions is not None else {}
        said = ["Stopped" if why == "stopped" else f"Stopped: {why}"] if why else []
        said.append(f"{self.ai.name}: {left:,} of the values listed to ask about" if left
                    else f"{self.ai.name}: nothing left to ask about in this list")
        if counts:
            said.append(f"{counts[opinion.AGREES]:,} agree, {counts[opinion.DISAGREES]:,} disagree, "
                        f"{counts[opinion.UNSURE]:,} can't tell")
        self.ai_said.set(" · ".join(said) + " · an opinion, not a check")

    def ask_ai(self) -> None:
        """Asks the model about the values listed, one by one, on a thread of its own; pressed again, it stops."""
        if self._asking is not None:
            self.stop_asking()
            return
        keys = self._to_ask()
        if not keys or not self._loaded.is_set():
            return
        asking = self._asking = _Asking(self.opinions, len(keys))
        rows, folder, home = [dict(self.rows[key]) for key in keys], self.folder(), self._home

        def run() -> None:
            try:
                asking.ended = opinion.ask_all(rows, asking.opinions, folder, asking.stop, asking.answered.append, home)
            except Exception as error:  # pylint: disable=broad-except  # said in the tab, not lost on a thread
                asking.ended = str(error) or type(error).__name__
        threading.Thread(target=run, name="ai-opinions", daemon=True).start()
        self.ask_button.configure(text="Stop")
        self.ai_said.set(f"{self.ai.name}: starting, 0 of {asking.total:,} …")
        self.after(200, lambda: self._ai_follow(asking))

    def _ai_follow(self, asking: "_Asking") -> None:
        """The answers as they come, into the list."""
        try:
            if asking is not self._asking or not self.winfo_exists():
                return
        except tk.TclError:
            return
        ended = asking.ended  # read first: the answers given before it are all shown
        here = self.opinions is asking.opinions
        while asking.shown < len(asking.answered):
            key = asking.answered[asking.shown]
            asking.shown += 1
            if here and key in self.rows and self.table.tree.exists(key):
                self.table.update_row(self._row(key))
                if key == self.current():
                    self._selected(page=False)
        if ended is None:
            self.ai_said.set(asking.said(opinion.Settings.load(self._home).name))
            self.after(300, lambda: self._ai_follow(asking))
            return
        self._asking = None
        if here and self.set_var.get() == AI_DISAGREES:
            self.fill()
        self._ai_tell(ended)
        self._ai_result(asking, ended)

    def _ai_result(self, asking: "_Asking", ended: str) -> None:
        """The window of the result: how many of the values asked about the model agrees with."""
        from .result_card import BAD, DONE, GOOD, GREY, WARNING, Outcome, Stat, number
        from .result_window import show_result
        said = Counter(filter(None, (asking.opinions.get(key) for key in asking.answered)))
        done = len(asking.answered)
        show_result(self, Outcome(
            "AI opinion finished" if not ended else "AI opinion stopped", WARNING if ended else DONE,
            (f"{ended[0].upper()}{ended[1:]}. " if ended and ended != "stopped" else "")
            + f"{number(done)} of {number(asking.total)} values answered. An opinion, not a check: look at the values it "
              "disagrees with.",
            [Stat(number(said[opinion.AGREES]), "agree", GOOD), Stat(number(said[opinion.DISAGREES]), "disagree", BAD),
             Stat(number(said[opinion.UNSURE]), "can't tell", GREY)],
            started=time.time() - (time.monotonic() - asking.began), step="AI opinion"))

    def stop_asking(self) -> None:
        if self._asking is not None:
            self._asking.stop.set()

    def wait_asked(self, timeout: float = 30.0) -> bool:
        """Turns the window's loop until the model has answered (for the tests)."""
        end = time.monotonic() + timeout
        while self._asking is not None and time.monotonic() < end:
            self.update()
            time.sleep(0.01)
        return self._asking is None

    # ------------------------------------------------------------------
    def fill(self) -> None:
        self._top_line()
        self._scope = [key for key, row in self.rows.items() if self._in_scope(row)]
        chosen = [key for key in self._scope if self._shown(key)]
        if self.set_var.get() == TOP:  # the best-ranked material first
            order = {value: number for number, value in enumerate(self._behind)}
            chosen.sort(key=order.__getitem__)
        elif self.set_var.get() == FAR:  # the furthest first
            chosen.sort(key=lambda key: -abs(self.comparison.place(key).distance))
        elif self.set_var.get() != EVERY:  # paper by paper: each PDF is opened once
            chosen.sort(key=lambda key: (self.rows[key].get("paper_id", ""), _number(self.rows[key].get("page")),
                                         self.rows[key].get("material_formula", "")))
        elif self.show_var.get() == SHOW[0]:  # the most worth checking first
            best_first = 1 if self.prop in (ENERGY, ELECTRONIC) else -1  # the lowest leads, or the highest

            def priority(key: str):
                row, check = self.rows[key], self.checks.get(key)
                return (0 if check is not None and check.status == INCONSISTENT else 1,
                        0 if self.comparison is not None and self.comparison.far(key) else 1,
                        0 if str(row.get("needs_check", "")).lower().startswith("yes") else 1,
                        best_first * _number(row.get(self.prop.column)), row.get("paper_id", ""), row.get("page", ""))
            chosen.sort(key=priority)
        self.table.fill([self._row(key) for key in chosen])
        self._tell()
        self._ai_line()
        if chosen and not self.table.selected():
            self.table.tree.selection_set(chosen[0])
            self.table.tree.focus(chosen[0])
        self._selected()

    def _tell(self) -> None:
        """How far the checking is, among the values chosen."""
        if not self.rows:
            self.progress.set(f"No {self.prop.label.lower()} in {self.folder()} yet.")
            return
        top = self.set_var.get() == TOP
        if top and self._ranking is not None and self.candidates is None:
            self.progress.set("Ranking the materials, with your checks …")
            return
        if top and self._ranking_problem:
            self.progress.set(f"The materials could not be ranked: {self._ranking_problem}")
            return
        counts = Counter(self._state(key) for key in self._scope)
        total = len(self._scope)
        done = total - counts[""]
        papers = len({self.rows[key].get("paper_id") for key in self._scope})
        share = f" ({100 * done / total:.1f} %)" if total else ""
        said = (f"{done:,} of {total:,} values checked{share} · {counts[CORRECT]} correct, {counts[CORRECTED]} corrected, "
                f"{counts[WRONG]} wrong · {len(self.table):,} shown · {papers:,} paper{'s' if papers != 1 else ''}")
        if self._followed:
            said += (f" · {self._followed} earlier check{'s' if self._followed != 1 else ''} brought up to date with the "
                     "new extraction")
        if top and self.candidates is not None:
            said += f" · ranked with {self.candidates.settings}"
            if self._ranking is not None:
                said += " · ranking again …"
            elif self.store.digest() != self._ranked_with:
                said = "Your checks changed the ranking: “Rank again” brings it up to date. " + said
        if self.prop is not ENERGY:
            said += " · kept, but not yet read by the ranking and the ML datasets (activation energies only)"
        self.progress.set(said)

    def _row(self, key: str):
        row, check, state = self.rows[key], self.checks.get(key), self._state(key)
        tags = ("wrong",) if state == WRONG else ("checked",) if state else \
            ("disputed",) if check is not None and check.status == INCONSISTENT else \
            ("far",) if self.comparison is not None and self.comparison.far(key) else ()
        arrhenius = "" if check is None or check.status == NOT_CHECKABLE else check.status
        flag = "!" if str(row.get("needs_check", "")).lower().startswith("yes") else ""
        return (key, [_MARK.get(state, flag), row.get("material_formula", ""), row.get(self.prop.column, ""),
                      shown(row), row.get("energy_kind", ""), row.get("transport_component", ""), row.get("data_origin", ""),
                      row.get("attribution", ""), row.get("page", ""), state or "–",
                      self.opinions.get(key) if self.opinions is not None else "", arrhenius, row.get("title", ""),
                      self._behind[key][1].rank if key in self._behind else ""],
                tags)

    def current(self) -> Optional[str]:
        chosen = self.table.tree.focus() or next(iter(self.table.selected()), "")
        return chosen if chosen in self.rows else None

    def _buttons(self, on: bool) -> None:
        for button in self.buttons:
            button.configure(state="normal" if on else "disabled")

    def _selected(self, page: bool = True) -> None:
        """The value chosen: its details, and its page (`page`: not drawn again when only the details changed)."""
        key = self.current()
        self._buttons(key is not None)
        online = key is not None and self.pdf(key) is None and self._doi(key)
        self.buttons[-1].configure(text="Open the article (DOI)" if online else "Open the PDF")
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        if key is None:
            self.details.configure(state="disabled")
            self._draw_page(None)
            return
        row, check = self.rows[key], self.checks.get(key)
        verdict = self.store.get(key) if self.store is not None else None
        self.details.insert("end", f"{row.get('material_formula')} — {row.get(self.prop.column)} {self.prop.unit}\n", "head")
        self.details.insert("end", f"page {row.get('page')} of “{row.get('title') or row.get('paper_id')}”"
                                   + (f" · doi {row['doi']}" if row.get("doi") else "") + "\n", "muted")
        temperature, by_default = condition(row)
        assumed = " (assumed, not stated)" if by_default else ""
        said = [row.get("energy_kind") or "kind not given"] if self.prop is ENERGY else []
        said += [f"{temperature or 'no temperature'}{assumed}", row.get("transport_component", "")]
        said += [row["mobile_ion"]] if self.prop is not ELECTRONIC and row.get("mobile_ion") else []
        said += [row.get("data_origin", ""), row.get("attribution", ""), row.get("family", ""),
                 f"confidence {row['confidence']}" if row.get("confidence") else ""]
        self.details.insert("end", " · ".join(filter(None, said)) + "\n", "muted")
        if key in self._behind:
            ranking, material = self._behind[key]
            count = len(material.values)
            self.details.insert("end", f"Rank {material.rank} of {ranking}: {material.energy_eV:.3g} eV, from {count} "
                                       f"value{'s' if count != 1 else ''}\n", "muted")
        if row.get("raw_value"):
            self.details.insert("end", f"printed as {row['raw_value']}\n", "muted")
        if str(row.get("needs_check", "")).lower().startswith("yes"):
            self.details.insert("end", f"The extraction asks for a look: {row['needs_check'][5:]}\n", "warn")
        if check is not None and check.status != NOT_CHECKABLE:
            self.details.insert("end", f"Arrhenius: {check.text}\n", "warn" if check.status == INCONSISTENT else "muted")
        if key in self.physics:
            said = self.physics[key]
            self.details.insert("end", f"Physics: {said.status}: {said.text}\n",
                                "warn" if said.status == physics.DISAGREES else "muted")
        place = self.comparison.place(key) if self.comparison is not None else None
        if place is not None:
            self.details.insert("end", f"Other papers: {self.place_text(place)}\n", "far" if place.far else "muted")
        said = self.opinions.record(key) if self.ai.enabled and self.opinions is not None else None
        if said is not None:
            by = opinion.BY_TAG[said["model"]].name if said["model"] in opinion.BY_TAG else said["model"]
            self.details.insert("end", f"AI ({by}): {said['opinion']} — quantity: {said['says_quantity']}; material: "
                                       f"{said['says_material']}. An opinion, not a check.\n",
                                "warn" if said["opinion"] == opinion.DISAGREES else "muted")
        if verdict is not None:
            fixed = ", ".join(f"{f} → {v}" for f, v in verdict.corrections.items())
            self.details.insert("end", f"Checked: {verdict.verdict}{' (' + fixed + ')' if fixed else ''}"
                                       f"{' — ' + verdict.note if verdict.note else ''}\n", "muted")
        else:
            for earlier in self.store.earlier(row) if self.store is not None else ():
                self.details.insert("end", f"The value printed here was checked before: {earlier}\n", "warn")
        sentence = row.get("sentence", "")
        self.details.insert("end", "“")
        start = self.details.index("end-1c")
        self.details.insert("end", sentence)
        self.details.insert("end", "”\n")
        for form in self._printed(row):
            at = self.details.search(form, start, "end")
            if at:
                self.details.tag_add("number", at, f"{at}+{len(form)}c")
                break
        self.details.configure(state="disabled")
        if page:
            self._draw_page(key)

    def place_text(self, place: Place) -> str:
        """A value among the others, in words."""
        def shown(value: float) -> str:
            return f"{value:.2f}" if self.prop is ENERGY else f"{value:.1e}"
        way = "above" if place.distance > 0 else "below"
        by = f"{abs(place.distance):.2f} eV {way}" if self.prop is ENERGY else \
            f"{10 ** abs(place.distance):,.1f} times {way}"
        return (f"{'far from them: ' if place.far else ''}this one is {by} their median, {shown(place.median)} {self.prop.unit} "
                f"({place.papers} papers, most from {shown(place.low)} to {shown(place.high)})")

    # ------------------------------------------------------------------
    def pdf(self, key: str) -> Optional[Path]:
        row = self.rows.get(key, {})
        names = [n for n in (row.get("filename"), row.get("paper_id")) if n]
        for folder in self._pdf_folders() or ():
            for name in names:
                path = Path(folder) / name
                if path.is_file():
                    return path
        return None

    def _draw_page(self, key: Optional[str]) -> None:
        self.canvas.delete("all")
        self._page_image = None
        if key is None:
            return
        path = self.pdf(key)
        row = self.rows[key]
        if path is None:
            text = (f"The PDF of this paper is not in its folder: its page {row.get('page')} cannot be shown.\n\n"
                    + ("“Open the article (DOI)” opens it on its publisher's site. " if self._doi(key) else "")
                    + f"To see the page here, put the PDF back in its folder, named {row.get('paper_id')}.")
            self.canvas.create_text(12, 12, anchor="nw", text=text, fill="#555555",
                                    width=max(self.canvas.winfo_width() - 24, 300))
            self.canvas.configure(scrollregion=(0, 0, 1, 1))
            return
        try:
            from mme.extraction.pdflib import pymupdf as fitz
            with fitz.open(str(path)) as document:
                number = int(float(row.get("page") or 1))
                page = document[max(0, min(number - 1, len(document) - 1))]
                width = max(self.canvas.winfo_width(), 420)
                zoom = (width - 20) / page.rect.width
                picture = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
                marks = self._marks(page, row)
                self._page_image = tk.PhotoImage(data=base64.b64encode(picture.tobytes("png")).decode("ascii"))
        except Exception as error:  # a damaged PDF must not stop the checking
            self.canvas.create_text(12, 12, anchor="nw", text=f"The page cannot be shown: {error}", fill="#555555")
            return
        self.canvas.create_image(10, 10, anchor="nw", image=self._page_image)
        for rect in marks:
            x0, y0, x1, y1 = (c * zoom + 10 for c in (rect.x0, rect.y0, rect.x1, rect.y1))
            self.canvas.create_rectangle(x0 - 2, y0 - 2, x1 + 2, y1 + 2, outline="#d97706", width=2)
        self.canvas.configure(scrollregion=(0, 0, self._page_image.width() + 20, self._page_image.height() + 20))
        if marks:  # the sentence in view
            top = max(0.0, (marks[0].y0 * zoom - 80) / max(self._page_image.height(), 1))
            self.canvas.yview_moveto(top)

    def _printed(self, row: Dict[str, str]) -> list:
        """The number as the paper may print it, the surest first: with its unit, alone, in the database's unit."""
        raw, number = row.get("raw_value", ""), row.get(self.prop.column, "")
        alone = _NUMBER.search(raw)
        forms = (raw, alone.group(0) if alone else "", number, number.rstrip("0").rstrip(".") if "." in number else "")
        return [form for form in dict.fromkeys(forms) if form]

    def _marks(self, page, row: Dict[str, str]) -> list:
        """Where the value's sentence is on the page: its first words, else the number."""
        words = row.get("sentence", "").split()
        for length in (8, 5):
            if len(words) >= length:
                found = page.search_for(" ".join(words[:length]))
                if found:
                    return found
        for form in self._printed(row):
            found = page.search_for(form)
            if found:
                return found
        return []

    # ------------------------------------------------------------------
    def _after_change(self, key: str) -> None:
        """The value's line again — the others stand as they are: a database holds thousands — and the next selected."""
        if self.comparison is not None:
            self.comparison.changed(key)
        order = list(self.table.tree.get_children())
        following = order[order.index(key) + 1] if key in order and order.index(key) + 1 < len(order) else None
        if self._shown(key):
            self.table.update_row(self._row(key))
        else:
            self.table.remove_row(key)
        self._tell()
        if following and self.table.tree.exists(following):
            self.table.tree.selection_set(following)
            self.table.tree.focus(following)
            self.table.tree.see(following)
        elif self.table.tree.exists(key):
            self.table.tree.selection_set(key)
            self.table.tree.focus(key)
        self._selected()
        self._tell_comparer()

    def mark(self, verdict: str) -> None:
        key = self.current()
        if key is None or self.store is None or not self._loaded.is_set():
            return  # nothing to check, or the list is being read again (its checks with it)
        self.store.set(self.rows[key], verdict, alike=self._alike[self._place(self.rows[key])])
        self._after_change(key)

    def undo(self) -> None:
        key = self.current()
        if key is None or self.store is None or not self._loaded.is_set():
            return  # nothing to check, or the list is being read again (its checks with it)
        self.store.clear(key)
        self._after_change(key)

    def correct_it(self) -> None:
        key = self.current()
        if key is None or self.store is None or not self._loaded.is_set():
            return  # nothing to check, or the list is being read again (its checks with it)
        CorrectionDialog(self, self.rows[key], self.prop, lambda fields, note: self._corrected(key, fields, note))

    def digitize(self) -> None:
        """The window that reads an activation energy from a plot, on the paper selected."""
        from .digitize import DigitizeWindow
        key = self.current()
        row = self.rows.get(key, {}) if key else {}
        if self._digitizer is None or not self._digitizer.winfo_exists() or self._digitizer.database != self.folder():
            if self._digitizer is not None and self._digitizer.winfo_exists():
                self._digitizer.close()
                if self._digitizer.winfo_exists():  # its points are kept
                    return
            self._digitizer = DigitizeWindow(self, self.folder(), self._pdf_folders, self._digitized, self._home)
        window = self._digitizer
        window.lift()
        if row and self.pdf(key) is not None and window.paper != row["paper_id"]:
            window.open(row["paper_id"], row.get("page", ""), row.get("title", ""),
                        material=row.get("material_formula", ""), ion=row.get("mobile_ion", ""))

    def _digitized(self) -> None:
        """A value was digitized, or deleted: the list follows, without reading the whole database again."""
        if self.prop is not ENERGY or not self._loaded.is_set():
            return  # read with the rest, the next time
        folder = self.folder()
        self.store = Verifications.of(folder, self._home, ENERGY)
        self.rows = {key: row for key, row in self.rows.items() if row.get("extracted_from") != digitize.SOURCE}
        for row in digitize.values(folder, self._home):
            self.rows[row["value_id"]] = {**row, "filename": row["paper_id"], "doi": "", "family": ""}
        self._alike = Counter(self._place(row) for row in self.rows.values())
        self.comparison = Comparison(self.rows, self.store.get, ENERGY)
        self.fill()
        self._tell_comparer()

    def compare(self) -> None:
        """The window that puts one material's values side by side, on the material selected."""
        if self.comparison is None or not self._loaded.is_set():
            return
        from .compare import CompareWindow
        if self._comparer is None or not self._comparer.winfo_exists():
            self._comparer = CompareWindow(self)
        self._comparer.lift()
        key = self.current()
        group = self.comparison.group_of(key) if key else None
        if group is not None:
            self._comparer.show_group(group.key, key)

    def _tell_comparer(self) -> None:
        if self._comparer is not None and self._comparer.winfo_exists():
            self._comparer.refresh()

    def go_to(self, key: str) -> bool:
        """Selects a value in the list, whatever the list was showing (the comparison window sends here)."""
        if key not in self.rows:
            return False
        if not self.table.tree.exists(key):
            self.search_var.set("")
            self.set_var.set(EVERY)
            self.family_var.set(EVERY_FAMILY)
            self.show_var.set("All")
            self.fill()
        self.table.tree.selection_set(key)
        self.table.tree.focus(key)
        self.table.tree.see(key)
        self._selected()
        return True

    def _corrected(self, key: str, fields: Dict[str, str], note: str) -> bool:
        try:
            self.store.set(self.rows[key], CORRECTED, fields, note, alike=self._alike[self._place(self.rows[key])])
        except ValueError as error:
            messagebox.showerror("Verify", str(error), parent=self)
            return False
        self._after_change(key)
        return True

    def _doi(self, key: str) -> str:
        doi = self.rows[key].get("doi", "").strip()
        return doi if doi.startswith("10.") else ""

    def open_pdf(self) -> None:
        """The paper: its PDF, or its page on the publisher's site when the PDF is no longer here."""
        key = self.current()
        path = self.pdf(key) if key else None
        if path is None and key and self._doi(key):
            webbrowser.open("https://doi.org/" + quote(self._doi(key), safe="/:;().-_"))
            return
        if path is None:
            messagebox.showinfo("Verify", "The PDF of this paper is not in its folder.", parent=self)
            return
        open_path(str(path))


class _Asking:
    """The values an AI model is being asked about."""

    def __init__(self, opinions: opinion.Opinions, total: int):
        self.opinions, self.total = opinions, total
        self.stop = runcontrol.RunControl()
        self.answered: list = []             # the ids, as they are answered (the thread adds, the window reads)
        self.shown = 0
        self.ended: Optional[str] = None     # why it ended ("": every value was asked)
        self.began = time.monotonic()

    def said(self, model: str) -> str:
        done = len(self.answered)
        text = f"{model}: {done:,} of {self.total:,} answered"
        if self.stop.is_set():
            return text + " · stopping …"
        if done >= 3:
            left = (time.monotonic() - self.began) / done * (self.total - done)
            text += f" · about {left / 3600:.1f} h left" if left > 5400 else f" · about {max(1, round(left / 60))} min left"
        return text + " · every answer is kept as it comes"


class CorrectionDialog(tk.Toplevel):
    """What the value really is: its material, number, temperature, component, ion, origin, …, and a note."""

    def __init__(self, parent: tk.Misc, row: Dict[str, str], prop: Property, on_save: Callable[[Dict[str, str], str], bool]):
        super().__init__(parent)
        self.title("Correct the value")
        self.transient(parent.winfo_toplevel())
        from .layout import over
        over(self, parent)
        self.bind("<Escape>", lambda event: self.destroy())
        self.on_save = on_save
        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        from .design import website_line
        website_line(self)
        ttk.Label(body, text="Put right what the extraction read wrong; leave the rest as it is.",
                  foreground="#8c8c8c").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.vars: Dict[str, tk.StringVar] = {}
        known = {"material_formula": ("Material (formula)", None), prop.column: (f"{prop.label} ({prop.unit})", None),
                 "temperature": ("Temperature (298 K, 450 °C, …)", None), "energy_kind": ("Kind of energy", KINDS),
                 "transport_component": ("Component", COMPONENTS), "mobile_ion": ("Mobile ion", IONS),
                 "data_origin": ("Origin", ORIGINS), "attribution": ("Result of", ATTRIBUTIONS)}
        fields = [(name, *shown) for name, shown in known.items() if name in prop.fields]
        for line, (name, label, choices) in enumerate(fields, start=1):
            ttk.Label(body, text=label).grid(row=line, column=0, sticky="w", pady=2, padx=(0, 10))
            var = tk.StringVar(value=row.get(name, ""))
            self.vars[name] = var
            widget = ttk.Combobox(body, values=choices, textvariable=var, width=30) if choices else \
                ttk.Entry(body, textvariable=var, width=33)
            widget.grid(row=line, column=1, sticky="w", pady=2)
        ttk.Label(body, text="Note").grid(row=len(fields) + 1, column=0, sticky="nw", pady=2)
        self.note = tk.Text(body, width=40, height=3, wrap="word")
        self.note.grid(row=len(fields) + 1, column=1, sticky="w", pady=2)
        buttons = ttk.Frame(body)
        buttons.grid(row=len(fields) + 2, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Save", command=self.save).pack(side="right", padx=6)

    def save(self) -> None:
        if self.on_save({name: var.get() for name, var in self.vars.items()}, self.note.get("1.0", "end").strip()):
            self.destroy()


def verify_tab(book: ttk.Notebook, output_dir: Callable[[], str], pdf_folders: Callable[[], Sequence[str]],
               window: str = "verify") -> VerifyView:
    """Adds the Verify tab to a window's notebook; it reads the database when it is first shown, and again each time."""
    view = VerifyView(book, output_dir, pdf_folders, window=window)
    book.add(view, text="Verify")
    book.bind("<<NotebookTabChanged>>", lambda event: view.show() if book.select() == str(view) else None, add="+")
    return view


def open_verify(book: ttk.Notebook, view: VerifyView) -> None:
    """Brings the Verify tab to the front with the values the database holds now (it reads them when it is shown; read
    again here when it is the tab shown already)."""
    if book.select() == str(view):
        view.show()
    else:
        book.select(view)


__all__ = ["VerifyView", "CorrectionDialog", "open_verify", "verify_tab"]
