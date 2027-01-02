# mme/app/manual.py
"""The hub's Manual, in three tabs: how to use the program and what it needs; the flow of the project, with the
commands of each step (process_flow.py); every command with all of its options.

The options are not copied here: each command is asked for its own `--help` (in a separate Python,
in the background), so the manual always says what the installed program does. The make commands
(make_commands.py) are listed when the project folder is there. tkinter is imported lazily."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]  # the folder that holds the package mme: the repository, or site-packages
_BLUE = "#1f5f99"


from mme.extraction.about import NO_CONSOLE
from mme.extraction.gui.single import once


class Command(NamedTuple):
    name: str          # how it is typed once installed: mme-local
    module: str        # the python -m form: mme.extraction
    args: Tuple[str, ...]  # its sub-command, if any: ("extract",)
    part: str          # the part of the program it belongs to
    what: str          # what it does, in a few words
    make: str          # the make shortcut, "" when there is none
    window: str = ""   # where the same is done in the windows, "" when only a terminal does it

    @property
    def python_form(self) -> str:
        return " ".join(("python -m", self.module, *self.args))


COMMANDS: List[Command] = [
    Command("mme", "mme.app.commands", (), "Every command", "every command in one: mme help, mme commands, mme <part> …",
            "make help", "☰ Manual › Commands"),
    Command("mme-gui", "mme.app", (), "The one window", "opens the main window: one button per part", "make gui",
            "the main window itself"),
    Command("mme-local", "mme.extraction", ("extract",), "1 · Local extraction",
            "reads your PDFs into a database", "make local", "1 · Local extraction › Start extraction"),
    Command("mme-local gui", "mme.extraction", ("gui",), "1 · Local extraction", "the same, in its window",
            "make local-gui", "1 · Local extraction"),
    Command("mme-dois", "mme.web.Fetch_DOIs.get_dois", (), "2 · Web scraping",
            "1 · Fetch DOIs: collects the DOIs of the topic", "make doi", "2 · Web scraping › 1 · Fetch DOIs"),
    Command("mme-web", "mme.web", ("run",), "2 · Web scraping",
            "search, review, download and extract", "make web", "2 · Web scraping › 2 · Search, 3 · Download, 4 · Extract"),
    Command("mme-web gui", "mme.web", ("gui",), "2 · Web scraping", "the same, in its window", "make web-gui",
            "2 · Web scraping"),
    Command("mme-web update", "mme.web", ("update",), "2 · Web scraping",
            "every job run before, searched for the papers published since", "make update"),
    Command("mme-web pdfs", "mme.web", ("pdfs",), "2 · Web scraping",
            "the PDFs behind a ranking, in one folder", "make source-pdfs"),
    Command("mme-web coverage", "mme.web", ("coverage",), "2 · Web scraping",
            "how far each job's papers went, and by publisher", "make coverage", "2 · Web scraping › Coverage…"),
    Command("mme-classify", "mme.classification", (), "3 · Classification",
            "sorts the materials by crystal and structure family", "make classify",
            "3 · Classification › Classify everything"),
    Command("mme-classify gui", "mme.classification", ("gui",), "3 · Classification", "the same, in its window",
            "make classify-gui", "3 · Classification"),
    Command("mme-rank", "mme.ranking", (), "4 · Ranking",
            "ranks the materials by activation energy", "make rank", "4 · Ranking › Rank"),
    Command("mme-rank gui", "mme.ranking", ("gui",), "4 · Ranking", "the same, in its window",
            "make rank-gui", "4 · Ranking"),
    Command("mme-ml-export", "mme.datasets", (), "5 · ML datasets",
            "prepares a dataset for machine learning into Ready for ML/", "make ml-export",
            "5 · ML datasets › Generate the dataset for ML"),
    Command("mme-ml-export gui", "mme.datasets", ("gui",), "5 · ML datasets", "the same, step by step in its window",
            "make ml-gui", "5 · ML datasets"),
    Command("mme-eval sheet", "mme.evaluation", ("sheet",), "Evaluation",
            "draws papers, writes the workbook to annotate", "make eval-sheet", "Evaluate… › Make the Excel file"),
    Command("mme-eval score", "mme.evaluation", ("score",), "Evaluation",
            "precision, recall, F1 against the annotations", "make eval-score", "Evaluate… › Compute the scores"),
    Command("mme-eval agree", "mme.evaluation", ("agree",), "Evaluation",
            "agreement of two annotators", "make eval-agree", "Evaluate… › Compare"),
    Command("mme-eval benchmark", "mme.evaluation", ("benchmark",), "Evaluation",
            "MME against a keyword baseline and other tools, same papers", "make eval-benchmark"),
    Command("mme-eval gold", "mme.evaluation", ("gold",), "Evaluation",
            "the annotated papers as a public gold-standard dataset", "make eval-gold"),
    Command("mme-eval reference", "mme.evaluation", ("reference",), "Evaluation",
            "recall against curated databases (OBELiX, Liverpool)", "make eval-reference"),
]


def terminal_only() -> List[Command]:
    """The commands no window runs: the main window says so when it opens, the Commands tab explains them."""
    return [command for command in COMMANDS if not command.window]


TERMINAL_TITLE = "Only in a terminal"
TERMINAL_TEXT = ("The windows do nearly everything else. Open a terminal, type the command, and add --help for its options; each one "
                 "is explained further down. A few options of the other commands (such as mme-rank --bootstrap or "
                 "mme-eval score --predictions) and the make commands of the source code are for a terminal too.")

# How to use the program and what it needs. "§ " heading, "• " bullet, "    - " sub-point, "$ " a command to type,
# blank line a gap.
GUIDE = """
§ What this program does
MoukhlijMatExtract reads scientific papers on solid-state electrolytes, pulls out their data
(activation energies, conductivities, diffusion coefficients, …), ranks the materials and classifies
them by structure. It has five parts; run them in order.

