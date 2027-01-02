# mme/web/averageScrap/gui/job_dialog.py
"""The settings of the web search (the job file, configs/electrolyte/sse.yaml) as a form.

Only what a person may change is offered, each within its bounds (job.LIMITS):
  - the searches, the years, the sources, how many results each source gives;
  - the words that decide which papers are kept;
  - where copies are looked for, how many downloads at once, the largest PDF;
  - which data are extracted.
What may not be changed is shown, not offered: the folder of the PDFs (the search, its ledger
and "Delete outputs" look for them there), the job's name and its DOI list. "Reset to defaults" leaves them
as they are. The contact e-mail and the keys are set in the "API keys…" window. The "# headings" among the
words of a list are kept when saving."""

from __future__ import annotations

import dataclasses
import os
import tempfile
import tkinter as tk
import weakref
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from mme.extraction import safefile
from mme.extraction.config import SchemaConfig
from mme.extraction.gui import layout
from mme.extraction.gui.dialogs import Dialog
from mme.extraction.gui.widgets import WrapLabel

from ..job import (ABSTRACT_SOURCES, LABELS, LIMITS, NEEDS, RESOLVERS, SOURCES, Job, dump_job, load_job,
                   read_comments)

TITLE = "Web search settings"
_GREY = "#888888"
_COLUMNS = 4
# The data the web extraction can keep, by kind, in the order of the extraction's schema.
PROPERTY_GROUPS: Tuple[Tuple[str, Tuple[str, ...]], ...] = tuple(
    (kind.capitalize(), tuple(props)) for kind, props in SchemaConfig.SCHEMA.items())
ALL_PROPERTIES = tuple(p for _, props in PROPERTY_GROUPS for p in props)
TRANSPORT = ("Activation_Energy", "Ionic_Conductivity", "Diffusion_Coefficient", "Electronic_Conductivity")


# ---------------------------------------------------------------------------
# Who wants to know when the settings are saved (an open Web scraping window reloads them)
# ---------------------------------------------------------------------------
_listeners: List["weakref.WeakMethod"] = []


from mme.extraction.gui.single import once


def when_saved(method: Callable[[str], None]) -> None:
    """`method(path)` (a method of a window) is called each time a job file is saved from the form."""
    _listeners.append(weakref.WeakMethod(method))


def _tell_saved(path: str) -> None:
    for ref in list(_listeners):
        method = ref()
        if method is None:
            _listeners.remove(ref)
            continue
        try:
            method(path)
        except tk.TclError:  # a window being closed
            pass


def shipped_job() -> Tuple[Job, Dict[str, List[str]], Dict[str, List[str]]]:
    """The settings MoukhlijMatExtract comes with (configs/electrolyte/sse.yaml), with their comments."""
    from mme.home import CONFIGS, folder
    from ..about import SHIPPED_JOB
    real = folder(CONFIGS) / SHIPPED_JOB
    headings, notes = read_comments(str(real))
    return load_job(str(real)), headings, notes


@once("job-settings", "The search settings")
def open_job_settings(parent: tk.Misc, path: Optional[str] = None,
                      on_saved: Optional[Callable[[str], None]] = None) -> Optional["JobDialog"]:
    """The form for a job file (default: configs/electrolyte/sse.yaml, made from the shipped one if missing).
    A file that cannot be read is offered to be started over from the default settings."""
    from ..about import DEFAULT_JOB, ensure_default_job
    from ..job import load_env
    load_env()  # which keys are set: a source without its key is marked so
    path = path or DEFAULT_JOB
    if path == DEFAULT_JOB:
        ensure_default_job(path)
    try:
        job = load_job(path)
        headings, notes = read_comments(path)
    except (OSError, ValueError) as error:
        if not messagebox.askyesno(TITLE, f"{path} cannot be read:\n\n{error}\n\nOpen the settings with the "
                                          "default values instead? Your file is only replaced when you press Save.",
                                   parent=parent):
            return None
        job, headings, notes = shipped_job()
    return JobDialog(parent, job, path, on_saved or (lambda saved: None), headings, notes)


