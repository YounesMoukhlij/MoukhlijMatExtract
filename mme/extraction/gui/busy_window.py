# mme/extraction/gui/busy_window.py
"""The small “Working …” window: the program's mark and name, what it is busy with, for how long, a turning wheel: a program of its own, started by busy.py.

A window whose program is busy cannot draw, so a wheel inside it would stand still exactly when it is needed. This
one runs beside it and only reads orders, one JSON object per line on its standard input:

    {"do": "show", "over": [x, y, width, height], "text": "Refresh", "dark": false}
    {"do": "hide"}

It ends when its input closes, so it never outlives the window it serves. It needs nothing but Python and Tk (it is
started with `python -I`), takes neither the keyboard nor the focus, and has no icon in the Dock or the taskbar.

macOS can stop drawing the windows of a program that has been open for hours: this one was then an empty box. It is
seen only once its words are drawn, and ends with NOTHING_DRAWN when they are not: busy.py starts another one."""

import json
import os
import queue
import runpy
import signal
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

BRAND = runpy.run_path(str(Path(__file__).with_name("brand.py")))  # by its path: `python -I` knows no package
NAME = "MoukhlijMatExtract (MME)"
WIDTH, HEIGHT = 420, 150  # at least: larger where the letters are
DOTS, TURN_MS = 12, 70
AT_LEAST_S = 0.4   # once shown it stays this long: no flash
SECONDS_AFTER = 3  # from then on it says for how long
NOTHING_DRAWN = 3  # how its program ends when none of it was drawn
TURNS_TO_DRAW = 8  # turns of the wheel it is given to be drawn (a busy computer turns it slower, and draws it slower)
LIGHT = {"back": "#ffffff", "ink": "#1f2328", "muted": "#6b7280", "line": "#b9c2ce", "wheel": "#1f4e79"}
DARK = {"back": "#2a2e35", "ink": "#eef0f2", "muted": "#9ba3ad", "line": "#4a515c", "wheel": "#7fa8e0"}


def place(over, width: int = WIDTH, height: int = HEIGHT) -> str:
    """The middle of the window it is shown over, as a Tk geometry (a screen on the left has negative places)."""
    x, y, w, h = over
    return f"{width}x{height}+{int(x + (w - width) / 2)}+{int(y + (h - height) / 2)}"


def mix(back: str, front: str, share: float) -> str:
    a, b = (tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5)) for colour in (back, front))
    return "#{:02x}{:02x}{:02x}".format(*(round(p + (q - p) * share) for p, q in zip(a, b)))


def lasted(seconds: int) -> str:
    return f"{seconds} s" if seconds < 60 else f"{seconds // 60} min {seconds % 60:02d} s"


def shorten(text: str, most: int = 90) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def stay_in_the_background() -> None:
    """macOS: a program that never comes to the front (NSApplicationActivationPolicyProhibited): no Dock icon, and
    the window being worked in keeps the focus. Elsewhere a window without a frame is enough."""
    if sys.platform != "darwin":
        return
    import ctypes
    import ctypes.util
    try:
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        pointer = ctypes.c_void_p
        objc.objc_getClass.restype, objc.objc_getClass.argtypes = pointer, [ctypes.c_char_p]
        objc.sel_registerName.restype, objc.sel_registerName.argtypes = pointer, [ctypes.c_char_p]
        address = ctypes.cast(objc.objc_msgSend, pointer).value
        app = ctypes.CFUNCTYPE(pointer, pointer, pointer)(address)(
            objc.objc_getClass(b"NSApplication"), objc.sel_registerName(b"sharedApplication"))
        ctypes.CFUNCTYPE(ctypes.c_bool, pointer, pointer, ctypes.c_long)(address)(
            app, objc.sel_registerName(b"setActivationPolicy:"), 2)
    except Exception:  # another macOS: it only shows an icon in the Dock
        pass