§ What it needs
Everything the program needs is installed with it. Two files come by themselves, once, when they are first needed:
• The language model — ties each value to its material. The first extraction downloads it (13 MB).
• What reads scanned pages — downloaded at the first scanned page (4 MB). If this computer has the program Tesseract, that one
  reads them instead, a little better.
One thing is yours to enter:
• API keys — one per website, nearly all free. Enter them with the “API keys…” button of “Good to know” or of the Web
  scraping window. Without any key the open sources still work, but fewer papers are found and downloaded.

§ How to use it — the five steps
Steps 1 and 2 build the database; step 3 classifies it; steps 4 and 5 use the classes. Everything is saved in the folder
MoukhlijMatExtract of your home folder (~/MoukhlijMatExtract), whatever folder you start from.

• 1 · Local extraction — put your own PDFs in  ~/MoukhlijMatExtract/LocalExtraction/papers/ , then
  open this part. It reads them into a database at  LocalExtraction/local_output/ .
• 2 · Web scraping — find papers in the open sources (OpenAlex, arXiv, Crossref and dozens more):
    - 1 · Fetch DOIs — collects the DOIs of the topic from every search source of the job and saves them.
    - 2 · Search — searches with the saved keywords and the saved DOIs, and proposes the papers worth
      reading; review them in the table.
    - 3 · Download — fetches the legal open-access copy of each paper kept (Unpaywall, arXiv, PubMed
      Central, …) into  WebScraping/papers/downloaded papers/ .
    - 4 · Extract — reads them into a database at  WebScraping/web_output/ .
    - “Search settings…” changes what it looks for (searches, years, sources, words).
    - The button Options “Must see” ▾ opens the rest: the steps made to follow one another, how many papers to download, the
      results folder, Check setup, Delete outputs…. Look at them before you start: a small window says so
      each time, until you tick “Don't show this message again”. A line says which options are on.
• 3 · Classification — sorts the materials by crystal family (NASICON, garnet, …) and by structure
  family (oxide, sulfide, halide, …), one folder per class in  Classification/by_property/ ; “By property”
  then splits each family by property, mobile ion, transport component and origin. The extraction does not
  know the family of every material: run it before ranking and the ML datasets, which take each material's
  family from it (they say when it is missing or older than the databases).
• 4 · Ranking — ranks the materials by activation energy (the lowest first) or by ionic conductivity
  at room temperature (the highest first): Superionic, Performant, Acceptable or Rejected — one
  ranking for each mobile ion (Li+, Na+, …) and each transport component (bulk, grain boundary,
  total), never mixed. Each is written to its own folder in  SelectingTopMaterial/results/<ion>/
  (results_ionic_conductivity/ by conductivity).
• 5 · ML datasets — prepares datasets for machine learning, step by step: the family, the property,
  the transport component, measured or computed, the filters, then “Generate the dataset for ML”.
  They are written into  Ready for ML/ , one per mobile ion (…_Li, …_Na) or, if you choose so, one
  with all the ions (…_all_ions): one row per material, every value with its sentence and page, what
  was left out and why, and a datasheet.

