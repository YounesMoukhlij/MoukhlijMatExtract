# mme_gui/keys_button.py
"""The “API keys” button of the main window. The keys that are set are checked in the background each time the window
opens, and again after keys are saved (WebScraping/averageScrap/keycheck.py: one small request per key, a few
seconds). A red badge on the button's corner counts the keys their service refused — expired, revoked, mistyped, a
subscription ended: 1, 2, 5, … — and is gone when none is. Clicked, the button checks again and opens a window that
lists every key with what came back, says what to do about a refused one, and opens the API keys window."""

import logging
import os
import threading
from typing import Callable, List, Optional

_COLOUR = "#5b3f8c"  # violet: apart from Requirements (red/green), Manual (blue) and Make commands (teal)
_BADGE = "#d32f2f"
_STATE_COLOURS = {"works": "#2e7d32", "refused": "#d32f2f", "limited": "#b26a00", "not checked": "#6b7280",
                  "cannot be checked": "#6b7280"}
_POLL_MS = 250
_WATCH_MS = 2000  # how often the keys are compared with those checked (no request: only when one changed)


def _keys_set() -> dict:
    """The keys of this run as they stand: what a check would ask about."""
    from WebScraping.averageScrap.keycheck import PARTNERS, PROBES
    names = (*PROBES, *(setting for setting, _ in PARTNERS.values()))
    return {name: os.environ.get(name, "").strip() for name in names}


class KeyChecker:
    """Runs the check on a thread of its own and tells its listeners, on the window's thread, when it starts and ends."""

    def __init__(self, root, check: Optional[Callable[[], list]] = None):
        self.root = root
        self.results: Optional[list] = None  # None: not checked yet
        self.error: Optional[Exception] = None
        self.running = False
        self._check = check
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

    @property
    def refused(self) -> list:
        from WebScraping.averageScrap.keycheck import refused
        return refused(self.results or [])

    def start(self, automatic: bool = False) -> bool:
        """Starts a check unless one is running. `automatic` (the window opening): not when MME_SKIP_KEY_CHECK turns
        the check off. True if a check was started."""
        from WebScraping.averageScrap import keycheck
        if self.running or (automatic and keycheck.disabled()):
            return False
        self.running = True
        found = {}

        def work():
            try:
                if self._check is not None:
                    found["results"] = self._check()
                else:
                    from WebScraping.averageScrap.job import load_env
                    load_env()  # the keys of ~/MoukhlijMatExtract/.env, as every part reads them
                    self._asked = _keys_set()
                    found["results"] = keycheck.check()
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

    def watch(self) -> None:
        """Checks again whenever a key was changed since the last check, from whichever window it was saved."""
        try:
            if not self.root.winfo_exists():
                return
        except Exception:  # the window is gone
            return
        if not self.running and self._asked is not None and _keys_set() != self._asked:
            self.start(automatic=True)
        self.root.after(_WATCH_MS, self.watch)


def _background(widget) -> str:
    from tkinter import ttk
    try:
        return ttk.Style(widget).lookup("TFrame", "background") or widget.winfo_toplevel().cget("background")
    except Exception:
        return widget.winfo_toplevel().cget("background")


def add_keys_button(parent, root, checker: Optional[KeyChecker] = None):
    """The “API keys” button with its badge, in a frame of its own (the badge sits over the button's corner).
    The frame carries `.checker` (KeyChecker), `.badge_count()` (the number shown, 0 when hidden), `.open()` (what a
    click does) and `.check()` (a check in the background, as when the window opens)."""
    import tkinter as tk

    from LocalExtraction.gui.theme import label_hover
    checker = checker or KeyChecker(root)
    holder = tk.Frame(parent, background=_background(parent), highlightthickness=0, bd=0)
    button = tk.Label(holder, text="API keys", cursor="hand2", font=("TkDefaultFont", 11, "bold"), fg="white",
                      background=_COLOUR, padx=12, pady=4, relief="raised", bd=1)
    button.pack(padx=(0, 9), pady=9)  # room for the badge over the top-right corner
    label_hover(button, lambda: _COLOUR)
    badge = tk.Canvas(holder, height=20, width=20, background=holder.cget("background"), highlightthickness=0, bd=0)
    shown = {"count": 0}

    def draw(count: int) -> None:
        shown["count"] = count
        badge.delete("all")
        if not count:
            badge.place_forget()
            return
        text = str(count) if count < 100 else "99+"
        width = 20 if len(text) == 1 else 12 + 7 * len(text)
        badge.configure(width=width)
        if width == 20:
            badge.create_oval(1, 1, 19, 19, fill=_BADGE, outline=_BADGE)
        else:
            _pill(badge, width)
        badge.create_text(width / 2, 10, text=text, fill="white", font=("TkDefaultFont", 10, "bold"))
        badge.place(in_=button, relx=1.0, rely=0.0, x=9, y=-9, anchor="ne")  # over the corner, within the frame
        tk.Misc.tkraise(badge)  # the widget: a Canvas's own lift() raises what is drawn on it

    def refresh() -> None:
        if checker.running:
            button.configure(text="Checking…")
        else:
            button.configure(text="API keys")
        draw(0 if checker.running and checker.results is None else len(checker.refused))

    checker.listen(refresh)

    def open_it(event=None):
        checker.start()
        return open_results(root, checker)

    for widget in (button, badge):
        widget.bind("<Button-1>", open_it)
        widget.configure(cursor="hand2")
    holder.checker = checker
    holder.badge_count = lambda: shown["count"]
    holder.open = open_it

    def check_and_watch() -> bool:
        started = checker.start(automatic=True)
        if started:
            checker.watch()
        return started
    holder.check = check_and_watch
    holder.button = button
    refresh()
    return holder


