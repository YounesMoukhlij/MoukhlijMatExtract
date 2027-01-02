# mme/app/hub.py
"""The hub: one root window with a button per part, and the Manual at the top right (how to use the program, the flow
of the project, every command). Each part already exposes an App(root, ...) class that uses only root-safe calls, so
every part opens on a fresh Toplevel of the hub — no second Tk(), nothing rebuilt. tkinter is imported lazily, as in
every other part."""

import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable


def _toplevel(root):
    import tkinter as tk
    return tk.Toplevel(root)


# Each part opens once: asked again, the open window comes to the front and a message says so (single.py).
def _once(key: str, name: str, root, make):
    from mme.extraction.gui.single import open_once
    return open_once(key, name, root, make)


def _on_new_window(root, build) -> "object":
    from mme.extraction.gui.layout import complete
    with complete(_toplevel(root)) as top:
        build(top)
    return top


def open_local(root) -> None:
    from mme.extraction.gui.app import App
    _once("part:local", "Local extraction", root, lambda: _on_new_window(root, App))


def open_web(root) -> None:
    from mme.web.webgui import open_web as open_window
    _once("part:web", "Web scraping", root, lambda: open_window(root))


def open_rank(root) -> None:
    from mme.ranking.gui import App
    _once("part:rank", "Ranking", root, lambda: _on_new_window(root, App))


def open_ml(root) -> None:
    from mme.datasets.gui import MLWindow
    _once("part:ml", "ML datasets", root, lambda: _on_new_window(root, MLWindow))


def open_classify(root) -> None:
    from mme.classification.gui import App
    _once("part:classify", "Classification", root, lambda: _on_new_window(root, App))


# (button text, one-line description, what it opens, its key in mme.extraction.outputs.PARTS)
PARTS = (
    ("1 · Local extraction", "Your own PDFs (~/MoukhlijMatExtract/LocalExtraction/papers/) into a database.",
     open_local, "local"),
    ("2 · Web scraping", "Search the open sources, download the legal copies and extract them.", open_web, "web"),
    ("3 · Classification", "Sort the materials by crystal family and structure family: the families the ranking "
                           "and the ML datasets then use.", open_classify, "classify"),
    ("4 · Ranking", "Rank the materials by activation energy or ionic conductivity, each with its family from "
                    "3 · Classification.", open_rank, "rank"),
    ("5 · ML datasets", "Filter the data and prepare datasets for machine learning (Ready for ML/), by the families "
                        "of 3 · Classification.", open_ml, "ml"),
)


def open_delete(root, part: str) -> None:
    """The "Delete outputs…" dialog of one part."""
    from mme.extraction.gui.delete_outputs import DeleteOutputsDialog
    from mme.extraction.outputs import PARTS as NAMES
    _once(f"delete:{part}", f"“Delete outputs” of {NAMES[part][0]}", root, lambda: DeleteOutputsDialog(root, part))


def home_ready() -> "Path":
    """Makes the main results folder (~/MoukhlijMatExtract), every part's folders, its configs/ (the job files that
    are missing) and its docs/ (the documents), and works from there. A part needs them before it opens."""
    from mme.extraction.about import PART_FOLDERS, enter_project_home
    from mme.web.averageScrap.about import ensure_default_job
    home = enter_project_home(*PART_FOLDERS)  # configs/ and docs/ too (mme.home.populate)
    ensure_default_job()
    return home


_WARN, _OK = "#d97706", "#2e9e5b"


def _shown_home() -> str:
    from mme.extraction.about import PROJECT_HOME
    try:
        return "~/" + str(PROJECT_HOME.relative_to(Path.home()))
    except ValueError:
        return str(PROJECT_HOME)


def home_problem() -> "tuple[str, str]":
    """What the main results folder lacks: ("missing" | "configs" | "docs" | "", what to tell the user)."""
    import mme.home
    from mme.extraction.about import PROJECT_HOME
    state, shown = mme.home.status(PROJECT_HOME), _shown_home()
    jobs, documents = len(mme.home.shipped(mme.home.CONFIGS)), len(mme.home.shipped(mme.home.DOCS))
    if not state["home"]:
        return "missing", (f"{shown} does not exist: it holds your PDFs, the results, the {jobs} job files of the web "
                           f"search (configs/) and the {documents} documents (docs/). Create it to start.")
    missing = state[mme.home.CONFIGS]
    if missing:
        names = ", ".join(missing[:4]) + ("…" if len(missing) > 4 else "")
        return "configs", (f"{len(missing)} of the {jobs} job files are missing from {shown}/configs ({names}): the web "
                           "scraping needs them. Press “Restore the job files” to make them again.")
    if state[mme.home.DOCS]:
        return "docs", (f"{len(state[mme.home.DOCS])} of the {documents} documents are missing from {shown}/docs. "
                        "Press “Restore the job files” to make them again.")
    return "", f"✓ {jobs} job files in configs/ · {documents} documents in docs/"


