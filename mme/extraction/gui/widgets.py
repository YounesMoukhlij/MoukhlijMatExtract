# mme/extraction/gui/widgets.py
"""The few building blocks the windows are made of: a read-only log, a sortable table, a folder row."""

import fnmatch
import os
import shutil
import subprocess
import sys
import time
import tkinter as tk
from collections import deque
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import logline

# One row of a table: (its identifier, the cell texts in column order, the tags that colour it).
Row = Tuple[str, Sequence[str], Sequence[str]]
_MAX_LOG_LINES = 5000
_FLUSH_MS = 200  # how often the log shows the lines written since (in one go)
# Seconds between two progress lines shown: the latest of those said meanwhile is. Each one draws the window again, whole
# on macOS (80 ms of work): five a second kept half a core busy for as long as a step ran.
SAY_EVERY = 1.0



def short_path(path: str) -> str:
    """A path inside the working folder the short way, as the terminal commands write it; any other one as it is —
    on Windows, one on another drive too (relpath cannot go from D: to C:, and raises)."""
    try:
        relative = os.path.relpath(path)
    except ValueError:
        return path
    return path if relative.startswith("..") else relative

class Stopped(Exception):
    """Stop was pressed while a task was still waiting for its turn."""


_TEXT = (".csv", ".md", ".txt", ".yaml", ".yml", ".json", ".log", ".toml", ".env", ".bib")
_NO_PROGRAM = 1155  # Windows: no program is chosen for this kind of file


def open_path(path) -> None:
    """Shows a file or a folder with the program the system uses for it. When there is none, a text opens in Notepad
    and Windows asks which program to use; where nothing can open it, its place is said."""
    path = str(path)
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", path])
        elif os.name == "nt":
            _open_on_windows(path)
        else:
            _open_on_linux(path)
    except OSError:
        said = "No program of this computer opens it" if os.path.exists(path) else "It is not there any more"
        messagebox.showinfo("MoukhlijMatExtract", f"{said}:\n\n{path}")


def _open_on_windows(path: str) -> None:
    try:
        os.startfile(path)  # type: ignore[attr-defined]
    except OSError as error:
        if getattr(error, "winerror", None) != _NO_PROGRAM:
            raise
        if path.lower().endswith(_TEXT):
            subprocess.Popen(["notepad.exe", path])
        else:
            subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", path])


