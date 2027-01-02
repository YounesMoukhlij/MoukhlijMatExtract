# mme/extraction/gui/logpane.py
"""The activity log of every window: one short line for each thing the program did.

    time       what kind      what happened, in a few words   the details, in grey
    23:38:05   ▶ STEP         a step begins: a band across the log
    23:38:09   ✓ DONE         green
    23:38:12   ! WARNING      amber, on a light amber row
    23:38:15   ✕ ERROR        red, on a light red row

A coloured bar down the left edge says the same as the word, so that a long log is read at a glance; the buttons above
show every line, the warnings or the errors only. What each message becomes is decided in logline.py.

`LogPane` is the log itself; `Activity` the log of a window that has no frame of window.py around it (Ranking,
Classification, ML datasets, Evaluate…): it also takes in what the program logs while the window's step runs."""

import logging
import queue
import time
import tkinter as tk
from collections import deque
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import logline

_MAX_LOG_LINES = 5000
_FLUSH_MS = 200  # how often the log shows the lines written since (in one go)
_LISTEN_MS = 200  # how often `Activity` looks at what the program logged

# The sign and the word of each kind of line.
LABELS = {logline.STEP: ("▶", "STEP"), logline.HEAD: ("›", "PART"), logline.DONE: ("✓", "DONE"),
          logline.INFO: ("•", "INFO"), logline.MINOR: ("·", "NOTE"), logline.WARNING: ("!", "WARNING"),
          logline.ERROR: ("✕", "ERROR")}

# The colours of a kind of line: (its row, its sign and word, what happened, the details, the bar at the left edge).
# Each text is read on its row with a contrast of 4.5 at least (tests/test_logpane.py).
COLOURS = {
    "light": {"paper": "#ffffff",
              logline.STEP: ("#24477a", "#ffffff", "#ffffff", "#d5e1f2", "#14325c"),
              logline.HEAD: ("#e9eff7", "#1f4e79", "#1f4e79", "#57606a", "#7fa3cc"),
              logline.DONE: ("#ffffff", "#1a7f37", "#1f2328", "#57606a", "#2da44e"),
              logline.INFO: ("#ffffff", "#1f5f99", "#1f2328", "#57606a", "#9dbfe0"),
              logline.MINOR: ("#ffffff", "#6b7280", "#57606a", "#57606a", "#d5dbe3"),
              logline.WARNING: ("#fff6dd", "#8a5600", "#714600", "#57606a", "#e0a030"),
              logline.ERROR: ("#fdecea", "#b42318", "#9f1f15", "#57606a", "#d1382b")},
    "dark": {"paper": "#1e1e1e",
             logline.STEP: ("#24477a", "#ffffff", "#ffffff", "#c9d8ee", "#7fa8e0"),
             logline.HEAD: ("#29323f", "#9cc0f0", "#d3e3f8", "#a9b1bb", "#5f86ba"),
             logline.DONE: ("#1e1e1e", "#4cc38a", "#eef0f2", "#a9b1bb", "#2f9e68"),
             logline.INFO: ("#1e1e1e", "#7fb2ee", "#eef0f2", "#a9b1bb", "#3d6ea5"),
             logline.MINOR: ("#1e1e1e", "#9ba3ad", "#a9b1bb", "#a9b1bb", "#3b414a"),
             logline.WARNING: ("#3a2e12", "#f5b942", "#f8d28a", "#c3c0b4", "#d99a1c"),
             logline.ERROR: ("#421f1d", "#ff8a80", "#ffb3ab", "#cbbcba", "#e5534b")},
}


class _Entry:
    """A line of the log, once or many times said: `items`, what the messages joined in it add."""
    __slots__ = ("line", "clock", "at", "items", "tag")

    def __init__(self, line: "logline.Line", clock: str, at: float):
        self.line, self.clock, self.at = line, clock, at
        self.items: List[str] = [line.item]
        self.tag = ""  # its place in the text, when a later message may change it


