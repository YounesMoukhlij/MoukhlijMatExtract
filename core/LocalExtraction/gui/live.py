# LocalExtraction/gui/live.py
"""The settings of a window whose step reads them when it starts — a short step: the ranking, the classification, the
drawing and scoring of the evaluation, seconds each. Changed while the step runs, they hold all the same: once the step
ends it is made again with the settings as they are then, so what the window shows and writes follows them.

    live = RerunOnChange(root, running=lambda: self._busy, rerun=self.classify, say=self.status.set)
    live.watch(self.write_files, self.out)            # the settings the step reads
    ...                                               # when the step ends (on the window's thread):
    if live.finished(): return                        # made again: what it gave is replaced in a moment

The long steps (search, download, extraction) follow their settings while they run instead (livesettings.py)."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

AGAIN = "Settings changed during the step — it is made again with them once this pass ends."


class RerunOnChange:
    def __init__(self, widget: tk.Misc, running: Callable[[], bool], rerun: Callable[[], None],
                 say: Optional[Callable[[str], None]] = None):
        self.widget, self.running, self.rerun, self.say = widget, running, rerun, say
        self.pending = False

    def watch(self, *variables: tk.Variable) -> None:
        """These variables are settings the step reads (a source ticked later too: watched when it is added)."""
        for variable in variables:
            variable.trace_add("write", self._changed)

    def _changed(self, *_: object) -> None:
        try:
            busy = self.running()
        except Exception:
            busy = False
        if busy and not self.pending:
            self.pending = True
            if self.say is not None:
                self.say(AGAIN)

    def finished(self) -> bool:
        """The step ended: True when settings changed during it — the step is then made again with them (soon, on the
        window's thread), and what it gave is about to be replaced."""
        if not self.pending:
            return False
        self.pending = False
        try:
            self.widget.after(50, self.rerun)
        except tk.TclError:  # the window is closing
            return False
        return True

    def cancel(self) -> None:
        """Stopped by hand: nothing is made again."""
        self.pending = False