def _open_on_linux(path: str) -> None:
    for command in (["xdg-open"], ["gio", "open"]):
        if shutil.which(command[0]):
            # Its own session: closing the terminal, or Ctrl-C, does not close the program that shows the file
            subprocess.Popen([*command, path], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    raise OSError("neither xdg-open nor gio is installed")


class Pausable:
    """Pause / Resume, and the "no internet" notice, for a panel whose step runs with `self.stop_event`
    (a runcontrol.RunControl) and says where it is in `self.status`. Progress lines go through
    `show_status`, so that they do not hide the notice while it stands."""

    PAUSED = "Paused — what was under way finishes, then it waits. Press Resume to go on."

    def pause_button(self, parent: tk.Misc) -> ttk.Button:
        self._pause = ttk.Button(parent, text="Pause", command=self.toggle_pause, state="disabled")
        self._held, self._offline = "", False
        self._said, self._said_at = "", float("-inf")  # the progress line shown, and when
        self._saying: Optional[Callable[[], None]] = None  # what waits to be shown
        return self._pause

    def set_pause_button(self, busy: bool) -> None:
        from .theme import CURRENT
        paused = busy and self.stop_event.paused
        self._pause.configure(text="Resume" if paused else "Pause", state="normal" if busy else "disabled",
                              style=CURRENT if paused else "TButton")  # blue while paused
        if not busy:
            self._offline = False

    def toggle_pause(self) -> None:
        if not self.running() or self.stop_event.is_set():
            return
        if self.stop_event.paused:
            self.stop_event.resume()
            self.activity.write("--- Resumed.")
            self.on_resume()
        else:
            self._held = self._held if self._notice() else self.status.get()
            self.stop_event.pause()
            self.activity.write("--- Paused: what was under way finishes, then it waits. Press Resume to go on.")
            self.on_pause()
        self.set_pause_button(True)
        self._refresh_status()

    def on_pause(self) -> None:
        """What else pausing takes (a step that runs as its own program is told)."""

    def on_resume(self) -> None:
        """What else resuming takes."""

    def show_status(self, text: str, also: Optional[Callable[[], None]] = None) -> None:
        """A progress line (`also`: what is shown with it, the progress bar say), at most every SAY_EVERY seconds: the
        latest is shown once they have passed, unless the window said something else meanwhile."""
        self._held = text

        def say() -> None:
            self._said_at = time.monotonic()
            if also is not None:
                also()
            if not self._notice():
                self.status.set(text)
                self._said = text
        wait = self._said_at + SAY_EVERY - time.monotonic()
        if wait <= 0 or self.status.get() != self._said:
            self._saying = None
            say()
            return
        waiting, self._saying = self._saying is not None, say
        if not waiting:
            self.after(int(1000 * wait) + 1, self._say_held)

    def _say_held(self) -> None:
        say, self._saying = self._saying, None
        try:
            if say is not None and self.running() and self.status.get() == self._said:
                say()
        except tk.TclError:  # the window is closing
            pass

    def show_progress(self, bar: ttk.Progressbar, tracker) -> None:
        """The line and the bar of the step under way."""
        from .progress import show_fraction
        self.show_status(tracker.line(), lambda: show_fraction(bar, tracker))

    def connection_changed(self, online: bool) -> None:
        if not self.running() or online != self._offline:
            return
        if not online and not self._notice():
            self._held = self.status.get()
        self._offline = not online
        self._refresh_status()

    def _notice(self) -> str:
        from ..runcontrol import WAITING
        if self.stop_event.paused:
            return self.PAUSED
        return WAITING if self._offline else ""

    def _refresh_status(self) -> None:
        self.status.set(self._notice() or self._held or self.status.get())


class WrapLabel(ttk.Label):
    """A label for a sentence: it wraps at the width it is given, however the window is resized,
    instead of asking for the width of its whole text. Pack or grid it so that it fills its row."""

    def __init__(self, parent: tk.Misc, **options: object):
        options.setdefault("wraplength", 420)
        options.setdefault("justify", "left")
        super().__init__(parent, **options)
        self.bind("<Configure>", self._fit)

    def _fit(self, event: "tk.Event") -> None:
        width = max(event.width - 6, 120)
        if abs(width - int(self.cget("wraplength"))) > 4:
            self.configure(wraplength=width)


class _Entry:
    """A line of the log, once or many times said: `items`, what the messages joined in it add."""
    __slots__ = ("line", "clock", "at", "items", "tag")

    def __init__(self, line: "logline.Line", clock: str, at: float):
        self.line, self.clock, self.at = line, clock, at
        self.items: List[str] = [line.item]
        self.tag = ""  # its place in the text, when a later message may change it


class LogPane(ttk.Frame):
    """What the program did, one short line each: the time, a coloured sign, what happened, then the details in grey
    (logline.read). Lines that repeat themselves are joined. It keeps to the end unless the reader scrolled up."""

    SIGNS = {logline.STEP: "▶", logline.HEAD: "›", logline.DONE: "✓", logline.INFO: "•", logline.MINOR: "·",
             logline.WARNING: "!", logline.ERROR: "✕"}
    JOIN_SECONDS = 600  # a line joins an earlier one of the same key written within this time

    def __init__(self, parent: tk.Misc, height: int = 8, clearable: bool = False,
                 also_clear: Optional[Callable[[], None]] = None):
        """`clearable`: the "Copy the log" and "Clear the log" buttons above the lines; `also_clear`: what else the
        second one empties (the window's own log strip)."""
        super().__init__(parent)
        self._also_clear = also_clear
        row = 0
        if clearable:
            tools = ttk.Frame(self)
            tools.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(4, 2))
            self.clear_button = ttk.Button(tools, text="Clear the log", command=self.reset)
            self.clear_button.pack(side="right")
            self.copy_button = ttk.Button(tools, text="Copy the log", command=self.copy)
            self.copy_button.pack(side="right", padx=6)
            row = 1
        self.text = tk.Text(self, height=height, wrap="word", state="disabled", relief="flat", borderwidth=0,
                            highlightthickness=0, font=("TkDefaultFont", 11), padx=10, pady=6, cursor="arrow")
        bar = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        self.text.grid(row=row, column=0, sticky="nsew")
        bar.grid(row=row, column=1, sticky="ns")
        self.rowconfigure(row, weight=1)
        self.columnconfigure(0, weight=1)
        self._looks()
        self._said: "deque[str]" = deque(maxlen=_MAX_LOG_LINES)  # the messages in full, for contents() and Copy
        self._pending: "deque[Tuple[str, str, Optional[logline.Line], str, float]]" = deque(maxlen=_MAX_LOG_LINES)
        self._open: Dict[str, _Entry] = {}  # key -> the line a later message may still change
        self._tags = 0
        self._flush_at: Optional[str] = None

    def _looks(self) -> None:
        from tkinter import font as tkfont

        from . import theme
        colours, dark = theme.palette(self), theme.is_dark(self)
        plain = tkfont.Font(self, font=self.text.cget("font"))
        sign = plain.measure("00:00") + 14
        start = sign + plain.measure("▶") + 8
        self.text.configure(tabs=(sign, start))
        look = self.text.tag_configure
        look("line", lmargin2=start, spacing1=1, spacing3=2)
        look("apart", lmargin2=start, spacing1=9, spacing3=3)  # a step stands apart from what is above it
        look("muted", foreground=colours["muted"])
        look("strong", font=(*self._family(plain), "bold"))
        look("ink", foreground=colours["ink"])
        look(logline.STEP, foreground=colours["accent"], font=(*self._family(plain), "bold"))
        look(logline.HEAD, foreground=colours["accent"])
        look(logline.DONE, foreground="#4cc38a" if dark else "#1a7f4b")
        look(logline.INFO, foreground=colours["accent"])
        look(logline.MINOR, foreground=colours["muted"])
        look(logline.WARNING, foreground="#f0b040" if dark else "#9a6200")
        look(logline.ERROR, foreground="#ff7b72" if dark else "#b42318")

    @staticmethod
    def _family(font: "tk.font.Font") -> Tuple[str, int]:
        return font.cget("family"), font.cget("size")

    def write(self, message: str, level: str = "", short: Optional["logline.Line"] = None) -> None:
        """Adds a message. `level`: that of the engine's log ("WARNING", …); `short`: the line to show for it, when
        the caller knows better than logline.read. Lines are put in the text in batches, every _FLUSH_MS at most: a
        step that writes thousands of lines (a long search) must not keep the window busy writing them one by one —
        the buttons, Stop among them, would wait behind them."""
        clock = time.strftime("%H:%M:%S")
        mark = f"{level}: " if level in ("WARNING", "ERROR", "CRITICAL") else ""
        for number, line in enumerate(message.strip("\n").split("\n")):
            self._said.append(f"{clock}  {mark}{line}" if number == 0 else f"{'':10}{line}")
        self._pending.append((message, level, short, clock[:5], time.monotonic()))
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
                    if fresh.pop(id(known), None) is None:
                        gone.append(known)
                self._open[line.key] = entry
            fresh[id(entry)] = entry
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
        lines = int(self.text.index("end-1c").split(".")[0])
        if lines > _MAX_LOG_LINES:
            self.text.delete("1.0", f"{lines - _MAX_LOG_LINES + 1}.0")
        self.text.configure(state="disabled")
        kept = {entry.tag for entry in self._open.values()}
        self.text.tag_delete(*[tag for tag in self.text.tag_names() if tag.startswith("entry ") and tag not in kept] or [""])
        if at_end:
            self.text.see("end")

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
        said, detail = line.join(entry.items) if line.join is not None else (line.text, line.detail)
        apart = "apart" if line.kind in (logline.STEP, logline.HEAD) else "line"
        own: Tuple[str, ...] = (apart,)
        if line.key:
            if not entry.tag:
                self._tags += 1
                entry.tag = f"entry {self._tags}"
            own = (apart, entry.tag)
        look = {logline.STEP: "strong", logline.HEAD: "strong", logline.MINOR: "muted"}.get(
            line.kind, line.kind if line.kind in (logline.WARNING, logline.ERROR) else "ink")
        parts: List[object] = [f"{entry.clock}\t", (*own, "muted"), f"{self.SIGNS[line.kind]}\t", (*own, line.kind),
                               said, (*own, look)]
        if detail:
            parts += [f"   {detail}", (*own, "muted")]
        return [*parts, "\n", own]

    def contents(self) -> str:
        """Every message written so far, in full, those not shown yet included."""
        return "".join(line + "\n" for line in self._said)

    def shown(self) -> str:
        """The lines as they are on the screen."""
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
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")


