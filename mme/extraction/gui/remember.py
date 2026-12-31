# mme/extraction/gui/remember.py
"""The settings of the windows, kept from one time to the next: a box ticked, a number typed, a folder chosen in a window
is written as it changes, and the window opens on it the next time.

    self.remember = Remembered("web")
    self.remember.follow("then_extract", self.then_extract)     # put back now, kept from now on
    self.remember.follow("workers", self.workers_var, given=workers is not None)

One small file per window, ~/.moukhlijmatextract/windows/<window>.json: outside the main folder, so that deleting the
results never loses the settings. What an option of the command line says (`given`) holds for that opening. Never kept
here: an API key (it has its own file and its own button), what is typed to find something in a list, and the boxes of
“Delete outputs…”."""

from __future__ import annotations

import json
import logging
import os
import threading
import tkinter as tk
from pathlib import Path
from typing import Any, Callable, Container, Optional

from ..safefile import replace

FOLDER = Path.home() / ".moukhlijmatextract" / "windows"
_WRITING = threading.Lock()


class Remembered:
    """The settings kept of one window. Two windows never share a file; the same window opened twice does, and each
    writes only the setting changed in it."""

    def __init__(self, window: str):
        self.path = FOLDER / f"{window}.json"

    def _read(self) -> dict:
        try:
            said = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # none yet, or damaged: the window opens as shipped
            return {}
        return said if isinstance(said, dict) else {}

    def get(self, name: str, default: Any = None) -> Any:
        return self._read().get(name, default)

    def set(self, name: str, value: Any) -> None:
        with _WRITING:
            said = self._read()
            if name in said and said[name] == value and type(said[name]) is type(value):
                return
            said[name] = value
            part = self.path.with_name(f"{self.path.name}.{os.getpid()}.part")
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                part.write_text(json.dumps(said, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
                replace(part, self.path)
            except OSError as error:  # a read-only home: the window works, it only forgets
                logging.getLogger(__name__).debug("Could not keep the setting %s: %s", name, error)

    def follow(self, name: str, variable: tk.Variable, given: bool = False, among: Optional[Container] = None,
               valid: Optional[Callable[[Any], bool]] = None, box: Optional[tk.Misc] = None) -> None:
        """Puts the value kept back into `variable` (unless `given`: the command line said another), then keeps every
        change of it. `among`: the only values it may take; `valid`: whether a value makes sense. One that does not (a
        number half typed, a choice this version no longer has) is neither kept nor put back. `box`: a list whose
        choice the window also changes by itself (what it named is not in the data shown): only what a person takes in
        it is kept."""
        def right(value: Any) -> bool:
            try:
                return (among is None or value in among) and (valid is None or bool(valid(value)))
            except (ValueError, TypeError):
                return False

        kept = self.get(name)
        if not given and type(kept) is _type_of(variable) and right(kept):
            variable.set(kept)

        def changed(*_: object) -> None:
            try:
                value = variable.get()
            except (tk.TclError, ValueError):  # a number being typed: the last one is kept
                return
            if right(value):
                self.set(name, value)
        if box is not None:
            box.bind("<<ComboboxSelected>>", changed, add="+")
        else:
            variable.trace_add("write", changed)


def _type_of(variable: tk.Variable) -> type:
    return bool if isinstance(variable, tk.BooleanVar) else int if isinstance(variable, tk.IntVar) else str
