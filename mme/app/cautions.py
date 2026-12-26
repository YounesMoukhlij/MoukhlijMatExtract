# mme/app/cautions.py
"""“Good to know”: what a person should be careful of before a long step, on their own system (Windows, Ubuntu, macOS),
and what this computer itself lacks (no Tesseract, a disk almost full, a results folder that a cloud synchronises).

Shown when the main window opens, until “Don't show this message again” is ticked; the button “Good to know” of the main
window opens it at any time. The same cautions are in docs/MANUAL.md, § 2."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import List, NamedTuple, Optional

OFF = Path.home() / ".moukhlijmatextract" / "cautions-not-shown"
LOW_DISK_GB = 10
_CLOUDS = ("onedrive", "dropbox", "google drive", "googledrive", "icloud", "mobile documents", "nextcloud")


class Caution(NamedTuple):
    title: str
    text: str


def system(platform: str = sys.platform) -> str:
    return {"darwin": "macOS", "win32": "Windows"}.get(platform, "Linux")


# --- What this computer lacks ------------------------------------------------------------------------------------------
def has_tesseract() -> bool:
    """Whether scanned pages can be read: tesseract where the reading of the PDFs looks for it (ocr.py)."""
    import os
    places = [os.environ.get("TESSERACT_CMD", ""), r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe", "/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract"]
    return shutil.which("tesseract") is not None or any(place and Path(place).is_file() for place in places)


def free_gb(home: Path) -> Optional[float]:
    """The free space of the disk that holds the results; None when it cannot be read."""
    for folder in (home, *home.parents):
        if folder.is_dir():
            try:
                return shutil.disk_usage(folder).free / 1e9
            except OSError:
                return None
    return None


def in_a_cloud(home: Path) -> bool:
    return any(cloud in part.lower() for part in home.resolve().parts for cloud in _CLOUDS)


def found_here(home: Path, platform: str = sys.platform) -> List[Caution]:
    """What was looked at on this computer, and needs something done."""
    found = []
    if not has_tesseract():
        how = {"win32": "Install it from github.com/UB-Mannheim/tesseract/wiki.", "darwin": "In a terminal: brew install tesseract"}
        found.append(Caution("Scanned PDFs cannot be read yet", "Tesseract is not installed: pages that are pictures give no "
                             f"value. {how.get(platform, 'In a terminal: sudo apt install tesseract-ocr')}"))
    free = free_gb(home)
    if free is not None and free < LOW_DISK_GB:
        found.append(Caution("The disk is almost full", f"{free:.1f} GB are free. A thousand PDFs take about 5 GB: free some "
                             "space first, or download fewer papers at a time (Options, “Download at most”)."))
    if in_a_cloud(home):
        found.append(Caution("Your results are in a synchronised folder", f"{home} is in a cloud folder (OneDrive, Dropbox …). "
                             "Pause the synchronisation while a step runs: it can hold a file the program is saving."))
    from mme.extraction.keep_awake import KeepAwake
    if not KeepAwake(platform).supported():
        found.append(Caution("This computer may fall asleep", "The program cannot keep it awake here: turn off the automatic "
                             "sleep in the settings of the system before a long step."))
    return found


# --- What to be careful of, by system ---------------------------------------------------------------------------------
_WINDOWS = (
    Caution("Close Excel before a step ends", "Windows does not let a program replace a file that is open in Excel. The program "
            "waits for you, 10 minutes at most; if the file stays open, that save is not made and the earlier file stays."),
    Caution("Leave the laptop open and plugged in", "The computer is kept awake while a step runs, but closing the lid, or an "
            "empty battery, still stops it."),
    Caution("Windows Update can restart the computer", "Before a step of many hours, pause the updates in Settings, Windows "
            "Update. After a restart, start the step again: it goes on from what was saved."),
)
_LINUX = (
    Caution("Leave the laptop open and plugged in", "The computer is kept awake while a step runs, but closing the lid, or an "
            "empty battery, can still stop it."),
    Caution("Install what Ubuntu leaves out", "The windows need python3-tk, and scanned PDFs need tesseract-ocr: "
            "sudo apt install python3-tk tesseract-ocr"),
    Caution("Close a result file before a step ends", "LibreOffice keeps showing the old values, and saving there would put them "
            "back over the new ones. Open the file again after the step."),
)
_MACOS = (
    Caution("Leave the laptop open and plugged in", "The computer is kept awake while a step runs, but closing the lid, or an "
            "empty battery, still stops it."),
    Caution("Close a result file before a step ends", "Excel or Numbers keeps showing the old values, and saving there would put "
            "them back over the new ones. Open the file again after the step."),
)
_EVERYWHERE = (
    Caution("Open the program once", "Two copies working on the same job at the same time can spoil its results."),
    Caution("Check a value before you publish it", "The values are read by a program, and some are wrong. Each one has its "
            "sentence and its page: compare it with the paper."),
    Caution("Keep the PDFs for your own research", "Do not share or publish them: each publisher's licence says what is allowed."),
)


def for_system(platform: str = sys.platform) -> List[Caution]:
    own = {"darwin": _MACOS, "win32": _WINDOWS}.get(platform, _LINUX)
    return [*own, *_EVERYWHERE]


# --- The window -------------------------------------------------------------------------------------------------------
def wanted() -> bool:
    try:
        return not OFF.exists()
    except OSError:
        return True


def want(yes: bool) -> None:
    try:
        if yes:
            OFF.unlink(missing_ok=True)
        else:
            OFF.parent.mkdir(parents=True, exist_ok=True)
            OFF.touch()
    except OSError:
        pass  # a read-only home: shown again next time, nothing worse


def open_window(root, home: Optional[Path] = None, platform: str = sys.platform):
    """The window, over the main one. Returns it."""
    import tkinter as tk
    from tkinter import ttk

    from mme.extraction import about
    from mme.extraction.gui.dialogs import Dialog
    from mme.extraction.gui import theme

    home = Path(home or about.PROJECT_HOME)
    window = Dialog(root, f"Good to know on {system(platform)}", keep_awake=False)
    window.resizable(False, False)
    ttk.Label(window.body, text=f"Good to know on {system(platform)}", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
    table = ttk.Frame(window.body)
    table.pack(fill="x", pady=(8, 0))
    red = theme._MUST_SEE[0] if not theme.is_dark(window) else "#e57373"
    rows = [(caution, True) for caution in found_here(home, platform)] + [(caution, False) for caution in for_system(platform)]
    for row, (caution, here) in enumerate(rows):
        title = ttk.Label(table, text=caution.title, font=("TkDefaultFont", 11, "bold"), wraplength=210, justify="left")
        if here:  # found on this computer: something to do now
            title.configure(foreground=red)
        title.grid(row=row, column=0, sticky="nw", padx=(0, 14), pady=5)
        ttk.Label(table, text=caution.text, wraplength=440, justify="left").grid(row=row, column=1, sticky="w", pady=5)
    buttons = ttk.Frame(window.body)
    buttons.pack(fill="x", pady=(14, 0))
    never = tk.BooleanVar(window, value=not wanted())
    ttk.Checkbutton(buttons, text="Don't show this message again", variable=never,
                    command=lambda: want(not never.get())).pack(side="left")
    close = ttk.Button(buttons, text="I understand", style=theme.NEXT, command=window.destroy)
    close.pack(side="right")
    window.bind("<Return>", lambda event: window.destroy())
    close.focus_set()
    window.never, window.rows = never, rows  # for the tests
    return window


def show_at_start(root, delay_ms: int = 0) -> None:
    """Once the other questions of the start are answered (dock.when_free): never two windows at a time."""
    from .dock import when_free
    if wanted():
        when_free(root, lambda: open_window(root) if wanted() else None, delay_ms)
