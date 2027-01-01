# mme/app/process_flow.py
"""“Process flow”: the whole of MoukhlijMatExtract from scratch, as the windows show it — set up once, build the
database (your own PDFs, or the literature from the web: Fetch DOIs → Search → review → Download → Extract), use it
(check values by hand, rank, classify, ML datasets), measure the accuracy, share it. Each step names the window and
the button, and the commands that do the same in a terminal: `mme …` once installed with pip, `make …` in the folder of
the source code; the step of the window it was opened from is
marked “You are here”.

Every window with a header band has the floating “⇄ Flow” button (design.header calls `add_flow_button`): a click
opens this window, a drag moves the button out of the way. A click on a step says what it is, why it matters and
where to click, with its commands to copy; the steps of the five parts can be opened from there. The Manual has the same
flow in a tab of its own (FlowView)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from mme.extraction.gui.single import once

from .make_commands import BY_TARGET

COLUMN_X, BOX_W, WIDTH = (30, 245, 460, 675), 195, 900  # the four columns of boxes

# (key, title, purpose, colour light, colour dark) — the stages of the make commands, in the same colours.
STAGES = (
    ("start", "1 · Start", "Once: install, check it works, create the main folder.", "#2a78d6", "#3987e5"),
    ("build", "2 · Build the database", "Papers into tables: your own PDFs, or legal copies found on the web.",
     "#eb6834", "#d95926"),
    ("use", "3 · Use the database", "Check values by hand, rank the materials, classify them, datasets for ML.",
     "#1baf7a", "#199e70"),
    ("measure", "4 · Measure the accuracy", "How right is the extraction? Annotate a sample, score, compare.",
     "#6250d6", "#9085e9"),
    ("share", "5 · Share and publish", "The dataset on Zenodo; every table and figure of the article.",
     "#e34948", "#e66767"),
    ("care", "Look after the project", "Any time: the documents, the versions, tidying, the help of each command.",
     "#6b7280", "#9ba3ad"),
)
STAGE = {key: (title, about, light, dark) for key, title, about, light, dark in STAGES}


@dataclass(frozen=True)
class Step:
    key: str
    stage: str
    title: str
    where: str          # the window › the button (or the terminal)
    what: str
    why: str
    opens: str = ""     # a part the window can open: local, web, rank, classify, ml
    make: Tuple[str, ...] = ()  # its make commands (make_commands.py), the main one first
    pip: Tuple[Tuple[str, str], ...] = ()  # more commands of the installed program: (command, what it does)

    @property
    def installed(self) -> Tuple[Tuple[str, str], ...]:
        """Its commands once the program is installed with pip, the main one first, each with what it does."""
        return self.pip + tuple((BY_TARGET[t].installed, BY_TARGET[t].what) for t in self.make if BY_TARGET[t].installed)

    @property
    def main_command(self) -> str:
        return self.installed[0][0] if self.installed else f"make {self.make[0]}"


# The program as pip installs it: the author's repository, in one file.
PACKAGE = "https://github.com/YounesMoukhlij/MoukhlijMatExtract/archive/refs/heads/main.zip"

STEPS: Tuple[Step, ...] = (
    Step("install", "start", "Install the program", "Terminal, once",
         "Installs the program with everything it needs, then the English language model.",
         "Done once per computer. With the source code instead, make install does both; make install-locked "
         "installs the exact versions used for published results.",
         make=("install", "install-locked"),
         pip=((f"pip install {PACKAGE}", "Installs the program and its mme commands (Python 3.11 to 3.13)."),
              ("python -m spacy download en_core_web_sm", "The language model, once: it ties each value to its material."),
              (f"pip install --upgrade --force-reinstall --no-deps {PACKAGE}", "Later: brings the program up to date."))),
    Step("check", "start", "Check it works", "Terminal, if you like",
         "Says the version installed. With the source code: runs the worked example, two open-access papers through "
         "every step, with the values expected.",
         "A version printed means the program is installed; the example shows that it gives the right values.",
         make=("demo", "test", "hooks"),
         pip=(("mme --version", "Prints the version: the program is installed and answers."),
              ("mme help", "Every command at a glance, with the typical runs."))),
    Step("folder", "start", "Create the main folder", "Main window › Create the main results folder",
         "Makes ~/MoukhlijMatExtract with its job files (configs/) and the documents.",
         "Every part reads and writes there, so they find each other's results.",
         pip=(("mme gui", "Opens the main window: its button makes the folder. Any part run from a terminal makes it too."),)),
    Step("hub", "start", "The main window", "The Dock icon, or a terminal",
         "One button per part, with the status of each and its results.",
         "Where every step starts; “‹ Back” in each window comes back here.",
         make=("gui", "app")),
    Step("local", "build", "① Local extraction", "Main window › 1 · Local extraction",
         "Reads the PDFs you put in LocalExtraction/papers and extracts their materials and values.",
         "When you already have the papers: put them in the folder and press Start. Only new PDFs are read again.",
         "local",
         make=("local", "local-gui", "local-rebuild", "reread", "local-cathode", "local-anode")),
    Step("job", "build", "Choose a job", "Web scraping › Job file · Search settings… · API keys…",
         "The job: the keywords, the years, the sources to search; your API keys for the publishers.",
         "One job per topic (garnet, NASICON …), each with its own papers and its own database.", "web",
         make=("web-check", "web-gui")),
    Step("dois", "build", "1 · Fetch DOIs", "Web scraping › 1 · Fetch DOIs",
         "Asks every search source of the job (OpenAlex, Crossref, OSTI, HAL, …) for the DOIs of its keywords.",
         "Builds the list of papers to retrieve before anything is downloaded.", "web",
         make=("doi",)),
    Step("search", "build", "2 · Search", "Web scraping › 2 · Search",
         "Searches with the saved keywords and DOIs, completes each paper's record and abstract, scores it.",
         "Finds the papers on the topic and proposes those worth downloading.", "web",
         make=("web", "web-dois", "web-cathode", "web-anode", "update")),
    Step("review", "build", "Review the candidates", "Web scraping › Candidates tab › ✓ Yes / ✗ No",
         "The papers proposed, best first: keep or drop them.",
         "You decide what is downloaded; the program learns from your choices.", "web",
         pip=(("mme web gui", "The Web scraping window: its Candidates tab. Without a window: mme web writes the list to "
               "candidates.csv, in the job's folder of papers; write yes or no there, then run mme web --stage fetch."),)),
    Step("download", "build", "3 · Download", "Web scraping › 3 · Download (then Options › “Get the rest with my browser…”)",
         "Downloads the legal copies: open access, and the publishers' services with your keys.",
         "Legal sources only; what has no free copy goes to a list for you to get by hand.", "web",
         make=("web-fetch", "coverage", "source-pdfs")),
    Step("extract", "build", "4 · Extract", "Web scraping › 4 · Extract",
         "Extracts the downloaded PDFs into the job's database (web_output_<job>).",
         "The same extraction as for your own PDFs, page and sentence recorded for each value.", "web",
         make=("web-extract",)),
    Step("verify", "use", "Check values by hand", "Local or Web window › Verify tab",
         "Marks extracted activation energies correct, corrected or wrong.",
         "Optional, and worth it: the ranking and the ML datasets apply your checks.", "local",
         pip=(("mme local gui", "The Local extraction window: its Verify tab, for the values of your own PDFs."),
              ("mme web gui", "The Web scraping window: its Verify tab, for the values of the papers from the web."))),
    Step("classify", "use", "③ Classification", "Main window › 3 · Classification › ▶ Classify everything",
         "Sorts the materials by crystal family and chemical family, then by property, mobile ion, type and origin.",
         "Compare like with like; it makes the families the ranking and the ML datasets use.", "classify",
         make=("classify", "classify-gui")),
    Step("rank", "use", "④ Ranking", "Main window › 4 · Ranking › Rank",
         "Ranks the materials by activation energy or ionic conductivity, one ranking per mobile ion and transport "
         "component.",
         "The best candidates in the database, with the evidence behind each rank.", "rank",
         make=("rank", "rank-gui", "rank-cathode", "rank-anode")),
    Step("ml", "use", "⑤ ML datasets", "Main window › 5 · ML datasets",
         "Family → property → type → origin → filters → Generate: a clean dataset in “Ready for ML”.",
         "Comparable values, each measurement counted once, with a datasheet.", "ml",
         make=("ml-export", "ml-gui")),
    Step("evaluate", "measure", "Evaluate…", "Local, Web, Classification or Ranking window: Evaluate… › Make the Excel file",
         "Draws papers at random and writes the workbook to annotate.",
         "A journal will ask how often the extraction is right: this is where it starts.", "web",
         make=("eval-sheet", "eval-reference")),
    Step("score", "measure", "Compute the scores", "Evaluate… › Compute the scores",
         "Precision, recall and F1 with 95 % intervals, from the papers you annotated.",
         "The accuracy figure of the article — measured again after each change of the program.", "web",
         make=("eval-score", "eval-agree")),
    Step("benchmark", "measure", "Benchmark · gold standard", "Terminal",
         "MME against a keyword baseline and other tools; the annotated papers as a public dataset.",
         "Shows it beats simpler methods, and gives others a reference set to cite.",
         make=("eval-benchmark", "eval-gold")),
    Step("paper", "share", "Every table and figure", "Terminal, with the source code",
         "Makes the article's tables and figures again from the data, the environment recorded.",
         "Reproducibility: a reviewer runs one command and gets your numbers.",
         make=("paper",)),
    Step("documents", "care", "Documents and versions", "Terminal",
         "Writes the reference documents again, freezes the package versions, tidies up, says the version.",
         "After a change to the program: its documents and its environment stay exact.",
         make=("commands", "dictionary", "lock", "manual", "version", "clean", "help")),
    Step("helps", "care", "The help of each command", "Terminal",
         "Prints every option of one command, as its --help does. The Manual shows the same, all together.",
         "To see what a command can do before running it.",
         make=("gui-help", "local-help", "local-gui-help", "web-help", "web-gui-help", "doi-help", "rank-help",
               "rank-gui-help", "classify-help", "classify-gui-help", "eval-help", "mme-help")),
)
BY_KEY: Dict[str, Step] = {s.key: s for s in STEPS}

BOX_H = 96
NODES: Dict[str, Tuple[int, int]] = {
    "install": (0, 70), "check": (1, 70), "folder": (2, 70), "hub": (3, 70),
    "local": (0, 310), "job": (1, 310), "dois": (2, 310), "search": (3, 310),
    "review": (1, 450), "download": (2, 450), "extract": (3, 450),
    "verify": (0, 740), "classify": (1, 740), "rank": (2, 740), "ml": (3, 740),
    "evaluate": (0, 926), "score": (2, 926), "benchmark": (3, 926),
    "paper": (2, 1112),
    "documents": (0, 1298), "helps": (1, 1298),
}
PLACES: Dict[str, Tuple[int, int, int, str, str]] = {
    "database": (0, 3, 592, "Your database",
                 "LocalExtraction/local_output · WebScraping/web_output_<job> — see it with “Results…”"),
    "annotate": (1, 1, 926, "You annotate", "correct / partly / wrong, and the values missed"),
    "article": (3, 3, 1112, "The article", "every number reproducible"),
}
PLACE_H = 62
EDGES: Tuple[Tuple[str, str], ...] = (
    ("install", "check"), ("check", "folder"), ("folder", "hub"),
    ("hub", "local"), ("hub", "job"), ("job", "dois"), ("dois", "search"), ("search", "review"),
    ("review", "download"), ("download", "extract"),
    ("local", "database"), ("extract", "database"),
    ("database", "verify"), ("database", "classify"), ("classify", "rank"), ("classify", "ml"),
    ("evaluate", "annotate"), ("annotate", "score"), ("score", "benchmark"),
    ("paper", "article"),
)
LANES = (("start", 22, 190), ("build", 208, 674), ("use", 692, 860), ("measure", 878, 1046), ("share", 1064, 1232),
         ("care", 1250, 1418))
HEIGHT = 1432

# The window a flow is opened from (its header's title) → the steps it does: “You are here”.
HERE: Dict[str, Tuple[str, ...]] = {
    "MoukhlijMatExtract (MME)": ("hub",),
    "Local extraction": ("local", "verify", "evaluate"),
    "Web scraping": ("job", "dois", "search", "review", "download", "extract"),
    "Ranking the materials": ("rank",),
    "Classification": ("classify",),
    "Classification flow": ("classify",),
    "ML datasets": ("ml",),
}


def fits(text: str, font: tuple, width: int) -> bool:
    from tkinter import font as tkfont
    return tkfont.Font(font=font).measure(text) <= width


def fitted_font(text: str, width: int, size: int, family: str = "", smallest: int = 9) -> tuple:
    """A font for `text` no wider than `width`: `size`, or smaller where this system's font is wider. Bold, or the
    `family` given."""
    def font(points: int) -> tuple:
        return (family, points) if family else ("TkDefaultFont", points, "bold")
    while size > smallest and not fits(text, font(size), width):
        size -= 1
    return font(size)


def here_of(title: str) -> Tuple[str, ...]:
    return HERE.get(title, ())


def _rounded(canvas, x1, y1, x2, y2, r, **options):
    points = (x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2,
              x1, y2 - r, x1, y1 + r, x1, y1)
    return canvas.create_polygon(points, smooth=True, splinesteps=12, **options)


def ink_on(colour: str) -> str:
    """White or near-black, whichever reads better on this background (WCAG contrast)."""
    colour = colour.lstrip("#")
    channels = [int(colour[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    light = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    return "#ffffff" if (1.05 / (light + 0.05)) >= ((light + 0.05) / 0.05) else "#0b0b0b"


class FlowDiagram:
    """The process on a canvas; a click on a step calls `on_pick(key)`."""

    def __init__(self, canvas, colours: Dict[str, str], dark: bool, on_pick, here: Tuple[str, ...] = ()):
        self.canvas, self.c, self.dark, self.on_pick, self.here = canvas, colours, dark, on_pick, here
        self.items: Dict[str, int] = {}
        self.anchors: Dict[str, Tuple[float, float, float, float]] = {}
        self.texts: List[str] = []
        self.chosen: Optional[str] = None
        self.draw()

    def colour(self, stage: str) -> str:
        return STAGE[stage][3 if self.dark else 2]

    def text(self, x, y, words, **options):
        self.texts.append(words)
        return self.canvas.create_text(x, y, text=words, **options)

    def label(self, x, y, words, ink, font):
        item = self.text(x, y, words, anchor="w", fill=ink, font=font)
        x1, y1, x2, y2 = self.canvas.bbox(item)
        back = self.canvas.create_rectangle(x1 - 4, y1 - 1, x2 + 4, y2 + 1, fill=self.c["stripe"], outline="")
        self.canvas.tag_raise(item, back)
        return item

    def box(self, key: str, column: int, y: float) -> None:
        cv, c, step = self.canvas, self.c, BY_KEY[key]
        x, tag = COLUMN_X[column], f"s:{key}"
        here = key in self.here
        _rounded(cv, x + 2, y + 3, x + BOX_W + 2, y + BOX_H + 3, 12, fill="#0b0b0b" if self.dark else "#dfe3ea",
                 outline="")
        outline = _rounded(cv, x, y, x + BOX_W, y + BOX_H, 12, fill=c["selected"] if here else c["card"],
                           outline=c["accent"] if here else c["line"], width=2 if here else 1, tags=tag)
        cv.create_rectangle(x + 1, y + 10, x + 6, y + BOX_H - 10, fill=self.colour(step.stage), outline="", tags=tag)
        self.text(x + 16, y + 18, step.title, anchor="w", fill=c["ink"], tags=tag,
                  font=fitted_font(step.title, BOX_W - 26, 12))  # smaller where the system's font is wider (Windows)
        self.text(x + 16, y + 46, step.where, anchor="w", fill=c["muted"], font=("TkDefaultFont", 10),
                  width=BOX_W - 24, tags=tag)
        from .manual import mono
        # Its main command, and how many more the panel shows; where there is no room, without that number, then without
        # its options (the panel has them).
        family, room, command = mono(10)[0], BOX_W - 26, step.main_command
        more = f"  +{len(step.installed) - 1}" if len(step.installed) > 1 else ""
        for words in (command + more, command, command.split(" --")[0]):
            font = fitted_font(words, room, 10, family)
            if fits(words, font, room):
                break
        self.text(x + 16, y + 80, words, anchor="w", fill=c["garnet"], font=font, tags=tag)
        if here:
            pill_x = x + BOX_W - 88
            _rounded(cv, pill_x, y - 10, pill_x + 84, y + 10, 10, fill=c["garnet"], outline="", tags=tag)
            self.text(pill_x + 42, y, "You are here", fill="white", font=("TkDefaultFont", 9, "bold"), tags=tag)
        self.items[key] = outline
        self.anchors[key] = (x, y, x + BOX_W, y + BOX_H)
        cv.tag_bind(tag, "<Button-1>", lambda event: self.choose(key, tell=True))
        cv.tag_bind(tag, "<Enter>", lambda event: cv.configure(cursor="hand2"))
        cv.tag_bind(tag, "<Leave>", lambda event: cv.configure(cursor=""))

    def place(self, key: str, first: int, last: int, y: float, title: str, line: str) -> None:
        cv, c = self.canvas, self.c
        x0, x1 = COLUMN_X[first], COLUMN_X[last] + BOX_W
        height = PLACE_H
        _rounded(cv, x0, y, x1, y + height, 12, fill=c["selected"], outline=c["accent"], width=1, dash=(4, 3))
        self.text(x0 + 16, y + 18, title, anchor="w", fill=c["ink"], font=("TkDefaultFont", 12, "bold"))
        self.text(x0 + 16, y + 40, line, anchor="w", fill=c["muted"], font=("TkDefaultFont", 10), width=x1 - x0 - 26)
        self.anchors[key] = (x0, y, x1, y + height)

    def edge(self, a: str, b: str) -> None:
        ax0, ay0, ax1, ay1 = self.anchors[a]
        bx0, by0, bx1, by1 = self.anchors[b]
        line = {"fill": self.c["accent"], "width": 2, "arrow": "last", "arrowshape": (9, 11, 4)}
        cv = self.canvas
        if abs(ay0 - by0) < 5:  # side by side: level, whatever the height of each
            y = (ay0 + min(ay1, by1)) / 2
            cv.create_line(ax1, y, bx0, y, **line)
            return
        if ax1 - ax0 > bx1 - bx0 + 10:
            x = (bx0 + bx1) / 2
            cv.create_line(x, ay1, x, by0, **line)
            return
        start = (ax0 + ax1) / 2
        if bx1 - bx0 > ax1 - ax0 + 10:
            cv.create_line(start, ay1, start, by0, **line)
            return
        end = (bx0 + bx1) / 2
        turn = next((bottom + 8 for _, top, bottom in LANES if ay1 < bottom < by0), by0 - 14)
        cv.create_line(start, ay1, start, turn, end, turn, end, by0, **line)

    def draw(self) -> None:
        for stage, top, bottom in LANES:
            _rounded(self.canvas, 12, top, WIDTH - 12, bottom, 18, fill=self.c["stripe"], outline="")
        for key, (first, last, y, title, line) in PLACES.items():
            self.place(key, first, last, y, title, line)
        for key, (column, y) in NODES.items():
            self.box(key, column, y)
        for a, b in EDGES:
            self.edge(a, b)
        for stage, top, _ in LANES:
            title, about, *_ = STAGE[stage]
            dot = self.canvas.create_oval(26, top + 14, 38, top + 26, fill=self.colour(stage), outline="")
            name = self.label(46, top + 20, title, self.c["ink"], ("TkDefaultFont", 13, "bold"))
            self.label(self.canvas.bbox(name)[2] + 18, top + 20, about, self.c["muted"], ("TkDefaultFont", 10))
            self.canvas.tag_raise(dot)
        quiet, italic = self.c["muted"], ("TkDefaultFont", 10, "italic")
        self.label(COLUMN_X[0], 292, "Your own PDFs", quiet, italic)
        self.label(COLUMN_X[1], 292, "or papers from the web (legal copies only)", quiet, italic)
        for key in self.items:
            self.canvas.tag_raise(f"s:{key}")

    def choose(self, key: str, tell: bool = False) -> None:
        if self.chosen in self.items:
            old = self.chosen
            here = old in self.here
            self.canvas.itemconfigure(self.items[old], width=2 if here else 1,
                                      outline=self.c["accent"] if here else self.c["line"])
        self.chosen = key
        self.canvas.itemconfigure(self.items[key], width=3, outline=self.c["accent"])
        if tell:
            self.on_pick(key)


INTRO = ("The whole process, from scratch, top to bottom. Each step says the window and the button.\n\n"
         "Click a step: what it does, why it matters, and the commands that do it in a terminal, to copy: mme … once "
         "the program is installed with pip, make … in the folder of the source code. The parts open from here.\n\n“You are here” marks the step of the window you came from.")
PARTS = {"local": "Local extraction", "web": "Web scraping", "rank": "Ranking", "classify": "Classification",
         "ml": "ML datasets"}


class FlowView:
    """The diagram and, on its right, the panel that explains the step chosen — in `parent`, a frame of the Process
    flow window or of the Manual. `diagram`, `here` and `chosen` say what it shows."""

    def __init__(self, parent, here_title: str = ""):
        import tkinter as tk
        from tkinter import ttk

        from mme.extraction.gui import theme
        from mme.extraction.gui.widgets import Scrolled, WrapLabel
        self.colours, self.dark = theme.palette(parent), theme.is_dark(parent)
        self.chosen: Optional[str] = None
        colours = self.colours
        # The panel first: when the window narrows, the diagram gives way, not the words.
        self.scrolled = scrolled = Scrolled(parent)
        scrolled.configure(width=380)
        scrolled.pack(side="right", fill="y")
        self.panel = panel = ttk.Frame(scrolled.inner, padding=(18, 4, 10, 14))
        panel.pack(fill="both", expand=True)
        left = ttk.Frame(parent)
        left.pack(side="left", fill="both", expand=True)
        self.canvas = canvas = tk.Canvas(left, width=WIDTH, background=colours["card"], highlightthickness=0,
                                         scrollregion=(0, 0, WIDTH, HEIGHT))
        bar = ttk.Scrollbar(left, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self.badge = tk.Label(panel, text="How to read it", font=("TkDefaultFont", 10, "bold"), padx=8, pady=2,
                              background=colours["accent"], foreground=ink_on(colours["accent"]))
        self.badge.pack(anchor="w")
        self.title = ttk.Label(panel, text="", font=("TkDefaultFont", 15, "bold"), wraplength=330, justify="left")
        self.title.pack(anchor="w", pady=(10, 4))
        self.intro = WrapLabel(panel, text=INTRO, wraplength=330)
        self.intro.pack(anchor="w", fill="x")
        self.sections = {key: (ttk.Label(panel, text=head, style="Section.TLabel"),
                               WrapLabel(panel, text="", wraplength=330))
                         for key, head in (("where", "Where"), ("what", "What it does"), ("why", "Why it matters"))}
        self.open_button = ttk.Button(panel, text="", style="Next.TButton")
        self.commands = ttk.Frame(panel)

        def wheel(event) -> None:
            step = -1 if (event.num == 4 or getattr(event, "delta", 0) > 0) else 1
            canvas.yview_scroll(step * max(1, abs(getattr(event, "delta", 0)) // 120 or 1), "units")
        turns = ("<MouseWheel>", "<Button-4>", "<Button-5>")
        canvas.bind("<Enter>", lambda event: [canvas.bind_all(turn, wheel) for turn in turns])
        canvas.bind("<Leave>", lambda event: [canvas.unbind_all(turn) for turn in turns])
        self.set_here(here_title)

    def set_here(self, title: str) -> None:
        """The steps of the window `title` marked “You are here” (the diagram drawn again), and brought into view."""
        self.here, self.chosen = here_of(title), None
        self.canvas.delete("all")
        self.diagram = FlowDiagram(self.canvas, self.colours, self.dark, self.show, self.here)
        if self.here:  # the window it came from in view
            self.canvas.yview_moveto(max(0.0, (NODES[self.here[0]][1] - 120) / HEIGHT))

    def show(self, key: str) -> None:
        """The step `key` explained in the panel."""
        step = BY_KEY[key]
        stage_title, _, light, darker = STAGE[step.stage]
        colour = darker if self.dark else light
        self.badge.configure(text=stage_title, background=colour, foreground=ink_on(colour))
        self.title.configure(text=step.title + ("   · you are here" if key in self.here else ""))
        self.intro.pack_forget()
        for head, words in self.sections.values():
            head.pack_forget()
            words.pack_forget()
        self.open_button.pack_forget()
        self.commands.pack_forget()
        for name, (head, words) in self.sections.items():
            words.configure(text=getattr(step, name))
            head.pack(anchor="w", pady=(10, 2))
            words.pack(anchor="w", fill="x")
        if step.opens:
            self.open_button.configure(text=f"Open {PARTS[step.opens]}", command=lambda: self.open_part(step.opens))
            self.open_button.pack(anchor="w", pady=(14, 0))
        self._show_commands(step)
        self.scrolled.canvas.yview_moveto(0)
        self.diagram.choose(key)
        self.chosen = key

    def _show_commands(self, step: Step) -> None:
        """The commands of the step, each with a button that copies it: those of the installed program, with what they
        do, then the same with the source code."""
        for child in self.commands.winfo_children():
            child.destroy()
        if step.installed:
            self._head("In a terminal, from any folder", "The program installed with pip.")
            for command, what in step.installed:
                self._command(command, what)
        if step.make:
            self._head("With the source code", "In the project's folder, where the Makefile is."
                       + ("" if step.installed else " This step needs it: it is not in the installed program."))
            for target in step.make:
                command = BY_TARGET[target]  # explained above already when the installed program has it
                self._command(command.command, "" if command.installed else command.what)
        self.commands.pack(anchor="w", fill="x", pady=(6, 0))

    def _head(self, words: str, note: str) -> None:
        from tkinter import ttk

        from mme.extraction.gui.widgets import WrapLabel
        ttk.Label(self.commands, text=words, style="Section.TLabel").pack(anchor="w", pady=(12, 0))
        WrapLabel(self.commands, text=note, style="Muted.TLabel", wraplength=330).pack(anchor="w", fill="x")

    def _command(self, words: str, what: str) -> None:
        """One command: its line, “Copy”, and what it does under it."""
        import tkinter as tk

        from mme.extraction.gui.widgets import WrapLabel

        from .manual import mono
        colours, box = self.colours, self.commands
        row = tk.Frame(box, background=colours["stripe"], padx=8, pady=5)
        row.pack(fill="x", pady=(6, 0))
        copy = tk.Label(row, text="Copy", cursor="hand2", font=("TkDefaultFont", 10, "underline"),
                        background=colours["stripe"], foreground=colours["accent"])
        copy.pack(side="right", anchor="n", padx=(8, 0))
        tk.Label(row, text=words, font=mono(11), anchor="w", justify="left", wraplength=270,
                 background=colours["stripe"], foreground=colours["ink"]).pack(side="left", fill="x", expand=True)
        copy.bind("<Button-1>", lambda event: self._copy(words, copy))
        if what:
            WrapLabel(box, text=what, style="Muted.TLabel", wraplength=330).pack(anchor="w", fill="x", pady=(2, 0))

    def _copy(self, words: str, label) -> None:
        for row in self.commands.winfo_children():  # one says “Copied”: the last
            for child in row.winfo_children():
                if str(child.cget("text")) == "✓ Copied":
                    child.configure(text="Copy")
        self.canvas.clipboard_clear()
        self.canvas.clipboard_append(words)
        label.configure(text="✓ Copied")

    def open_part(self, part: str) -> None:
        from . import hub
        opener = {"local": hub.open_local, "web": hub.open_web, "rank": hub.open_rank,
                  "classify": hub.open_classify, "ml": hub.open_ml}[part]
        hub._open(self.canvas._root(), opener, what=PARTS[part])


def _here_again(window, parent, here_title: str = "") -> None:
    """The flow already open, asked from another window: “You are here” moves to that window's steps."""
    window.view.set_here(here_title)


