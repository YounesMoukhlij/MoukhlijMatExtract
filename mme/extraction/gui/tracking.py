# mme/extraction/gui/tracking.py
"""The “🕘 Tracking…” button of a part's window, and the window it opens: everything the part tracks, by time —

  Timeline     every download and every PDF read, newest first
  Downloads    where each paper to download stands now (web part)
  Extractions  what came of each PDF: extracted, no data, damaged, failed, a copy
  Runs         each download and each extraction: when, how long, what it did

Above the tabs, a card per kind of result with its count: a click shows only those (again: all). A search box, a
period (today, 7 days, 30 days), Live (read again by itself while something changes, every 2.5 s: a running download
or extraction fills it as it goes), Export this view (CSV). Double-click a line: its PDF, else its page. Right-click:
open the PDF, show it in its folder, open the page, copy, delete the selected extracted PDFs. “Delete the extracted
PDFs…” frees the disk of the PDFs whose values are in the database (gui/delete_pdfs.py).

The records are read on a working thread (mme/extraction/tracking.py); nothing the part wrote is changed, but for
the PDFs one asks to delete. One window per part: asked again, the open one comes to the front."""

from __future__ import annotations

import csv
import os
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from dataclasses import dataclass
from datetime import datetime, timedelta
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .. import filestatus
from ..tracking import DOWNLOAD, DOWNLOADS, EXTRACTION, EXTRACTIONS, RUNS, TIMELINE, Snapshot, Source, signature
from . import busy, design, layout, theme
from .widgets import Table, open_path

BUTTON_TEXT = "🕘 Tracking…"
SourceMaker = Callable[[], Source]
LIVE_MS = 2500
_POLL_MS = 100
FRESH_SECONDS = 120  # a line newer than this is shown in bold: what just happened stands out
PERIODS = (("All time", None), ("Today", 0), ("Last 7 days", 7), ("Last 30 days", 30))

# The tone of each result, and its colours (light, dark).
GOOD, BAD, WARN, WAIT, INFO, MUTED = "good", "bad", "warn", "wait", "info", "muted"
TONES = {GOOD: ("#1a7f37", "#4ac26b"), BAD: ("#b3261e", "#f47067"), WARN: ("#9a6700", "#d29922"),
         WAIT: ("#57606a", "#9ba3ad"), INFO: ("#1f4e79", "#7fa8e0"), MUTED: ("#8c8c8c", "#7d838b")}
TONE_OF = {"downloaded": GOOD, "extracted": GOOD, "finished": GOOD, "not downloaded": BAD, "damaged": BAD,
           "failed": BAD, "waiting": WAIT, "no data": WARN, "PDF deleted": WARN, "stopped": WARN,
           "to download": INFO, "copy": MUTED, "extracted, PDF deleted": MUTED}
MARK = {GOOD: "✓", BAD: "✗", WARN: "!", WAIT: "⏳", INFO: "→", MUTED: "·"}


@dataclass
class Line:
    """One line of a tab: its id, its cells, its tone, and what it opens."""
    id: str
    cells: List[str]
    tone: str
    result: str = ""
    time: str = ""
    path: str = ""
    link: str = ""
    file: str = ""
    search: str = ""
    deletable: bool = False  # extracted, a copy or damaged, and still in the folder (right-click: delete)


@dataclass
class Group:
    """A card above a tab: its label, its tone, which lines it shows."""
    label: str
    tone: str
    keep: Callable[[Line], bool]


def _is(*results: str) -> Callable[[Line], bool]:
    return lambda line: line.result in results


# ----------------------------------------------------------------------------------------- the tabs, as data
COLUMNS: Dict[str, Sequence[Tuple[str, str, int]]] = {
    TIMELINE: (("time", "time", 140), ("stage", "stage", 96), ("result", "result", 140), ("article", "article", 360),
               ("detail", "from / why", 230), ("todo", "what to do", 300)),
    DOWNLOADS: (("status", "status", 170), ("title", "title", 340), ("year", "year", 50), ("journal", "journal", 150),
                ("extraction", "extraction", 90), ("why", "why", 220), ("todo", "what to do", 300), ("doi", "DOI", 170)),
    EXTRACTIONS: (("result", "result", 120), ("article", "article / file", 340), ("values", "values", 60),
                  ("materials", "materials", 72), ("why", "why", 260), ("todo", "what to do", 300),
                  ("here", "in folder", 70), ("checked", "read at", 140)),
    RUNS: (("started", "started", 140), ("part", "part", 100), ("status", "status", 90), ("duration", "took", 90),
           ("summary", "what it did", 520)),
}
STRETCH = {TIMELINE: "article", DOWNLOADS: "title", EXTRACTIONS: "article", RUNS: "summary"}