class BusyWindow:
    def __init__(self, root: tk.Tk, alpha: float = 1.0):
        """`alpha`: how opaque it is once drawn (the tests leave it out of sight)."""
        self.root = root
        root.withdraw()
        self.window = window = tk.Toplevel(root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.configure(highlightthickness=1)
        self.top = tk.Frame(window)  # the program: its mark and its name
        self.top.pack(fill="x", padx=18, pady=(12, 8))
        self.mark = tk.Canvas(self.top, width=28, height=28, highlightthickness=0, borderwidth=0)
        self.mark.pack(side="left", padx=(0, 10))
        self.name = tk.Label(self.top, text=NAME, anchor="w", font=("TkDefaultFont", 13, "bold"))
        self.name.pack(side="left", fill="x", expand=True)
        self.rule = tk.Frame(window, height=1)
        self.rule.pack(fill="x")
        self.body = tk.Frame(window)
        self.body.pack(fill="both", expand=True, padx=18, pady=(8, 12))
        self.wheel = tk.Canvas(self.body, width=44, height=44, highlightthickness=0, borderwidth=0)
        self.wheel.pack(side="left", padx=(0, 14))
        self.words = tk.Frame(self.body)
        self.words.pack(side="left", fill="x", expand=True)
        # What it is busy with: on two lines when it is long.
        self.title = tk.Label(self.words, anchor="w", justify="left", wraplength=WIDTH - 110, font=("TkDefaultFont", 13))
        self.title.pack(fill="x")
        self.line = tk.Label(self.words, anchor="w")
        self.line.pack(fill="x", pady=(2, 0))
        self.dots = []
        from math import cos, pi, sin
        for i in range(DOTS):
            angle = 2 * pi * i / DOTS
            x, y = 22 + 16 * sin(angle), 22 - 16 * cos(angle)
            self.dots.append(self.wheel.create_oval(x - 3, y - 3, x + 3, y + 3, outline=""))
        self.colours, self.turn, self.shown_at, self.text = LIGHT, 0, None, ""
        self._turning = self._hiding = None
        # macOS sends <Expose> as it draws a window, and only then: whether this one was is checked there.
        self.checks = root.tk.call("tk", "windowingsystem") == "aqua"
        self.alpha = alpha
        self.drawn, self._turns = True, 0  # since it was shown last
        self.title.bind("<Expose>", self._was_drawn)

    def show(self, over, text: str = "", dark: bool = False) -> None:
        if self._hiding is not None:
            self.root.after_cancel(self._hiding)
            self._hiding = None
        self.colours = c = DARK if dark else LIGHT
        self.text = shorten(text)
        for widget in (self.window, self.top, self.mark, self.name, self.body, self.wheel, self.words, self.title, self.line):
            widget.configure(background=c["back"])
        self.rule.configure(background=c["line"])
        self.mark.delete("all")
        BRAND["draw"](self.mark, 28, dark)
        self.name.configure(foreground=c["ink"])
        self.title.configure(text=self.text or "Working …")
        self.window.configure(highlightbackground=c["line"], highlightcolor=c["line"])
        self.title.configure(foreground=c["ink"])
        self.line.configure(foreground=c["muted"])
        self.window.update_idletasks()
        self.window.geometry(place(over, max(WIDTH, self.window.winfo_reqwidth()), max(HEIGHT, self.window.winfo_reqheight())))
        if self.shown_at is None:
            self.shown_at = time.monotonic()
            self.drawn, self._turns = not self.checks, 0
            self.window.attributes("-alpha", self.alpha if self.drawn else 0.0)
            self.window.deiconify()
        self.window.lift()
        self.window.attributes("-topmost", False)  # macOS forgets it for a window that was hidden: said again
        self.window.attributes("-topmost", True)
        if self._turning is None:
            self._turn()

    def _was_drawn(self, event: "tk.Event") -> None:
        if not self.drawn and self.shown_at is not None:
            self.drawn = True
            self.root.after(1, lambda: self.window.attributes("-alpha", self.alpha))  # the drawing ends first

    def give_up(self) -> None:
        os._exit(NOTHING_DRAWN)  # at once: nothing is left to close, and a loop that draws nothing may not end

    def _turn(self) -> None:
        self._turns += 1
        if not self.drawn and self._turns > TURNS_TO_DRAW:
            self.give_up()
        for i, dot in enumerate(self.dots):
            behind = (self.turn - i) % DOTS  # 0: the head of the wheel, then fading
            self.wheel.itemconfigure(dot, fill=mix(self.colours["back"], self.colours["wheel"],
                                                   max(0.15, 1 - behind / DOTS)))
        self.turn = (self.turn + 1) % DOTS
        seconds = int(time.monotonic() - self.shown_at)
        self.line.configure(text="Please wait" + (f" · {lasted(seconds)}" if seconds >= SECONDS_AFTER else " …"))
        self._turning = self.root.after(TURN_MS, self._turn)

    def hide(self) -> None:
        if self.shown_at is None or self._hiding is not None:
            return
        left = AT_LEAST_S - (time.monotonic() - self.shown_at)
        self._hiding = self.root.after(max(1, int(left * 1000)), self._hide)

    def _hide(self) -> None:
        self._hiding = None
        if self._turning is not None:
            self.root.after_cancel(self._turning)
            self._turning = None
        self.shown_at = None
        self.window.withdraw()


def main() -> None:
    for name in ("SIGINT", "SIGHUP"):  # Ctrl-C is for the program it serves: it ends with it
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.SIG_IGN)
    orders: "queue.SimpleQueue" = queue.SimpleQueue()

    def read() -> None:
        for line in sys.stdin:
            orders.put(line)
        orders.put(None)
    root = tk.Tk()
    stay_in_the_background()
    window = BusyWindow(root)
    threading.Thread(target=read, daemon=True).start()

    def follow() -> None:
        while True:
            try:
                line = orders.get_nowait()
            except queue.Empty:
                break
            if line is None:
                root.destroy()
                return
            order = json.loads(line)
            if order.pop("do") == "show":
                window.show(**order)
            else:
                window.hide()
        root.after(30, follow)
    follow()
    root.mainloop()


if __name__ == "__main__":
    main()