def restore(root) -> bool:
    """Makes the main results folder when it is missing, and every job file and document that is missing (a job file
    the user edited is never written over). Says what was made. Returns whether all is there now."""
    from tkinter import messagebox

    import mme.home
    from mme.extraction.about import PROJECT_HOME
    existed = PROJECT_HOME.is_dir()
    try:
        written = mme.home.populate(PROJECT_HOME) if existed else []
        home_ready()
    except OSError as error:
        messagebox.showerror("MoukhlijMatExtract", f"The folder could not be made:\n{error}", parent=root)
        return False
    if not existed:
        written = [Path(p) for p in mme.home.job_files(PROJECT_HOME / mme.home.CONFIGS)] + list((PROJECT_HOME / mme.home.DOCS).glob("*.md"))
    made = [p for p in written if p.suffix == ".yaml"]
    # By folder: "  electrolyte/ — argyrodite.yaml, garnet.yaml, …"
    jobs = "\n".join(f"  {name}/ — {', '.join(sorted(p.name for p in made if p.parent.name == name))}"
                     for name in mme.home.JOB_FOLDERS if any(p.parent.name == name for p in made))
    documents = sorted(p.name for p in written if p.suffix == ".md")
    shown = _shown_home()
    if not existed:
        message = (f"Made {shown}, with a folder for each part:\n\n"
                   "LocalExtraction/papers — put your own PDFs here\nLocalExtraction/local_output\n"
                   "WebScraping/papers, web_output\nSelectingTopMaterial/results\n"
                   "Classification\n"
                   f"configs — the {len(made)} job files of the web search:\n{jobs}\n"
                   f"docs — the {len(documents)} documents: {', '.join(documents)}")
    elif written:
        message = (f"Made again in {shown}:\n\n"
                   + (f"configs/ — {len(made)} job file(s):\n{jobs}\n" if made else "")
                   + (f"docs/ — {len(documents)} document(s): {', '.join(documents)}\n" if documents else "")
                   + "\nThe job files you edited were kept as they are.")
    else:
        message = (f"Everything is there already in {shown}: every job file in configs/ and every document in docs/. "
                   "(A job file you edited is never written over.)")
    messagebox.showinfo("MoukhlijMatExtract", message, parent=root)
    return not home_problem()[0]


def folder_button(parent, root):
    """The main results folder, ~/MoukhlijMatExtract, which holds the folders of every part, the job files (configs/)
    and the documents (docs/): "Create the main results folder" while it does not exist, then "Open the main results
    folder"; "Restore the job files" makes again whatever is missing; "Open the documents". The line under them
    says what is missing, if anything. It looks again each time the hub comes to the front (the folder may have been
    deleted)."""
    from tkinter import ttk

    from mme.extraction.about import PROJECT_HOME
    from mme.extraction.gui import widgets
    from mme.extraction.gui.widgets import WrapLabel

    row = ttk.Frame(parent)
    status = WrapLabel(row, justify="left", font=("TkDefaultFont", 11, "bold"))
    status.pack(side="bottom", fill="x", pady=(6, 0))
    button = ttk.Button(row)
    button.pack(side="left")
    restore_button = ttk.Button(row, text="Restore the job files", command=lambda: (restore(root), refresh()))
    restore_button.pack(side="left", padx=(6, 0))
    docs_button = ttk.Button(row, text="Open the documents", command=lambda: open_documents())
    docs_button.pack(side="left", padx=(6, 0))
    where = WrapLabel(row, foreground="#8c8c8c", justify="left")
    where.pack(side="left", padx=10, fill="x", expand=True)
    shown = _shown_home()

    def refresh(event=None) -> None:
        exists = PROJECT_HOME.is_dir()
        button.configure(text="Open the main results folder" if exists else "Create the main results folder")
        where.configure(text=f"{shown} — every part's PDFs, databases, results, job files and documents"
                        if exists else f"{shown} does not exist yet")
        level, text = home_problem()
        status.configure(text=("⚠ " + text) if level else text, foreground=_WARN if level else _OK)

    def press() -> None:
        if PROJECT_HOME.is_dir():
            widgets.open_path(str(PROJECT_HOME))
        else:
            restore(root)
        refresh()

    def open_documents() -> None:
        import mme.home
        documents = PROJECT_HOME / mme.home.DOCS
        if not documents.is_dir() or home_problem()[0] in ("missing", "docs"):
            if not restore(root):
                refresh()
                return
        widgets.open_path(str(documents))
        refresh()

    button.configure(command=press)
    refresh()
    root.bind("<FocusIn>", lambda event: refresh() if event.widget is root else None, add="+")
    row.refresh = refresh  # the hub refreshes it after opening a part (which makes the folder)
    return row


