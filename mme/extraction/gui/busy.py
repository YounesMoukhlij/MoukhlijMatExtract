# mme/extraction/gui/busy.py
"""A small window with a turning wheel whenever a click keeps the program busy.

    busy.install()                      # before the windows are built (crashlog.watch does it)
    busy.start(root) … busy.stop()      # around the window's loop (crashlog.run does it)
    busy.during(widget, still, text)    # work on another thread: shown while still() is true
    busy.Pace()                         # how often a window may read again by itself

Nothing has to be said for an action that freezes the window: every action of Tk runs through tkinter.CallWrapper, so
it is known when one runs, and a beat in the window's loop says when that loop last turned. An action under way and no
beat for DELAY_S: the window is frozen. A thread sees it and shows the wheel, which is drawn by another process
(busy_window.py) because this one cannot draw then.

Waiting for the person is not being busy: a question, a file dialog, a menu or a dialog that is open shows nothing.
Everything here is a comfort: when the wheel cannot be shown, the program works as before."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import commondialog, ttk
from typing import Callable, List, Optional, Tuple

from ..about import NO_CONSOLE
from .busy_window import NOTHING_DRAWN

DELAY_S = 0.4      # quicker than this, nothing is shown
_BEAT_MS = 100
_LOOK_S = 0.05
_START_MS = 800    # the wheel's process starts once the window is there: it does not slow the opening
_HELPER = Path(__file__).with_name("busy_window.py")

_stack: List[str] = []  # what the main thread is in, the latest last: "run" (an action) or "wait" (for the person)
_since = 0.0            # when the action under way began, or went on after a wait
_dialogs = 0            # questions and file dialogs of the system that are open
_installed = False
_watcher: Optional["Watcher"] = None


def _enter(what: str) -> None:
    global _since
    if what == "run" and _stack[-1:] != ["run"]:
        _since = time.monotonic()
    _stack.append(what)


def _leave() -> None:
    global _since
    if _stack and _stack.pop() == "wait":
        _since = time.monotonic()


def _on_main() -> bool:
    return threading.current_thread() is threading.main_thread()


def _wrapped(owner, name: str, what: str, dialog: bool = False) -> None:
    original = getattr(owner, name)

    def call(self, *args, **kwargs):
        global _dialogs
        if not _on_main():
            return original(self, *args, **kwargs)
        _enter(what)
        _dialogs += dialog
        try:
            return original(self, *args, **kwargs)
        finally:
            _dialogs -= dialog
            _leave()
    call.__name__, call.__doc__, call.__wrapped__ = name, original.__doc__, original
    setattr(owner, name, call)


def install() -> None:
    """Once per process, before the windows are built: an action made earlier is not seen."""
    global _installed
    if _installed:
        return
    _installed = True
    _wrapped(tk.CallWrapper, "__call__", "run")
    for name in ("wait_window", "wait_variable", "wait_visibility"):
        _wrapped(tk.Misc, name, "wait")
    tk.Misc.waitvar = tk.Misc.wait_variable
    _wrapped(tk.Menu, "tk_popup", "wait")  # macOS: returns when the menu is closed
    _wrapped(commondialog.Dialog, "show", "wait", dialog=True)  # messagebox, filedialog


class Helper:
    """The process that draws the wheel. One that ended is replaced — it ends by itself when nothing of it was drawn
    (busy_window.NOTHING_DRAWN) — except one that could not start, or that stopped as soon as it did."""

    AGAIN = 3    # other ones started for one showing, at most
    SOON_S = 5.0

    def __init__(self) -> None:
        self.process: Optional[subprocess.Popen] = None
        self.failed = False
        self.again = 0
        self._started = 0.0

    def start(self) -> None:
        if self._ended():
            code, process = self.process.returncode, self.process
            self.process = None
            _close(process.stdin)
            self.failed = code != NOTHING_DRAWN and time.monotonic() - self._started < self.SOON_S
            logging.getLogger(__name__).debug("The “Working” window ended (%s)", code)
        if self.process is not None or self.failed:
            return
        options = NO_CONSOLE or {"start_new_session": True}
        try:
            self._started = time.monotonic()
            self.process = subprocess.Popen([sys.executable, "-I", str(_HELPER)], stdin=subprocess.PIPE,
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
        except (OSError, ValueError):
            logging.getLogger(__name__).debug("The “Working” window could not start", exc_info=True)
            self.failed = True

    def _ended(self) -> bool:
        return self.process is not None and self.process.poll() is not None

    def gone(self) -> bool:
        """Whether the process that was told to show the wheel has ended: it is to be told again, to another one."""
        if self.failed or self.again >= self.AGAIN or not self._ended():
            return False
        self.again += 1
        return True

    def send(self, **order) -> None:
        if order["do"] == "hide":
            self.again = 0
        self.start()
        if self.failed:
            return
        try:
            self.process.stdin.write((json.dumps(order) + "\n").encode())
            self.process.stdin.flush()
        except (OSError, ValueError):  # it is ending: seen at the next look
            pass

    def close(self) -> None:
        process, self.process, self.failed = self.process, None, True
        if process is None:
            return
        _close(process.stdin)  # it ends by itself then
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def _close(pipe) -> None:
    try:
        pipe.close()
    except OSError:  # what was last written to it was not read
        pass


class Watcher:
    def __init__(self, root: tk.Misc, helper=None):
        self.root, self.helper = root, helper or Helper()
        self.beat = time.monotonic()
        self.over: Tuple[int, int, int, int] = (0, 0, 0, 0)
        self.pressed = ""      # the text of the button pressed last
        self.in_front = True   # one of the program's windows has the keyboard
        self.waits: List[tuple] = []             # (widget, still, text, since, behind)
        self.waiting: Optional[tuple] = None     # (text, since, behind) of the oldest one, for the thread
        self.shown = ""        # the text shown; "" none is
        self.dark = False
        self._ended = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------------------------ on the window's thread
    def start(self) -> None:
        from . import theme
        self.dark = theme.is_dark(self.root)
        self.root.bind_all("<ButtonPress-1>", self._press, add="+")
        self.root.bind_all("<KeyPress>", self._key, add="+")
        self._beat()
        self.root.after(_START_MS, self._go)

    def _go(self) -> None:
        self._thread = threading.Thread(target=self._watch, name="mme-busy", daemon=True)
        self._thread.start()

    def _press(self, event) -> None:
        self.pressed = ""
        widget = event.widget
        try:
            if isinstance(widget, (ttk.Button, tk.Button, ttk.Checkbutton, ttk.Radiobutton)):
                self.pressed = str(widget.cget("text"))
            self._measure(widget.winfo_toplevel())
        except (tk.TclError, AttributeError):
            pass

    def _key(self, event) -> None:
        self.pressed = ""

    def _measure(self, window) -> None:
        if window.winfo_viewable():
            self.over = (window.winfo_rootx(), window.winfo_rooty(), window.winfo_width(), window.winfo_height())

    def _beat(self) -> None:
        if self._ended.is_set():
            return
        try:
            focused = str(self.root.tk.call("focus", "-displayof", self.root._w))
            self.in_front = bool(focused)
            if focused:
                self._measure(self.root.nametowidget(focused).winfo_toplevel())
        except (tk.TclError, KeyError, AttributeError):  # a list of a combobox, which tkinter does not know
            pass
        self.waits = [wait for wait in self.waits if self._still(wait)]
        self.waiting = (*self.waits[0][2:4], any(wait[4] for wait in self.waits)) if self.waits else None
        self.beat = time.monotonic()
        try:
            self.root.after(_BEAT_MS, self._beat)
        except tk.TclError:
            self._ended.set()

    @staticmethod
    def _still(wait) -> bool:
        widget, still = wait[:2]
        try:
            return bool(widget.winfo_exists() and still())
        except Exception:  # its window is gone
            return False

    def during(self, widget: tk.Misc, still: Callable[[], bool], text: str, behind: bool = False) -> None:
        try:  # shown over the window the work is for, also when another window had the keyboard last
            self._measure(widget.winfo_toplevel())
        except (tk.TclError, AttributeError):
            pass
        self.waits.append((widget, still, text, time.monotonic(), behind))
        self.waiting = (*self.waits[0][2:4], any(wait[4] for wait in self.waits))

    # ------------------------------------------------------------------------------------------- on its own thread
    def wanted(self, now: float) -> Optional[str]:
        """What to show now: the text of the action the program is busy with, or None."""
        if _dialogs:
            return None
        waiting = self.waiting
        if waiting and waiting[2] and now - waiting[1] > DELAY_S:
            return waiting[0] or "Working …"  # asked from outside the program (Ctrl-C in the terminal)
        if not self.in_front:
            return None
        if waiting and now - waiting[1] > DELAY_S:
            return waiting[0] or "Working …"
        quiet = now - self.beat
        if _stack[-1:] == ["run"] and now - max(self.beat, _since) > DELAY_S:
            return self.pressed or "Working …"
        if self.shown and quiet > DELAY_S and _stack[-1:] != ["wait"]:
            return self.shown  # the action is over, but the window is still drawing what it made
        return None

    def look(self) -> None:
        text = self.wanted(time.monotonic()) or ""
        if text == self.shown and not (text and self.helper.gone()):
            return
        if text:
            self.helper.send(do="show", over=list(self.over), text=text, dark=self.dark)
        else:
            self.helper.send(do="hide")
        self.shown = text

    def _watch(self) -> None:
        self.helper.start()
        while not self._ended.wait(_LOOK_S):
            self.look()

    def stop(self) -> None:
        self._ended.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self.helper.close()


def start(root: tk.Misc) -> None:
    global _watcher
    if _watcher is not None:
        return
    try:
        install()
        _watcher = Watcher(root)
        _watcher.start()
    except Exception:  # the window opens without it
        logging.getLogger(__name__).debug("The “Working” window is off", exc_info=True)


def stop() -> None:
    global _watcher
    watcher, _watcher = _watcher, None
    if watcher is not None:
        watcher.stop()


def during(widget: tk.Misc, still: Callable[[], bool], text: str = "", behind: bool = False) -> None:
    """Work on another thread that the person asked for, with no bar of its own: the wheel is shown until still() is
    false or `widget` is closed. Called on the window's thread; still() is asked there too. `behind`: shown also
    while none of the program's windows has the keyboard (asked from the terminal, which has it)."""
    if _watcher is not None:
        _watcher.during(widget, still, text, behind)


class Pace:
    """A window that reads its records again by itself, every few seconds, rests between two readings ten times what the last
    one took: a job of 290,000 papers takes 7 seconds to count, and kept the computer busy for as long as its window was open."""
    REST = 10

    def __init__(self) -> None:
        self._began = self._until = 0.0

    def begin(self) -> None:
        self._began = time.monotonic()

    def end(self) -> None:
        now = time.monotonic()
        self._until = now + self.REST * (now - self._began)

    def rested(self) -> bool:
        return time.monotonic() >= self._until


STOPPING = "Stopping — saving the work"


def stopping(widget: tk.Misc, still: Callable[[], bool], behind: bool = False) -> None:
    """A step that was told to stop and is saving what it finished: the wheel is shown until it has ended."""
    during(widget, still, STOPPING, behind)
