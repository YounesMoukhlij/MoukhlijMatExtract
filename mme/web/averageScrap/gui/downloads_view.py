# mme/web/averageScrap/gui/downloads_view.py
"""The Downloads tab of the Web scraping window: every paper of the last download, one line each, in plain words —
downloaded (and from where), not downloaded (why, and what to do), or waiting on a busy site. It reads
download_log.csv of the job's papers folder, the record every download writes, so it shows a run made from the
terminal too, and is filled live while a download runs."""

import os
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk
from typing import Callable, Dict, List, Optional

from mme.extraction.gui import layout, theme
from mme.extraction.gui.widgets import Row

from .. import download_log
from ..download_log import GOT, MISSED, WAITING
from ..pdf_folder import pdf_at

_FILTERS = ("All", "Downloaded", "Not downloaded", "Waiting")
LAST, EVERY = "Last download", "Every paper tried so far"
_WANTED = {"Downloaded": GOT, "Not downloaded": MISSED, "Waiting": WAITING}
_MARK = {GOT: "✓ downloaded", MISSED: "✗ not downloaded", WAITING: "⏳ waiting"}
_COLUMNS = (("time", "time", 130), ("result", "result", 140), ("title", "title", 340), ("from_or_why", "from / why", 200),
            ("todo", "what to do", 300), ("year", "year", 46), ("journal", "journal", 150))
_EVERY = 1.5  # seconds between two readings of the log while a download runs
INFO = (f"{theme.INFO}  Every paper of the last download, one line each: ✓ downloaded and from where, ✗ not downloaded with why and "
        "what to do, ⏳ waiting on a busy site. Double-click a line: the PDF if it was downloaded, else the paper's page. "
        "Every download is kept in download_log.csv of the papers folder.")