def warn_if_missing(root) -> None:
    """At the start of the main window: when the main results folder or its job files are missing (a fresh
    computer, or a folder deleted), a small window says so and offers to make them now."""
    from tkinter import messagebox
    level, text = home_problem()
    if level not in ("missing", "configs"):
        return
    question = "Create it now?" if level == "missing" else "Make the missing job files again now?"
    root._mme_asking = True  # the other windows of the start wait for the answer (dock.when_free)
    try:
        if messagebox.askyesno("MoukhlijMatExtract", f"{text}\n\n{question}", icon="warning", parent=root):
            restore(root)
    finally:
        root._mme_asking = False
    refresh = getattr(root, "_mme_folder_refresh", None)
    if refresh is not None:
        refresh()


def open_results(root, part: str) -> None:
    """Every result of a part, table by table."""
    from mme.extraction.gui.browser import open_results as browse
    from mme.extraction.outputs import PARTS as NAMES
    _once(f"results:{part}", f"The results of {NAMES[part][0]}", root, lambda: browse(root, part))


def _open(root, opener: Callable, make_home: bool = True, what: str = "This part") -> None:
    """Opens a part. When the main results folder or its job files are missing, a small window says so first and
    asks to make them: a part works in that folder (the web scraping with its job files); “No” leaves it closed."""
    from tkinter import messagebox
    try:
        if make_home:
            level, text = home_problem()
            if level in ("missing", "configs"):
                question = (f"{what} needs it: create it now, with every job file and document?" if level == "missing"
                            else f"{what} needs them: make the missing job files again now?")
                if not messagebox.askyesno("MoukhlijMatExtract", f"{text}\n\n{question}", icon="warning", parent=root):
                    return
            home_ready()
        opener(root)
    except Exception as error:  # one part failing to open must not take the hub down
        logging.getLogger(__name__).exception("Could not open a part from the hub")
        messagebox.showerror("MoukhlijMatExtract",
                             f"This part could not be opened:\n{type(error).__name__}: {error}", parent=root)
    refresh = getattr(root, "_mme_folder_refresh", None)
    if refresh is not None:
        refresh()


def part_status(part: str) -> str:
    """What a part's results folder holds now, in a few words ("database: 647 papers"); "" when nothing yet."""
    from mme.extraction.gui.browser import part_tables

    def rows(path) -> int:
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                return max(0, sum(1 for _ in f) - 1)
        except OSError:
            return 0
    try:
        _, folder, _ = part_tables(part)
    except ValueError:
        return ""
    if part in ("local", "web"):
        papers = rows(folder / "papers.csv")
        values = rows(folder / "activation_energy.csv")
        if not papers:
            return "no database yet"
        from mme.extraction.verification import Verifications
        checked = len(Verifications.of(folder, folder.parents[1]))  # ~/MoukhlijMatExtract/Verification/<database>.csv
        return (f"database: {papers:,} papers, {values:,} activation energies · {checked:,} checked by hand"
                + (f" ({100 * checked / values:.0f} %)" if values and checked else ""))
    if part == "rank":
        summary = folder / "summary.csv"
        if summary.is_file():
            import time
            return "last ranking: " + time.strftime("%d %b %Y %H:%M", time.localtime(summary.stat().st_mtime))
        return "no ranking written yet"
    if part == "ml":
        made = [p for p in folder.iterdir() if (p / "dataset.csv").is_file()] if folder.is_dir() else []
        return f"{len(made)} dataset(s) in Ready for ML/" if made else "no dataset prepared yet"
    every = folder / "all_materials.csv"
    return f"classes written for {rows(every):,} materials" if every.is_file() else "no classes written yet"