class _Filter(tk.Label):
    """A button above the log: the lines it shows, and how many there are ("2 warnings")."""

    def __init__(self, parent: tk.Misc, one: str, many: str, colours: Tuple[str, str, str], choose: Callable[[], None]):
        """`colours`: (filled, its text on the window when it is not chosen, when there is nothing to show)."""
        super().__init__(parent, font=("TkDefaultFont", 11, "bold"), padx=10, pady=3, takefocus=1)
        self._words, self._colours, self._choose = (one, many), colours, choose
        self.count, self.chosen = 0, False
        for event in ("<ButtonRelease-1>", "<space>", "<Return>"):
            self.bind(event, lambda event: self.press())

    def press(self) -> None:
        if self.count or self.chosen:
            self._choose()

    def show(self, count: int, chosen: bool) -> None:
        self.count, self.chosen = count, chosen
        filled, text, none = self._colours
        background = ttk.Style(self).lookup("TFrame", "background") or self.master.winfo_toplevel().cget("background")
        self.configure(text=f"{count:,} {self._words[0 if count == 1 else 1]}", cursor="hand2" if count else "",
                       background=filled if chosen else background,
                       foreground="white" if chosen else text if count else none)


class LogPane(ttk.Frame):
    """What the program did, one short line each (the looks: see the top of this file). Lines that repeat themselves are
    joined. It keeps to the end unless the reader scrolled up."""

    JOIN_SECONDS = 600  # a line joins an earlier one of the same key written within this time
    EMPTY = "Nothing yet: what the program does is written here, line by line, once a step runs."

    def __init__(self, parent: tk.Misc, height: int = 8, clearable: bool = False,
                 also_clear: Optional[Callable[[], None]] = None, empty: str = EMPTY):
        """`clearable`: the row above the lines — every line, the warnings or the errors only, “Copy the log” and “Clear
        the log”; without it the lines are a little smaller, for a strip at the bottom of a window. `also_clear`: what
        else “Clear the log” empties (the window's own log strip). `empty`: what is said while there is no line."""
        super().__init__(parent)
        from . import theme
        self._also_clear = also_clear
        self._colours = COLOURS["dark" if theme.is_dark(self) else "light"]
        self._shown: Optional[str] = None  # the kind of line shown alone (WARNING or ERROR); None: every line
        self._counts: Dict[str, int] = dict.fromkeys(LABELS, 0)
        self._filters: Dict[Optional[str], _Filter] = {}
        row = 0
        if clearable:
            self._tools().grid(row=0, column=0, columnspan=2, sticky="ew", pady=(4, 4))
            row = 1
        self.text = tk.Text(self, height=height, wrap="word", state="disabled", relief="flat", borderwidth=0,
                            highlightthickness=0, font=("TkDefaultFont", 12 if clearable else 11), padx=0, pady=0,
                            cursor="arrow", background=self._colours["paper"])
        bar = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        self.text.grid(row=row, column=0, sticky="nsew")
        bar.grid(row=row, column=1, sticky="ns")
        self.rowconfigure(row, weight=1)
        self.columnconfigure(0, weight=1)
        self._looks(roomy=clearable)
        self.empty = tk.Label(self.text, text=empty, background=self._colours["paper"],
                              foreground=self._colours[logline.MINOR][3], font=("TkDefaultFont", 11))
        self.empty.place(relx=0.5, rely=0.5, anchor="center")
        self._said: "deque[str]" = deque(maxlen=_MAX_LOG_LINES)  # the messages in full, for contents() and Copy
        self._pending: "deque[Tuple[str, str, Optional[logline.Line], str, float]]" = deque(maxlen=_MAX_LOG_LINES)
        self._open: Dict[str, _Entry] = {}  # key -> the line a later message may still change
        self._tags = 0
        self._flush_at: Optional[str] = None
        self._count()

    # ------------------------------------------------------------------ the row above the lines
    def _tools(self) -> ttk.Frame:
        from . import theme
        tools, quiet = ttk.Frame(self), theme.palette(self)["muted"]
        # Filled with the dark shade in both appearances: its text is white.
        light, here = COLOURS["light"], self._colours
        for kind, one, many, filled, text in ((None, "line", "lines", light[logline.STEP][0], here[logline.HEAD][1]),
                                              (logline.WARNING, "warning", "warnings", "#8a5600", here[logline.WARNING][1]),
                                              (logline.ERROR, "error", "errors", "#b42318", here[logline.ERROR][1])):
            button = _Filter(tools, one, many, (filled, text, quiet), lambda kind=kind: self.show_only(kind))
            button.pack(side="left", padx=(0, 4))
            self._filters[kind] = button
        self.clear_button = ttk.Button(tools, text="Clear the log", command=self.reset)
        self.clear_button.pack(side="right")
        self.copy_button = ttk.Button(tools, text="Copy the log", command=self.copy)
        self.copy_button.pack(side="right", padx=6)
        return tools

    def show_only(self, kind: Optional[str] = None) -> None:
        """Shows the lines of one kind alone (WARNING, ERROR), or every line: None, or the kind shown already."""
        self._shown = None if kind == self._shown else kind
        for each in LABELS:
            self.text.tag_configure(f"row {each}", elide=self._shown not in (None, each))
        self._count()
        self.text.see("end")

    def _count(self) -> None:
        for kind, button in self._filters.items():
            button.show(sum(self._counts.values()) if kind is None else self._counts[kind], kind == self._shown)

    # ------------------------------------------------------------------ the looks
    def _looks(self, roomy: bool) -> None:
        from tkinter import font as tkfont
        plain = tkfont.Font(self, font=self.text.cget("font"))
        family, size = plain.cget("family"), plain.cget("size")
        strong, label = (family, size, "bold"), (family, size - 2 if size > 0 else size + 2, "bold")
        measure = tkfont.Font(self, font=label).measure
        # Each column begins where the one before ends, whatever the font of the system is.
        sign = plain.measure("  00:00:00") + 16
        word = sign + max(measure(s) for s, _ in LABELS.values()) + 6
        start = word + max(measure(w) for _, w in LABELS.values()) + 14
        self.text.configure(tabs=(sign, word, start))
        look = self.text.tag_configure
        air = 3 if roomy else 1
        for kind in LABELS:
            row, mark, said, detail, edge = self._colours[kind]
            more = 3 if kind == logline.STEP and roomy else 0  # the band of a step is a little taller
            look(f"row {kind}", background=row, lmargin2=start, lmargincolor=row, rmargin=12, spacing1=air + more,
                 spacing3=air + more)
            look(f"edge {kind}", background=edge)
            look(f"time {kind}", foreground=detail)
            look(f"mark {kind}", foreground=mark, font=label)
            look(f"said {kind}", foreground=said, font=strong if kind in (logline.STEP, logline.HEAD) else plain)
            look(f"detail {kind}", foreground=detail)
        self._plain = plain  # kept: Tk forgets the font once Python does

    # ------------------------------------------------------------------ writing
    def write(self, message: str, level: str = "", short: Optional["logline.Line"] = None) -> None:
        """Adds a message. `level`: that of the engine's log ("WARNING", …); `short`: the line to show for it, when
        the caller knows better than logline.read. Lines are put in the text in batches, every _FLUSH_MS at most: a
        step that writes thousands of lines (a long search) must not keep the window busy writing them one by one —
        the buttons, Stop among them, would wait behind them."""
        clock = time.strftime("%H:%M:%S")
        mark = f"{level}: " if level in ("WARNING", "ERROR", "CRITICAL") else ""
        for number, line in enumerate(message.strip("\n").split("\n")):
            self._said.append(f"{clock}  {mark}{line}" if number == 0 else f"{'':10}{line}")
        self._pending.append((message, level, short, clock, time.monotonic()))
        if self._flush_at is None:
            self._flush_at = self.after(_FLUSH_MS, self._flush)

    def _flush(self) -> None:
        self._flush_at = None
        if not self._pending or not self.winfo_exists():
            return
        fresh: Dict[int, _Entry] = {}   # the lines to add at the end, in their order
        changed: Dict[int, _Entry] = {}  # those already shown that say more now
        gone: List[_Entry] = []         # those a newer line takes the place of
        pending, self._pending = self._pending, deque(maxlen=_MAX_LOG_LINES)
        for message, level, short, clock, at in pending:
            line = short or logline.read(message, level)
            if line is None:
                continue
            if line.kind in (logline.STEP, logline.HEAD):
                self._open.clear()  # what a new step says is not joined to the one before
            entry = _Entry(line, clock, at)
            if line.key:
                known = self._open.get(line.key)
                if known is not None and at - known.at < self.JOIN_SECONDS:
                    if line.join is not None:
                        known.items.append(line.item)
                        known.at = at
                        if id(known) not in fresh:
                            changed[id(known)] = known
                        continue
                    self._counts[known.line.kind] -= 1
                    if fresh.pop(id(known), None) is None:
                        gone.append(known)
                self._open[line.key] = entry
            fresh[id(entry)] = entry
            self._counts[line.kind] += 1
        at_end = self.text.yview()[1] >= 0.999
        self.text.configure(state="normal")
        if self.text.compare("end-1c", "!=", "1.0"):  # the last line has no end of its own (no empty row below it)
            self.text.insert("end-1c", "\n", self.text.tag_names("end-2c"))
        for entry in gone:
            self._erase(entry)
        parts: List[object] = []
        for entry in changed.values():
            where = self._erase(entry)
            if where is not None:
                self.text.insert(where, *self._drawn(entry))
            else:  # cut off the top of a long log: said again at the end
                parts.extend(self._drawn(entry))
        for entry in fresh.values():
            parts.extend(self._drawn(entry))
        if parts:
            self.text.insert("end-1c", *parts)
        if self.text.compare("end-1c", "!=", "1.0"):
            self.text.delete("end-2c")
            self._colour_end(next(t for t in self.text.tag_names("end-2c") if t.startswith("row ")))
            self.empty.place_forget()
        lines = int(self.text.index("end-1c").split(".")[0])
        if lines > _MAX_LOG_LINES:
            self.text.delete("1.0", f"{lines - _MAX_LOG_LINES + 1}.0")
        self.text.configure(state="disabled")
        kept = {entry.tag for entry in self._open.values()}
        self.text.tag_delete(*[tag for tag in self.text.tag_names() if tag.startswith("entry ") and tag not in kept] or [""])
        self._count()
        if at_end:
            self.text.see("end")

    def _colour_end(self, row: str = "") -> None:
        """The end of the text takes the look of the last line, whose colour then goes to the edge of the log too."""
        for tag in self.text.tag_names("end-1c"):
            self.text.tag_remove(tag, "end-1c", "end")
        if row:
            self.text.tag_add(row, "end-1c", "end")

    def _erase(self, entry: _Entry) -> Optional[str]:
        """Takes a line off the text; where it was."""
        place = self.text.tag_ranges(entry.tag) if entry.tag else ()
        if not place:
            return None
        where = str(place[0])
        self.text.delete(place[0], place[-1])
        return where

    def _drawn(self, entry: _Entry) -> List[object]:
        """The pieces of a line and their looks, as Text.insert takes them."""
        line = entry.line
        kind, (sign, word) = line.kind, LABELS[line.kind]
        said, detail = line.join(entry.items) if line.join is not None else (line.text, line.detail)
        own: Tuple[str, ...] = (f"row {kind}",)
        if line.key:
            if not entry.tag:
                self._tags += 1
                entry.tag = f"entry {self._tags}"
            own = (*own, entry.tag)
        parts: List[object] = [" ", (*own, f"edge {kind}"), f" {entry.clock}\t", (*own, f"time {kind}"),
                               f"{sign}\t{word}\t", (*own, f"mark {kind}"), said, (*own, f"said {kind}")]
        if detail:
            parts += [f"   {detail}", (*own, f"detail {kind}")]
        return [*parts, "\n", own]

    # ------------------------------------------------------------------ reading, copying, clearing
    def contents(self) -> str:
        """Every message written so far, in full, those not shown yet included."""
        return "".join(line + "\n" for line in self._said)

    def shown(self) -> str:
        """The lines as they are on the screen: the time, the sign, the word and what is said, a tab between them."""
        return self.text.get("1.0", "end-1c")

    def copy(self) -> None:
        """The "Copy the log" button: the messages in full, to paste in an e-mail or a report of a problem."""
        self.clipboard_clear()
        self.clipboard_append(self.contents())

    def reset(self) -> None:
        """The "Clear the log" button: this log, and what `also_clear` names, emptied. Only what is shown:
        no result, ledger or file is touched; what a step writes next is shown as before."""
        self.clear()
        if self._also_clear is not None:
            self._also_clear()

    def clear(self) -> None:
        self._pending.clear()
        self._said.clear()
        self._open.clear()
        self._counts = dict.fromkeys(LABELS, 0)
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self._colour_end()
        self.text.configure(state="disabled")
        self.empty.place(relx=0.5, rely=0.5, anchor="center")
        if self._shown is not None:
            self.show_only(None)
        self._count()