# ---------------------------------------------------------------------------
# Small widgets
# ---------------------------------------------------------------------------
class ScrollFrame(ttk.Frame):
    """A frame whose content scrolls up and down (each tab of the form is one)."""

    def __init__(self, parent: tk.Misc):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        self.inner = ttk.Frame(self.canvas, padding=(2, 4, 4, 4))
        window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self._window = window
        self._followed: set = set()  # the rows whose size is followed
        self.inner.bind("<Configure>", lambda e: self._fit())
        self.canvas.bind("<Configure>", lambda e: self._fit())
        self.canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")

    def _fit(self) -> None:
        """The content as wide as the tab, and at least as high (no bare canvas shows below it)."""
        for row in self.inner.winfo_children():  # a text on one more line makes the content taller: its row says it,
            if row not in self._followed:        # the content, whose height is set here, does not
                self._followed.add(row)
                row.bind("<Configure>", lambda e: self._fit(), add="+")
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.canvas.itemconfigure(self._window, width=width, height=max(height, self.inner.winfo_reqheight()))
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _wheel(self, event: tk.Event) -> str:
        if getattr(event, "num", 0) in (4, 5):  # Linux
            step = -1 if event.num == 4 else 1
        else:
            step = -event.delta if abs(event.delta) < 120 else -event.delta // 120
        self.canvas.yview_scroll(int(step) or (1 if event.delta < 0 else -1), "units")
        return "break"

    def wheel_everywhere(self) -> None:
        """The wheel scrolls the tab wherever the pointer is on it — but a text box scrolls itself."""
        def walk(widget: tk.Misc) -> None:
            if isinstance(widget, tk.Text):
                return
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(sequence, self._wheel)
            for child in widget.winfo_children():
                walk(child)
        walk(self.canvas)


def _heading(parent: tk.Misc, text: str) -> None:
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=(14, 2))
    ttk.Label(row, text=text, font=("TkDefaultFont", 12, "bold")).pack(side="left")


def _note(parent: tk.Misc, text: str) -> None:
    WrapLabel(parent, text=text, foreground=_GREY, justify="left").pack(fill="x", anchor="w")


def _words_box(parent: tk.Misc, height: int) -> tk.Text:
    frame = ttk.Frame(parent)
    frame.pack(fill="x", pady=(4, 0))
    box = tk.Text(frame, height=height, wrap="none", relief="solid", borderwidth=1, padx=5, pady=3, undo=True)
    bar = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
    box.configure(yscrollcommand=bar.set)
    box.tag_configure("heading", foreground="#4a90d9")
    box.pack(side="left", fill="x", expand=True)
    bar.pack(side="right", fill="y")
    box.bind("<KeyRelease>", lambda e: _colour_headings(box), add="+")
    return box


def _colour_headings(box: tk.Text) -> None:
    box.tag_remove("heading", "1.0", "end")
    for number, line in enumerate(box.get("1.0", "end").splitlines(), start=1):
        if line.strip().startswith("#"):
            box.tag_add("heading", f"{number}.0", f"{number}.end")


def _layout(box: tk.Text) -> List[str]:
    """A list as the box shows it: its words (one per line, each once) and its "# headings"."""
    out, seen = [], set()
    for line in box.get("1.0", "end").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            out.append("# " + line.lstrip("#").strip())
        elif line not in seen:
            seen.add(line)
            out.append(line)
    return out


def _words(layout: Sequence[str]) -> List[str]:
    return [entry for entry in layout if not entry.startswith("#")]


def _spin(parent: tk.Misc, label: str, limit: str, increment: float = 1, after: str = "") -> tk.StringVar:
    low, high = LIMITS[limit]
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=(8, 0))
    ttk.Label(row, text=label).pack(side="left")
    var = tk.StringVar()
    ttk.Spinbox(row, textvariable=var, from_=low, to=high, increment=increment, width=7).pack(side="left", padx=6)
    ttk.Label(row, text=after or f"({low} to {high})", foreground=_GREY).pack(side="left")
    return var


