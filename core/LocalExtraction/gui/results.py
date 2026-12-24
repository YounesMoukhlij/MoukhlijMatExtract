# LocalExtraction/gui/results.py
"""What a folder of results holds, in one line, with the ways to its files."""

import os
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Callable, Optional

from .. import database, filestatus
from ..exporter import StrictExporter
from . import busy
from .widgets import WrapLabel, open_path

if TYPE_CHECKING:
    from .window import Window


def pending_pdfs(folder: str, output_dir: str) -> int:
    """How many papers of a folder an extraction will read: the PDFs the database does not have yet, and those whose
    publisher's XML came since."""
    try:
        pdfs = {name for name in os.listdir(folder) if name.lower().endswith(".pdf")}
    except OSError:
        return 0
    papers = database.table(output_dir, "papers")
    new = pdfs - set(papers["filename"]) if "filename" in papers else pdfs
    if new and "filename" in papers:  # a copy of a paper of the database, under another name, is not read again
        ids = set(papers["paper_id"]) if "paper_id" in papers else set()
        new -= filestatus.copies(output_dir, folder, set(papers["filename"]) | ids)
    from ..fulltext import checked_by_hand, to_read  # the papers read again from their publisher's XML
    wanted = [c for c in ("filename", "paper_id", "extracted_with") if c in papers]
    return len(new | set(to_read(folder, papers[wanted].to_dict("records") if len(papers) else [],
                             checked_by_hand(output_dir))))


class ResultsLine(ttk.Frame):
    """What one folder of results holds (articles, activation energies, those to look at), and the "Results" menu: its
    tables, its folder, its workbook, the rebuild. The values themselves are in the Verify tab and the tables."""

    def __init__(self, parent: tk.Misc, app: "Window", output_dir: Callable[[], str]):
        super().__init__(parent)
        self.app, self._output_dir = app, output_dir
        self.summary: dict = {}  # what the last show counted: articles, energies, to look at, checked
        self._reading: object = None  # the reading under way: an older one, ended, is not shown
        self._loaded = threading.Event()
        self.count = tk.StringVar(value="Nothing extracted yet.")
        self.files = ttk.Menubutton(self, text="Results")
        self.menu = menu = tk.Menu(self.files, tearoff=False)
        menu.add_command(label="Browse every table…", command=self.browse)
        menu.add_command(label="Open the folder", command=self._open_folder)
        menu.add_command(label="Open the workbook (Excel)", command=self._open_workbook)
        menu.add_separator()
        menu.add_command(label="Count again", command=self.show)
        menu.add_command(label="Rebuild…", command=lambda: self.app.rebuild(self._output_dir()))
        self.files.configure(menu=menu)
        self.files.pack(side="right", padx=(8, 0))
        WrapLabel(self, textvariable=self.count, wraplength=300).pack(side="left", fill="x", expand=True)

    def show(self, then: Optional[Callable[[], None]] = None) -> None:
        """Reads the folder again and says what it holds: on a thread of its own, so the window answers
        while a large database is read; `then` runs once they are shown. Asked again meanwhile, the newer reading
        is the one shown (and its `then` the one run)."""
        folder = self._output_dir()
        token = self._reading = object()
        self._loaded.clear()
        self.count.set(f"Reading {folder or 'the results'} …")
        read: list = []

        def run() -> None:
            try:
                read.append(_count(folder))
            except Exception as error:  # pylint: disable=broad-except  # said in the line, not lost on a thread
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
            if isinstance(read[0], Exception):
                self.summary = {}
                self.count.set(f"The results could not be read: {read[0]}")
            else:
                self._apply(folder, read[0])
            self._loaded.set()
            if then is not None:
                then()

        thread = threading.Thread(target=run, name="results-counter", daemon=True)
        thread.start()
        busy.during(self, thread.is_alive, "Reading the results")
        self.after(50, when_read)

    def wait_loaded(self, timeout: float = 30.0) -> bool:
        """Turns the window's loop until the values are read and shown (for the tests)."""
        end = time.monotonic() + timeout
        while not self._loaded.is_set() and time.monotonic() < end:
            self.update()
            time.sleep(0.01)
        return self._loaded.is_set()

    def _apply(self, folder: str, read: dict) -> None:
        """What `_count` found, into the line (the main thread)."""
        self.summary = summary = read["summary"]
        articles, energies = summary["articles"], summary["energies"]
        if read["outdated"]:
            self.count.set(f"{folder} holds a database of an earlier version: it is rebuilt (its files kept aside) "
                           "when an extraction starts.")
        elif not articles:
            self.count.set(f"Nothing extracted into {folder or 'a folder'} yet.")
        else:
            self.count.set(f"{folder}: {articles} article{'s' if articles != 1 else ''} read, {energies} activation "
                           f"energies from {summary['giving']} of them · {summary['flagged']} to look at · "
                           f"{summary['verified']} checked by hand · {read['disputed']} disputed by the Arrhenius check")

    def browse(self) -> None:
        """Every table of the database, in a window of its own."""
        from .browser import open_database
        open_database(self, self._output_dir())

    def _open_folder(self) -> None:
        folder = self._output_dir()
        if folder and os.path.isdir(folder):
            open_path(folder)
        else:
            messagebox.showinfo("MoukhlijMatExtract", "This folder does not exist yet: the first extraction makes it.",
                                parent=self)

    def _open_workbook(self) -> None:
        path = os.path.join(self._output_dir(), "database.xlsx")
        if os.path.exists(path):
            open_path(path)
        else:
            messagebox.showinfo("MoukhlijMatExtract", "There is no workbook yet: it is written when an extraction ends.",
                                parent=self)


def _count(folder: str) -> dict:
    """How many articles and activation energies `folder` holds, and how many of them are flagged, checked by hand or
    disputed; read on a thread of its own, so nothing of the window is touched here."""
    rows = database.activation_energies(folder)
    verified = disputed = flagged = 0
    if len(rows) and folder:
        from ..arrhenius import INCONSISTENT, cross_check
        from ..verification import Verifications, row_id
        store, checks = Verifications.of(Path(folder)), cross_check(Path(folder))
        ids = [row_id(row) for row in rows.astype(str).to_dict("records")]
        verified = sum(1 for key in ids if store.get(key))
        disputed = sum(1 for key in ids if (test := checks.get(key)) and test.status == INCONSISTENT)
        flagged = int(rows["needs_check"].astype(str).str.lower().str.startswith("yes").sum()) \
            if "needs_check" in rows else 0
    giving = rows["paper_id"].nunique() if len(rows) and "paper_id" in rows else 0
    return {"disputed": disputed, "outdated": bool(folder) and StrictExporter.is_outdated(folder),
            "summary": {"articles": len(database.table(folder, "papers")), "energies": len(rows), "flagged": flagged,
                        "verified": verified, "giving": giving}}
