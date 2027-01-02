# mme/extraction/gui/layout.py
"""Windows that fit the screen they open on, and areas a person resizes by dragging the line between them.

    complete(window)               `with complete(window): …` what builds it: seen once all of it is there
    place(window, size, minsize)   the size asked for, fitted to the screen (a little larger on a large one, never
                                   larger than what the menu bar and the dock or taskbar leave), centred — a dialog
                                   over the window it belongs to
    over(window, parent)           a dialog as large as what it holds, always, over the window it belongs to
    as_tall_as(window, body, needs)  a window that stays as tall as what it holds, until a person resizes it
    minimum(window, width, height) a smallest size the screen can hold
    holds(window, row, around)     that smallest size made wide enough for a row of buttons, whatever the text
    wraps(row)                     a row of buttons whose last ones go on a line under it where it is too narrow for all
    shares(split, part)            the line between two lists, so that both show some rows in a short window
    Stack(parent)                  controls above (built in `.host`, scrolling when short), tabs below (`.below`),
                                   a line to drag between them"""

from __future__ import annotations

import time
import tkinter as tk
from contextlib import contextmanager
from tkinter import ttk
from typing import Callable, Iterable, Iterator, Optional, Sequence, Tuple, Union

Size = Union[str, Sequence[int]]
_LARGE = (1600, 1000)   # a screen beyond this gets windows up to GROW times larger than asked
GROW = 1.3
# The text of the windows is wider on some systems (Ubuntu's) than on the one their sizes were chosen on (macOS: 6.1
# pixels a letter): the windows are made wider by as much, so that no button is cut.
_SAMPLE, _SAMPLE_WIDTH, WIDER = "Open the results folder", 140, 1.35
STILL = 60              # milliseconds a row of buttons must stay wide before it goes back on fewer lines
ANSWER = 1.0            # seconds after a size was given: one the window has by then is the system's answer, not a person's
EDGE = 6                # pixels between the edge of a window and what it holds: thin, the content takes the room
MARGIN = EDGE + 2       # around what is read rather than worked in: the title band, the footer, the dialogs
BOX = (6, 2, 6, 4)      # inside a titled box (ttk.LabelFrame), whose title has a line of its own above
BOOK = (EDGE, 4, EDGE, 2)  # around tabs that fill a window from one edge to the other


def _pair(size: Size) -> Tuple[int, int]:
    if isinstance(size, str):
        width, height = (int(n) for n in size.lower().split("x"))
        return width, height
    return int(size[0]), int(size[1])


@contextmanager
def complete(window: tk.Misc) -> Iterator[tk.Misc]:
    """Keeps a window out of sight while it is built: Tk shows it as soon as it can, an empty box for a second or more on
    a slow computer."""
    window.withdraw()
    try:
        yield window
        window.update_idletasks()  # everything has its place
    finally:
        window.deiconify()


def usable(widget: tk.Misc) -> Tuple[int, int]:
    """What a window may take of the screen: the width less a margin, the height less the menu bar and the dock or
    taskbar."""
    return int(widget.winfo_screenwidth() * 0.96), int(widget.winfo_screenheight() * 0.88)


def text_factor(widget: tk.Misc) -> float:
    """How much wider the text of this system is than where the sizes were chosen (never less than 1)."""
    from tkinter import font
    try:
        measured = font.nametofont("TkDefaultFont", root=widget).measure(_SAMPLE)
    except tk.TclError:
        return 1.0
    return min(WIDER, max(1.0, measured / _SAMPLE_WIDTH))


def fitted(widget: tk.Misc, size: Size) -> Tuple[int, int]:
    """The size asked for, for this screen: wider where the text is, grown on a large screen, cut to what the screen
    can show."""
    width, height = _pair(size)
    width = int(width * text_factor(widget))
    grow = min(GROW, max(1.0, min(widget.winfo_screenwidth() / _LARGE[0], widget.winfo_screenheight() / _LARGE[1])))
    room_w, room_h = usable(widget)
    return min(int(width * grow), room_w), min(int(height * grow), room_h)