def build(root):
    """Builds the hub on `root`."""
    import tkinter as tk
    from tkinter import ttk

    from mme.extraction.gui import design, theme
    from mme.extraction.gui.widgets import WrapLabel
    theme.apply(root)  # buttons that light up under the mouse
    root.title("MoukhlijMatExtract (MME)")
    colours = theme.palette(root)

    band = design.header(root, "MoukhlijMatExtract (MME)",
                  "Battery-materials data from the scientific literature: search, legal retrieval, extraction, "
                  "ranking and classification", kicker="Literature mining for solid electrolytes, cathodes and anodes")
    root._mme_band = band  # the announcement of the website opens under it
    root._mme_hub = True  # the windows opened from here say “Back to the main window”

    def about() -> None:
        from mme.extraction.gui.about_window import open_about
        open_about(root)
    foot = design.footer(root, about=about)  # as in every window: “Keep the computer awake”, the website
    foot.pack(side="bottom", fill="x")
    from mme.extraction.gui.widgets import Scrolled
    body = Scrolled(root)  # a screen too short for it all: the rest is a scroll away, never cut off
    body.pack(fill="both", expand=True)
    frame = ttk.Frame(body.inner, padding=(24, 14, 24, 18))
    frame.pack(fill="both", expand=True)

    top = ttk.Frame(frame)
    top.pack(fill="x")
    ttk.Label(top, text="The pipeline", style="Section.TLabel").pack(side="left")
    from .manual import add_manual_button  # how to use it, the project's flow, every command
    root._mme_manual = add_manual_button(top, root)
    root._mme_manual.pack(side="right")
    ttk.Button(top, text="About & methods", command=about).pack(side="right", padx=(0, 8))
    from . import cautions  # what to be careful of on this system; shown at the start too, until told not to
    ttk.Button(top, text="Good to know", command=lambda: _once(
        "cautions", "“Good to know”", root, lambda: cautions.open_window(root))).pack(side="right", padx=(0, 8))

    WrapLabel(frame, style="Muted.TLabel", wraplength=860,
              text="Pick a step. Each opens in its own window; the pipeline runs left to right — "
                   "1 or 2 build the database, 3 classifies it, 4 and 5 use its classes.").pack(fill="x", pady=(4, 10))
    folder = folder_button(frame, root)
    folder.pack(fill="x", pady=(0, 12))

    statuses = []
    wrapping = []  # the labels that wrap: the height the hub needs follows them
    for label, description, opener, part in PARTS:
        card = ttk.Frame(frame, padding=(0, 0, 12, 0), relief="solid", borderwidth=1)
        card.pack(fill="x", pady=4)
        tk.Frame(card, background=colours["garnet"], width=4).pack(side="left", fill="y")
        inner = ttk.Frame(card, padding=(12, 9, 0, 9))
        inner.pack(side="left", fill="x", expand=True)
        ttk.Button(inner, text=label, width=22, style=theme.MAIN,
                   command=lambda o=opener, n=label: _open(root, o, what=n.split(" · ", 1)[-1])).pack(side="left")
        ttk.Button(inner, text="Delete outputs…",
                   command=lambda p=part: _open(root, lambda r: open_delete(r, p), make_home=False)).pack(side="right")
        ttk.Button(inner, text="Results…",
                   command=lambda p=part: _open(root, lambda r: open_results(r, p), make_home=False)).pack(side="right",
                                                                                                         padx=(0, 6))
        texts = ttk.Frame(inner)
        texts.pack(side="left", padx=14, fill="x", expand=True)
        said = WrapLabel(texts, text=description, wraplength=360)  # wraps to the room it has
        said.pack(fill="x", anchor="w")
        status = WrapLabel(texts, style="Muted.TLabel", font=("TkDefaultFont", 10), wraplength=360)
        status.pack(fill="x", anchor="w")
        wrapping += [said, status]
        statuses.append((part, status))

    def refresh(event=None) -> None:
        folder.refresh()
        for part, status in statuses:
            status.configure(text=part_status(part))
    root._mme_folder_refresh = refresh
    refresh()
    root.bind("<FocusIn>", lambda event: refresh() if event.widget is root else None, add="+")  # a part ran meanwhile

    about_footer(frame).pack(side="bottom", fill="x", pady=(18, 0))
    # It opens as tall as all it holds (the cards and the footer, whatever the fonts), as far as the screen allows,
    # centred; it can be made smaller, the rest then scrolls. The descriptions wrap once it is shown: it grows with
    # them until a person resizes it.
    from mme.extraction.gui import layout

    def wanted() -> int:
        return band.winfo_reqheight() + frame.winfo_reqheight() + foot.winfo_reqheight() + 2

    root.update_idletasks()
    layout.place(root, (max(920, frame.winfo_reqwidth()), wanted()), (820, 560))
    sized = {"by_us": int(root.geometry().split("x")[1].split("+")[0]), "by_hand": False}  # the height it opens at

    def fit_height() -> None:
        try:
            height = min(wanted(), layout.usable(root)[1])
            if not sized["by_hand"] and root.winfo_ismapped() and root.winfo_height() < height:
                sized["by_us"] = height
                root.geometry(f"{root.winfo_width()}x{height}")
        except tk.TclError:  # the window is closing
            pass

    def resized(width: int, height: int) -> None:
        if height != sized["by_us"]:
            sized["by_hand"] = True  # a person chose its size: left as it is

    layout.resized(root, resized)
    for label in wrapping:
        label.bind("<Configure>", lambda event: root.after_idle(fit_height), add="+")


