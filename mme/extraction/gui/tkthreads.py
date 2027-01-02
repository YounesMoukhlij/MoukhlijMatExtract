# mme/extraction/gui/tkthreads.py
"""A window and the threads that work beside it (they read a database, extract, rank, download).

  - Tk variables, images and fonts are released on the main thread only. Python's garbage collector can free a
    window's StringVar / BooleanVar, its pictures (the charts of the Statistics window, a page of the Verify
    window) or its fonts on whichever thread happens to be running. Releasing it there means a call into Tcl from
    that thread: it waits for the main thread, and fails ("main thread is not in main loop") once the window's
    loop has ended — the kind of call from the wrong thread that can bring Tk down on macOS. `install(root)` makes
    such a release wait in a queue that the main thread empties.
  - The window has its turn at once. Each time a window is drawn, moved or clicked, Tk calls Python, up to a
    thousand times in a row, and each call waits until the thread that computes lets go of Python: 5 ms unless it
    is told otherwise. Local extraction opened on a database of 30,000 papers without answering for 5 seconds."""

import queue
import sys
import threading
import tkinter as tk
from tkinter import font as tkfont

TURN = 0.0005  # seconds a thread may compute while the window waits
_LATER: "queue.SimpleQueue" = queue.SimpleQueue()
_original = tk.Variable.__del__
_original_image = tk.Image.__del__
_original_font = tkfont.Font.__del__
_EVERY_MS = 2000


def _release(variable: tk.Variable) -> None:
    if threading.current_thread() is threading.main_thread():
        _original(variable)
    elif getattr(variable, "_tk", None) is not None:
        _LATER.put(("variable", variable._tk, variable._name, variable._tclCommands))
        variable._tk = None


def _release_image(image: tk.Image) -> None:
    if threading.current_thread() is threading.main_thread():
        _original_image(image)
    elif getattr(image, "name", None) and getattr(image, "tk", None) is not None:
        _LATER.put(("image", image.tk, image.name, ()))
        image.name = None  # the original release then does nothing


def _release_font(font: tkfont.Font) -> None:
    if threading.current_thread() is threading.main_thread():
        _original_font(font)
    elif getattr(font, "delete_font", False) and getattr(font, "_tk", None) is not None:
        _LATER.put(("font", font._tk, font.name, ()))
        font.delete_font = False  # the original release then does nothing


def release_waiting() -> int:
    """Releases the variables, images and fonts freed on other threads; returns how many (main thread only)."""
    count = 0
    while True:
        try:
            kind, interpreter, name, commands = _LATER.get_nowait()
        except queue.Empty:
            return count
        count += 1
        try:
            if kind in ("image", "font"):
                interpreter.call(kind, "delete", name)
                continue
            if interpreter.getboolean(interpreter.call("info", "exists", name)):
                interpreter.globalunsetvar(name)
            for command in commands or ():
                interpreter.deletecommand(command)
        except (tk.TclError, RuntimeError):
            pass  # its interpreter is gone with its window


def install(root: tk.Misc) -> None:
    """Once per Tk interpreter (theme.apply calls it)."""
    sys.setswitchinterval(min(TURN, sys.getswitchinterval()))
    tk.Variable.__del__ = _release
    tk.Image.__del__ = _release_image
    tkfont.Font.__del__ = _release_font

    def every() -> None:
        release_waiting()
        try:
            root.after(_EVERY_MS, every)
        except tk.TclError:
            pass
    root.after(_EVERY_MS, every)