def _sort_key(text: str) -> Tuple[int, float, str]:
    """Numbers before words, and as numbers; an empty answer last."""
    if text in ("", "NONE"):
        return 2, 0.0, ""
    try:
        return 0, float(text), ""
    except ValueError:
        return 1, 0.0, text.lower()


class Table(ttk.Frame):
    """A table of text rows. Click a heading to sort by that column (numbers as numbers), click
    again to reverse; double-click or press Return on a row to open it."""

    def __init__(self, parent: tk.Misc, columns: Sequence[Tuple[str, str, int]],
                 on_open: Optional[Callable[[str], None]] = None, stretch: str = "", height: int = 10):
        super().__init__(parent)
        self.columns = [name for name, _, _ in columns]
        self._headings = {name: heading for name, heading, _ in columns}
        self.tree = ttk.Treeview(self, columns=self.columns, show="headings", selectmode="extended", height=height)
        for name, heading, width in columns:
            self.tree.heading(name, text=heading, anchor="w", command=lambda n=name: self.sort_by(n))
            self.tree.column(name, width=width, minwidth=36, anchor="w", stretch=(name == stretch))
        vertical = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self._rows: List[Row] = []
        self._sorted: Optional[Tuple[str, bool]] = None  # (column, reversed)
        self._on_open = on_open
        from .design import stripes
        stripes(self.tree)  # every other row shaded
        if on_open is not None:
            self.tree.bind("<Double-1>", self._opened)
            self.tree.bind("<Return>", self._opened)

    def tag(self, name: str, **look: str) -> None:
        self.tree.tag_configure(name, **look)

    def _opened(self, event: "tk.Event") -> None:
        # A double click on a heading sorts twice; it does not open the row that happens to have the focus.
        if event.type == tk.EventType.ButtonPress and self.tree.identify_region(event.x, event.y) != "cell":
            return
        row = self.tree.focus()
        if row and self._on_open is not None:
            self._on_open(row)

    def fill(self, rows: Sequence[Row]) -> None:
        """Shows these rows, in the order chosen by the last click on a heading, and keeps the
        selection on the rows that are still there."""
        self._rows = list(rows)
        self._show()

    def _show(self) -> None:
        rows = self._rows
        if self._sorted is not None:
            column, reverse = self._sorted
            index = self.columns.index(column)
            rows = sorted(rows, key=lambda row: _sort_key(str(row[1][index])), reverse=reverse)
        selected, top = set(self.tree.selection()), self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for index, (identifier, values, tags) in enumerate(rows):
            self.tree.insert("", "end", iid=identifier, values=list(values),
                             tags=[*tags, "stripe"] if index % 2 else list(tags))
        kept = [identifier for identifier, _, _ in rows if identifier in selected]
        if kept:
            self.tree.selection_set(kept)
        self.tree.yview_moveto(top)

    def update_row(self, row: Row) -> None:
        """Changes one row where it stands, without redrawing the others."""
        identifier, values, tags = row
        for index, (known, _, _) in enumerate(self._rows):
            if known == identifier:
                self._rows[index] = row
                break
        if self.tree.exists(identifier):
            striped = "stripe" in self.tree.item(identifier, "tags")
            self.tree.item(identifier, values=list(values), tags=[*tags, "stripe"] if striped else list(tags))

    def remove_row(self, identifier: str) -> None:
        """Takes one row out, without redrawing the others."""
        self._rows = [row for row in self._rows if row[0] != identifier]
        if self.tree.exists(identifier):
            self.tree.delete(identifier)

    def sort_by(self, column: str) -> None:
        reverse = self._sorted is not None and self._sorted[0] == column and not self._sorted[1]
        self._sorted = (column, reverse)
        for name in self.columns:
            mark = (" ▼" if reverse else " ▲") if name == column else ""
            self.tree.heading(name, text=self._headings[name] + mark)
        self._show()

    def selected(self) -> List[str]:
        return list(self.tree.selection())

    def __len__(self) -> int:
        return len(self._rows)