§ Checking the values
• The Verify tab of windows 1 and 2 shows each value with its sentence, beside the page it was read from: say whether
  it is correct (c), wrong (w), or correct it (e). The ranking follows your checks.
• “AI opinion…” in that tab is optional and off: an AI model on this computer says whether it agrees with a value.
  It needs the free program Ollama (ollama.com) and a model of 3 to 20 GB; the window says which ones this
  computer can run. It never changes your data.

§ Where your files go
Everything lands in  ~/MoukhlijMatExtract , the main results folder:  LocalExtraction/ ,
WebScraping/ ,  SelectingTopMaterial/results/  and  Classification/ . The button under the title
makes it (“Create the main results folder”) and then opens it (“Open the main results folder”);
opening a part makes it too. Every table names its articles (a title column).

§ Seeing every result
• “Results…”, next to each part here, opens every table of that part: the papers, the materials,
  each transport quantity, every property, the methods, the rankings, the classes — searchable and
  sortable, with every cell of the chosen row.

§ When a step ends
• A window opens with its result: done, with problems, or nothing new; the numbers; the main findings
  with their articles; and buttons for the next step. Steps that follow one another share it, a tab each.
  Once it is closed, the same result stays above the tables of the step's window.
• After a search, ended or stopped: the new articles found, accepted and refused, and why. After a download: the
  articles downloaded, those that were not and why, and those not tried yet.
• “⏱ Progress details” gives the result in short too: the numbers and the first findings, or why it failed.
• Pause holds a running step (what is under way finishes first); Resume goes on. Stop ends it;
  the next run goes on where it stopped.
• No internet? The step says so and waits for the connection to come back, then goes on by itself.
• Work already done is skipped and said so (“Already extracted”, “Already ranked”, …): running a part
  again only does what is new.
• “Delete outputs…”, next to each part here and in each window, starts a part over. The files go to
  the Trash; your own PDFs, the search settings and the API keys are never deleted.

§ Good to know
• The “Project flow” tab of this window draws the whole project, step by step, with the commands of each step; the
  “Commands” tab explains every command with all its options, to run each part from a terminal. A few have no window:
  that tab lists them first.
• Web scraping fetches legal open-access copies only, and follows each site's robots.txt.
• macOS: when the main window opens, it offers to add MoukhlijMatExtract to the Dock (one click to start it, with
  its own name and icon). Declined? mme-gui --install-app makes the app, to open from Applications or drag to
  the Dock.