def keep_strip(split: ttk.PanedWindow, tall: int = 112, short: int = 66, least: int = 50) -> None:
    """The log under the line of `split` opens `tall` pixels high (five lines), `short` in a short window, where what is
    above needs the room, and `least` (two lines) in the smallest (a screen of 768 pixels); the line can then be
    dragged."""
    def settle(event: "tk.Event") -> None:
        split.unbind("<Map>")
        split.winfo_toplevel().update_idletasks()
        height = split.winfo_height()
        split.sashpos(0, max(height - (tall if height > 700 else short if height > 560 else least), 200))
    split.bind("<Map>", settle)


class _Listener(logging.Handler):
    """Keeps what the program logs, from any thread, for the window's own thread to show (the only one that may touch a
    widget). Only what the named parts of the program log (another window may be working at the same time), and not what
    the windows themselves log (gui.py): they say it with `say` and `end`, it would be there twice."""

    def __init__(self, parts: Sequence[str]):
        super().__init__()
        self.heard: "queue.SimpleQueue[Tuple[str, str]]" = queue.SimpleQueue()
        self._folders = tuple(f"/mme/{part}/" for part in parts)

    def emit(self, record: logging.LogRecord) -> None:
        path = record.pathname.replace("\\", "/")
        if (record.levelno >= logging.INFO and not path.endswith("/gui.py")
                and any(folder in path for folder in self._folders)):
            self.heard.put((self.format(record), record.levelname))


