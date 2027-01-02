# mme/evaluation/gui.py
"""The Evaluate window: how accurate is the extraction in one results folder? Opened from Local extraction and Web
scraping, and from Classification and Ranking on a database they read: the same window, the same Excel file.

The program cannot grade its own answers, so the window takes the steps of `mme-eval`: draw papers at random into a
workbook (sheet), let a person mark each extracted value in it (correct / partly / wrong, and the values missed),
compute precision, recall and F1 from those marks (score), and compare two annotators' copies (agree).

Each results folder keeps its own workbook and report by default: Evaluation/annotation_<part>.xlsx and
Evaluation/scores_<part>/ for the part's own folder (local_output, web_output), annotation_web_<name>.xlsx and
scores_web_<name>/ for another one (web_output_<name>, a job's own database) — the scores of one database are never
shown, or scored again, as those of another. To follow a written protocol (an article), the window's settings give
the workbook (one per annotator: annotation_A.xlsx, annotation_B.xlsx), the folder the papers are drawn from (a
held-out copy) and the seed, as `mme-eval sheet --out --source --seed` do. A workbook's report is always written
beside it, in scores_<its name> (scores_A for annotation_A.xlsx), and the window opens on the settings last given for a
results folder: its workbook, folder, seed, number of papers and second annotator's file (gui/remember.py)."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, Optional, Sequence

from mme.extraction import crashlog
from mme.extraction.about import PROJECT_HOME
from mme.extraction.gui import layout, logline, theme
from mme.extraction.runcontrol import RunControl, StepStopped, bound
from mme.extraction.gui.dialogs import Dialog
from mme.extraction.gui.logpane import Activity
from mme.extraction.gui.remember import Remembered
from mme.extraction.gui.result_card import GREY, WARNING, Outcome, Stat, number
from mme.extraction.gui.result_window import show_result
from mme.extraction.gui.single import open_once
from mme.extraction.gui.widgets import WrapLabel, open_path
from mme.extraction.gui.window import fit_to_screen

from .about import DEFAULT_DIR, SEED
from .score import FIELD_WORDS

_QUIET = "#8c8c8c"
_BOLD = ("TkDefaultFont", 11, "bold")
_CHOICES = "window_choices.json"  # in the Evaluation folder: the workbook last used for each results folder


_USUAL = {"local": "local_output", "web": "web_output"}  # the folder of each part's own database


def _tag(part: str, source: "str | os.PathLike | None" = None) -> str:
    """The name of the evaluation of a results folder: the part ("web") for the part's own folder, and the part
    with the folder's own name for another ("web_garnet_nasicon" for web_output_garnet_nasicon)."""
    name = Path(source).name if source else ""
    usual = _USUAL.get(part, "")
    if not name or name == usual:
        return part
    rest = name[len(usual) + 1:] if usual and name.startswith(usual + "_") else name
    return f"{part}_{re.sub(r'[^A-Za-z0-9_.-]+', '_', rest)}"


def workbook_of(part: str, source: "str | os.PathLike | None" = None) -> Path:
    return DEFAULT_DIR / f"annotation_{_tag(part, source)}.xlsx"


def scores_for(workbook: "str | os.PathLike") -> Path:
    """The report folder of a workbook, beside it: scores_<tag> for annotation_<tag>.xlsx, scores for
    annotation.xlsx (as mme-eval score writes it), scores_<name> for any other name."""
    workbook = Path(workbook)
    stem = workbook.stem
    if stem == "annotation":
        return workbook.parent / "scores"
    if stem.startswith("annotation_") and len(stem) > len("annotation_"):
        stem = stem[len("annotation_"):]
    return workbook.parent / f"scores_{stem}"


def scores_of(part: str, source: "str | os.PathLike | None" = None) -> Path:
    return scores_for(workbook_of(part, source))


def workbook_about(path: "str | os.PathLike") -> Dict[str, str]:
    """The About sheet of a workbook made by mme-eval sheet (seed, databases, …); {} when it has none or cannot be
    read."""
    try:
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True)
    except Exception as error:  # not a workbook, locked, …
        logging.getLogger(__name__).debug("Could not read %s: %s", path, error)
        return {}
    try:
        if "About" not in book.sheetnames:
            return {}
        return {str(row[0]).strip(): "" if row[1] is None else str(row[1]).strip()
                for row in book["About"].iter_rows(values_only=True) if row and len(row) > 1 and row[0] is not None}
    finally:
        book.close()


