# mme/extraction/gui/result_card.py
"""What a step has done, shown the moment it ends — the same card in every window of the project.

    ✓  Extraction finished                                   finished 14:32 · took 3 min 12 s   ✕
       23 new articles read into LocalExtraction/local_output
    ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐
    │   23   │ │   61   │ │   46   │ │  260   │      big numbers, a coloured bar on top of each
    │articles│ │  Ea    │ │   σ    │ │materials│
    └────────┘ └────────┘ └────────┘ └────────┘
    • Lowest activation energy: Li6PS5Cl — 0.19 eV (Article title)
    [ Open the workbook ]  [ Check the values (Verify) ]  [ Open the folder ]

A window makes one card (`ResultCard`), placed where it should appear; `show(Outcome)` fills it and
makes it appear, `hide()` takes it away (a new run hides it). The tiles wrap when the window narrows.
A step that has just ended also opens its result in a window of its own (result_window.py), and gives it in short to
“⏱ Progress details” (progress.py), when the card is told the step followed there (`tracker`)."""

from __future__ import annotations

import time
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .widgets import WrapLabel

DONE, WARNING, FAILED, NOTHING = "done", "warning", "failed", "nothing"
_LOOK: Dict[str, Tuple[str, str]] = {  # status → (sign, colour)
    DONE: ("✓", "#2e9e5b"), WARNING: ("⚠", "#d08c00"), FAILED: ("✕", "#d0453f"), NOTHING: ("○", "#8c8c8c"),
}
ACCENT = "#4a90d9"
GOOD, BAD, GREY = "#2e9e5b", "#d0453f", "#8c8c8c"
_TILE_WIDTH = 190
_ACTIONS_PER_ROW = 4


@dataclass
class Stat:
    value: str
    label: str
    accent: str = ACCENT
    hint: str = ""  # a small line under the label: "+5 new", "of 40,825"


@dataclass
class Outcome:
    title: str
    status: str = DONE
    detail: str = ""
    stats: List[Stat] = field(default_factory=list)
    highlights: List[str] = field(default_factory=list)
    actions: List[Tuple[str, Callable[[], None]]] = field(default_factory=list)
    started: Optional[float] = None  # time.time() when the step began: the card says how long it took
    when: str = ""  # said in the corner in place of "finished HH:MM" (a card that no run made)
    step: str = ""  # the step it is the result of: its tab in the result window (the title when empty)


def number(n: int) -> str:
    return f"{n:,}"


def took(seconds: float) -> str:
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} min {seconds:02d} s"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} h {minutes:02d} min"
    days, hours = divmod(hours, 24)  # many hours said in days
    return f"{days} day{'s' if days > 1 else ''}" + (f" {hours} h" if hours else "")