• “‹ Back to the main window”, at the top left of each window (⌘[ on macOS, Alt+← elsewhere), brings you
  back here; while a step runs it asks first, and keeps what the step has finished.
• The website shows how to use the program step by step and gives an overview of the project:
  the “Project Website” button at the bottom of every window opens it.
"""

# The commands, in the same marks.
START = """
§ Start here
• Installed with pip (the README gives the command), the commands work from any folder (on Windows, as
  .venv\\Scripts\\mme-gui, from the folder that holds .venv):
$ mme gui                                the main window
$ mme help                               every command at a glance
• mme-gui is the same as mme gui, mme-local as mme local, and so on. Every part runs from the terminal, with the
  commands below.
• With the source code, they run inside the project's venv. Open a terminal in the project folder, then:
$ source .venv/bin/activate              (Windows: .venv\\Scripts\\activate)
• Each mme-* command has a python -m form that works without installing the project
  (mme-local = python -m mme.extraction extract), and a make shortcut (make local).
• Any command followed by --help prints the options listed in this manual.
• Folders you give are relative to ~/MoukhlijMatExtract, where everything is saved.
• Stop a command with Ctrl-C: what is done is kept, and the next run goes on from there.

§ Typical runs
$ mme-local                              read the PDFs of LocalExtraction/papers
$ mme-local --input ~/Downloads/pdfs     read the PDFs of another folder
$ mme-dois --count 500                   1 · Fetch DOIs: add 500 new DOIs to the list
$ mme-web                                2 · Search (keywords + saved DOIs), then stop for your review
$ mme-web --stage fetch --limit 50       after the review: download 50 approved papers, extract them
$ mme-web --dois                         only the saved DOIs: check, download, extract
$ mme-web --check                        test the network, the API keys and the folders
$ mme-web --job configs/cathode/cathode.yaml --output WebScraping/web_output_cathode     the same for cathodes
$ mme-web --job configs/anode/anode.yaml --output WebScraping/web_output_anode         … and for anodes
$ mme-local --domain cathode --input ~/pdfs/cathodes --output LocalExtraction/output_cathode
$ mme-rank --component bulk --element Li --top 20
$ mme-rank --kind arrhenius --origin experimental --attribution this-work     one kind of energy, measured
$ mme-rank --domain cathode --source WebScraping/web_output_cathode            a cathode database
$ mme-classify --force                   classify again even when nothing changed
$ mme-eval sheet --papers 60             draw 60 papers to annotate (accuracy of the extraction)
$ mme-eval score                         precision, recall, F1 from the annotated workbook
$ mme-eval benchmark --tool CDE=cde.csv  MME against a keyword baseline and another tool, side by side
$ mme commands                           every option of every command (docs/COMMANDS.md)
"""


def paragraphs(block: str) -> List[str]:
    """The marked lines of a text, each whole: a line broken where it is written here goes back to the one it continues,
    for the window to wrap it at its own width."""
    whole: List[str] = []
    for line in block.strip("\n").splitlines():
        starts = not line.strip() or line.startswith(("§ ", "• ", "$ ", "    - "))
        before = whole[-1] if whole else ""
        plain = not line.startswith("  ")  # a paragraph goes on with a line of its own kind only
        if starts or not before.strip() or before.startswith(("§ ", "$ ")) or plain and before.startswith(("• ", "    - ")):
            whole.append(line)
        else:
            whole[-1] = f"{before} {line.strip()}"
    return whole


def overview() -> List[str]:
    """The "every command at a glance" table, as fixed-width lines."""
    rows = [("Command", "Same as", "make", "What it does")]
    rows += [(c.name, c.python_form, c.make or "–", c.what) for c in COMMANDS]
    widths = [max(len(row[i]) for row in rows) for i in range(3)]
    lines = []
    for n, row in enumerate(rows):
        lines.append("   ".join(cell.ljust(w) for cell, w in zip(row, widths)) + "   " + row[3])
        if n == 0:
            lines.append("   ".join("─" * w for w in widths) + "   " + "─" * len(row[3]))
    return lines


def make_lines(root: Path = ROOT) -> List[str]:
    """The lines `make help` prints, read from the Makefile; [] when there is no Makefile (installed
    with pip, without the project folder)."""
    try:
        text = (root / "Makefile").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    lines: List[str] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("help:"):
            inside = True
            continue
        if not inside:
            continue
        if not line.startswith("\t"):
            break
        found = re.match(r'\t@echo "(.*)"\s*$', line)
        if found and "$(" not in found.group(1):  # the line naming the venv's python is left out
            lines.append(found.group(1).replace('\\"', '"'))
    while lines and not lines[0].strip():
        lines.pop(0)
    return lines


# ---- the options of each command, from its own --help ------------------------------------------------

_HELP: Dict[Tuple[str, Tuple[str, ...]], str] = {}  # read once per session
_HELP_LOCK = threading.Lock()
_POOL: Optional[ThreadPoolExecutor] = None


def help_text(command: Command, timeout: float = 90) -> Tuple[bool, str]:
    """(True, the --help of `command`) or (False, why it could not be read). Runs it in a separate
    Python, so nothing of the command (folders, logging, Tk) touches this one."""
    key = (command.module, command.args)
    with _HELP_LOCK:
        if key in _HELP:
            return True, _HELP[key]
    env = dict(os.environ, COLUMNS="100", NO_COLOR="1", PYTHONIOENCODING="utf-8",
               MME_AS_COMMAND="1")  # each help names its mme-* command, as a user types it
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(ROOT), os.environ.get("PYTHONPATH", "")) if p)
    try:
        done = subprocess.run([sys.executable, "-P", "-m", command.module, *command.args, "--help"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=env, cwd=str(ROOT), stdin=subprocess.DEVNULL, **NO_CONSOLE)
    except subprocess.TimeoutExpired:
        return False, f"It did not answer within {timeout:.0f} s."
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"It could not be started: {error}"
    text = done.stdout.strip("\n")
    if done.returncode != 0 or not text:
        tail = "\n".join(done.stderr.strip().splitlines()[-6:])
        return False, f"It ended with code {done.returncode}." + (f"\n{tail}" if tail else "")
    with _HELP_LOCK:
        _HELP[key] = text
    return True, text


def read_all() -> Dict[Command, Future]:
    """Starts reading every command's --help in the background; one future per command."""
    global _POOL
    if _POOL is None:
        _POOL = ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 2), thread_name_prefix="mme-manual")
    return {command: _POOL.submit(help_text, command) for command in COMMANDS}