def minimum(window: tk.Misc, width: int, height: int) -> Tuple[int, int]:
    """Sets (and returns) a smallest size the screen can hold."""
    room_w, room_h = usable(window)
    size = min(width, room_w), min(height, room_h)
    window.minsize(*size)
    return size


def holds(window: tk.Misc, row: tk.Misc, around: int) -> None:
    """The smallest width of `window` raised, if need be, to what `row` (its longest row of buttons) and the `around`
    pixels beside it take: no button is cut where the text is wider (Linux, a larger font), as far as the screen
    allows. Computed from what the row asks for, not measured on the window drawn: it is still settling then."""
    window.update_idletasks()
    low_w, low_h = window.minsize()
    # a row that wraps may be on two lines already: what it takes on one
    asked = max(row.winfo_reqwidth(), row.one_line() if hasattr(row, "one_line") else 0)
    needed = min(asked + around, usable(window)[0])
    if needed > low_w:
        window.minsize(needed, low_h)


def wraps(row: tk.Misc, width: int = 0) -> None:
    """Call it once the buttons of `row` are packed (side by side, each at the size it asks for): those the row is too
    narrow for go on a line under it, and come back when it is wide enough. Packed alone, the last ones were cut, then
    not shown at all. One the window shows or hides later is followed too.

    `width`: how wide the row is, in a window as large as what it holds; its buttons are placed once, for it. Such a row
    must not follow the width it has: two lines made the window narrower and one line wider, each calling for the other,
    without end.

    The row then says how wide it is with all its buttons side by side: `row.one_line()`."""
    ruler = ttk.Frame(row, height=1)  # as wide as the row: what its buttons are measured against
    packed: dict = {}                 # each button, and how it was packed
    lines: list = []                  # the lines under the first one
    asked = {"fit": False, "fewer": False}
    main = row.nametowidget(".")      # what waits is asked of it, not of the row: the row may be gone by then

    def where(child: tk.Misc) -> str:
        return str(child.pack_info()["in"]) if child.winfo_manager() == "pack" else ""

    def takes(child: tk.Misc) -> int:
        beside = packed[child]["padx"]
        return child.winfo_reqwidth() + (sum(beside) if isinstance(beside, tuple) else 2 * int(beside))

    def soon(event: tk.Event) -> None:
        """Once for all of them: each button says when it is drawn, moved or hidden."""
        if not asked["fit"]:
            asked["fit"] = True
            main.after_idle(fit)

    def later() -> None:
        asked["fewer"] = False
        fit(still_wide=True)

    def fit(event: Optional[tk.Event] = None, still_wide: bool = False) -> None:
        asked["fit"] = False
        try:
            for child in row.pack_slaves():
                if child is not ruler and child not in lines and child not in packed:
                    packed[child] = {name: value for name, value in child.pack_info().items() if name != "in"}
                    if not width:
                        for sequence in ("<Configure>", "<Map>", "<Unmap>"):
                            child.bind(sequence, soon, add="+")
            room = width or ruler.winfo_width()
            if room <= 1:  # not drawn yet
                return
            wanted: list = [[]]
            taken = 0
            for child in packed:
                if not where(child):
                    continue
                wide = takes(child)
                if wanted[-1] and taken + wide > room:
                    wanted.append([])
                    taken = 0
                wanted[-1].append(child)
                taken += wide
            now = [[child for child in packed if where(child) == str(host)] for host in (row, *lines)]
            wanted, now = [line for line in wanted if line], [line for line in now if line]
            if wanted == now:
                return
            if len(wanted) < len(now) and not still_wide:
                # Wide enough for fewer lines: only if it still is in a moment. A window that is taking its size is wide
                # for an instant, and narrow again because of them.
                if not asked["fewer"]:
                    asked["fewer"] = True
                    main.after(STILL, later)
                return
            for child in packed:
                if where(child):
                    child.pack_forget()
            for line in lines:
                line.destroy()
            lines[:] = [ttk.Frame(row) for _ in wanted[1:]]
            for line in reversed(lines):
                line.lower()  # under the buttons, which stay children of the row
                line.pack(side="bottom", fill="x", pady=(4, 0))
            for host, children in zip((row, *lines), wanted):
                for child in children:
                    child.pack(in_=host, **packed[child])
        except tk.TclError:  # the window is closing
            pass

    if not width:
        first = row.pack_slaves()[:1]
        ruler.pack(side="top", fill="x", **({"before": first[0]} if first else {}))
        ruler.bind("<Configure>", fit, add="+")
    fit()
    row.one_line = lambda: sum(takes(child) for child in packed if where(child))


