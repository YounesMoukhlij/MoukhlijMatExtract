# mme/extraction/gui/result_window.py
"""The window that opens when a step ends, with its result: what the result card says (result_card.py), in front of the
person, who may have been doing something else for an hour.

One per window of the program. Steps that follow one another (search, then download, then extraction) go into the same
window, a tab each, the last one in front; a step run again takes the place of its earlier result. It never waits for an
answer: the next step goes on behind it."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import ttk
from typing import Dict, Optional

from . import layout, theme
from .dialogs import Dialog
from .result_card import Outcome, ResultCard

WIDTH, TILE_WIDTH = 780, 250


class ResultWindow(Dialog):
    def __init__(self, parent: tk.Misc):
        super().__init__(parent, "Result", keep_awake=False)
        self.resizable(False, False)
        self._over = parent
        self._width = min(WIDTH, self.winfo_screenwidth() - 80)
        tk.Frame(self.body, width=self._width, height=1).pack()  # as wide with a short result as with a long one
        self.book = ttk.Notebook(self.body)
        self.book.pack(fill="both", expand=True)
        self.results: Dict[str, ResultCard] = {}  # step → its result, in its tab
        close = ttk.Button(self.body, text="Close", style=theme.NEXT, command=self.destroy)
        close.pack(anchor="e", pady=(10, 0))
        self.bind("<Return>", lambda event: self.destroy())

    def add(self, outcome: Outcome) -> None:
        step = outcome.step or outcome.title
        card = self.results.pop(step, None)
        if card is not None:
            self.book.forget(card)
            card.destroy()
        card = ResultCard(self.book, closable=False, width=self._width, tile_width=TILE_WIDTH, fixed=True)
        card.show(replace(outcome, actions=[(label, self._then(action)) for label, action in outcome.actions]), bell=False,
                  pack=False)
        self.book.add(card, text=f" {step} ")
        self.book.select(card)
        self.results[step] = card
        self.title(f"MoukhlijMatExtract · {outcome.title}")
        self.in_front()

    def _then(self, action):
        """A button of the result closes this window first: what it opens or shows is then in view. (The card of the
        window it belongs to keeps the same buttons.)"""
        def act() -> None:
            self.destroy()
            action()
        return act

    def in_front(self) -> None:
        top = self._over.winfo_toplevel()
        if top.state() == "iconic":  # minimised: a window that belongs to it would stay hidden with it
            self.wm_transient("")
        layout.over(self, self._over)
        self.deiconify()
        self.lift()


def show_result(parent: tk.Misc, outcome: Outcome) -> Optional[ResultWindow]:
    """The result of a step that has just ended, in the result window of the window `parent` is in."""
    try:
        top = parent.winfo_toplevel()
        window = getattr(top, "_mme_result", None)
        if window is None or not window.winfo_exists():
            window = top._mme_result = ResultWindow(top)
        window.add(outcome)
        return window
    except tk.TclError:  # the window was closed as the step ended
        return None