class ResultCard(ttk.Frame):
    """The card; hidden until `show`. `pack_options` say where it goes when shown. `width`: what it will have, for the
    tiles to be placed before it is drawn. `tracker`: gives the step followed in “⏱ Progress details” (its Tracker).

    `fixed`: the card is in a window as wide as what it holds, `width` at the least. Its tiles are then placed once, for
    that width. Placed again at each new width, they changed the width they were placed for: on Ubuntu, three tiles
    needed 774 pixels and had 754, two were placed on a line instead, the window took back its width, three were placed
    — without end, and the program froze as a step ended."""

    PADDING = 12

    def __init__(self, parent: tk.Misc, closable: bool = True, width: int = 900, tile_width: int = _TILE_WIDTH,
                 fixed: bool = False, tracker: Optional[Callable[[], object]] = None, **pack_options):
        super().__init__(parent, padding=(self.PADDING, 8), relief="solid" if closable else "flat", borderwidth=1 if closable else 0)
        self._closable, self._width, self._tile_width, self._fixed = closable, width, tile_width, fixed
        self._pack = {"fill": "x", "pady": (4, 8), **pack_options}
        self._tracker = tracker
        self.outcome: Optional[Outcome] = None
        self._tiles: List[ttk.Frame] = []
        self._needed = tile_width  # the width of a tile: the widest of them, measured once when they are made
        self._tile_area: Optional[ttk.Frame] = None

    # ------------------------------------------------------------------
    def show(self, outcome: Outcome, bell: bool = True, pack: bool = True) -> None:
        """`bell`: a step has just ended — it is heard, and its result opens in a window too."""
        self.outcome = outcome
        for child in self.winfo_children():
            child.destroy()
        sign, colour = look(outcome.status)

        head = ttk.Frame(self)
        head.pack(fill="x")
        ttk.Label(head, text=sign, foreground=colour, font=("TkDefaultFont", 18, "bold")).pack(side="left", padx=(0, 10))
        titles = ttk.Frame(head)
        titles.pack(side="left", fill="x", expand=True)
        ttk.Label(titles, text=outcome.title, font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        if outcome.detail:
            WrapLabel(titles, text=outcome.detail, foreground=GREY, justify="left").pack(fill="x", anchor="w")
        if self._closable:
            ttk.Button(head, text="✕", width=2, command=self.hide).pack(side="right", anchor="n")
        when = outcome.when or datetime.now().strftime("finished %H:%M")
        if outcome.started is not None and not outcome.when:
            when += f" · took {took(time.time() - outcome.started)}"
        ttk.Label(head, text=when, foreground=GREY).pack(side="right", anchor="n", padx=8)

        if outcome.stats:
            self._tile_area = ttk.Frame(self)
            self._tile_area.pack(fill="x", pady=(8, 0))
            self._needed = self._tile_width
            self._tiles = [self._tile(self._tile_area, stat) for stat in outcome.stats]
            if self._fixed:
                self._arrange(self._width - 2 * self.PADDING - 4)  # 4: the borders of the card and of its tab
            else:
                self._tile_area.bind("<Configure>", lambda e: self._arrange(e.width))
                self._arrange(self.winfo_width() if self.winfo_width() > 1 else self._width)

        if outcome.highlights:
            lines = ttk.Frame(self)
            lines.pack(fill="x", pady=(4, 0))
            for line in outcome.highlights[:4]:
                WrapLabel(lines, text=f"•  {line}", justify="left").pack(fill="x", anchor="w", pady=1)

        if outcome.actions:
            buttons = ttk.Frame(self)
            buttons.pack(fill="x", pady=(8, 0))
            for index, (label, action) in enumerate(outcome.actions):  # rows of _ACTIONS_PER_ROW: none runs off
                ttk.Button(buttons, text=label, command=action).grid(
                    row=index // _ACTIONS_PER_ROW, column=index % _ACTIONS_PER_ROW, sticky="w",
                    padx=(0 if index % _ACTIONS_PER_ROW == 0 else 6, 0), pady=(0, 4))

        if pack and not self.winfo_ismapped():
            self.pack(**self._pack)
        if bell:
            self.announce(outcome)

    def announce(self, outcome: Outcome, followed: bool = True) -> None:
        """The result of a step that has just ended, heard and in its window; the card stays as it is. `followed`: it is
        the step of “⏱ Progress details”, which says it too."""
        from .result_window import show_result
        tracker = self._tracker() if followed and self._tracker is not None else None
        if tracker is not None:
            tracker.give_result(outcome)
        try:
            self.bell()
        except tk.TclError:
            pass
        show_result(self, outcome)

    def hide(self) -> None:
        if self.winfo_ismapped() or self.winfo_manager():
            self.pack_forget()

    # ------------------------------------------------------------------
    def _tile(self, parent: ttk.Frame, stat: Stat) -> ttk.Frame:
        tile = ttk.Frame(parent, padding=(10, 0, 10, 6), relief="groove", borderwidth=1)
        tk.Frame(tile, height=3, background=stat.accent or ACCENT).pack(fill="x", pady=(0, 4))
        line = ttk.Frame(tile)
        line.pack(fill="x")
        value = ttk.Label(line, text=stat.value, font=("TkDefaultFont", 18, "bold"))
        value.pack(side="left")
        label = ttk.Label(line, text=stat.label)
        label.pack(side="left", padx=(6, 0), anchor="s", pady=(0, 2))
        words = 0
        if stat.hint:
            letters = ("TkDefaultFont", 10)
            WrapLabel(tile, text=stat.hint, foreground=GREY, font=letters,
                      wraplength=self._tile_width - 30).pack(fill="x", anchor="w")
            words = max(tkfont.Font(self, font=letters).measure(word) for word in stat.hint.split() or [""])
        # As wide as its number and label need with the letters of this system (wider on Ubuntu), so no word is cut: 22 is
        # the padding and the border, 6 the gap to the next tile. The small line below them only counts for its longest
        # word, never for the width it has now: it wraps to its tile, so the tiles would be placed by a width that
        # placing them changes.
        self._needed = max(self._needed, value.winfo_reqwidth() + 6 + label.winfo_reqwidth() + 22 + 6, words + 6 + 22 + 6)
        return tile

    def _arrange(self, width: int) -> None:
        """As many tiles on a line as the width holds; the rest go below."""
        if not self._tiles:
            return
        columns = max(1, min(len(self._tiles), width // self._needed))
        for index, tile in enumerate(self._tiles):
            tile.grid(row=index // columns, column=index % columns, sticky="nsew", padx=(0, 6), pady=(0, 6))
        for column in range(len(self._tiles)):
            self._tile_area.columnconfigure(column, weight=1 if column < columns else 0, uniform="tile" if column < columns else "")


def in_short(outcome: Outcome, lines: int = 3) -> List[str]:
    """A result in a few lines: its numbers, then its first findings — and before them what it says of itself when it has
    no number or did not go to its end (why it failed, what was kept)."""
    said = [stats_line(outcome.stats[:6])] if outcome.stats else []
    if outcome.detail and (not outcome.stats or outcome.status in (WARNING, FAILED)):
        said.append(outcome.detail)
    said = (said + outcome.highlights)[:lines]
    return [line if len(line) <= 200 else line[:199].rstrip() + "…" for line in said]


def look(status: str) -> Tuple[str, str]:
    """(sign, colour) of a status."""
    return _LOOK.get(status, _LOOK[DONE])


def stats_line(stats: Sequence[Stat]) -> str:
    """The tiles as one line of text, for the log: "23 articles read · 61 activation energies"."""
    return " · ".join(f"{s.value} {s.label}" for s in stats)