def shares(split: ttk.PanedWindow, part: float) -> None:
    """The line between two lists one above the other: the upper one has `part` of the height. Left to their weights, a
    short window showed the heading of one of them and no row. Once dragged, the line stays where it was put."""
    line = {"by_hand": False, "height": 0}

    def put(event: tk.Event) -> None:
        height = split.winfo_height()
        if height > 1 and height != line["height"] and not line["by_hand"]:
            line["height"] = height
            split.sashpos(0, int(height * part))
    split.bind("<Configure>", put, add="+")
    split.bind("<ButtonRelease-1>", lambda event: line.update(by_hand=True), add="+")


def place(window: tk.Misc, size: Size, minsize: Optional[Size] = None, parent: Optional[tk.Misc] = None,
          exact: bool = False) -> Tuple[int, int]:
    """Sizes `window` for the screen and centres it: on the screen, or over `parent` (a dialog). `exact`: the size is that
    of what it holds, and only cut to what the screen can show. Returns the size it will have (Tk does not say it of a
    window not seen yet)."""
    room_w, room_h = usable(window)
    width, height = (min(_pair(size)[0], room_w), min(_pair(size)[1], room_h)) if exact else fitted(window, size)
    if minsize is not None:
        low_w, low_h = minimum(window, *_pair(minsize))
        width, height = max(width, low_w), max(height, low_h)
    screen_w, screen_h = window.winfo_screenwidth(), window.winfo_screenheight()
    if parent is not None and parent.winfo_ismapped():
        top = parent.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - width) // 2
        y = top.winfo_rooty() + (top.winfo_height() - height) // 3
    else:
        x, y = (screen_w - width) // 2, max((screen_h - height) // 3, 0)
    x = min(max(x, 0), max(screen_w - width, 0))
    y = min(max(y, 0), max(screen_h - height, 0))
    window.geometry(f"{width}x{height}+{x}+{y}")
    return width, height


def as_tall_as(window: tk.Misc, body: tk.Misc, needs: Callable[[], int]) -> None:
    """Keeps `window` as tall as `needs()`, what it holds, as far as the screen allows: the texts of `body` wrap once it is
    shown, and one may change later. Until a person resizes it: it then stays as they left it. A size it has soon after one
    was given here is not theirs: Linux says each late, and a system may give another than the one it is asked."""
    ours: set = set()           # the sizes that are not a person's
    asked, answered = None, 0.0  # the last one given here, and when the system has answered to it

    def fit() -> None:
        nonlocal asked, answered
        try:
            if not window.winfo_ismapped():
                return
            size = window.winfo_width(), window.winfo_height()
            if asked is None or time.monotonic() < answered:
                ours.add(size)
            wanted = size[0], min(needs(), usable(window)[1])
            if size not in ours or wanted == asked:  # a person's; or asked already, and the system gave what it could
                return
            if asked is None or abs(size[1] - wanted[1]) > 1:
                asked, answered = wanted, time.monotonic() + ANSWER
                ours.add(wanted)
                window.geometry("{}x{}".format(*wanted))
        except tk.TclError:  # the window is closing
            pass
    # `body` takes its new height last, once everything in it has its place: told by one of its texts, it was too soon.
    body.bind("<Configure>", lambda event: window.after_idle(fit), add="+")


def wide(body: tk.Misc, width: int) -> None:
    """Call it first: what `body` will hold is at least this wide, in the text of this system. A window of texts is then as
    tall as they are (`over`), rather than of a height chosen for it, with an empty strip under them."""
    ttk.Frame(body, width=int(width * text_factor(body)), height=1).pack()