@once("process-flow", "The Process flow", again=_here_again)
def open_flow(parent, here_title: str = "") -> "object":
    """The window. `here_title`: the header title of the window it is opened from (its steps are marked). One is open
    at a time: asked again, it comes back with the steps of the window it is asked from marked."""
    import tkinter as tk
    from tkinter import ttk

    from mme.extraction.gui import design, layout, theme

    win = tk.Toplevel(parent)
    win.title("MoukhlijMatExtract · Process flow")
    layout.place(win, (1320, 880), (900, 560), parent=parent)
    theme.apply(win)
    design.header(win, "Process flow", "the whole of MoukhlijMatExtract, from scratch, window by window",
                  compact=True, flow=False)
    footer = ttk.Frame(win, padding=(14, 8))
    ttk.Label(footer, style="Muted.TLabel",
              text="The “⇄ Flow” button of every window opens this; the Manual has it too.").pack(side="left")
    design.back_button(footer, win).pack(side="right")
    body = ttk.Frame(win)
    body.pack(fill="both", expand=True, padx=14, pady=(10, 0))
    footer.pack(fill="x")
    design.website_line(win)
    win.bind("<Escape>", lambda event: design.go_back(win))
    win.view = FlowView(body, here_title)
    return win


# ---------------------------------------------------------------------------------------------- the floating button
# Where the button may sit, in order: (anchor, relx, rely, x, y). The first that covers no control is taken.
SPOTS = (("se", 1.0, 1.0, -18, -40), ("se", 1.0, 1.0, -46, -40), ("se", 1.0, 1.0, -46, -76), ("s", 0.5, 1.0, 0, -40),
         ("sw", 0.0, 1.0, 18, -40), ("se", 1.0, 1.0, -46, -120), ("e", 1.0, 0.5, -46, 0), ("sw", 0.0, 1.0, 18, -76))


