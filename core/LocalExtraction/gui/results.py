# LocalExtraction/gui/results.py
"""The activation energies of a folder of results, as it holds them."""

import os
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Callable, Optional

import pandas as pd

from .. import database, filestatus
from ..exporter import StrictExporter
from . import busy
from .dialogs import DetailsDialog
from .widgets import Table, WrapLabel, open_path

if TYPE_CHECKING:
    from .window import Window

# (column of activation_energy.csv, heading, width) — the ones worth a glance; a double click shows all. "checked"
# (a person's verdict, the Verify tab) and "arrhenius" (the cross-check) are worked out when the table is shown.
_COLUMNS = (
    ("material_formula", "material", 140), ("activation_energy_eV", "Ea (eV)", 58), ("energy_kind", "kind", 100),
    ("transport_component", "component", 84), ("data_origin", "origin", 84), ("attribution", "result of", 66),
    ("mobile_ion", "ion", 40), ("checked", "checked", 70), ("arrhenius", "Arrhenius", 88),
    ("needs_check", "look at it?", 150), ("confidence", "conf.", 48), ("extracted_from", "from", 54),
    ("page", "page", 42), ("reported_as", "called", 104), ("structure", "structure", 104),
    ("temperature", "temperature", 104), ("n_assumed", "assumed", 60), ("title", "article", 260),
)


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


class EnergiesView(ttk.Frame):
    """The table of the activation energies in one folder of results, with how many there are and
    the ways to the files themselves."""

    def __init__(self, parent: tk.Misc, app: "Window", output_dir: Callable[[], str]):
        super().__init__(parent, padding=(0, 6, 0, 0))
        self.app, self._output_dir = app, output_dir
        self._rows: Optional[pd.DataFrame] = None
        self.summary: dict = {}  # what the last show counted: articles, energies, to look at, checked
        self._reading: object = None  # the reading under way: an older one, ended, is not shown
        self._loaded = threading.Event()
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 4))
        self.count = tk.StringVar(value="Nothing extracted yet.")
        files = ttk.Menubutton(bar, text="Results")
        menu = tk.Menu(files, tearoff=False)
        menu.add_command(label="Browse every table…", command=self.browse)
        menu.add_command(label="Open the folder", command=self._open_folder)
        menu.add_command(label="Open the workbook (Excel)", command=self._open_workbook)
        menu.add_separator()
        menu.add_command(label="Rebuild…", command=lambda: self.app.rebuild(self._output_dir()))
        files.configure(menu=menu)
        files.pack(side="right")
        self.refresh = ttk.Button(bar, text="Refresh", command=self.show)
        self.refresh.pack(side="right", padx=4)
        WrapLabel(bar, textvariable=self.count, wraplength=300).pack(side="left", fill="x", expand=True)
        self.table = Table(self, _COLUMNS, on_open=self._details, stretch="title")
        self.table.tag("flag", foreground="#d97706")  # the extraction asks for a look
        self.table.pack(fill="both", expand=True)

    def show(self, then: Optional[Callable[[], None]] = None) -> None:
        """Reads the folder again and shows its activation energies: on a thread of its own, so the window answers
        while a large database is read; `then` runs once they are shown. Asked again meanwhile, the newer reading
        is the one shown (and its `then` the one run)."""
        folder = self._output_dir()
        token = self._reading = object()
        self._loaded.clear()
        self.refresh.configure(state="disabled")
        self.count.set(f"Reading {folder or 'the results'} …")
        read: list = []

        def run() -> None:
            try:
                read.append(_read_energies(folder))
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
                self._rows, self.summary = None, {}
                self.table.fill([])
                self.count.set(f"The activation energies could not be read: {read[0]}")
            else:
                self._apply(folder, read[0])
            self._loaded.set()
            if then is not None:
                then()

        thread = threading.Thread(target=run, name="energies-reader", daemon=True)
        thread.start()
        busy.during(self, thread.is_alive, "Reading the activation energies")
        self.after(50, when_read)

    def wait_loaded(self, timeout: float = 30.0) -> bool:
        """Turns the window's loop until the values are read and shown (for the tests)."""
        end = time.monotonic() + timeout
        while not self._loaded.is_set() and time.monotonic() < end:
            self.update()
            time.sleep(0.01)
        return self._loaded.is_set()

    def _apply(self, folder: str, read: dict) -> None:
        """What `_read_energies` found, into the table and the line above it (the main thread)."""
        rows, summary = read["rows"], read["summary"]
        self._rows, self.summary = rows, summary
        shown = [name for name, _, _ in _COLUMNS]
        self.table.fill([(str(index), [row.get(name, "") for name in shown],
                          ("flag",) if str(row.get("needs_check", "")).lower().startswith("yes") else ())
                         for index, row in rows.iterrows()])
        articles = summary["articles"]
        if read["outdated"]:
            self.count.set(f"{folder} holds a database of an earlier version: it is rebuilt (its files kept aside) "
                           "when an extraction starts.")
        elif not articles:
            self.count.set(f"Nothing extracted into {folder or 'a folder'} yet.")
        else:
            self.count.set(f"{folder}: {articles} article{'s' if articles != 1 else ''} read, {len(rows)} activation "
                           f"energies from {summary['giving']} of them · {summary['flagged']} to look at · "
                           f"{summary['verified']} checked by hand · {read['disputed']} disputed by the Arrhenius check "
                           "(double-click a row: everything about it)")

    def _details(self, identifier: str) -> None:
        if self._rows is None:
            return
        row = self._rows.iloc[int(identifier)]
        first = ("material_formula", "activation_energy_eV", "energy_kind", "checked", "arrhenius_check", "needs_check",
                 "reported_as", "extracted_from", "page", "sentence", "basis", "source", "title")
        pairs = [(name, row[name]) for name in first if name in row] + [
            (name, value) for name, value in row.items() if name not in first]
        DetailsDialog(self, f"{row.get('material_formula', '')}: {row.get('activation_energy_eV', '')} eV", pairs)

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


def _read_energies(folder: str) -> dict:
    """The activation energies of `folder`, with their checks and the counts of the line above them; read on a
    thread of its own, so nothing of the window is touched here."""
    rows = database.activation_energies(folder)
    verified = disputed = flagged = 0
    if len(rows) and folder:
        from ..arrhenius import INCONSISTENT, NOT_CHECKABLE, cross_check
        from ..verification import Verifications, row_id
        store, checks = Verifications.of(Path(folder)), cross_check(Path(folder))
        ids = [row_id(row) for row in rows.astype(str).to_dict("records")]
        verdicts = [store.get(key) for key in ids]
        tests = [checks.get(key) for key in ids]
        rows = rows.assign(checked=[v.verdict if v else "–" for v in verdicts],
                           arrhenius=[t.status if t and t.status != NOT_CHECKABLE else "" for t in tests],
                           arrhenius_check=[t.text if t else "" for t in tests])
        verified = sum(1 for v in verdicts if v)
        disputed = sum(1 for t in tests if t and t.status == INCONSISTENT)
        flagged = int(rows["needs_check"].astype(str).str.lower().str.startswith("yes").sum()) \
            if "needs_check" in rows else 0
    articles = len(database.table(folder, "papers"))
    giving = rows["paper_id"].nunique() if len(rows) and "paper_id" in rows else 0
    return {"rows": rows, "disputed": disputed, "outdated": bool(folder) and StrictExporter.is_outdated(folder),
            "summary": {"articles": articles, "energies": len(rows), "flagged": flagged, "verified": verified,
                        "giving": giving}}