def over(window: tk.Toplevel, parent: tk.Misc) -> None:
    """A dialog as large as what it holds, and always so (smaller, its buttons would go out of it), over the window it
    belongs to and whole on the screen (Windows opens it in a corner). Placed as soon as what it holds is there and that
    window is drawn (a question asked at the start comes before it): call it when the dialog is made."""
    window.resizable(False, False)

    def settle(tries: int = 60) -> None:
        try:
            window.update_idletasks()
            top = parent.winfo_toplevel()
            if not top.winfo_viewable() or top.winfo_width() <= 1:
                if tries:
                    window.after(50, settle, tries - 1)
                return
            width, height = window.winfo_reqwidth(), window.winfo_reqheight()
            x = top.winfo_rootx() + (top.winfo_width() - width) // 2
            y = top.winfo_rooty() + (top.winfo_height() - height) // 3
            x = min(max(x, 0), max(window.winfo_screenwidth() - width, 0))
            y = min(max(y, 0), max(window.winfo_screenheight() - height, 0))
            window.geometry(f"+{x}+{y}")
        except tk.TclError:  # closed already
            pass
    window.after_idle(settle)


class Stack:
    """Controls above, tabs below, a line to drag between them. Build the controls inside `host` (they scroll when the
    upper part is shorter than they are), then give the tabs to `below`:

        stack = Stack(panel)
        ttk.Button(stack.host, ...).pack(...)
        stack.below(notebook, cards=[result_card])     # the notebook a child of `panel`

    The upper part is as tall as what it holds while the tabs keep `keep` of the height at least; dragged by hand,
    the line stays where it was put. Cards (built in `host`, shown later) move the line as they are shown and closed."""

    # A short area (a window on a 1024 × 768 screen, a laptop at 150 %): the tabs keep more of it, the controls scroll.
    SHORT, SHORT_KEEP = 480, 0.62

    def __init__(self, parent: tk.Misc, keep: float = 0.4, short: int = SHORT):
        """`short`: the height under which the area is a short one (more for tabs that hold two lists)."""
        from .widgets import Scrolled
        self.keep, self.short_keep, self.short = keep, self.SHORT_KEEP, short  # less is kept while more controls show
        self.split = ttk.PanedWindow(parent, orient="vertical")
        self.split.pack(fill="both", expand=True)
        self.upper = Scrolled(self.split)
        self.split.add(self.upper, weight=0)
        self.host = self.upper.inner
        self._state = {"by_hand": False, "need": -1, "total": -1}

    def below(self, widget: tk.Misc, cards: Iterable = ()) -> None:
        self.split.add(widget, weight=1)
        widget.lift()  # drawn above the line's panes
        self.split.bind("<Configure>", self._resized, add="+")
        self.split.bind("<ButtonRelease-1>", lambda event: self._state.update(by_hand=True), add="+")
        self.host.bind("<Configure>", self._content, add="+")
        for card in cards:
            card._pack = {k: v for k, v in getattr(card, "_pack", {}).items() if k not in ("before", "after", "in_")}
            for sequence in ("<Map>", "<Unmap>"):  # a card shown or closed: the line follows it
                card.bind(sequence, lambda event: self.split.after_idle(self.fit), add="+")

    def fit(self) -> None:
        """The line where it belongs; moved only when that place changed (moving it resizes the panes, which would call
        this again)."""
        try:
            total, need = self.split.winfo_height(), self.host.winfo_reqheight() + 2
            if total <= 1:
                return
            self._state.update(need=need, total=total)
            keep = max(self.keep, self.short_keep) if total < self.short else self.keep
            wanted = max(min(need, int(total * (1 - keep))), 40)
            if abs(self.split.sashpos(0) - wanted) > 1:
                self.split.sashpos(0, wanted)
        except tk.TclError:  # the window is closing
            pass

    def _resized(self, event) -> None:  # the window resized: the line follows, unless it was dragged
        if not self._state["by_hand"] and event.widget is self.split and \
                self.split.winfo_height() != self._state["total"]:
            self.fit()

    def _content(self, event) -> None:  # what the upper part holds grew or shrank (a line wrapped, a notice shown)
        if not self._state["by_hand"] and self.host.winfo_reqheight() + 2 != self._state["need"]:
            self.split.after_idle(self.fit)