class DownloadsView(ttk.Frame):
    """`folder()`: the job's papers folder (None without a job). `missed()`: opens the papers to get by hand."""

    def __init__(self, parent: tk.Misc, folder: Callable[[], Optional[str]], missed: Callable[[], None],
                 tried: Optional[Callable[[], List[Dict[str, str]]]] = None):
        """`tried()`: a line for every paper downloaded or tried so far, from the ledger (“Every paper tried so far”)."""
        from mme.extraction.gui.widgets import LongTable, WrapLabel
        super().__init__(parent, padding=(0, 6, 0, 0))
        self.folder, self.tried = folder, tried
        self.rows: Dict[str, Dict[str, str]] = {}
        self._read_at, self._took = 0.0, 0.0
        self._log = download_log.Follower()
        WrapLabel(self, text=INFO, foreground="#6b7280", justify="left").pack(fill="x", pady=(0, 6))
        self.summary = tk.StringVar()
        ttk.Label(self, textvariable=self.summary, font=("TkDefaultFont", 12, "bold")).pack(anchor="w", pady=(0, 4))
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 4))
        self.range_var = tk.StringVar(value=LAST)
        from mme.extraction.gui.remember import Remembered
        remember = Remembered("web")
        remember.follow("downloads_range", self.range_var, among=(LAST, EVERY) if tried else (LAST,))
        span = ttk.Combobox(bar, values=(LAST, EVERY) if tried else (LAST,), textvariable=self.range_var,
                            state="readonly", width=22)
        span.pack(side="left", padx=(0, 8))
        span.bind("<<ComboboxSelected>>", lambda event: self.show(force=True))
        ttk.Label(bar, text="Show").pack(side="left")
        self.filter_var = tk.StringVar(value=_FILTERS[0])
        remember.follow("downloads_shown", self.filter_var, among=_FILTERS)
        choice = ttk.Combobox(bar, values=_FILTERS, textvariable=self.filter_var, state="readonly", width=15)
        choice.pack(side="left", padx=4)
        choice.bind("<<ComboboxSelected>>", lambda event: self._fill())
        ttk.Label(bar, text="containing").pack(side="left", padx=(8, 0))
        self.search_var = tk.StringVar()
        contains = ttk.Entry(bar, textvariable=self.search_var, width=18)
        contains.pack(side="left", padx=4)
        contains.bind("<KeyRelease>", lambda event: self._fill())
        ttk.Button(bar, text="Papers to get by hand…", command=missed).pack(side="right")
        ttk.Button(bar, text="Open the log (CSV)", command=self._open_log).pack(side="right", padx=(0, 6))
        ttk.Button(bar, text="Refresh", command=lambda: self.show(force=True)).pack(side="right", padx=(0, 6))
        layout.wraps(bar)
        self.table = LongTable(self, _COLUMNS, on_open=self._open, stretch="title")
        self.table.tag(GOT, foreground="#1a7f37")
        self.table.tag(MISSED, foreground="#b3261e")
        self.table.tag(WAITING, foreground="#8c8c8c")
        self.table.pack(fill="both", expand=True)
        self.show(force=True)

    # ------------------------------------------------------------------ reading
    def show(self, force: bool = False) -> None:
        """Reads what the log has more (at most every _EVERY seconds unless `force`, and longer apart when a long list
        takes its time: a twentieth of the window's time at most) and shows the last run."""
        if not force and time.monotonic() - self._read_at < max(_EVERY, 20 * self._took):
            return
        began = self._read_at = time.monotonic()
        folder = self.folder()
        if self.range_var.get() == EVERY and self.tried is not None:
            rows = self.tried()
        else:
            rows = self._log.last_run(folder) if folder else []
        self.rows = {row["key"]: row for row in rows}
        self._fill()
        self._read_at = time.monotonic()
        self._took = self._read_at - began

    def _fill(self) -> None:
        wanted = _WANTED.get(self.filter_var.get())
        text = self.search_var.get().strip().lower()
        rows, every = self.rows, self.range_var.get() == EVERY

        def shown(row: Dict[str, str]) -> bool:
            return (not wanted or row["result"] == wanted) and (
                not text or text in f"{row['title']} {row['journal']} {row['doi']} {row['why']} {row['source']}".lower())

        def line(key: str) -> Row:
            row = rows[key]
            return (key, [row["time"][:16] if every else row["time"][11:16], _MARK.get(row["result"], row["result"]),
                          row["title"] or row["doi"], f"from {row['source']}" if row["result"] == GOT else row["why"],
                          row["what_to_do"], row["year"], row["journal"]], (row["result"],))
        keys = [key for key, row in rows.items() if shown(row)]
        keys.sort(key=lambda key: rows[key]["time"], reverse=True)  # the latest first
        self.table.fill_from(keys, line)
        self.summary.set(self.summary_text())

    def summary_text(self) -> str:
        if not self.rows:
            return ("No download recorded yet for this job: press “3 · Download”, or choose “Every paper tried so "
                    "far”." if self.range_var.get() == LAST else "No paper of this job has been tried yet.")
        count = {GOT: 0, MISSED: 0, WAITING: 0}
        for row in self.rows.values():
            count[row["result"]] = count.get(row["result"], 0) + 1
        run = next(iter(self.rows.values()))["run"]
        head = "Every paper tried so far" if self.range_var.get() == EVERY else f"Download of {run}"
        return (f"{head}:  {len(self.rows):,} paper(s) tried  ·  ✓ {count[GOT]:,} downloaded  ·  "
                f"✗ {count[MISSED]:,} not downloaded  ·  ⏳ {count[WAITING]:,} waiting")

    # ------------------------------------------------------------------ actions
    def _open(self, key: str) -> None:
        row, folder = self.rows.get(key), self.folder()
        if row is None:
            return
        pdf = pdf_at(folder, row["file"]) if folder and row.get("file") else ""
        if pdf and os.path.isfile(pdf):
            from mme.extraction.gui.widgets import open_path
            open_path(pdf)
        elif row.get("link"):
            webbrowser.open(row["link"])

    def _open_log(self) -> None:
        folder = self.folder()
        path = download_log.path_of(folder) if folder else ""
        if not path or not os.path.isfile(path):
            messagebox.showinfo("MoukhlijMatExtract", "No download recorded yet for this job.", parent=self)
            return
        from mme.extraction.gui.widgets import open_path
        open_path(path)

    def selected_results(self) -> List[str]:
        """The result of each line shown (for the tests)."""
        return [self.table.tree.item(item, "values")[1] for item in self.table.tree.get_children()]