def about_footer(parent):
    """The end of the hub's page: what the project is, who made it, and where to find them."""
    import tkinter as tk
    import webbrowser
    from tkinter import ttk

    from mme.extraction.about import ABOUT_AUTHOR, ABOUT_PROJECT, CITE_TEXT, CONTACT_EMAIL, REPOSITORY

    footer = ttk.Frame(parent)
    ttk.Separator(footer).pack(fill="x", pady=(0, 12))
    columns = ttk.Frame(footer)
    columns.pack(fill="x")
    for column, (heading, text) in enumerate((("About the project", ABOUT_PROJECT),
                                              ("About the author", ABOUT_AUTHOR))):
        block = ttk.Frame(columns)
        block.grid(row=0, column=column, sticky="nw", padx=(0, 24) if column == 0 else 0)
        columns.columnconfigure(column, weight=1, uniform="about")
        ttk.Label(block, text=heading, font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        text_label = ttk.Label(block, text=text, justify="left", wraplength=340)
        text_label.pack(anchor="w", pady=(4, 0))
        # The text follows the width of its column when the window is resized.
        block.bind("<Configure>", lambda event, label=text_label: label.configure(wraplength=max(200, event.width)))

    ttk.Label(footer, text=CITE_TEXT, foreground="#888888", font=("TkDefaultFont", 9)).pack(anchor="w", pady=(12, 0))
    line = ttk.Frame(footer)
    line.pack(fill="x", pady=(4, 0))
    links = (("GitHub ↗", REPOSITORY), (CONTACT_EMAIL, f"mailto:{CONTACT_EMAIL}"))
    for index, (label, target) in enumerate(links):
        if index:
            ttk.Label(line, text=" · ", foreground="#888888", font=("TkDefaultFont", 9)).pack(side="left")
        link = tk.Label(line, text=label, fg="#4a90d9", cursor="hand2", font=("TkDefaultFont", 9, "underline"),
                        bg=ttk.Style().lookup("TFrame", "background") or None)
        link.pack(side="left")
        link.bind("<Button-1>", lambda event, url=target: webbrowser.open(url))
    return footer


# How long the first message stays on the main window, unless closed sooner: the time to read it.
ANNOUNCEMENT_SECONDS = 15


def announce_website(root, seconds: int = ANNOUNCEMENT_SECONDS):
    """A card over the top of the main window, each time it opens: the project has a website, to learn how to use
    the program and to get an overview of the project, with its button; and the commands no window runs, explained in
    the Manual (Commands), with its button too. It slides in, counts down the seconds left
    while a bar along its bottom shrinks with them, and closes by itself after `seconds` — or at once with its ✕.
    The pointer on it holds the countdown (time to read); leaving it lets the countdown go on. Drawn inside the
    window (not a window of its own): it never takes the focus nor outlives the hub. Returns the card; `card.close()`
    closes it."""
    import time
    import tkinter as tk

    from mme.extraction.gui import design, theme
    colours = theme.palette(root)
    # The button and the badge carry white: the deep blue of the chips reads well under it in light and dark alike.
    paper, accent, garnet = colours["card"], colours["chip"], colours["garnet"]
    card = tk.Frame(root, background=paper, highlightthickness=1, highlightbackground=colours["line"],
                    highlightcolor=colours["line"])
    tk.Frame(card, background=garnet, width=5).pack(side="left", fill="y")
    column = tk.Frame(card, background=paper)
    column.pack(side="left", fill="both", expand=True)
    body = tk.Frame(column, background=paper, padx=16, pady=12)
    body.pack(fill="both", expand=True)

    # The badge: a globe, drawn (no emoji or image: the same in light and dark, on every system).
    badge = tk.Canvas(body, width=44, height=44, background=paper, highlightthickness=0)
    badge.pack(side="left", anchor="n", padx=(0, 14), pady=(2, 0))
    badge.create_oval(2, 2, 42, 42, fill=accent, outline="")
    for box in ((11, 11, 33, 33), (17, 11, 27, 33)):
        badge.create_oval(*box, outline="white", width=1.5)
    for y in (17, 22, 27):
        badge.create_line(12 if y == 22 else 14, y, 32 if y == 22 else 30, y, fill="white", width=1.2)

    inner = tk.Frame(body, background=paper)
    inner.pack(side="left", fill="both", expand=True)
    head = tk.Frame(inner, background=paper)
    head.pack(fill="x")
    tk.Label(head, text=" NEW ", background=garnet, foreground="white",
             font=("TkDefaultFont", 9, "bold")).pack(side="left", padx=(0, 8))
    tk.Label(head, text="The MoukhlijMatExtract website", background=paper, foreground=colours["ink"],
             font=("TkDefaultFont", 13, "bold")).pack(side="left")
    cross = tk.Label(head, text="✕", background=paper, foreground=colours["muted"], cursor="hand2",
                     font=("TkDefaultFont", 13), padx=4)
    cross.pack(side="right", anchor="n", padx=(16, 0))
    tk.Label(inner, background=paper, foreground=colours["ink"], justify="left", wraplength=560,
             text="Learn how to use the program, step by step, and get an overview of the project.").pack(
        anchor="w", pady=(6, 10))
    actions = tk.Frame(inner, background=paper)
    actions.pack(fill="x")
    design.website_button(actions, size=11, label=False).pack(side="left")

    # What the windows do not do: said here, explained in the Manual.
    from .manual import open_manual, terminal_only
    tk.Frame(inner, background=colours["line"], height=1).pack(fill="x", pady=(14, 10))
    tk.Label(inner, text="Some commands work only in a terminal", background=paper, foreground=colours["ink"],
             font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
    tk.Label(inner, background=paper, foreground=colours["ink"], justify="left", wraplength=560,
             text="The windows do nearly everything. These commands have no window:").pack(anchor="w", pady=(4, 4))
    table = tk.Frame(inner, background=paper)
    table.pack(anchor="w", fill="x")
    for row, command in enumerate(terminal_only()):
        tk.Label(table, text=command.name, background=paper, foreground=garnet, font=("TkFixedFont", 11, "bold")).grid(
            row=row, column=0, sticky="nw", padx=(0, 14), pady=1)
        tk.Label(table, text=command.what, background=paper, foreground=colours["ink"], justify="left", wraplength=400,
                 font=("TkDefaultFont", 11)).grid(row=row, column=1, sticky="w", pady=1)
    tk.Label(inner, background=paper, foreground=colours["ink"], justify="left", wraplength=560,
             text="Every command is explained, with all its options, in ☰ Manual → Commands.").pack(anchor="w", pady=(6, 8))
    manual = tk.Label(inner, text="☰  Open Manual → Commands", background=accent, foreground="white", cursor="hand2",
                      font=("TkDefaultFont", 11, "bold"), padx=12, pady=5)
    manual.pack(anchor="w")
    theme.label_hover(manual, lambda: accent)
    note = tk.Label(inner, background=paper, foreground=colours["muted"], font=("TkDefaultFont", 9))
    note.pack(anchor="w", pady=(10, 0))

    # The time left, as a bar that shrinks from the right, along the bottom of the card.
    bar = tk.Canvas(column, height=4, background=colours["line"], highlightthickness=0)
    bar.pack(side="bottom", fill="x")
    fill = bar.create_rectangle(0, 0, 0, 4, fill=garnet, outline="")

    state = {"deadline": time.monotonic() + seconds, "held": None, "shown": None}
    jobs = {}

    def say(left: float) -> None:
        whole = max(0, int(left + 0.999))  # 15, 14, … 1: the second under way, as a person counts
        if whole != state["shown"]:
            state["shown"] = whole
            note.configure(text=(f"Closes in {whole} s" if state["held"] is None else "Held while the pointer is here")
                           + " · the website button stays at the bottom of every window.")

    def tick() -> None:
        if not card.winfo_exists():
            return
        now = time.monotonic()
        left = (state["held"] if state["held"] is not None else state["deadline"] - now)
        if left <= 0:
            close()
            return
        width = bar.winfo_width()
        bar.coords(fill, 0, 0, width * left / seconds, 4)
        say(left)
        jobs["tick"] = root.after(40, tick)  # 25 frames a second: a smooth bar

    def hold(event=None) -> None:
        if state["held"] is None:
            state["held"] = max(0.0, state["deadline"] - time.monotonic())
            state["shown"] = None

    def release(event=None) -> None:
        # Left only when the pointer leaves the card itself, not when it moves onto one of its parts.
        if state["held"] is not None and not _pointer_inside(card):
            state["deadline"] = time.monotonic() + state["held"]
            state["held"], state["shown"] = None, None

    def close(event=None) -> None:
        for job in jobs.values():
            try:
                root.after_cancel(job)
            except tk.TclError:
                pass
        jobs.clear()
        if card.winfo_exists():
            card.destroy()

    def show_commands() -> None:
        close()
        open_manual(root).show_commands()

    manual.bind("<ButtonRelease-1>", lambda event: root.after_idle(show_commands))
    # On release, after the event: a widget destroyed while the mouse is pressed on it can crash Tk on macOS
    # (design.go_back_later).
    cross.bind("<ButtonRelease-1>", lambda event: root.after_idle(close))
    cross.bind("<Enter>", lambda event: cross.configure(foreground=colours["ink"]))
    cross.bind("<Leave>", lambda event: cross.configure(foreground=colours["muted"]))
    card.bind("<Enter>", hold, add="+")
    card.bind("<Leave>", release, add="+")
    card.close, card.cross, card.bar, card.note, card.manual = close, cross, bar, note, manual  # hooks for the tests

    band = getattr(root, "_mme_band", None)
    root.update_idletasks()
    top = (band.winfo_height() + 3 if band is not None and band.winfo_exists() else 0) + 14

    def slide(step: int = 0, steps: int = 10) -> None:
        """In from a little above, slowing down as it lands (ease-out), in a quarter of a second."""
        if not card.winfo_exists():
            return
        done = step / steps
        card.place_configure(y=top - 24 * (1 - done) ** 3)
        if step < steps:
            jobs["slide"] = root.after(25, slide, step + 1, steps)

    card.place(relx=0.5, y=top - 24, anchor="n")
    card.lift()
    say(seconds)
    slide()
    jobs["tick"] = root.after(40, tick)
    root._mme_announcement = card
    return card


def _pointer_inside(widget) -> bool:
    """Whether the mouse pointer is over `widget` (or one of its parts)."""
    try:
        x, y = widget.winfo_pointerxy()
        return (widget.winfo_rootx() <= x < widget.winfo_rootx() + widget.winfo_width()
                and widget.winfo_rooty() <= y < widget.winfo_rooty() + widget.winfo_height())
    except Exception:
        return False


# What the windows of the parts need, loaded behind the hub while it is read: pandas and each part's
# code take about a second, which would otherwise freeze the first window opened. Not the PDF reader
# nor the language model: an extraction loads them on its own thread.
WARM_UP = ("pandas", "mme.extraction.gui.app", "mme.extraction.gui.browser", "mme.web.webgui",
           "mme.web.averageScrap.gui.app", "mme.ranking.gui", "mme.classification.gui")


def warm_up() -> threading.Thread:
    import importlib

    def load() -> None:
        for name in WARM_UP:
            try:
                importlib.import_module(name)
            except Exception:  # the window says what is wrong when it is opened
                logging.getLogger(__name__).debug("Could not load %s ahead", name, exc_info=True)
    worker = threading.Thread(target=load, name="mme-warm-up", daemon=True)
    worker.start()
    return worker


def print_live_banner(home: Path, version: str) -> float:
    """The banner the terminal shows while the window is open (mme-gui): what runs, where it works, and that the
    terminal is its console — closing it closes the program, Ctrl-C closes the window. Returns when it opened."""
    from mme.extraction.about import FULL_NAME, print_banner
    opened = time.time()
    try:
        print_banner(f"{FULL_NAME} {version} · mme-gui", "The window of the program: one button per part — local extraction, "
                     "web scraping, ranking, classification, ML export and evaluation.")
        print(f"  ● Running since {time.strftime('%H:%M', time.localtime(opened))} · main folder: {home}")
        print("    Keep this terminal open while you work: closing it closes the program.")
        print("    Ctrl-C here closes the window (a step that runs is stopped and saved first).")
        print(f"    An unexpected error is written to {home / 'logs'}, and said here.\n", flush=True)
    except (OSError, ValueError, AttributeError):  # no terminal to print to (opened from the app): nothing said
        pass
    return opened


def print_closed(opened: float) -> None:
    """The last line of the banner, once the window is closed: how long it was open."""
    minutes = int((time.time() - opened) // 60)
    lasted = f"{minutes // 60} h {minutes % 60:02d} min" if minutes >= 60 else f"{minutes} min"
    try:
        print(f"  ■ {time.strftime('%H:%M')} · the window was closed (open {lasted}).", flush=True)
    except (OSError, ValueError, AttributeError):
        pass


def main(argv=None) -> None:
    import argparse

    from mme.extraction.about import PROJECT_HOME, require_tk, version_text
    parser = argparse.ArgumentParser(
        prog="mme-gui", description="Open the MoukhlijMatExtract window: one button per part.")
    parser.add_argument("--version", action="version", version=version_text("mme-gui"))
    parser.add_argument("--install-app", action="store_true",
                        help="add MoukhlijMatExtract to the programs of this computer, with its own name and icon, to open "
                             "this window without a terminal: ~/Applications/MoukhlijMatExtract.app (macOS), the Start "
                             "menu and the Desktop (Windows), the applications menu (Linux)")
    args = parser.parse_args(argv)
    if args.install_app:
        from . import macapp, shortcut
        try:
            path = macapp.build() if sys.platform == "darwin" else shortcut.build()
        except (RuntimeError, OSError, subprocess.SubprocessError) as error:
            raise SystemExit(f"mme-gui --install-app: {error}")
        where = {"darwin": "Open it from Applications (or drag it to the Dock): the Dock then says MoukhlijMatExtract.",
                 "win32": "Open it from the Start menu or the Desktop."}
        print(f"Made {path}\n{where.get(sys.platform, 'Open it from the applications menu.')}")
        return
    require_tk("mme-gui")
    import tkinter as tk
    # The main results folder is not made here: "Create the main results folder" makes it, or the
    # first part opened. When it is there, the hub works from it.
    if PROJECT_HOME.is_dir():
        os.chdir(PROJECT_HOME)
    root = tk.Tk(className="MoukhlijMatExtract")  # Linux: the dock knows the window by it (shortcut.entry)
    from mme.extraction import crashlog
    crashlog.install("mme-gui")  # the hub does not enter the main folder: installed here
    crashlog.watch(root)  # every part opens on a Toplevel of this root: one place for their errors
    from mme.extraction.gui.layout import complete
    with complete(root):
        build(root)
    root.after(300, lambda: announce_website(root))  # the website, the commands without a window (15 s, or its ✕)
    root.after(600, lambda: warn_if_missing(root))  # the folder or its job files missing: said, and offered to be made
    from . import cautions
    cautions.show_at_start(root, delay_ms=1500)
    from . import dock  # not in the Dock, or the menu, yet? offered, once the other questions are answered
    if dock.should_offer():
        dock.offer(root, delay_ms=2500)
    warm_up()
    from mme.extraction.about import version
    opened = print_live_banner(PROJECT_HOME, version() or "dev")
    from mme.extraction.crashlog import run
    try:
        run(root)  # the loop, then the window closed cleanly
    finally:
        print_closed(opened)


if __name__ == "__main__":
    main()