# ---------------------------------------------------------------------------
# The form
# ---------------------------------------------------------------------------
class JobDialog(Dialog):
    """The settings of a job file, as a form. `on_saved(path)` is called once it is saved."""

    def __init__(self, parent: tk.Misc, job: Job, path: str, on_saved: Callable[[str], None],
                 headings: Optional[Dict[str, List[str]]] = None, notes: Optional[Dict[str, List[str]]] = None):
        super().__init__(parent, f"{TITLE} — {os.path.basename(path) or 'new'}", "900x760")
        layout.minimum(self, 760, 560)
        if headings is None and notes is None and os.path.exists(path):
            headings, notes = read_comments(path)
        self.job, self.path, self._on_saved = job, path, on_saved
        self.headings, self.notes = headings or {}, notes or {}

        WrapLabel(self.body, justify="left",
                  text=f"Saved in {os.path.abspath(path)}. The next search, download and extraction use them."
                  ).pack(fill="x")
        book = ttk.Notebook(self.body)
        book.pack(fill="both", expand=True, pady=(4, 0))
        self._scrolls: List[ScrollFrame] = []
        self._searches_tab(self._tab(book, "1 · Searches"))
        self._sources_tab(self._tab(book, "2 · Sources and years"))
        self._screening_tab(self._tab(book, "3 · Which papers"))
        self._download_tab(self._tab(book, "4 · Download"))
        self._extraction_tab(self._tab(book, "5 · Data extracted"))

        WrapLabel(self.body, foreground=_GREY, justify="left",
                  text=f"Not set here — the contact e-mail and the API keys: “API keys…” in the web window. "
                       f"Fixed — the folder of the papers ({job.fetch.folder}/), the job's name and its DOI list."
                  ).pack(fill="x", pady=(4, 0))
        buttons = ttk.Frame(self.body)
        buttons.pack(fill="x", pady=(4, 0))
        ttk.Button(buttons, text="Reset to defaults", command=self._reset).pack(side="left")
        ttk.Button(buttons, text="Save", command=lambda: self._save(self.path)).pack(side="right")
        ttk.Button(buttons, text="Save as…", command=self._save_as).pack(side="right", padx=6)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        self._fill(job, self.headings)

    def _tab(self, book: ttk.Notebook, title: str) -> ttk.Frame:
        scroll = ScrollFrame(book)
        book.add(scroll, text=title)
        self._scrolls.append(scroll)
        return scroll.inner

    # --- the tabs ------------------------------------------------------
    def _searches_tab(self, tab: ttk.Frame) -> None:
        _heading(tab, "What to search for")
        _note(tab, "One search per line. A line starting with # is a heading: it groups the searches below it and "
                   "is not searched.")
        self.queries = _words_box(tab, 18)
        self.query_count = tk.StringVar()
        ttk.Label(tab, textvariable=self.query_count, foreground=_GREY).pack(anchor="w")
        self.queries.bind("<KeyRelease>", lambda e: self._count(), add="+")

        _heading(tab, "Full-text searches (OpenAlex)")
        _note(tab, "One per line, with its phrases in quotes: every paper whose FULL TEXT holds all of them is found — "
                   "the papers that report the data even when their abstract does not say so. For example "
                   "\"activation energy\" \"ionic conductivity\". Needs the free OPENALEX_API_KEY for more than one "
                   "page.")
        self.fulltext_queries = _words_box(tab, 4)
        self.fulltext_max = _spin(tab, "Papers taken from each full-text search", "fulltext_max", increment=1000)
        self.fulltext_open_only = tk.BooleanVar()
        ttk.Checkbutton(tab, text="Only the papers OpenAlex knows a free copy of",
                        variable=self.fulltext_open_only).pack(anchor="w", pady=(4, 0))

        _heading(tab, "Papers you already know")
        _note(tab, "Optional: a text file with one DOI, DOI link or arXiv id per line. They are added to what the "
                   "searches find.")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(4, 0))
        self.ids_file = tk.StringVar()
        ttk.Entry(row, textvariable=self.ids_file).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse…", command=self._pick_ids).pack(side="left", padx=(6, 0))
        ttk.Button(row, text="Clear", command=lambda: self.ids_file.set("")).pack(side="left", padx=(6, 0))

    def _sources_tab(self, tab: ttk.Frame) -> None:
        _heading(tab, "Years")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(4, 0))
        low, high = LIMITS["years"]
        self.year_from, self.year_to = tk.StringVar(), tk.StringVar()
        ttk.Label(row, text="Published from").pack(side="left")
        ttk.Spinbox(row, textvariable=self.year_from, from_=low, to=high, width=6).pack(side="left", padx=4)
        ttk.Label(row, text="to").pack(side="left")
        ttk.Spinbox(row, textvariable=self.year_to, from_=low, to=high, width=6).pack(side="left", padx=4)
        ttk.Label(row, text="(both empty: any year)", foreground=_GREY).pack(side="left")

        _heading(tab, "How many results")
        self.max_per_query = _spin(tab, "Results asked of each source, for each search", "max_per_query")

        _heading(tab, "Where to search")
        _note(tab, "A source marked “key missing” is skipped until its key is set in “API keys…”.")
        self.search_frame = ttk.Frame(tab)
        self.search_frame.pack(fill="x", pady=(4, 0))
        self.include_preprints = tk.BooleanVar()
        ttk.Checkbutton(tab, text="Preprints count too (arXiv and the like)",
                        variable=self.include_preprints).pack(anchor="w", pady=(8, 0))

        _heading(tab, "Citations (snowballing)")
        _note(tab, "After the keywords, OpenAlex gives the papers each kept paper cites and the papers citing it; the "
                   "new ones are screened like the others. It finds what keyword searches miss.")
        self.snowball = tk.BooleanVar()
        ttk.Checkbutton(tab, text="Follow the citations of the papers kept", variable=self.snowball).pack(
            anchor="w", pady=(4, 0))
        self.snowball_citing = _spin(tab, "Papers citing each kept paper, the most cited first", "snowball_citing")

        _heading(tab, "Missing abstracts are asked of")
        _note(tab, "A paper found without its abstract is looked up there, in this order. Untick them all to ask "
                   "nobody (screening then reads the title only).")
        self.abstract_frame = ttk.Frame(tab)
        self.abstract_frame.pack(fill="x", pady=(4, 0))

    def _screening_tab(self, tab: ttk.Frame) -> None:
        _heading(tab, "How a paper is kept")
        _note(tab, "A paper is kept when its title or abstract has a topic word AND a property word, and its score "
                   "reaches the minimum: a word in the title counts 2 points, in the abstract 1, and each excluded "
                   "word costs 3. One word per line; a line starting with # is a heading. This rule is the selection "
                   "criterion, turned on or off in “Webscraping settings…” of the web window.")
        _heading(tab, "Topic words")
        self.topic_words = _words_box(tab, 8)
        _heading(tab, "Property words")
        self.property_words = _words_box(tab, 7)
        _heading(tab, "Excluded words")
        self.exclude_words = _words_box(tab, 6)
        self.min_score = _spin(tab, "Minimum score", "min_score", increment=0.5)
        self.propose_closed = tk.BooleanVar()
        ttk.Checkbutton(tab, variable=self.propose_closed,
                        text="Also keep papers no free copy is known for (the repositories are asked; what nobody "
                             "has is listed as “closed”, to get by hand)").pack(anchor="w", pady=(10, 0))
        self.review = tk.BooleanVar()
        ttk.Checkbutton(tab, variable=self.review,
                        text="In the terminal (mme-web): stop after the search, so the papers can be reviewed "
                             "before anything is downloaded").pack(anchor="w", pady=(6, 0))

    def _download_tab(self, tab: ttk.Frame) -> None:
        _heading(tab, "Where a copy is looked for")
        _note(tab, "Only legal copies. They are asked in this order; untick a place to skip it.")
        self.fetch_frame = ttk.Frame(tab)
        self.fetch_frame.pack(fill="x", pady=(4, 0))
        _heading(tab, "Downloads")
        self.fetch_workers = _spin(tab, "Downloads at once", "workers", after="(1 to 8 — more is impolite to the servers)")
        self.max_pdf_mb = _spin(tab, "Largest PDF accepted, in MB", "max_pdf_mb")
        _heading(tab, "Folder of the PDFs")
        self.fixed_folder = ttk.Label(tab, text=f"{self.job.fetch.folder}/   (fixed)")
        self.fixed_folder.pack(anchor="w")
        _note(tab, "Not a setting: the search, its ledger and “Delete outputs” look for the "
                   "papers there.")

    def _extraction_tab(self, tab: ttk.Frame) -> None:
        _heading(tab, "Data to extract")
        _note(tab, "Activation_Energy covers every name a paper gives it: migration barrier, energy barrier, Ea, …")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="Every property", command=lambda: self._tick(ALL_PROPERTIES)).pack(side="left")
        ttk.Button(row, text="Ion transport only", command=lambda: self._tick(TRANSPORT)).pack(side="left", padx=6)
        ttk.Button(row, text="None", command=lambda: self._tick(())).pack(side="left")
        self.properties: Dict[str, tk.BooleanVar] = {}
        for kind, props in PROPERTY_GROUPS:
            ttk.Label(tab, text=kind, font=("TkDefaultFont", 11, "bold")).pack(anchor="w", pady=(10, 2))
            grid = ttk.Frame(tab)
            grid.pack(fill="x")
            for index, name in enumerate(props):
                var = self.properties.setdefault(name, tk.BooleanVar())
                ttk.Checkbutton(grid, text=name.replace("_", " "), variable=var).grid(
                    row=index // _COLUMNS, column=index % _COLUMNS, sticky="w", padx=(0, 16))
        _note(tab, "Every value is kept. One the article gives no formula for (“the SPE”) has “no formula” as its material: it is in "
                   "unassigned_values.csv, and never ranked.")

    # --- filling the form ----------------------------------------------
    def _fill(self, job: Job, headings: Dict[str, List[str]]) -> None:
        def words(box: tk.Text, name: str, values: List[str]) -> None:
            box.delete("1.0", "end")
            layout = headings.get(name) if headings.get(name) and _words(headings[name]) == values else values
            box.insert("1.0", "\n".join(layout))
            _colour_headings(box)

        s, c, f, e = job.search, job.screen, job.fetch, job.extract
        words(self.queries, "search.queries", s.queries)
        self._count()
        words(self.fulltext_queries, "search.fulltext_queries", s.fulltext_queries)
        self.fulltext_max.set(f"{s.fulltext_max:g}")
        self.fulltext_open_only.set(s.fulltext_open_only)
        self.ids_file.set(s.ids_file)
        self.year_from.set(str(s.years[0]) if s.years else "")
        self.year_to.set(str(s.years[1]) if s.years else "")
        self.max_per_query.set(f"{s.max_per_query:g}")
        self.include_preprints.set(s.include_preprints)
        self.snowball.set(s.snowball)
        self.snowball_citing.set(f"{s.snowball_citing:g}")
        self.search_sources = self._checks(self.search_frame, SOURCES, s.sources)
        self.abstract_sources = self._checks(self.abstract_frame, ABSTRACT_SOURCES, s.abstract_sources)
        words(self.topic_words, "screen.topic_words", c.topic_words)
        words(self.property_words, "screen.property_words", c.property_words)
        words(self.exclude_words, "screen.exclude_words", c.exclude_words)
        self.min_score.set(f"{c.min_score:g}")
        self.propose_closed.set(c.propose_closed)
        self.review.set(c.review)
        self.fetch_sources = self._checks(self.fetch_frame, RESOLVERS, f.sources)
        self.fetch_workers.set(str(f.workers))
        self.max_pdf_mb.set(f"{f.max_pdf_mb:g}")
        self._tick(e.properties or ALL_PROPERTIES)
        for scroll in self._scrolls:  # the boxes of the sources were made again
            scroll.wheel_everywhere()

    def _checks(self, frame: ttk.Frame, known: Sequence[str], chosen: Sequence[str]) -> Dict[str, tk.BooleanVar]:
        """A box per known name — those chosen first, in their order (it is the order they are asked
        in), then the others."""
        for child in frame.winfo_children():
            child.destroy()
        order = [n for n in chosen if n in known] + [n for n in known if n not in chosen]
        variables: Dict[str, tk.BooleanVar] = {}
        for index, name in enumerate(order):
            variables[name] = tk.BooleanVar(value=name in chosen)
            missing = NEEDS.get(name) and not os.environ.get(NEEDS[name])
            text = LABELS.get(name, name) + (f"  ({'e-mail' if NEEDS[name] == 'MME_EMAIL' else 'key'} missing)"
                                             if missing else "")
            ttk.Checkbutton(frame, text=text, variable=variables[name]).grid(
                row=index // _COLUMNS, column=index % _COLUMNS, sticky="w", padx=(0, 16), pady=1)
        return variables

    def _tick(self, names: Sequence[str]) -> None:
        for name, var in self.properties.items():
            var.set(name in names)

    def _count(self) -> None:
        count = len(_words(_layout(self.queries)))
        self.query_count.set(f"{count} search{'es' if count != 1 else ''}")

    def _pick_ids(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="A list of papers (one DOI or arXiv id per line)",
                                          filetypes=[("Text file", "*.txt *.csv"), ("Any file", "*")])
        if path:
            self.ids_file.set(path)

    def _reset(self) -> None:
        if not messagebox.askyesno(TITLE, "Put back the settings MoukhlijMatExtract comes with?\n\nNothing is "
                                          "saved until you press Save.", parent=self):
            return
        job, headings, notes = shipped_job()
        # What the form says is fixed stays this job's: its name, its PDF folder, its DOI list (and the contact
        # e-mail, set elsewhere). The shipped ones would make this job read and write another job's DOIs.
        mine = self.job
        self.job = dataclasses.replace(
            job, name=mine.name, contact_email=mine.contact_email,
            search=dataclasses.replace(job.search, doi_list=mine.search.doi_list),
            fetch=dataclasses.replace(job.fetch, folder=mine.fetch.folder),
            extract=dataclasses.replace(job.extract, domain=mine.extract.domain))  # not on the form either
        self.notes = notes
        self._fill(self.job, headings)

    # --- reading the form ----------------------------------------------
    def _read(self) -> Job:
        """The job the form describes. Raises ValueError saying what is wrong in it."""
        def number(var: tk.StringVar, limit: str, what: str, whole: bool = True) -> float:
            low, high = LIMITS[limit]
            try:
                value = float(var.get().strip())
            except ValueError:
                raise ValueError(f"{what}: a number from {low} to {high} is expected") from None
            if whole and value != int(value):
                raise ValueError(f"{what}: a whole number is expected")
            if not low <= value <= high:
                raise ValueError(f"{what}: a number from {low} to {high} is expected")
            return int(value) if whole else value

        first, last = self.year_from.get().strip(), self.year_to.get().strip()
        if bool(first) != bool(last):
            raise ValueError("Years: give both the first and the last year, or neither")
        years = None
        if first:
            years = (int(number(self.year_from, "years", "First year")), int(number(self.year_to, "years", "Last year")))
            if years[0] > years[1]:
                raise ValueError("Years: the first year comes after the last one")
        queries = _words(_layout(self.queries))
        ids_file = self.ids_file.get().strip()
        fulltext = _words(_layout(self.fulltext_queries))
        if not queries and not ids_file and not fulltext:
            raise ValueError("Searches: give at least one search (or a full-text search, or a file of papers you "
                             "already know)")
        search_sources = [n for n, v in self.search_sources.items() if v.get()]
        if not search_sources:
            raise ValueError("Where to search: tick at least one source")
        fetch_sources = [n for n, v in self.fetch_sources.items() if v.get()]
        if not fetch_sources:
            raise ValueError("Where a copy is looked for: tick at least one place")
        topic, prop = _words(_layout(self.topic_words)), _words(_layout(self.property_words))
        if not topic or not prop:
            raise ValueError("Which papers: give at least one topic word and one property word")
        ticked = [name for name, var in self.properties.items() if var.get()]
        if not ticked:
            raise ValueError("Data to extract: tick at least one property")
        before = self.job.extract.properties
        if len(ticked) == len(ALL_PROPERTIES) and not before:
            properties: List[str] = []  # every property, as the file had it
        else:
            properties = [p for p in before if p in ticked] + [p for p in ticked if p not in before]

        job = self.job
        return dataclasses.replace(
            job,
            search=dataclasses.replace(
                job.search, queries=queries, ids_file=ids_file, years=years, sources=search_sources,
                max_per_query=number(self.max_per_query, "max_per_query", "Results per source"),
                include_preprints=self.include_preprints.get(), snowball=self.snowball.get(),
                snowball_citing=number(self.snowball_citing, "snowball_citing", "Papers citing each kept paper"),
                fulltext_queries=fulltext,
                fulltext_max=number(self.fulltext_max, "fulltext_max", "Papers from each full-text search"),
                fulltext_open_only=self.fulltext_open_only.get(),
                abstract_sources=[n for n, v in self.abstract_sources.items() if v.get()]),
            screen=dataclasses.replace(
                job.screen, topic_words=topic, property_words=prop, exclude_words=_words(_layout(self.exclude_words)),
                min_score=number(self.min_score, "min_score", "Minimum score", whole=False),
                review=self.review.get(), propose_closed=self.propose_closed.get()),
            fetch=dataclasses.replace(
                job.fetch, sources=fetch_sources, workers=number(self.fetch_workers, "workers", "Downloads at once"),
                max_pdf_mb=number(self.max_pdf_mb, "max_pdf_mb", "Largest PDF")),
            extract=dataclasses.replace(job.extract, properties=properties))

    def _layouts(self) -> Dict[str, List[str]]:
        return {"search.queries": _layout(self.queries), "search.fulltext_queries": _layout(self.fulltext_queries),
                "screen.topic_words": _layout(self.topic_words),
                "screen.property_words": _layout(self.property_words),
                "screen.exclude_words": _layout(self.exclude_words)}

    # --- saving ----------------------------------------------------------
    def _save_as(self) -> None:
        path = filedialog.asksaveasfilename(parent=self, title="Save the settings as", defaultextension=".yaml",
                                            initialdir=os.path.dirname(os.path.abspath(self.path)),
                                            filetypes=[("Job file", "*.yaml *.yml")])
        if path:
            self._save(path)

    def _save(self, path: str) -> None:
        try:
            job = self._read()
            # The selection criterion and the publisher's XML are not on this form: they are set in “Webscraping
            # settings…”, maybe while this form was open, so the file's values are kept.
            if os.path.exists(path):
                try:
                    on_disk = load_job(path)
                    job = dataclasses.replace(
                        job, screen=dataclasses.replace(job.screen, relevance_score=on_disk.screen.relevance_score),
                        fetch=dataclasses.replace(job.fetch, xml=on_disk.fetch.xml, xml_database=on_disk.fetch.xml_database))
                except (OSError, ValueError):
                    pass
            text = dump_job(job, self._layouts(), self.notes)
        except ValueError as error:
            messagebox.showerror(TITLE, str(error), parent=self)
            return
        if not write_job(self, path, text, TITLE):
            return
        self._on_saved(path)
        _tell_saved(path)
        self.destroy()


def write_job(parent: tk.Misc, path: str, text: str, title: str = TITLE) -> bool:
    """`text` (a whole job file) written to `path`, once the loader accepts it and the person agrees to lose the
    comments it cannot keep. False, with the reason shown, when it is not written."""
    try:
        # The loader is the judge of a job file: what it refuses is not saved.
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as trial:
            trial.write(text)
        try:
            load_job(trial.name)
        finally:
            os.remove(trial.name)
    except (ValueError, OSError) as error:
        messagebox.showerror(title, str(error), parent=parent)
        return False
    lost = _comments_lost(path, text)
    if lost and not messagebox.askyesno(
            title, f"{os.path.basename(path)} has {len(lost)} comment line(s) written by hand that the form "
                   f"cannot keep, e.g.:\n\n{lost[0]}\n\nSave anyway? (“Save as…” writes another file.)", parent=parent):
        return False
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        part = path + ".part"
        with open(part, "w", encoding="utf-8") as f:
            f.write(text)
        safefile.replace(part, path)
    except OSError as error:
        messagebox.showerror(title, f"The settings could not be saved:\n{error}", parent=parent)
        return False
    return True


def _comments_lost(path: str, text: str) -> List[str]:
    """The comment lines of the file at `path` that `text` (what replaces it) no longer holds,
    leaving out the headings of words that were removed (those go with their words)."""
    try:
        with open(path, encoding="utf-8") as f:
            old = [line.strip() for line in f if line.strip().startswith("#")]
    except OSError:
        return []
    kept = {line.strip() for line in text.splitlines()}
    headings, _ = read_comments(path)
    with_words = {entry for layout in headings.values() for entry in layout if entry.startswith("#")}
    return [line for line in old if line not in kept and line not in with_words]