def _controls(window, skip):
    """The rectangles (in the window's coordinates) of what a person clicks or types in: buttons, fields, boxes,
    scroll bars, links."""
    import tkinter as tk
    from tkinter import ttk
    kinds = (ttk.Button, tk.Button, ttk.Entry, tk.Entry, ttk.Combobox, ttk.Checkbutton, tk.Checkbutton,
             ttk.Radiobutton, ttk.Scrollbar, tk.Scrollbar, ttk.Spinbox, ttk.Scale)
    x0, y0 = window.winfo_rootx(), window.winfo_rooty()
    found = []

    def walk(widget):
        for child in widget.winfo_children():
            if isinstance(child, tk.Toplevel) or child is skip:
                continue
            try:
                if not child.winfo_ismapped():
                    continue
                link = isinstance(child, tk.Label) and str(child.cget("cursor")) == "hand2"
                if isinstance(child, kinds) or link:
                    found.append((child.winfo_rootx() - x0, child.winfo_rooty() - y0,
                                  child.winfo_width(), child.winfo_height()))
            except tk.TclError:
                continue
            walk(child)
    walk(window)
    return found


def _rectangle(spot, width, height, button_w, button_h):
    anchor, relx, rely, dx, dy = spot
    x, y = relx * width + dx, rely * height + dy
    left = x - button_w if "e" in anchor else x if "w" in anchor else x - button_w / 2
    top = y - button_h if anchor.startswith("s") else y - button_h / 2 if anchor in ("e", "w") else y
    return left, top, button_w, button_h