# ---- the window ----------------------------------------------------------------------------------------

def mono(size: int, weight: str = "normal") -> tuple:
    """The platform's fixed-width font (Menlo, Consolas, DejaVu Sans Mono, …). ("TkFixedFont", 11) would
    not do: Tk reads it as a family that does not exist and falls back to a proportional font."""
    from tkinter import font
    return (font.nametofont("TkFixedFont").actual("family"), size, weight)


class TextTab:
    """A tab of text with its sections listed on the left and a “Find” line above: every match lit, Next (or Enter)
    goes from one to the next."""

    def __init__(self, parent):
        import tkinter as tk
        from tkinter import ttk

        from mme.extraction.gui import theme
        colours = theme.palette(parent)
        top = ttk.Frame(parent, padding=(0, 4, 0, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Find:").pack(side="left")
        self.query = tk.StringVar(master=parent)
        self.entry = ttk.Entry(top, textvariable=self.query, width=34)
        self.entry.pack(side="left", padx=(6, 6))
        ttk.Button(top, text="Next", command=self.find_next).pack(side="left")
        self.found = ttk.Label(top, style="Muted.TLabel")
        self.found.pack(side="left", padx=10)
        self.status = ttk.Label(top, style="Muted.TLabel")
        self.status.pack(side="right")

        panes = ttk.PanedWindow(parent, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes)
        self.sections = tk.Listbox(left, activestyle="none", exportselection=False, borderwidth=0, highlightthickness=0,
                                   font=("TkDefaultFont", 12), width=26, background=colours["stripe"],
                                   foreground=colours["ink"], selectbackground=colours["selected"],
                                   selectforeground=colours["ink"])
        self.sections.pack(fill="both", expand=True)
        panes.add(left, weight=0)
        right = ttk.Frame(panes)
        self.text = text = tk.Text(right, wrap="word", padx=10, pady=4, relief="flat", font=("TkDefaultFont", 11),
                                   background=colours["card"], foreground=colours["ink"], undo=False,
                                   highlightthickness=0)
        bar = ttk.Scrollbar(right, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        panes.add(right, weight=1)

        ink, quiet, accent, garnet = colours["ink"], colours["muted"], colours["accent"], colours["garnet"]
        text.tag_configure("h", font=("TkDefaultFont", 15, "bold"), foreground=accent, spacing1=16, spacing3=6)
        text.tag_configure("h2", font=("TkDefaultFont", 12, "bold"), foreground=ink, spacing1=12, spacing3=2)
        text.tag_configure("cmdhead", font=mono(13, "bold"), foreground=accent, spacing1=18, spacing3=2)
        text.tag_configure("target", font=mono(12, "bold"), foreground=ink, lmargin1=18, spacing1=10)
        text.tag_configure("note", foreground=quiet, spacing3=6)
        text.tag_configure("bullet", lmargin1=18, lmargin2=34, spacing3=2)
        text.tag_configure("cont", lmargin1=34, lmargin2=34, spacing3=2)
        text.tag_configure("sub", lmargin1=42, lmargin2=58, foreground=quiet, spacing3=2)
        text.tag_configure("cmd", font=mono(11), foreground=garnet, lmargin1=34, lmargin2=34, spacing1=1, spacing3=1)
        text.tag_configure("fixed", font=mono(11), lmargin1=18, lmargin2=18, wrap="none")
        text.tag_configure("pending", foreground=quiet, lmargin1=18, font=("TkDefaultFont", 11, "italic"))
        text.tag_configure("error", foreground=garnet, lmargin1=18, lmargin2=18)
        text.tag_configure("found", background="#ffe58a", foreground="#1f2328")
        text.tag_configure("current", background="#ffb84d", foreground="#1f2328")

        self.marks: List[str] = []  # the mark of each section listed, in the text
        self.sections.bind("<<ListboxSelect>>", self._go_to)
        self.query.trace_add("write", lambda *a: self.highlight())
        self.entry.bind("<Return>", self.find_next)

    def heading(self, title: str, tag: str = "h", listed: Optional[str] = None) -> None:
        mark = f"section{len(self.marks)}"
        self.text.mark_set(mark, "end-1c")
        self.text.mark_gravity(mark, "left")
        self.text.insert("end", title + "\n", tag)
        self.marks.append(mark)
        self.sections.insert("end", listed or title)

    def write(self, words: str, *tags: str) -> None:
        self.text.insert("end", words + "\n", tags)

    def write_marked(self, block: str) -> None:
        for line in paragraphs(block):
            if line.startswith("§ "):
                self.heading(line[2:])
            elif line.startswith("$ "):
                self.write(line[2:], "cmd")
            elif line.startswith("• "):
                self.write(line, "bullet")
            elif line.startswith("    - "):
                self.write("– " + line[6:], "sub")
            else:
                self.write(line)

    def _go_to(self, event=None) -> None:
        chosen = self.sections.curselection()
        if chosen:
            self.text.see("end")  # so the heading lands at the top, not just in view
            self.text.see(self.marks[chosen[0]])

    def highlight(self) -> int:
        import tkinter as tk
        text = self.text
        text.tag_remove("found", "1.0", "end")
        text.tag_remove("current", "1.0", "end")
        words = self.query.get().strip()
        if not words:
            self.found.configure(text="")
            return 0
        count, start, length = 0, "1.0", tk.IntVar(master=text)
        while True:
            at = text.search(words, start, "end", nocase=True, count=length)
            if not at or not length.get():
                break
            text.tag_add("found", at, f"{at}+{length.get()}c")
            start = f"{at}+{length.get()}c"
            count += 1
        self.found.configure(text=f"{count} found" if count else "not found")
        return count

    def find_next(self, event=None) -> None:
        if not self.highlight_kept():
            return
        text = self.text
        current = text.tag_ranges("current")
        after = current[1] if current else text.index("@0,0")
        hit = text.tag_nextrange("found", after) or text.tag_nextrange("found", "1.0")
        text.tag_remove("current", "1.0", "end")
        text.tag_add("current", *hit)
        text.see(hit[0])

    def highlight_kept(self) -> bool:
        """Whether a match is lit (the match under way is kept: Next goes on from it)."""
        return bool(self.text.tag_ranges("found")) or bool(self.highlight())


@once("manual", "The Manual")
def open_manual(parent) -> "object":
    """The Manual window: what is fixed is shown at once, each command's options as they come."""
    import tkinter as tk
    from tkinter import ttk

    from mme.extraction.gui import design, layout, theme

    from .process_flow import FlowView

    win = tk.Toplevel(parent)
    win.title("MoukhlijMatExtract · Manual")
    layout.place(win, (1320, 880), (900, 560), parent=parent)
    theme.apply(win)
    design.header(win, "Manual", "how to use the program, the flow of the project, every command",
                  flow=False)
    footer = ttk.Frame(win, padding=(layout.EDGE, 4))
    tabs = ttk.Notebook(win, padding=layout.BOOK)
    tabs.pack(fill="both", expand=True)
    footer.pack(fill="x")

    pages = {}
    for key, title in (("guide", "How to use it"), ("flow", "Project flow"), ("commands", "Commands")):
        pages[key] = ttk.Frame(tabs, padding=(0, 2, 0, 0) if key == "flow" else 0)
        tabs.add(pages[key], text=f"  {title}  ")

    # ---- how to use it, and what it needs
    guide = TextTab(pages["guide"])
    guide.write_marked(GUIDE)
    guide.text.configure(state="disabled")

    # ---- the flow of the project, the commands of each step
    flow = FlowView(pages["flow"])

    # ---- every command, its options, the make commands
    tab = TextTab(pages["commands"])
    text = tab.text
    tab.heading(TERMINAL_TITLE)
    tab.write(TERMINAL_TEXT, "note")
    for command in terminal_only():
        tab.write(command.name, "target")
        tab.write(f"{command.what[:1].upper()}{command.what[1:]}.", "cont")
    tab.write_marked(START)
    tab.heading("Every command at a glance")
    tab.write("\n".join(overview()), "fixed")
    if make_lines():
        from .make_commands import COMMANDS as MAKE, STAGES
        tab.heading("make commands")
        tab.write("From the project folder (where the Makefile is). Options go as NAME=value: "
                  "make local INPUT=~/pdfs WORKERS=8", "note")
        for key, title, about, *_ in STAGES:
            tab.heading(title, "h2", listed=f"   {title}")
            tab.write(about, "note")
            for command in MAKE:
                if command.stage == key:
                    tab.write(f"make {command.target}", "target")
                    tab.write(command.what, "cont")
                    tab.write(f"Why: {command.why}", "cont")
                    if command.installed:
                        tab.write(f"Installed with pip: {command.installed}", "cont")
                    if command.options:
                        tab.write(f"Options: {command.options}", "cont")
                    if command.command != f"make {command.target}":
                        tab.write(command.command, "cmd")
    tab.heading("All the options", listed="All the options:")
    tab.write("Every command with all its options — each one below is the command's own --help.", "note")

    futures = read_all()
    pending: Dict[Command, str] = {}
    for n, command in enumerate(COMMANDS):
        tab.heading(command.name, "cmdhead", listed=f"   {command.name}")
        also = f"{command.part} — {command.what}.   Same as: {command.python_form}"
        if command.make:
            also += f"   ·   make: {command.make}"
        tab.write(also, "note")
        tab.write(f"In the windows: {command.window}" if command.window else "Only in a terminal: no window does it.", "note")
        tag = f"wait{n}"
        tab.write("Reading its options…", "pending", tag)
        pending[command] = tag
    text.insert("end", "\n")
    text.configure(state="disabled")

    def fill(command: Command, ok: bool, body: str) -> None:
        tag = pending.pop(command)
        ranges = text.tag_ranges(tag)
        if not ranges:
            return
        text.configure(state="normal")
        start = ranges[0]
        text.delete(start, ranges[1])
        if ok:
            text.insert(start, body + "\n", "fixed")
        else:
            text.insert(start, f"Its options could not be read here. {body}\n"
                               f"In a terminal: {command.name} --help\n", "error")
        text.configure(state="disabled")
        if tab.query.get().strip():
            tab.highlight()

    def poll() -> None:
        if not win.winfo_exists():
            return
        for command in list(pending):
            future = futures[command]
            if future.done():
                try:
                    ok, body = future.result()
                except Exception as error:  # never leave a section waiting
                    ok, body = False, str(error)
                fill(command, ok, body)
        left_over = len(pending)
        tab.status.configure(text=f"Reading the options of {left_over} command{'s' if left_over != 1 else ''}…"
                             if left_over else f"{len(COMMANDS)} commands")
        if left_over:
            win.after(100, poll)

    def find(event=None) -> str:
        shown = {str(pages["guide"]): guide, str(pages["commands"]): tab}.get(str(tabs.select()))
        if shown is None:  # the flow has no text to look in: the commands do
            tabs.select(pages["commands"])
            shown = tab
        shown.entry.focus_set()
        return "break"

    win.bind("<Command-f>" if sys.platform == "darwin" else "<Control-f>", find)
    win.bind("<Escape>", lambda event: design.go_back(win))

    def copy_all() -> None:
        shown = guide if str(tabs.select()) == str(pages["guide"]) else tab
        win.clipboard_clear()
        win.clipboard_append(shown.text.get("1.0", "end-1c"))
        shown.status.configure(text="The whole text is copied.")

    copy_button = ttk.Button(footer, text="Copy the text", command=copy_all)
    copy_button.pack(side="right")
    tabs.bind("<<NotebookTabChanged>>", lambda event: copy_button.configure(
        state="disabled" if str(tabs.select()) == str(pages["flow"]) else "normal"))
    ttk.Label(footer, style="Muted.TLabel",
              text="Any command followed by --help prints its options in a terminal.").pack(side="left")
    design.website_line(win)

    win.tabs, win.guide_text, win.flow, win.manual_text = tabs, guide.text, flow, text  # hooks for the tests
    win.manual_pending, win.find_entry = pending, tab.entry
    win.show_commands = lambda: tabs.select(pages["commands"])  # what the first message of the main window opens
    poll()
    return win


def add_manual_button(parent, root):
    """The blue “Manual” button of the main window. `widget.open()` opens the manual (the tests use it)."""
    import tkinter as tk

    button = tk.Label(parent, text="☰ Manual", cursor="hand2", font=("TkDefaultFont", 11, "bold"), fg="white",
                      background=_BLUE, padx=12, pady=4, relief="raised", bd=1)

    def open_it(event=None):
        return open_manual(root)

    button.bind("<Button-1>", open_it)
    button.open = open_it
    from mme.extraction.gui.theme import label_hover
    label_hover(button, lambda: _BLUE)
    return button