def groups(tab: str, downloads: bool) -> List[Group]:
    """The cards of a tab (the download ones only for a part that downloads)."""
    every = Group("All", INFO, lambda line: True)
    if tab == TIMELINE:
        cards = [Group("Downloaded", GOOD, lambda l: l.cells[1] == DOWNLOAD and l.result == "downloaded"),
                 Group("Not downloaded", BAD, _is("not downloaded")),
                 Group("Waiting", WAIT, _is("waiting"))] if downloads else []
        return [every, *cards, Group("Extracted", GOOD, lambda l: l.cells[1] == EXTRACTION and l.result == "extracted"),
                Group("No data", WARN, _is("no data")), Group("Damaged", BAD, _is("damaged")),
                Group("Failed", BAD, _is("failed"))]
    if tab == DOWNLOADS:
        return [every, Group("To download", INFO, _is("to download")), Group("Downloaded", GOOD, _is("downloaded")),
                Group("Extracted", GOOD, _is("extracted", "extracted, PDF deleted")),
                Group("Not downloaded", BAD, _is("not downloaded")), Group("Waiting", WAIT, _is("waiting")),
                Group("Damaged", BAD, _is("damaged")), Group("PDF deleted", WARN, _is("PDF deleted"))]
    if tab == EXTRACTIONS:
        return [every, Group("Extracted", GOOD, _is("extracted")), Group("No data", WARN, _is("no data")),
                Group("Damaged", BAD, _is("damaged")), Group("Failed", BAD, _is("failed")),
                Group("Copies", MUTED, _is("copy")),
                Group("PDF deleted", MUTED, lambda l: l.cells[6] == "no")]
    return [every, Group("Finished", GOOD, _is("finished")), Group("Stopped", WARN, _is("stopped", "failed"))]


def lines(snapshot: Snapshot) -> Dict[str, List[Line]]:
    """The lines of every tab, from a snapshot (in the order to show them: the newest, or the most urgent, first)."""
    tabs: Dict[str, List[Line]] = {TIMELINE: [], EXTRACTIONS: [], RUNS: []}
    seen: Dict[str, int] = {}

    def unique(text: str) -> str:
        seen[text] = seen.get(text, 0) + 1
        return text if seen[text] == 1 else f"{text}#{seen[text]}"
    for e in snapshot.events:
        tone = TONE_OF.get(e.result, MUTED)
        tabs[TIMELINE].append(Line(unique(f"t|{e.stage}|{e.time}|{e.key}"),
                                   [e.time[:16], e.stage, f"{MARK[tone]} {e.result}", e.article, e.detail, e.todo],
                                   tone, e.result, e.time, e.path, e.link, os.path.basename(e.path),
                                   f"{e.article} {e.detail} {e.key} {e.stage} {e.result}".lower()))
    if snapshot.downloads is not None:
        tabs[DOWNLOADS] = []
        for row in snapshot.downloads:
            tone = TONE_OF.get(row["status"], MUTED)
            tabs[DOWNLOADS].append(Line(unique(f"d|{row['key']}"),
                                        [f"{MARK[tone]} {row['status']}", row.get("title") or row.get("doi", ""),
                                         row.get("year", ""), row.get("journal", ""), row.get("extraction", ""),
                                         row.get("why", ""), row.get("what_to_do", ""), row.get("doi", "")],
                                        tone, row["status"], "", row.get("path", ""), row.get("link", ""),
                                        row.get("file", ""),
                                        " ".join(str(v) for v in row.values()).lower()))
    for row in snapshot.extractions:
        tone = TONE_OF.get(row["result"], MUTED)
        here = row.get("pdf_in_folder", "")
        tabs[EXTRACTIONS].append(Line(unique(f"e|{row['file']}"),
                                      [f"{MARK[tone]} {row['result']}", row.get("title") or row["file"],
                                       row.get("values", ""), row.get("materials", ""), row.get("why", ""),
                                       row.get("what_to_do", ""), here, (row.get("checked_at") or "")[:16]],
                                      tone, row["result"], row.get("checked_at", ""), row.get("path", ""), "",
                                      row["file"], f"{row.get('title', '')} {row['file']} {row.get('why', '')} "
                                                   f"{row['result']}".lower(),
                                      deletable=row["result"] in (*filestatus.DELETABLE, filestatus.DAMAGED) and here == "yes"))
    for row in snapshot.runs:
        tone = TONE_OF.get(row["status"], MUTED)
        tabs[RUNS].append(Line(unique(f"r|{row['part']}|{row['started']}"),
                               [row["started"][:16], row["part"], f"{MARK[tone]} {row['status']}", row["duration"],
                                row["summary"]], tone, row["status"], row["started"],
                               search=" ".join(row.values()).lower()))
    return tabs