class LongTable(Table):
    """A table for tens or hundreds of thousands of rows. It holds their identifiers and `make`, which gives the row of
    one; the first FIRST rows are drawn, the others as they are scrolled to. (Every row drawn at once: 220,000 papers
    took a gigabyte in the window, and seconds each time the table was filled.)"""

    FIRST = 1000

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._make: Callable[[str], Row] = lambda identifier: (identifier, [], ())
        self._order: List[str] = []  # as shown; the first `_drawn` of them are in the tree
        self._drawn = 0
        self._more_due = False
        bar = next(child for child in self.winfo_children()
                   if isinstance(child, ttk.Scrollbar) and str(child.cget("orient")) == "vertical")

        def scrolled(first: str, last: str) -> None:
            bar.set(first, last)
            if self._drawn < len(self._order) and float(last) > 0.9 and not self._more_due and self.tree.winfo_ismapped():
                self._more_due = True
                self.after_idle(self._draw_more)
        self.tree.configure(yscrollcommand=scrolled)

    def fill_from(self, identifiers: Sequence[str], make: Callable[[str], Row]) -> None:
        """Shows the rows of these identifiers; `make` gives the row of one, as it is when it is drawn."""
        self._make = make
        self._rows = list(identifiers)
        self._show()

    def fill(self, rows: Sequence[Row]) -> None:
        known = {row[0]: row for row in rows}
        self.fill_from(list(known), known.__getitem__)

    def _show(self) -> None:
        self._order = self._rows
        if self._sorted is not None:
            column, reverse = self._sorted
            index, make = self.columns.index(column), self._make
            self._order = sorted(self._rows, key=lambda key: _sort_key(str(make(key)[1][index])), reverse=reverse)
        selected, top, drawn = set(self.tree.selection()), self.tree.yview()[0], self._drawn
        self.tree.delete(*self.tree.get_children())
        self._drawn = 0
        # Scrolled down: as many rows as before, so that the same place is shown again.
        self._draw(max(self.FIRST, drawn if top > 0 else 0))
        kept = [key for key in self._order[:self._drawn] if key in selected]
        if kept:
            self.tree.selection_set(kept)
        self.tree.yview_moveto(top)

    def _draw(self, count: int) -> None:
        """Draws rows until `count` are."""
        for index in range(self._drawn, min(count, len(self._order))):
            identifier, values, tags = self._make(self._order[index])
            self.tree.insert("", "end", iid=identifier, values=list(values),
                             tags=[*tags, "stripe"] if index % 2 else list(tags))
        self._drawn = min(max(count, self._drawn), len(self._order))

    def _draw_more(self) -> None:
        self._more_due = False
        try:
            self._draw(2 * self._drawn)
        except tk.TclError:  # the window is closing
            pass

    def update_row(self, row: Row) -> None:
        """Changes one row where it stands; one not drawn yet is made as it is then."""
        identifier, values, tags = row
        if self.tree.exists(identifier):
            striped = "stripe" in self.tree.item(identifier, "tags")
            self.tree.item(identifier, values=list(values), tags=[*tags, "stripe"] if striped else list(tags))

    def remove_row(self, identifier: str) -> None:
        self._rows = [key for key in self._rows if key != identifier]
        self._order = [key for key in self._order if key != identifier]
        if self.tree.exists(identifier):
            self.tree.delete(identifier)
            self._drawn -= 1