def _pill(canvas, width: int) -> None:
    """A red pill for a number of two digits or more."""
    canvas.create_oval(1, 1, 19, 19, fill=_BADGE, outline=_BADGE)
    canvas.create_oval(width - 19, 1, width - 1, 19, fill=_BADGE, outline=_BADGE)
    canvas.create_rectangle(10, 1, width - 10, 19, fill=_BADGE, outline=_BADGE)


def open_results(root, checker: KeyChecker):
    """The window of the check: every key that is set, what its service answered, what to do about a refused one."""
    from LocalExtraction.gui.single import open_once
    return open_once("api-key-check", "The check of the API keys", root, lambda: _ResultsWindow(root, checker).window)


class _ResultsWindow:
    def __init__(self, root, checker: KeyChecker):
        import tkinter as tk
        from tkinter import ttk

        from LocalExtraction.gui.theme import palette
        self.root, self.checker = root, checker
        self.window = tk.Toplevel(root)
        self.window.title("MoukhlijMatExtract · API keys check")
        self.window.geometry("760x520")
        self.colours = palette(root)
        frame = ttk.Frame(self.window, padding=(20, 16))
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Are the API keys still accepted?", style="Section.TLabel").pack(anchor="w")
        ttk.Label(frame, style="Muted.TLabel", wraplength=700, justify="left",
                  text="Each key that is set is sent once to its service, as the program sends it. Refused means the "
                       "service turned it down (HTTP 401 or 403): expired, revoked, mistyped, or a subscription that "
                       "ended. Not checked means the service did not answer — nothing is wrong with the key. Checked "
                       "each time the main window opens.").pack(anchor="w", pady=(2, 10))
        self.status = ttk.Label(frame)
        self.status.pack(anchor="w", pady=(0, 6))
        buttons = ttk.Frame(frame)
        buttons.pack(side="bottom", fill="x", pady=(12, 0))
        from LocalExtraction.gui.widgets import Scrolled
        listed = Scrolled(frame)  # many keys, or advice on several: the rest is a scroll away
        listed.pack(fill="both", expand=True)
        self.rows = ttk.Frame(listed.inner)
        self.rows.pack(fill="both", expand=True)
        self.again = ttk.Button(buttons, text="Check again", command=lambda: checker.start())
        self.again.pack(side="left")
        ttk.Button(buttons, text="Open the API keys window", command=self.open_keys).pack(side="left", padx=8)
        ttk.Button(buttons, text="Close", command=self.window.destroy).pack(side="right")
        self._unlisten = checker.listen(self.refresh)
        self.window.bind("<Destroy>", lambda e: e.widget is self.window and self._unlisten(), add="+")
        self.refresh()

    def open_keys(self) -> None:
        from LocalExtraction.gui.single import open_once
        from WebScraping.averageScrap.gui.dialogs import SettingsDialog
        open_once("api-keys", "The API keys window", self.window,
                  lambda: SettingsDialog(self.window, on_saved=lambda: self.checker.start()))

    def refresh(self) -> None:
        import tkinter as tk
        from tkinter import ttk

        from WebScraping.averageScrap.keycheck import advice
        for child in self.rows.winfo_children():
            child.destroy()
        checker = self.checker
        self.again.configure(state="disabled" if checker.running else "normal")
        if checker.running:
            self.status.configure(text="Checking …")
        elif checker.error is not None:
            self.status.configure(text=f"The check could not run: {type(checker.error).__name__}: {checker.error}")
        elif checker.results is not None:
            bad = len(checker.refused)
            works = sum(s.state == "works" for s in checker.results)
            self.status.configure(text=(f"{bad} key{'s' if bad != 1 else ''} refused · " if bad else "No key refused · ")
                                  + f"{works} accepted · {len(checker.results)} set")
        if not checker.results:
            if checker.results is not None and not checker.running:
                ttk.Label(self.rows, text="No API key is set. Open the API keys window to add one.").pack(anchor="w")
            return
        for status in checker.results:
            row = ttk.Frame(self.rows)
            row.pack(fill="x", pady=2)
            colour = _STATE_COLOURS.get(status.state, "#6b7280")
            dot = tk.Canvas(row, width=12, height=12, highlightthickness=0, background=_background(row))
            dot.create_oval(1, 1, 11, 11, fill=colour, outline=colour)
            dot.pack(side="left", padx=(0, 8))
            ttk.Label(row, text=status.label, width=36).pack(side="left")
            tk.Label(row, text=status.state, foreground=colour, background=_background(row),
                     font=("TkDefaultFont", 11, "bold"), width=16, anchor="w").pack(side="left")
            ttk.Label(row, text=status.detail, style="Muted.TLabel").pack(side="left")
            if status.state == "refused":
                ttk.Label(self.rows, text=advice(status), wraplength=650, justify="left",
                          style="Muted.TLabel").pack(anchor="w", padx=(20, 0), pady=(0, 6))