class Activity(LogPane):
    """The log of a window that says itself what it does: `begin` a step, `say` what happens, `end` it. Between the two,
    what the parts of the program named in `parts` ("ranking", "web", …) log is written too."""

    def __init__(self, parent: tk.Misc, parts: Sequence[str], **options):
        options.setdefault("clearable", True)
        super().__init__(parent, **options)
        self._listener = _Listener(parts)
        self._listen_at: Optional[str] = None
        self.bind("<Destroy>", lambda event: self._stop_listening() if event.widget is self else None, add="+")

    def begin(self, title: str, detail: str = "") -> None:
        self.say(title, detail, logline.STEP)
        if self._listen_at is None:
            root = logging.getLogger()
            if root.level > logging.INFO:  # what it does, not only what goes wrong (as window.py)
                root.setLevel(logging.INFO)
            root.addHandler(self._listener)
            self._listen_at = self.after(_LISTEN_MS, self._listen)

    def say(self, text: str, detail: str = "", kind: str = logline.INFO, key: str = "") -> None:
        """A line of its own. `key`: it takes the place of the last line of the same key (how far a step is)."""
        self._hear()  # in the order things happened
        self.write(f"{text}: {detail}" if detail else text,
                   {logline.WARNING: "WARNING", logline.ERROR: "ERROR"}.get(kind, ""),
                   short=logline.Line(kind, text, detail, key=key))

    def end(self, text: str, detail: str = "", kind: str = logline.DONE) -> None:
        self.say(text, detail, kind)
        self._stop_listening()

    def _hear(self) -> None:
        while True:
            try:
                message, level = self._listener.heard.get_nowait()
            except queue.Empty:
                return
            self.write(message, level)

    def _listen(self) -> None:
        self._hear()
        self._listen_at = self.after(_LISTEN_MS, self._listen)

    def _stop_listening(self) -> None:
        logging.getLogger().removeHandler(self._listener)
        if self._listen_at is not None:
            try:
                self.after_cancel(self._listen_at)
            except tk.TclError:  # the window is closing
                pass
            self._listen_at = None