class FolderRow(ttk.Frame):
    """A label, the path, and a button to pick it: a folder, or a file of one kind. A file row also has a list button,
    named after the file chosen, that lists the files of that kind in the folder Browse… opens, to take one in a
    click. `folders`: the names of folders that belong together (configs/electrolyte, cathode, anode): the list then
    shows each of them as a submenu, whichever holds the file chosen, and the files beside them."""

    def __init__(self, parent: tk.Misc, label: str, value: str, pick: str = "folder",
                 file_types: Sequence[Tuple[str, str]] = (), on_change: Optional[Callable[[], None]] = None,
                 label_width: int = 0, folders: Sequence[str] = ()):
        super().__init__(parent)
        self._folders = tuple(folders)
        self.var = tk.StringVar(value=value)
        self._pick, self._file_types, self._on_change = pick, list(file_types), on_change
        ttk.Label(self, text=label, width=label_width or len(label) + 1).grid(row=0, column=0, sticky="w")
        self.entry = ttk.Entry(self, textvariable=self.var)
        self.entry.grid(row=0, column=1, sticky="ew", padx=4)
        self.entry.bind("<Return>", lambda event: self._changed())
        self.entry.bind("<FocusOut>", lambda event: self._changed())
        ttk.Button(self, text="Browse…", command=self._browse, width=9).grid(row=0, column=2)
        self.choices: Optional[ttk.Menubutton] = None
        if pick == "file":
            # The files of that kind in the folder Browse… opens, one click away: pressed, the list opens; pressed
            # again (or a file taken), it closes. Made each time it opens, so a file added since is in it. The button
            # says which file is chosen now, whether picked here, browsed or typed.
            self.choices = ttk.Menubutton(self)
            self._menu = tk.Menu(self.choices, tearoff=False, postcommand=self._fill_choices)
            self._submenus: List[tk.Menu] = []
            self.choices.configure(menu=self._menu)
            self.choices.grid(row=0, column=3, padx=(2, 0))
            self._picked = tk.StringVar()
            self.var.trace_add("write", lambda *_: self._name_choice())
            self._name_choice()
        self.columnconfigure(1, weight=1)
        self._last = value

    def get(self) -> str:
        return self.var.get().strip()

    def set(self, value: str) -> None:
        self.var.set(value)
        self._last = value

    def _changed(self) -> None:
        if self.get() != self._last:
            self._last = self.get()
            if self._on_change is not None:
                self._on_change()

    def _browse(self) -> None:
        start = self.get() or "."
        if self._pick == "folder":
            path = filedialog.askdirectory(title="Choose a folder", initialdir=start if os.path.isdir(start) else ".")
        else:
            path = filedialog.askopenfilename(title="Choose a file", filetypes=self._file_types or [("All files", "*")],
                                              initialdir=self.folder())
        if path:
            self._take(path)

    def folder(self) -> str:
        """The folder Browse… opens for a file: the one of the file named, else the current folder."""
        return os.path.dirname(self.get()) or "."

    def groups(self) -> List[Tuple[str, List[str]]]:
        """(folder name, its files) of each of `folders` beside or in `folder()` that has files, then ("", the files
        that are in none of them); ("", files of `folder()`) alone when there are no such folders."""
        here = self.folder()
        root = here if os.path.basename(os.path.abspath(here)) not in self._folders else os.path.dirname(here) or (
            "." if os.path.basename(here) in self._folders else os.pardir)
        found = [(name, self.files(os.path.join(root, name))) for name in self._folders]
        found = [(name, files) for name, files in found if files]
        return [*found, ("", self.files(root))] if found else [("", self.files())]

    def files(self, folder: Optional[str] = None) -> List[str]:
        """The files of the kinds asked (all when none) in `folder` (default: `folder()`), by name; none when the folder
        cannot be read."""
        patterns = [p for _, kinds in self._file_types for p in kinds.split()] or ["*"]
        folder = folder or self.folder()
        try:
            names = sorted(os.listdir(folder), key=str.lower)
        except OSError:
            return []
        return [os.path.join(folder, name) for name in names
                if not name.startswith(".") and os.path.isfile(os.path.join(folder, name))
                and any(fnmatch.fnmatch(name.lower(), p.lower()) for p in patterns)]

    def choice_text(self) -> str:
        """What the list button says: the name of the file chosen ("garnet_nasicon.yaml"), shortened when long (the
        button draws its own arrow)."""
        name = os.path.basename(self.get())
        if len(name) > 28:
            name = name[:27] + "…"
        return name or "Choose…"

    def _name_choice(self) -> None:
        if self.choices is not None:
            try:
                self.choices.configure(text=self.choice_text())
            except tk.TclError:  # closing
                pass

    def _fill_choices(self) -> None:
        self._menu.delete(0, "end")
        groups = self.groups()
        current = os.path.abspath(self.get()) if self.get() else ""
        self._picked.set(current)
        for old in self._submenus:
            old.destroy()
        self._submenus = []
        for name, files in groups:
            menu = self._menu
            if name:
                menu = tk.Menu(self._menu, tearoff=False)
                self._submenus.append(menu)
                self._menu.add_cascade(label=name, menu=menu)
            for path in files:
                menu.add_radiobutton(label=os.path.basename(path), variable=self._picked,
                                     value=os.path.abspath(path), command=lambda p=path: self._take(p))
        if not any(files for _, files in groups):
            self._menu.add_command(label=f"No such file in {os.path.abspath(self.folder())}", state="disabled")
        self._menu.add_separator()
        self._menu.add_command(label="Browse…", command=self._browse)

    def _take(self, path: str) -> None:
        self.var.set(short_path(path))
        self._changed()