def free_spot(window, button):
    """The first of SPOTS where the button covers no control of the window (the first when none is free)."""
    width, height = window.winfo_width(), window.winfo_height()
    bw, bh = button.winfo_reqwidth(), button.winfo_reqheight()
    controls = _controls(window, button)
    for spot in SPOTS:
        x, y, w, h = _rectangle(spot, width, height, bw, bh)
        if x < 0 or y < 0 or x + w > width or y + h > height:
            continue
        if not any(x < cx + cw and cx < x + w and y < cy + ch and cy < y + h for cx, cy, cw, ch in controls):
            return spot
    return SPOTS[0]


def add_flow_button(window, title: str):
    """The floating “⇄ Flow” button of a window, above its content: a click opens the process flow (the window's
    steps marked), a drag moves it. It sits where it covers no button, field or scroll bar (SPOTS), looked for again
    when the window is resized — until it is dragged: then it stays where it was put. Returns it."""
    import tkinter as tk

    from mme.extraction.gui import theme
    colours = theme.palette(window)
    rest, lit = colours["accent"], colours["garnet"]
    button = tk.Label(window, text="⇄  Flow", cursor="hand2", font=("TkDefaultFont", 11, "bold"),
                      background=rest, foreground=ink_on(rest), padx=12, pady=5, relief="flat", bd=0)
    state = {"spot": SPOTS[0], "dragged": False, "pending": None, "size": None}

    def put() -> None:
        anchor, relx, rely, x, y = state["spot"]
        try:
            button.place(relx=relx, rely=rely, x=x, y=y, anchor=anchor)
            button.lift()
        except tk.TclError:
            pass

    def settle() -> None:
        state["pending"] = None
        try:
            if not window.winfo_exists() or state["dragged"]:
                return
            state["spot"] = free_spot(window, button)
        except tk.TclError:
            return
        put()

    def resized(event) -> None:
        if event.widget is not window:
            return
        button.lift()
        size = (event.width, event.height)
        if size == state["size"] or state["dragged"]:
            return
        state["size"] = size
        if state["pending"] is not None:
            window.after_cancel(state["pending"])
        state["pending"] = window.after(400, settle)  # once the window has its size and its content
    drag = {"from": None, "moved": False}

    def press(event) -> None:
        drag["from"] = (event.x_root, event.y_root, button.winfo_x(), button.winfo_y())
        drag["moved"] = False

    def move(event) -> None:
        if drag["from"] is None:
            return
        x0, y0, bx, by = drag["from"]
        dx, dy = event.x_root - x0, event.y_root - y0
        if abs(dx) + abs(dy) > 4:
            drag["moved"], state["dragged"] = True, True
            left = min(max(bx + dx, 4), window.winfo_width() - button.winfo_width() - 4)
            top = min(max(by + dy, 4), window.winfo_height() - button.winfo_height() - 4)
            # kept from the bottom right, so that it stays in its corner when the window is resized
            state["spot"] = ("se", 1.0, 1.0, left + button.winfo_width() - window.winfo_width(),
                             top + button.winfo_height() - window.winfo_height())
            put()

    def release(event) -> None:
        if not drag["moved"]:
            open_flow(window, title)
        drag["from"] = None

    button.bind("<ButtonPress-1>", press)
    button.bind("<B1-Motion>", move)
    button.bind("<ButtonRelease-1>", release)
    button.bind("<Enter>", lambda event: button.configure(background=lit, foreground=ink_on(lit)))
    button.bind("<Leave>", lambda event: button.configure(background=rest, foreground=ink_on(rest)))
    button.open = lambda: open_flow(window, title)  # hooks for the tests
    button.settle = settle
    window.after_idle(put)
    window.after(600, settle)
    window.bind("<Configure>", resized, add="+")

    def tab_changed(event) -> None:  # another tab, other controls in the corner: looked at again
        if state["dragged"]:
            return
        if state["pending"] is not None:
            window.after_cancel(state["pending"])
        state["pending"] = window.after(250, settle)
    window.bind("<<NotebookTabChanged>>", tab_changed, add="+")
    window._mme_flow_button = button
    return button