def since(period: Optional[int], now: Optional[datetime] = None) -> str:
    """The first time of a period, as the records write it ("" for all time)."""
    if period is None:
        return ""
    now = now or datetime.now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=period)
    return start.strftime("%Y-%m-%d %H:%M:%S")


# ----------------------------------------------------------------------------------------- the button
def tracking_button(bar: tk.Misc, part: str, source: SourceMaker, side: str = "right") -> ttk.Button:
    """The button, packed in `bar`. `source` is asked when it is pressed and at each reading: the window may have
    another job or folder by then."""
    button = ttk.Button(bar, text=BUTTON_TEXT, command=lambda: open_tracking(bar.winfo_toplevel(), part, source))
    button.pack(side=side, padx=(6, 0))
    return button


def open_tracking(parent: tk.Misc, part: str, source: SourceMaker) -> Optional[tk.Misc]:
    from .single import open_once
    return open_once(f"tracking:{part}", f"The tracking of {part}", parent,
                     lambda: TrackingWindow(parent, part, source))


# ----------------------------------------------------------------------------------------- the window
class TrackingWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, part: str, source: SourceMaker, live: bool = True):
        super().__init__(parent)
        self.part, self.make_source = part, source
        self.title(f"MoukhlijMatExtract · Tracking — {part}")
        layout.place(self, (1240, 820), (900, 560), parent=parent)
        theme.apply(self)
        self.dark = theme.is_dark(self)
        self.colours = theme.palette(self)
        design.header(self, "Tracking", f"{part} — every download and extraction, by time", flow=False)

        self.source: Optional[Source] = None
        self.tabs: Dict[str, List[Line]] = {}
        self.has_downloads = False
        self.filter: Dict[str, int] = {}  # the card chosen in each tab (0: All)
        self._signature: tuple = ()
        self._busy, self._pace = False, busy.Pace()
        self._result: Optional[Tuple[str, object]] = None
        self._updated = ""

        # The bottom bar first: a short window shrinks the table, never cuts the buttons off.
        bottom = ttk.Frame(self, padding=(layout.EDGE, 4))
        bottom.pack(side="bottom", fill="x")
        self.status = tk.StringVar(value="Reading the records …")
        ttk.Label(bottom, textvariable=self.status, foreground=self.colours["muted"]).pack(side="left")
        ttk.Button(bottom, text="Close", command=self.destroy).pack(side="right")
        self.delete_button = ttk.Button(bottom, text="🗑  Delete the extracted PDFs…", command=self.delete_extracted)
        self.delete_button.pack(side="right", padx=(0, 6))
        self.file_button = ttk.Button(bottom, text="Open the file of this tab", command=self.open_file)
        self.file_button.pack(side="right", padx=(0, 6))

        body = ttk.Frame(self, padding=(layout.EDGE, 4, layout.EDGE, 0))
        body.pack(side="top", fill="both", expand=True)
        self.cards = ttk.Frame(body)
        self.cards.pack(fill="x", pady=(0, 4))

        tools = ttk.Frame(body)
        tools.pack(fill="x", pady=(0, 2))
        ttk.Label(tools, text="🔎").pack(side="left")
        self.search = tk.StringVar()
        entry = ttk.Entry(tools, textvariable=self.search, width=34)
        entry.pack(side="left", padx=(4, 12))
        self.search.trace_add("write", lambda *args: self.show())
        ttk.Label(tools, text="Period").pack(side="left")
        self.period = tk.StringVar(value=PERIODS[0][0])
        from .remember import Remembered
        remember = Remembered("tracking")
        remember.follow("period", self.period, among=[name for name, _ in PERIODS])
        period = ttk.Combobox(tools, values=[name for name, _ in PERIODS], textvariable=self.period,
                              state="readonly", width=13)
        period.pack(side="left", padx=(4, 12))
        period.bind("<<ComboboxSelected>>", lambda event: self.show())
        self.live = tk.BooleanVar(value=live)
        remember.follow("live", self.live, given=not live)
        ttk.Checkbutton(tools, text="● Live", variable=self.live,
                        command=lambda: self.refresh(force=True) if self.live.get() else None).pack(side="left")
        ttk.Button(tools, text="Export this view (CSV)…", command=self.export).pack(side="right")
        ttk.Button(tools, text="⟳ Refresh", command=lambda: self.refresh(force=True)).pack(side="right", padx=(0, 6))

        self.book = ttk.Notebook(body)
        self.book.pack(fill="both", expand=True)
        self.tables: Dict[str, Table] = {}
        self.pages: Dict[str, ttk.Frame] = {}
        self._bold = tkfont.nametofont("TkDefaultFont").copy()
        self._bold.configure(weight="bold")
        for tab in (TIMELINE, DOWNLOADS, EXTRACTIONS, RUNS):
            page = ttk.Frame(self.book, padding=(0, 2, 0, 0))
            table = Table(page, COLUMNS[tab], on_open=lambda iid, t=tab: self.open_line(t, iid), stretch=STRETCH[tab],
                          height=16)
            for tone, (light, dark) in TONES.items():  # what went well stays in plain ink: what needs you stands out
                if tone != GOOD:
                    table.tag(tone, foreground=dark if self.dark else light)
            table.tag("fresh", font=self._bold)
            table.pack(fill="both", expand=True)
            table.tree.bind("<Button-3>", lambda event, t=tab: self._menu(event, t))
            table.tree.bind("<Button-2>" if sys.platform == "darwin" else "<Control-Button-3>",
                            lambda event, t=tab: self._menu(event, t))
            self.tables[tab], self.pages[tab] = table, page
            self.book.add(page, text=tab)
        self.book.bind("<<NotebookTabChanged>>", lambda event: self.show())
        self.bind("<Destroy>", lambda event: setattr(self, "_closed", True) if event.widget is self else None, add="+")
        self._closed = False
        self.refresh(force=True)
        self.after(LIVE_MS, self._tick)

    # ------------------------------------------------------------------------------------------- reading
    def _tick(self) -> None:
        if self._closed:
            return
        if self.live.get() and self._pace.rested():
            self.refresh()
        self.after(LIVE_MS, self._tick)

    def refresh(self, force: bool = False) -> None:
        """Reads the records again (on a working thread) — only when one of them changed, unless `force`."""
        if self._busy:
            return
        try:
            self.source = self.make_source()
        except Exception as error:  # the window has no job or folder to read
            self.status.set(f"Nothing to show: {error}")
            return
        mark = signature(self.source.watched)
        if not force and mark == self._signature:
            return
        self._signature, self._busy = mark, True
        self._pace.begin()
        read = self.source.read

        def run() -> None:
            try:
                self._result = ("ok", read())
            except Exception as error:  # a record that cannot be read: said, the window stays
                self._result = ("error", error)
        thread = threading.Thread(target=run, daemon=True, name="tracking-read")
        thread.start()
        if force:  # asked by the person, not by the window itself
            busy.during(self, thread.is_alive, "Reading the records")
        self.after(_POLL_MS, self._poll)

    def _poll(self) -> None:
        if self._closed:
            return
        if self._result is None:
            self.after(_POLL_MS, self._poll)
            return
        kind, value = self._result
        self._result, self._busy = None, False
        self._pace.end()
        if kind == "error":
            self.status.set(f"The records could not be read: {value}")
            return
        self.load(value)

    def load(self, snapshot: Snapshot) -> None:
        """Shows a snapshot: the tabs filled, the Downloads tab only for a part that downloads."""
        self.has_downloads = snapshot.downloads is not None
        self.tabs = lines(snapshot)
        downloads = self.pages[DOWNLOADS]
        if self.has_downloads and str(downloads) not in self.book.tabs():
            self.book.insert(1, downloads, text=DOWNLOADS)
        elif not self.has_downloads and str(downloads) in self.book.tabs():
            self.book.forget(downloads)
        self._updated = datetime.now().strftime("%H:%M:%S")
        self.show()

    # ------------------------------------------------------------------------------------------- showing
    def current(self) -> str:
        try:
            return self.book.tab(self.book.select(), "text")
        except tk.TclError:
            return TIMELINE

    def visible(self, tab: Optional[str] = None) -> List[Line]:
        """The lines of a tab its card, the search and the period let through."""
        tab = tab or self.current()
        every = self.tabs.get(tab, [])
        cards = groups(tab, self.has_downloads)
        chosen = cards[min(self.filter.get(tab, 0), len(cards) - 1)]
        text = self.search.get().strip().lower()
        start = since(dict(PERIODS).get(self.period.get()))
        timed = tab != DOWNLOADS  # where each line has its time
        return [line for line in every if chosen.keep(line) and (not text or text in line.search)
                and (not start or not timed or line.time >= start)]

    def show(self) -> None:
        if self._closed:
            return
        tab = self.current()
        shown = self.visible(tab)
        fresh = (datetime.now() - timedelta(seconds=FRESH_SECONDS)).strftime("%Y-%m-%d %H:%M:%S")
        self.tables[tab].fill([(line.id, line.cells, (line.tone, "fresh") if line.time and line.time >= fresh
                                else (line.tone,)) for line in shown])
        self._cards(tab)
        total = len(self.tabs.get(tab, []))
        updated = f" · updated {self._updated}" if self._updated else ""
        live = " · ● live" if self.live.get() else ""
        empty = "" if total else (" — nothing recorded yet: " + ("download or extract first" if self.has_downloads
                                                                   else "extract first"))
        self.status.set(f"{len(shown):,} of {total:,} line(s) shown{empty}{updated}{live}")
        self.file_button.state(["!disabled"] if self.source and self.source.files.get(tab) else ["disabled"])

    def _cards(self, tab: str) -> None:
        """A card per kind of result of the tab, with its count; the chosen one framed in the accent colour."""
        for child in self.cards.winfo_children():
            child.destroy()
        every = self.tabs.get(tab, [])
        chosen = self.filter.get(tab, 0)
        for index, group in enumerate(groups(tab, self.has_downloads)):
            count = sum(1 for line in every if group.keep(line))
            colour = TONES[group.tone][1 if self.dark else 0] if count or index == 0 else self.colours["muted"]
            frame = tk.Frame(self.cards, background=self.colours["card"], highlightthickness=2 if index == chosen else 1,
                             highlightbackground=self.colours["accent"] if index == chosen else self.colours["line"],
                             padx=12, pady=6, cursor="hand2")
            frame.pack(side="left", padx=(0, 8))
            number = tk.Label(frame, text=f"{count:,}", background=self.colours["card"], foreground=colour,
                              font=("TkDefaultFont", 18, "bold"), cursor="hand2")
            number.pack(anchor="w")
            label = tk.Label(frame, text=group.label, background=self.colours["card"],
                             foreground=self.colours["ink"] if index == chosen else self.colours["muted"],
                             font=("TkDefaultFont", 10, "bold" if index == chosen else "normal"), cursor="hand2")
            label.pack(anchor="w")
            for widget in (frame, number, label):
                widget.bind("<Button-1>", lambda event, i=index, t=tab: self.choose(t, i))

    def choose(self, tab: str, index: int) -> None:
        """A card clicked: only its lines (the same card again, or All: every line)."""
        self.filter[tab] = 0 if self.filter.get(tab, 0) == index else index
        self.show()

    # ------------------------------------------------------------------------------------------- actions
    def line(self, tab: str, iid: str) -> Optional[Line]:
        return next((line for line in self.tabs.get(tab, []) if line.id == iid), None)

    def open_line(self, tab: str, iid: str) -> None:
        """Double-click: the PDF if it is there, else the paper's page."""
        line = self.line(tab, iid)
        if line is None:
            return
        if line.path and os.path.isfile(line.path):
            open_path(line.path)
        elif line.link:
            webbrowser.open(line.link)
        elif line.path:
            messagebox.showinfo("MoukhlijMatExtract", f"The PDF is no longer in the folder:\n{line.path}", parent=self)

    def _selected(self, tab: str) -> List[Line]:
        found = [self.line(tab, iid) for iid in self.tables[tab].tree.selection()]
        return [line for line in found if line is not None]

    def _menu(self, event: "tk.Event", tab: str) -> None:
        tree = self.tables[tab].tree
        row = tree.identify_row(event.y)
        if not row:
            return
        if row not in tree.selection():
            tree.selection_set(row)
        tree.focus(row)
        chosen = self._selected(tab)
        first = chosen[0] if chosen else None
        menu = tk.Menu(self, tearoff=False)
        has_pdf = bool(first and first.path and os.path.isfile(first.path))
        menu.add_command(label="Open the PDF", state="normal" if has_pdf else "disabled",
                         command=lambda: open_path(first.path))
        menu.add_command(label="Show it in its folder", state="normal" if has_pdf else "disabled",
                         command=lambda: reveal(first.path))
        menu.add_command(label="Open the paper's page", state="normal" if first and first.link else "disabled",
                         command=lambda: webbrowser.open(first.link))
        menu.add_separator()
        menu.add_command(label="Copy the line(s)", command=lambda: self._copy(chosen))
        deletable = [line for line in chosen if line.deletable]
        if tab == EXTRACTIONS:
            menu.add_separator()
            menu.add_command(label=f"Delete the selected PDF(s) ({len(deletable)})…",
                             state="normal" if deletable else "disabled",
                             command=lambda: self.delete_extracted([line.file for line in deletable]))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _copy(self, chosen: List[Line]) -> None:
        self.clipboard_clear()
        self.clipboard_append("\n".join("\t".join(line.cells) for line in chosen))

    def open_file(self) -> None:
        """The record the tab is read from (download_log.csv, extraction_status.csv …)."""
        path = self.source.files.get(self.current(), "") if self.source else ""
        if path and os.path.isfile(path):
            open_path(path)
        else:
            messagebox.showinfo("MoukhlijMatExtract", "Nothing recorded yet for this tab.", parent=self)

    def export(self) -> Optional[str]:
        """The lines shown, as a CSV file the person names."""
        tab = self.current()
        shown = self.visible(tab)
        if not shown:
            messagebox.showinfo("MoukhlijMatExtract", "No line to export in this view.", parent=self)
            return None
        name = f"tracking_{tab.lower()}_{datetime.now():%Y%m%d_%H%M}.csv"
        path = filedialog.asksaveasfilename(parent=self, title="Export this view", initialfile=name,
                                            defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return None
        write_view(path, [heading for _, heading, _ in COLUMNS[tab]], shown)
        self.status.set(f"✓ {len(shown):,} line(s) exported to {path}")
        return path

    def delete_extracted(self, files: Optional[List[str]] = None) -> None:
        """The PDFs whose values are in the database, deleted to free the disk (asked first)."""
        if self.source is None:
            return
        from .delete_pdfs import offer_deletion
        offer_deletion(self, self.source.output_dir, self.source.input_dir, files,
                       on_done=lambda result: self.refresh(force=True), web=self.has_downloads)


def write_view(path: str, headings: List[str], shown: List[Line]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headings)
        for line in shown:
            writer.writerow([cell.lstrip("✓✗!⏳→· ") if index in (0, 2) else cell
                             for index, cell in enumerate(line.cells)])


def reveal(path: str) -> None:
    """The file shown selected in its folder (Finder, Explorer); elsewhere its folder opened."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        elif sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        else:
            open_path(os.path.dirname(path))
    except OSError:
        open_path(os.path.dirname(path))