class Scrolled(ttk.Frame):
    """A frame whose content (`inner`) scrolls up and down, with the bar or the mouse wheel. The bar shows only when
    the content is taller than the frame: on a large screen nothing changes; on a small one nothing is cut off."""

    def __init__(self, parent: tk.Misc):
        super().__init__(parent)
        # Its size comes from its window or its pane, never from what it holds: else the bar, shown when the content
        # is taller, asked for height, the window grew, the bar went, the window shrank — a loop that never settled.
        self.pack_propagate(False)
        background = ttk.Style().lookup("TFrame", "background") or None
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=background, height=1)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        # Where the bar goes while it is hidden: an empty strip as wide, so the content keeps its width either way.
        # Else showing the bar narrowed the content, text wrapped onto more lines and the bar stayed; hiding it widened
        # the content, the text took fewer lines and the bar went — without end.
        self.gap = ttk.Frame(self, width=self.bar.winfo_reqwidth())
        self.gap.pack(side="right", fill="y")
        self.inner = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self._pending, self._flush_job = 0, None  # turns of the wheel not shown yet (_scroll)
        self.inner.bind("<Configure>", lambda event: self._resized())
        self.canvas.bind("<Configure>", self._canvas_resized)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        # The wheel scrolls this frame only while the pointer is over it. Moving onto one of its widgets is
        # reported to the frame as leaving it: the wheel is let go only when the pointer is really out.
        self.bind("<Enter>", lambda event: self._wheel(True))
        self.bind("<Leave>", self._leave)
        self.bind("<Destroy>", lambda event: self._wheel(False) if event.widget is self else None)

    def scrolls(self) -> bool:
        """Whether the content is taller than the frame (the bar is shown)."""
        return bool(self.bar.winfo_manager())

    def _canvas_resized(self, event: "tk.Event") -> None:
        try:
            self.canvas.itemconfigure(self._window, width=event.width)
        except tk.TclError:  # the window is closing: Tk may still deliver a resize to a canvas already gone
            return
        self._resized()

    def _resized(self) -> None:
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            taller = self.inner.winfo_reqheight() > self.canvas.winfo_height() + 1
            if taller and not self.bar.winfo_manager():
                self.gap.pack_forget()
                self.bar.pack(side="right", fill="y", before=self.canvas)
            elif not taller and self.bar.winfo_manager():
                self.bar.pack_forget()
                self.gap.pack(side="right", fill="y", before=self.canvas)
                self.canvas.yview_moveto(0)
        except tk.TclError:  # the window is closing (see _canvas_resized)
            pass

    def _inside(self, x_root: int, y_root: int) -> bool:
        """Whether the pointer is over this area. Asked by window path, not by widget: under the pointer may be a
        window Tk makes itself, with no Python widget behind it (the open list of a combobox, “….popdown”), which
        winfo_containing cannot name (KeyError). An open list is not this area: the wheel scrolls the list."""
        try:
            path = self._path_at(x_root, y_root)
        except tk.TclError:  # the window is closing
            return False
        return bool(path) and path.startswith(str(self)) and ".popdown" not in path

    def _path_at(self, x_root: int, y_root: int) -> str:
        """The path of the window under a point of the screen ("" for none): the window system's answer (the one
        place it is asked, which a test without a screen gives instead)."""
        return str(self.tk.call("winfo", "containing", "-displayof", self._w, x_root, y_root))

    def _leave(self, event: "tk.Event") -> None:
        if not self._inside(event.x_root, event.y_root):
            self._wheel(False)

    def _wheel(self, on: bool) -> None:
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            if on:
                self.canvas.bind_all(sequence, self._scroll)
            else:
                self.canvas.unbind_all(sequence)

    def _scroll(self, event: "tk.Event") -> None:
        if not self._inside(event.x_root, event.y_root) or not self.scrolls():
            return
        if getattr(event, "num", 0) in (4, 5):  # Linux
            steps = -1 if event.num == 4 else 1
        else:  # Windows (steps of 120) and macOS (small steps)
            steps = -int(event.delta / 120) if abs(event.delta) >= 120 else -event.delta
        # Added up, then shown in one move once the waiting events are read: a trackpad sends dozens of small turns
        # a second, and redrawing the area for each one made the scrolling lag behind the fingers.
        self._pending += steps
        if self._flush_job is None:
            self._flush_job = self.canvas.after_idle(self._flush)

    def _flush(self) -> None:
        steps, self._pending, self._flush_job = self._pending, 0, None
        if steps:
            try:
                self.canvas.yview_scroll(steps, "units")
            except tk.TclError:  # the window closed meanwhile
                pass
