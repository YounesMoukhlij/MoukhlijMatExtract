# mme/web/averageScrap/gui/keys_button.py
"""The “API keys…” button of the Web scraping and Classification windows. The keys that are set are checked in the
background each time the window opens, and again after keys are saved (keycheck.py: one small request per key, a few
seconds). A red badge on the button's corner counts the keys their service refused — not active yet, expired, revoked,
mistyped, a subscription ended — and is gone when none is. Clicked, the button opens the API keys window (dialogs.SettingsDialog),
where the card of each key says what its service answered and what to do about a refused one."""

import logging
import os
import threading
from typing import Callable, List, Optional, Sequence

_BADGE = "#d32f2f"
_POLL_MS = 250
_WATCH_MS = 2000  # how often the keys are compared with those checked (no request: only when one changed)


class KeyChecker:
    """Runs the check on a thread of its own and tells its listeners, on the window's thread, when it starts and ends."""

    def __init__(self, root, check: Optional[Callable[[], list]] = None, names: Optional[Sequence[str]] = None):
        """`names`: the settings to check alone (the Classification window: those of the structure databases)."""
        self.root = root
        self.names = names
        self.results: Optional[list] = None  # None: not checked yet
        self.error: Optional[Exception] = None
        self.running = False
        self._check = check
        self._watching = False
        self._listeners: List[Callable[[], None]] = []
        self._asked: Optional[dict] = None  # the keys the last check asked about

    def listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: listener in self._listeners and self._listeners.remove(listener)

    def _tell(self) -> None:
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:  # said in the log, and the others are still told
                logging.getLogger(__name__).exception("The API keys check could not be shown")

    def _keys_set(self) -> dict:
        """The keys of this run as they stand: what a check would ask about."""
        from mme.web.averageScrap.keycheck import PARTNERS, PROBES
        names = (*PROBES, *(setting for setting, _ in PARTNERS.values()))
        return {name: os.environ.get(name, "").strip() for name in names if self.names is None or name in self.names}

    @property
    def refused(self) -> list:
        from mme.web.averageScrap.keycheck import refused
        return refused(self.results or [])

    def start(self, automatic: bool = False) -> bool:
        """Starts a check unless one is running. `automatic` (the window opening): not when MME_SKIP_KEY_CHECK turns
        the check off. True if a check was started."""
        from mme.web.averageScrap import keycheck
        if self.running or (automatic and keycheck.disabled()):
            return False
        self.running = True
        found = {}

        def work():
            try:
                if self._check is not None:
                    found["results"] = self._check()
                else:
                    from mme.web.averageScrap.job import load_env
                    load_env()  # the keys of ~/MoukhlijMatExtract/.env, as every part reads them
                    self._asked = self._keys_set()
                    found["results"] = keycheck.check(names=self.names)
            except Exception as error:  # the check must never trouble the window
                found["error"] = error

        thread = threading.Thread(target=work, name="mme-key-check", daemon=True)
        thread.start()

        def poll():
            try:
                if not self.root.winfo_exists():
                    return
            except Exception:  # the window is gone
                return
            if thread.is_alive():
                self.root.after(_POLL_MS, poll)
                return
            self.running = False
            self.error = found.get("error")
            self.results = found.get("results", self.results if self.error else [])
            for line in keycheck.summary(self.results or []):
                print(line)
            self._tell()

        self._tell()
        self.root.after(_POLL_MS, poll)
        return True

    def check_and_watch(self) -> bool:
        """What a window does as it opens: a check in the background, then another whenever a key changes."""
        started = self.start(automatic=True)
        if started and not self._watching:
            self._watching = True
            self.root.after(_WATCH_MS, self.watch)
        return started

    def watch(self) -> None:
        """Checks again whenever a key was changed since the last check, from whichever window it was saved."""
        try:
            if not self.root.winfo_exists():
                return
        except Exception:  # the window is gone
            return
        if not self.running and self._asked is not None and self._keys_set() != self._asked:
            self.start(automatic=True)
        self.root.after(_WATCH_MS, self.watch)


def _background(widget) -> str:
    from tkinter import ttk
    try:
        return ttk.Style(widget).lookup("TFrame", "background") or widget.winfo_toplevel().cget("background")
    except Exception:
        return widget.winfo_toplevel().cget("background")


def add_keys_button(parent, checker: KeyChecker, open_keys: Callable[[], object], text: str = "API keys…"):
    """The “API keys…” button with its badge, in a frame of its own (the badge sits over the button's corner).
    `open_keys` opens the API keys window: what a click does. The frame carries `.button`, `.checker` and
    `.badge_count()` (the number shown, 0 when hidden)."""
    import tkinter as tk
    from tkinter import ttk

    holder = ttk.Frame(parent)
    button = ttk.Button(holder, text=text, command=open_keys)
    button.pack(padx=(0, 10), pady=6)  # room for the badge over the top-right corner
    badge = tk.Canvas(holder, height=20, width=20, background=_background(parent), highlightthickness=0, bd=0,
                      cursor="hand2")
    badge.bind("<ButtonRelease-1>", lambda event: button.invoke())
    shown = {"count": 0}

    def draw(count: int) -> None:
        shown["count"] = count
        badge.delete("all")
        if not count:
            badge.place_forget()
            return
        label = str(count)
        width = 20 if len(label) == 1 else 12 + 7 * len(label)
        badge.configure(width=width)
        if width == 20:
            badge.create_oval(1, 1, 19, 19, fill=_BADGE, outline=_BADGE)
        else:
            _pill(badge, width)
        badge.create_text(width / 2, 10, text=label, fill="white", font=("TkDefaultFont", 10, "bold"))
        badge.place(relx=1.0, y=0, anchor="ne")
        tk.Misc.tkraise(badge)  # the widget: a Canvas's own lift() raises what is drawn on it

    unlisten = checker.listen(lambda: draw(len(checker.refused)))
    holder.bind("<Destroy>", lambda event: event.widget is holder and unlisten(), add="+")
    holder.checker, holder.button, holder.badge_count = checker, button, lambda: shown["count"]
    draw(len(checker.refused))
    return holder


def _pill(canvas, width: int) -> None:
    """A red pill for a number of two digits or more."""
    canvas.create_oval(1, 1, 19, 19, fill=_BADGE, outline=_BADGE)
    canvas.create_oval(width - 19, 1, width - 1, 19, fill=_BADGE, outline=_BADGE)
    canvas.create_rectangle(10, 1, width - 10, 19, fill=_BADGE, outline=_BADGE)