def _read_choices() -> dict:
    try:
        data = json.loads((DEFAULT_DIR / _CHOICES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def remembered_workbook(key: str) -> Optional[Path]:
    """The workbook last used in the window of `key` (a part and its results folder), if any."""
    value = _read_choices().get(key)
    return Path(value) if isinstance(value, str) and value else None


def remember_workbook(key: str, workbook: Path) -> None:
    data = _read_choices()
    data[key] = str(workbook)
    try:
        DEFAULT_DIR.mkdir(parents=True, exist_ok=True)
        (DEFAULT_DIR / _CHOICES).write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    except OSError as error:  # only a convenience: the window still works
        logging.getLogger(__name__).debug("Could not remember the workbook: %s", error)


def _pct(x: Optional[float]) -> str:
    return "–" if x is None else f"{100 * x:.1f} %"


class EvaluationDialog(Dialog):
    """The steps for the database in `source`; `part` ("local" or "web") names its default workbook."""

    def __init__(self, parent: tk.Misc, source: str, part: str, title: str):
        super().__init__(parent, f"Evaluate — {title}", fit_to_screen(parent, "1080x1000"))
        layout.minimum(self, 760, 560)
        theme.apply(self)
        self.source, self.part = Path(source), part
        self._key = f"{part}:{os.path.abspath(source)}"
        self.workbook = workbook_of(part, source)
        self.scores = scores_for(self.workbook)
        self.second: Optional[Path] = None  # the second annotator's copy (step 4)
        self._about_of: Optional[Path] = None  # the workbook whose seed and folder were last read back
        self._drawn: list = []  # what its About sheet said then: [the workbook, its seed, its folder]
        self._keeping = False  # the window is open on its last settings: each change is kept from now on
        self._busy = False
        self._step = ""  # the step under way: "make", "score" or "compare"
        self._said = ""  # how far it is, said by its thread
        self._control = RunControl()  # the Stop of step 1, which can download PDFs for minutes

        # From the bottom up: the bottom row, with the status line, keeps its room on any screen; above it, the settings
        # and the steps (scrolling when the window is short) and, below a line to drag, the result and the log.
        bottom = ttk.Frame(self.body)
        bottom.pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Button(bottom, text="Close", command=self.destroy).pack(side="right", padx=(6, 0))
        from mme.extraction.gui.statistics import statistics_button
        from .stats import evaluation_charts
        statistics_button(bottom, f"Evaluation · {part}",
                          lambda: (f"evaluation-{self.scores.name}",
                                   lambda scores=self.scores: evaluation_charts(scores, DEFAULT_DIR / "benchmark")),
                          side="right")
        self.status = tk.StringVar()  # beside these buttons: a line of its own took the room of the steps
        WrapLabel(bottom, textvariable=self.status, foreground=_QUIET).pack(side="left", fill="x", expand=True)
        from mme.extraction.gui.layout import Stack
        stack = Stack(self.body, keep=0.21)
        body = stack.host

        WrapLabel(body, text="How accurate is this extraction? The program cannot grade its own answers: a person "
                             "checks the values of a few papers drawn at random, then the scores are computed from "
                             "those checks.").pack(fill="x")
        WrapLabel(body, text=f"Results folder: {self.source}", foreground=_QUIET).pack(fill="x", pady=(2, 4))

        # Settings every step reads (mme-eval sheet --out --source --seed)
        setup = ttk.LabelFrame(body, text=" Settings — for an article, those of your protocol ", padding=layout.BOX)
        setup.pack(fill="x")
        setup.columnconfigure(1, weight=1)
        ttk.Label(setup, text="Excel file:").grid(row=0, column=0, sticky="w")
        self.book_text = tk.StringVar()
        ttk.Entry(setup, textvariable=self.book_text).grid(row=0, column=1, sticky="ew", padx=6)
        self.book_button = ttk.Button(setup, text="Choose…", command=self.choose_workbook)
        self.book_button.grid(row=0, column=2, sticky="e")
        ttk.Label(setup, text="Draw from:").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.draw_from = tk.StringVar(value=str(self.source))
        ttk.Entry(setup, textvariable=self.draw_from).grid(row=1, column=1, sticky="ew", padx=6, pady=(4, 0))
        self.folder_button = ttk.Button(setup, text="Choose…", command=self.choose_folder)
        self.folder_button.grid(row=1, column=2, sticky="e", pady=(4, 0))
        ttk.Label(setup, text="Random seed:").grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.seed = tk.IntVar(value=SEED)
        row = ttk.Frame(setup)
        row.grid(row=2, column=1, columnspan=2, sticky="ew", padx=6, pady=(4, 0))
        ttk.Spinbox(row, from_=0, to=2 ** 31 - 1, width=12, textvariable=self.seed).pack(side="left", anchor="n")
        WrapLabel(row, text="One file per annotator (a name alone, such as annotation_A, goes in the Evaluation "
                              "folder); the folder to draw from and score again from; the seed of the draw and of the "
                              "95 % intervals. A file made before gives back its seed and folder.",
                  foreground=_QUIET).pack(side="left", fill="x", expand=True, padx=(12, 0))

        # 1 · Make the Excel file (the "workbook" of mme-eval)
        one = ttk.LabelFrame(body, text=" 1 · Make the Excel file to check ", padding=layout.BOX)
        one.pack(fill="x", pady=(4, 0))
        row = ttk.Frame(one)
        row.pack(fill="x")
        ttk.Label(row, text="Papers to check:").pack(side="left")
        self.count = tk.IntVar(value=60)
        ttk.Spinbox(row, from_=1, to=1000, width=6, textvariable=self.count).pack(side="left", padx=6)
        self.make_button = ttk.Button(row, text="Make the Excel file", command=self.make)
        self.make_button.pack(side="left", padx=(6, 0))
        self.stop_button = ttk.Button(row, text="Stop", command=self._control.set, state="disabled")
        self.stop_button.pack(side="left", padx=(6, 0))
        drawn = ("your PDFs" if part == "local" else "the scientific articles about batteries with a record of a legal copy")
        WrapLabel(one, text=f"Drawn at random among {drawn}; the file lists every value extracted from them. "
                            "10 papers give a quick idea; an article needs 50–60."
                            + ("" if part == "local" else " PDFs deleted since the extraction are downloaded again: "
                               "it can take some minutes."),
                  foreground=_QUIET).pack(fill="x", pady=(4, 0))

        # 2 · Check the values
        two = ttk.LabelFrame(body, text=" 2 · Check the values — your part ", padding=layout.BOX)
        two.pack(fill="x", pady=(4, 0))
        WrapLabel(two, text="Open the Excel file (its first sheet, Guide, explains it). For each value, look at the "
                            "paper at the page given and choose correct, partly or wrong; write the values it missed in "
                            "the Missed sheet (every property of the extraction settings is in its list); write yes "
                            "under done for each paper you finished; save. “open the PDF”, in the Papers and the "
                            "Values sheet, opens the paper.").pack(fill="x")
        row = ttk.Frame(two)
        row.pack(fill="x", pady=(6, 0))
        self.open_button = ttk.Button(row, text="Open the Excel file", command=self.open_workbook)
        self.open_button.pack(side="left")
        self.workbook_note = tk.StringVar()
        ttk.Label(row, textvariable=self.workbook_note, foreground=_QUIET).pack(side="left", padx=8)

        # 3 · Score
        three = ttk.LabelFrame(body, text=" 3 · Compute the scores ", padding=layout.BOX)
        three.pack(fill="x", pady=(4, 0))
        row = ttk.Frame(three)
        row.pack(fill="x")
        self.score_button = ttk.Button(row, text="Compute the scores", command=self.score)
        self.score_button.pack(side="left")
        self.report_button = ttk.Button(row, text="Open the report",
                                        command=lambda: open_path(str(self.scores / "report.md")))
        self.report_button.pack(side="left", padx=6)
        self.rescore = tk.BooleanVar(value=False)
        # A setting a step reads, changed while it runs: the step is made again with it once it ends
        # (mme/extraction/gui/live.py) — the papers drawn again, the scores computed again.
        from mme.extraction.gui.live import RerunOnChange
        self.live = {
            "make": RerunOnChange(self, lambda: self._busy and self._step == "make", lambda: self.make(again=True),
                                  say=self.status.set),
            "score": RerunOnChange(self, lambda: self._busy and self._step == "score", self.score, say=self.status.set)}
        self.live["make"].watch(self.draw_from, self.seed, self.count)
        self.live["score"].watch(self.draw_from, self.seed, self.rescore)
        ttk.Checkbutton(three, text="Score the values now in the folder drawn from\n(after the program changed and the "
                                    "papers were extracted again)", variable=self.rescore).pack(anchor="w", pady=(6, 0))

        # 4 · Agreement of two annotators (mme-eval agree)
        four = ttk.LabelFrame(body, text=" 4 · Compare with a second annotator — optional ", padding=layout.BOX)
        four.pack(fill="x", pady=(4, 0))
        WrapLabel(four, text="A second person checks a copy of the Excel file made before you start, without seeing "
                             "your verdicts (about 20 % of the papers): Cohen's κ, and how far your two sets of "
                             "reference values agree.").pack(fill="x")
        row = ttk.Frame(four)
        row.pack(fill="x", pady=(6, 0))
        self.second_button = ttk.Button(row, text="Choose their file…", command=self.choose_second)
        self.second_button.pack(side="left")
        self.compare_button = ttk.Button(row, text="Compare", command=self.compare)
        self.compare_button.pack(side="left", padx=6)
        self.second_note = tk.StringVar(value="no file chosen")
        ttk.Label(row, textvariable=self.second_note, foreground=_QUIET).pack(side="left", padx=2)

        book = self.book = ttk.Notebook(self.body)
        self.result = tk.Text(book, height=6, wrap="word", relief="flat", padx=6, pady=4,
                              font=("TkFixedFont", 11))
        self.result.tag_configure("bold", font=_BOLD)
        book.add(self.result, text="Result")
        # What each step did, line by line, as in the other windows (the PDFs are downloaded again by the web part).
        self.activity = Activity(book, ("evaluation", "web"), height=6,
                                 empty="Nothing yet: what each step does is said here once it runs.")
        book.add(self.activity, text="Activity")
        stack.below(book)

        # The window opens on the workbook last named for this results folder, else on the folder's own one (also when
        # the one used the last time was deleted).
        self.remember = Remembered("evaluate")
        used, typed = remembered_workbook(self._key), self.remember.get(f"{self._key}:workbook")
        start = Path(typed) if isinstance(typed, str) and typed else used
        if start is None or start == used and not start.exists():
            start = self.workbook
        self.book_text.trace_add("write", lambda *_: self._workbook_changed())
        self._show_workbook(start)
        self._last_settings()

    def _last_settings(self) -> None:
        """The settings as they were left the last time for this results folder; each change is kept from now on. The
        seed and the folder of a workbook drawn again since (in the terminal, say) are those of its About sheet."""
        keep, key = self.remember, self._key
        same = keep.get(f"{key}:drawn", []) == self._drawn
        shown = (self.seed.get(), self.draw_from.get())
        keep.follow(f"{key}:seed", self.seed, given=not same, valid=lambda n: n >= 0)
        keep.follow(f"{key}:draw_from", self.draw_from, given=not same, valid=lambda text: bool(text.strip()))
        if (self.seed.get(), self.draw_from.get()) != shown:
            self.status.set("The seed and the folder are those you set the last time.")
        for variable in (self.seed, self.draw_from):
            variable.trace_add("write", lambda *_: keep.set(f"{key}:drawn", self._drawn))
        keep.follow(f"{key}:papers", self.count, valid=lambda n: n >= 1)
        keep.follow(f"{key}:rescore", self.rescore)
        self._keeping = True
        second = keep.get(f"{key}:second")
        if isinstance(second, str) and Path(second).is_file() and Path(second).resolve() != self.workbook.resolve():
            self.set_second(Path(second))

    # ------------------------------------------------------------------
    def _show_workbook(self, path: Path) -> None:
        """Puts `path` in the Excel file field: its name alone when it is in the Evaluation folder."""
        self.book_text.set(path.name if path.parent == DEFAULT_DIR else str(path))

    def _workbook_from_text(self) -> Path:
        text = self.book_text.get().strip()
        if not text:
            return workbook_of(self.part, self.source)
        path = Path(text).expanduser()
        if path.suffix.lower() != ".xlsx":
            path = path.with_name(path.name + ".xlsx")
        return path if path.is_absolute() else DEFAULT_DIR / path

    def _workbook_changed(self) -> None:
        self.workbook = self._workbook_from_text()
        self.scores = scores_for(self.workbook)
        if not self.workbook.exists():
            self._drawn = []
        elif self.workbook != self._about_of:
            self._about_of = self.workbook
            self._read_back(self.workbook)
        if self._keeping:
            self.remember.set(f"{self._key}:workbook", str(self.workbook))
            self.remember.set(f"{self._key}:drawn", self._drawn)
        self._refresh()
        self._show_last_scores()

    def _read_back(self, workbook: Path) -> None:
        """The seed and the folder a workbook was drawn with (its About sheet), so that scoring it, or scoring it
        again, uses them."""
        about = workbook_about(workbook)
        self._drawn = [str(workbook), about.get("seed", ""), about.get("databases", "")]
        said = []
        seed = about.get("seed", "")
        if re.fullmatch(r"-?\d+", seed):
            self.seed.set(int(seed))
            said.append(f"seed {seed}")
        folders = [f.strip() for f in about.get("databases", "").split(" ; ") if f.strip()]
        if len(folders) == 1:
            folder = Path(folders[0]).expanduser()
            folder = folder if folder.is_absolute() else PROJECT_HOME / folder  # mme-eval reads from the project home
            self.draw_from.set(str(folder))
            said.append(f"drawn from {folder}")
        if said:
            self.status.set(f"{workbook.name}: " + ", ".join(said) + ".")

    def _draw_folder(self) -> Path:
        text = self.draw_from.get().strip()
        if not text:
            return self.source
        folder = Path(text).expanduser()
        return folder if folder.is_absolute() else PROJECT_HOME / folder

    def _seed(self) -> Optional[int]:
        try:
            return int(self.seed.get())
        except (tk.TclError, ValueError):
            messagebox.showerror("Evaluate", "The random seed must be a whole number.", parent=self)
            return None

    def _refresh(self) -> None:
        has_book = self.workbook.exists()
        has_report = (self.scores / "report.md").exists()
        idle = "disabled" if self._busy else "normal"
        for button in (self.make_button, self.book_button, self.folder_button, self.second_button):
            button.configure(state=idle)
        self.stop_button.configure(state="normal" if self._busy and self._step == "make" else "disabled")
        self.open_button.configure(state="normal" if has_book else "disabled")
        self.score_button.configure(state=idle if has_book else "disabled")
        self.report_button.configure(state="normal" if has_report else "disabled")
        ready = has_book and self.second is not None and self.second.exists()
        self.compare_button.configure(state=idle if ready else "disabled")
        self.workbook_note.set(self.workbook.name if has_book else "no file yet: make it first (step 1)")
        # The step to take next is blue: make the file, then check it, then score it.
        theme.suggest(self.make_button, not has_book)
        theme.suggest(self.open_button, has_book and not has_report)
        theme.suggest(self.score_button, has_book and has_report)

    def _in_background(self, what: str, work: Callable[[], object], done: Callable[[object], None],
                       step: str = "") -> None:
        """Runs `work` on its own thread (reading the databases and the bootstrap take seconds) and gives its
        result to `done` on the window's thread; an error is shown, not raised. `step`: which one ("make", "score"):
        its settings changed meanwhile, it is made again with them instead of its result being shown."""
        self._busy, self._step, self._said, self._started = True, step, "", time.time()
        self._control.clear()
        self.status.set(what + " …")
        self.activity.begin(what, self.workbook.name)
        self.configure(cursor="watch")
        self._refresh()
        box: dict = {}

        def run() -> None:
            try:
                with bound(self._control):
                    box["result"] = work()
            except StepStopped:
                box["stopped"] = True
            except Exception as error:  # shown in the window
                logging.getLogger(__name__).debug("Evaluation step failed", exc_info=True)
                box["error"] = error

        thread = threading.Thread(target=run, name="mme-evaluation", daemon=True)
        thread.start()
        from mme.extraction.gui import busy
        busy.during(self, thread.is_alive, what)
        root = self.master  # waits on the main window: this one may be closed before the step ends

        def wait() -> None:
            if thread.is_alive():
                try:
                    if self._said:
                        if self.status.get() != self._said + " …":
                            self.activity.say(self._said, key="how far")
                        self.status.set(self._said + " …")
                except tk.TclError:  # the window was closed
                    pass
                root.after(100, wait)
                return
            self._busy = False
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            self.configure(cursor="")
            self.status.set("")
            if step in self.live and self.live[step].finished():  # its settings changed during it: made again
                self.activity.end("A setting changed during the step", "made again with it", logline.INFO)
                self._refresh()
                return
            if "stopped" in box:
                self.status.set("Stopped. The PDFs already downloaded are kept: the next time starts from there.")
                self._result(f"{what}: stopped", "The PDFs already downloaded are kept: the next time starts from there.",
                             "Excel file", status=WARNING)
            elif "error" in box:
                error = box["error"]
                said = crashlog.plainly(error) if crashlog.refusal(error) else str(error)
                self.activity.end(f"{what}: not done", said, logline.ERROR)
                messagebox.showerror("Evaluate", said, parent=self)
            else:
                done(box["result"])
            self._refresh()

        root.after(100, wait)

    def _result(self, title: str, detail: str, step: str, stats=(), lines=(), actions=(), status: str = "done") -> None:
        """The result of what has just ended, in the result window and in the log."""
        for line in lines:
            self.activity.say(line)
        self.activity.end(title, " · ".join(f"{stat.label} {stat.value}" for stat in stats) or detail,
                          logline.WARNING if status == WARNING else logline.DONE)
        show_result(self, Outcome(title, status, detail, list(stats), list(lines), list(actions), self._started, step=step))

    # ------------------------------------------------------------------
    def choose_workbook(self) -> None:
        start = self.workbook.parent if self.workbook.parent.is_dir() else DEFAULT_DIR
        path = filedialog.askopenfilename(parent=self, title="The Excel file to check or score",
                                          initialdir=str(start if start.is_dir() else Path.home()),
                                          filetypes=[("Excel file", "*.xlsx")])
        if path:
            self._show_workbook(Path(path))
            remember_workbook(self._key, self.workbook)

    def open_workbook(self) -> None:
        """Opens the Excel file with the program the system uses for it (Excel, Numbers, LibreOffice)."""
        if not self.workbook.exists():
            messagebox.showerror("Evaluate", f"There is no file {self.workbook} (any more): make it (step 1).",
                                 parent=self)
            self._refresh()
            return
        try:
            open_path(str(self.workbook))
        except OSError as error:
            messagebox.showerror("Evaluate", f"{self.workbook.name} could not be opened: {error}", parent=self)

    def choose_folder(self) -> None:
        start = self._draw_folder()
        folder = filedialog.askdirectory(parent=self, title="The results folder to draw the papers from",
                                         initialdir=str(start if start.is_dir() else PROJECT_HOME), mustexist=True)
        if folder:
            self.draw_from.set(folder)

    def choose_second(self) -> None:
        start = self.workbook.parent if self.workbook.parent.is_dir() else Path.home()
        path = filedialog.askopenfilename(parent=self, title="The second annotator's Excel file",
                                          initialdir=str(start), filetypes=[("Excel file", "*.xlsx")])
        if not path:
            return
        self.set_second(Path(path))

    def set_second(self, path: Path) -> None:
        """The second annotator's copy of the workbook (step 4); never the workbook itself."""
        if path.resolve() == self.workbook.resolve():
            messagebox.showerror("Evaluate", "This is your own Excel file: choose the second annotator's copy.",
                                 parent=self)
            return
        self.second = path
        self.remember.set(f"{self._key}:second", str(path))
        self.second_note.set(path.name)
        self._refresh()

    def make(self, again: bool = False) -> None:
        """`again`: made again because its settings changed while it ran — the file it just made is replaced without
        asking (what became of the one before was asked the first time)."""
        from .steps import ALREADY_READ, DELETE, KEEP, make_sheet, pdfs_beside
        try:
            count = int(self.count.get())
        except (tk.TclError, ValueError):
            count = 0
        if count < 1:
            messagebox.showerror("Evaluate", "The number of papers must be 1 or more.", parent=self)
            return
        seed = self._seed()
        if seed is None:
            return
        folder, workbook = self._draw_folder(), self.workbook
        if not (folder / "papers.csv").exists():
            messagebox.showerror("Evaluate", f"There is no database in {folder} yet: extract papers first.",
                                 parent=self)
            return
        if again:
            existing = DELETE  # the file this window has just made, with the settings changed since
        elif workbook.exists():
            from mme.extraction.gui.dialogs import ask_choice
            existing = ask_choice(
                self, "The Excel file is already there",
                f"{workbook.name} is already there, and it may hold your checks.\n\nWhat becomes of it? It is "
                "changed only once the new file is made: if anything goes wrong, it stays as it is.",
                [(DELETE, "Delete it and make a new one", "The old file and every check in it are deleted for good."),
                 (KEEP, "Keep it and make a new one", f"The old file is renamed {workbook.stem}.<date>.xlsx, "
                                                      "beside the new one.")])
            if existing is None:
                return
        else:
            existing = None

        def work():
            # The PDFs of part 1 are the user's own; the web ones are drawn only with a record of a legal copy.
            counts = make_sheet([folder], workbook, papers=count, seed=seed, legal_only=self.part != "local",
                                existing=existing, job_database=self.source if self.part != "local" else None,
                                say=lambda text: setattr(self, "_said", text))
            return counts["kept"], counts

        def done(result) -> None:
            kept, counts = result
            self._about_of = workbook  # drawn with the settings shown: nothing to read back
            remember_workbook(self._key, workbook)
            lines = [f"{counts['papers']} papers drawn (seed {seed}), {counts['values']} extracted values to check, "
                     f"in {workbook.name}."]
            if counts["without_values"]:
                lines.append(f"Papers with no value extracted: {counts['without_values']} (the values you find in them "
                             "count as missed).")
            if counts["papers"] < count:
                lines.append(f"Only {counts['papers']} papers could be drawn.")
            if counts.get("read_before"):
                lines.append(f"{counts['read_before']} paper(s) read before, listed in {ALREADY_READ}, were not drawn.")
            if counts.get("left_out"):
                lines.append(f"{counts['left_out']} paper(s) without a record of a legal copy were not drawn.")
            if counts.get("off_subject"):
                lines.append(f"{counts['off_subject']} paper(s) that are not scientific articles about batteries were not "
                             "drawn.")
            if counts.get("deleted"):
                lines.append(f"{counts['deleted']} paper(s) whose PDF is no longer on this computer were not drawn.")
            if counts.get("again"):
                lines.append(f"{counts['again']} PDF(s) deleted since the extraction were downloaded again, into "
                             f"{pdfs_beside(workbook).name}.")
            if counts.get("lost"):
                lines.append(f"{counts['lost']} paper(s) could not be downloaded again: others drawn at random took their "
                             "place (the Not found sheet lists them).")
            if kept:
                lines.append(f"The old file is kept as {kept.name}.")
            elif existing == DELETE and not again:
                lines.append("The old file was deleted.")
            lines.append("Next: open the Excel file and check the values (step 2); “open the PDF” in its Papers "
                         "sheet opens each paper's PDF on this computer.")
            self._write("Excel file made", "\n".join(lines))
            notes = [f"Only {counts['papers']} papers could be drawn."] if counts["papers"] < count else []
            if counts.get("lost"):
                notes.append(f"{counts['lost']} paper(s) could not be downloaded again: others took their place.")
            if counts.get("again"):
                notes.append(f"{counts['again']} deleted PDF(s) were downloaded again.")
            if kept:
                notes.append(f"The old file is kept as {kept.name}.")
            self._result("Excel file made", f"{workbook.name}. Next: open it and check the values (step 2).", "Excel file",
                         [Stat(number(counts["papers"]), "papers drawn"), Stat(number(counts["values"]), "values to check"),
                          Stat(number(counts["without_values"]), "papers with no value", GREY, "look for missed values")],
                         notes, [("Open the Excel file", self.open_workbook)])

        self._in_background("Drawing the papers and writing the Excel file", work, done, step="make")

    def score(self) -> None:
        from .steps import score_sheet
        seed = self._seed()
        if seed is None:
            return
        workbook, scores = self.workbook, self.scores
        sources = [self._draw_folder()] if self.rescore.get() else None

        def done(result) -> None:
            remember_workbook(self._key, workbook)
            self._show_scores(result[0], result[2].warnings)
            self._scores_result(result[0])

        self._in_background("Computing the scores", lambda: score_sheet(workbook, scores, sources, seed=seed), done,
                            step="score")

    def compare(self) -> None:
        from .steps import agree_sheets
        first, second = self.workbook, self.second
        if second is None:
            return
        self._in_background("Comparing the two annotators", lambda: agree_sheets(first, second),
                            lambda result: (self._show_agreement(result, first, second), self._agreement_result(result)))

    def _scores_result(self, metrics: dict) -> None:
        from .steps import summary_rows
        rows = summary_rows(metrics)
        name, p, r, f, a = next((row for row in rows if row[0].endswith("all")), rows[0])
        self._result("Scores computed", f"{metrics['papers']} papers checked: {metrics['gold']} values in them, "
                     f"{metrics['extracted']} extracted. The report has the 95 % intervals and every error.", "Scores",
                     [Stat(_pct(p), "precision", hint="of the values extracted, the share right"),
                      Stat(_pct(r), "recall", hint="of the values in the papers, the share found right"), Stat(_pct(f), "F1"),
                      *([Stat(_pct(a), "accuracy")] if a is not None else [])],
                     [f"{row[0]}: precision {_pct(row[1])}, recall {_pct(row[2])}, F1 {_pct(row[3])}"
                      for row in rows if row[0] != name],
                     [("Open the report", lambda: open_path(str(self.scores / "report.md")))])

    def _agreement_result(self, result: dict) -> None:
        kappa = "–" if result["kappa"] is None else f"{result['kappa']:.3f}"
        self._result("The two annotators compared", f"{result['papers']} papers done by both. κ: 1 is full agreement, 0 no more "
                     "than chance.", "Agreement",
                     [Stat(kappa, "Cohen's κ"), Stat(_pct(result["raw_agreement"]), "raw agreement"),
                      Stat(number(result["rows"]), "values judged by both")])

    # ------------------------------------------------------------------
    def _write(self, title: str, text: str) -> None:
        self.result.configure(state="normal")
        self.result.delete("1.0", "end")
        self.result.insert("end", title + "\n", "bold")
        self.result.insert("end", text)
        self.result.configure(state="disabled")

    def _show_scores(self, metrics: dict, warnings=()) -> None:
        from .steps import summary_rows
        rows = summary_rows(metrics)
        width = max([22] + [len(row[0]) for row in rows]) + 2
        lines = [f"{metrics['papers']} papers checked: {metrics['gold']} values in them, {metrics['extracted']} extracted."]
        lines += ["", f"{'':{width}}{'precision':>11}{'recall':>9}{'F1':>9}{'accuracy':>11}"]
        lines += [f"{name:{width}}{_pct(p):>11}{_pct(r):>9}{_pct(f):>9}{_pct(a):>11}" for name, p, r, f, a in rows]
        if metrics.get("marks"):
            lines += ["", "From your marks — TP: marked correct · FP: marked partly or wrong · FN: marked partly, or "
                          "missed. precision = TP/(TP+FP): of the values extracted, the share right in every field · "
                          "recall = TP/(TP+FN): of the values in the papers, the share extracted right · F1 = 2PR/(P+R) · "
                          "accuracy = TP/(TP+FP+FN) (Jaccard index): of all the values involved, the share the program got right. "
                          "The report has the 95 % intervals and every error."]
        else:
            lines += ["", "Paired with the reference values: precision: of the values extracted, the share that is right · "
                          "recall: of the values in the papers, the share extracted · record: the right value for the "
                          "right material · value: the right value. The report has the 95 % intervals and every error."]
        if warnings:
            lines += ["", f"{len(warnings)} warning(s) — see the report, e.g.: {warnings[0]}"]
        self._write(f"Scores — {self.workbook.name}", "\n".join(lines))

    def _show_agreement(self, result: dict, first: Path, second: Path) -> None:
        kappa = "–" if result["kappa"] is None else f"{result['kappa']:.3f}"
        lines = [f"{first.name} and {second.name}: {result['papers']} papers done by both, {result['rows']} extracted "
                 "values judged by both.", "",
                 f"Cohen's κ of the verdicts: {kappa}   (raw agreement {_pct(result['raw_agreement'])})",
                 "κ field by field: " + "; ".join(f"{FIELD_WORDS[f]} " + ("–" if k is None else f"{k:.3f}")
                                                  for f, k in result["kappa_fields"].items()),
                 f"F1 of one reference set against the other: value level {_pct(result['value_f1'])}, record level "
                 f"{_pct(result['record_f1'])}"]
        if result["confusion"]:
            lines.append("Verdicts (first / second): "
                         + ", ".join(f"{k}: {v}" for k, v in sorted(result["confusion"].items())))
        lines += ["", "κ: 1 is full agreement, 0 no more than chance; 0.6 or more is usually read as substantial. Below "
                      "it, settle the differences together, refine the guideline, and report both."]
        self._write("Agreement of the two annotators", "\n".join(lines))

    def _show_last_scores(self) -> None:
        """The scores of the last time, when there are any: the window opens on them."""
        path = self.scores / "metrics.json"
        if not path.exists():
            self._write("No scores yet", f"For {self.workbook.name}: make the Excel file (1), check the values in it "
                                         "(2), then compute the scores (3).")
            return
        try:
            with open(path, encoding="utf-8") as f:
                self._show_scores(json.load(f))
        except (OSError, ValueError, KeyError) as error:
            logging.getLogger(__name__).debug("Could not read %s: %s", path, error)


def evaluate_button(parent: tk.Misc, source: Callable[[], str], part: str, title: str) -> ttk.Button:
    """The “Evaluate…” button of a part's window: opens the evaluation of the results folder `source()` gives."""
    def open_it() -> None:
        # Once per results folder: another job's folder (each web job has its own) opens its own evaluation, not the
        # window left open on the folder of the job chosen before.
        folder = os.path.abspath(source())
        open_once(f"evaluate:{part}:{folder}", f"Evaluate — {title}", parent,
                  lambda: EvaluationDialog(parent, folder, part, title))
    return ttk.Button(parent, text="Evaluate…", command=open_it)


_TITLES = {"local": "local articles", "web": "web articles"}


def part_of(source: "str | os.PathLike") -> str:
    """The part a results folder is of: "web" for a database of the Web scraping, "local" for any other. Its evaluation is
    then the one that part's own window opens."""
    path = Path(os.path.abspath(source))
    return "web" if path.name.startswith(_USUAL["web"]) or path.parent.name == "WebScraping" else "local"


def open_evaluation(parent: tk.Misc, source: "str | os.PathLike"):
    """The evaluation of a results folder, as the window of its part opens it."""
    folder, part = os.path.abspath(source), part_of(source)
    return open_once(f"evaluate:{part}:{folder}", f"Evaluate — {_TITLES[part]}", parent,
                     lambda: EvaluationDialog(parent, folder, part, _TITLES[part]))


def evaluate_databases_button(parent: tk.Misc, databases: Callable[[], Sequence[Path]],
                              name: Callable[[Path], str] = str) -> ttk.Button:
    """“Evaluate…” in a window that reads several databases (Classification, Ranking): opens the evaluation of the one
    ticked; of several, the one chosen in a menu, each having its own Excel file. `name`: a folder as the window shows
    it. The button carries `.choices()`, the menu of several (None: one or none)."""
    def choices() -> Optional[tk.Menu]:
        found = [folder for folder in databases() if (Path(folder) / "papers.csv").is_file()]
        if not found:
            messagebox.showinfo("Evaluate", "Tick a database that holds papers first: the evaluation checks the values "
                                            "extracted into it.", parent=parent)
        elif len(found) == 1:
            open_evaluation(parent, found[0])
        else:
            menu = tk.Menu(button, tearoff=False)
            for folder in found:
                menu.add_command(label=f"Evaluate {name(folder)}", command=lambda f=folder: open_evaluation(parent, f))
            return menu
        return None

    def open_it() -> None:
        menu = choices()
        if menu is not None:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
    button = ttk.Button(parent, text="Evaluate…", command=open_it)
    button.choices = choices
    return button
