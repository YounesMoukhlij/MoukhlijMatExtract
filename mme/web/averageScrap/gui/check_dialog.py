# mme/web/averageScrap/gui/check_dialog.py
"""“Check setup”: what this setup can reach and whether its keys work — `--check` in a window.

    ▌ ✓  Ready, with 2 things to look at                    [ 24 working ] [ 2 to look at ] [ 9 without a key ]
    ▌    The program works without them: each line says what came back.
    The essentials                                                                                      4 of 4 work
      ✓  OpenAlex               reachable
    Finding the papers                                                                                12 of 21 work
      ✕  CORE                   HTTP 401 (the key was refused)                                    [ API keys… ]
      ○  NASA ADS               No key yet: this service is skipped. The key is free.           [ Get a key ↗ ]

Each line appears the moment its service answers."""

import os
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk
from typing import Callable, Dict, Iterator, List, Optional

from mme.extraction.gui import theme
from mme.extraction.gui.dialogs import Dialog
from mme.extraction.gui.progress import still, turn
from mme.extraction.gui.widgets import Scrolled

from ..doctor import ESSENTIAL, GROUPS, MISSING, PROBLEM, WORKS, Finding, findings
from ..job import KEY_SIGNUP, NOT_FREE, Job

_SIGNS = {WORKS: "✓", PROBLEM: "✕", MISSING: "○"}
_COUNTS = ((WORKS, "working"), (PROBLEM, "to look at"), (MISSING, "without a key"))
_COLOURS = {"light": {WORKS: "#1a7f37", PROBLEM: "#c62828", MISSING: "#6b7280", "warn": "#b26a00"},
            "dark": {WORKS: "#4cc271", PROBLEM: "#ff8a80", MISSING: "#9ba3ad", "warn": "#f0b04a"}}


def _sentence(parent: tk.Misc, **options) -> tk.Label:
    """A sentence on a coloured card, wrapped at the width it is given (a ttk label would keep its own background)."""
    label = tk.Label(parent, justify="left", anchor="w", **{"wraplength": 420, **options})

    def fit(event: "tk.Event") -> None:
        if abs(max(event.width - 6, 120) - int(label.cget("wraplength"))) > 4:
            label.configure(wraplength=max(event.width - 6, 120))
    label.bind("<Configure>", fit)
    return label


def _ask(job: Job, output_dir: str) -> Iterator[Finding]:
    from ..http import PoliteClient
    return findings(job, PoliteClient(job.email()), papers_csv=os.path.join(output_dir, "papers.csv"))


def explain(found: Finding) -> str:
    """What a line says: a missing key in one short sentence (its button leads to where it is had), else what came
    back."""
    if found.key == "MME_EMAIL":
        return "No contact e-mail yet. Unpaywall needs it to find the free copies: give it in “API keys…”."
    if found.key:
        return "No key yet: this service is skipped." + (" The key is free." if found.key not in NOT_FREE else
                                                         " Access is given on request.")
    return found.said[:1].upper() + found.said[1:]


def verdict(found: List[Finding]) -> tuple:
    """(state, title, sentence) of the banner, once everything was tried."""
    count = {state: sum(f.state == state for f in found) for state, _ in _COUNTS}
    if any(f.essential and not f.ok for f in found):
        return PROBLEM, "Not ready yet", ("The search needs OpenAlex, and the download a folder it can write in: see "
                                          "“The essentials”.")
    keys = (f"{count[MISSING]} service{'s wait' if count[MISSING] != 1 else ' waits'} for a key or an e-mail: optional, "
            "each one opens more papers.") if count[MISSING] else ""
    if count[PROBLEM]:
        things = f"{count[PROBLEM]} thing{'s' if count[PROBLEM] != 1 else ''}"
        return "warn", f"Ready, with {things} to look at", ("The program works without them. " + keys).strip()
    return WORKS, "Ready", keys or "Every service of this job answers."


class CheckDialog(Dialog):
    """The check of the setup of `job`, run when the window opens and at “Check again”."""

    def __init__(self, parent: tk.Misc, job: Job, output_dir: str, open_keys: Optional[Callable[[], None]] = None,
                 ask: Callable[[Job, str], Iterator[Finding]] = _ask):
        super().__init__(parent, "Check of the setup", "920x720")
        self.job, self._output_dir, self._open_keys, self._ask = job, output_dir, open_keys, ask
        self.colours = {**theme.palette(self), **_COLOURS["dark" if theme.is_dark(self) else "light"]}
        self.found: List[Finding] = []
        self.rows: List[tuple] = []  # (the finding, its line)
        self.running = False
        self._stop = threading.Event()  # the check under way is no longer wanted: it asks nothing more

        self._banner()
        tools = ttk.Frame(self.body)
        tools.pack(fill="x", pady=(10, 4))
        self.only = tk.BooleanVar(value=False)
        from mme.extraction.gui.remember import Remembered
        Remembered("check-setup").follow("only_problems", self.only)
        ttk.Checkbutton(tools, text="Show only what does not work or has no key", variable=self.only,
                        command=self._filter).pack(side="left")
        self.progress = ttk.Progressbar(tools, mode="indeterminate", length=160)

        # The buttons first, at the bottom: they stay in view when the window is short.
        buttons = ttk.Frame(self.body)
        buttons.pack(side="bottom", fill="x", pady=(10, 0))
        self.again = ttk.Button(buttons, text="Check again", command=self.start)
        self.again.pack(side="left")
        if open_keys is not None:
            ttk.Button(buttons, text="API keys…", command=open_keys).pack(side="left", padx=6)
        self.copy_button = ttk.Button(buttons, text="Copy the report", command=self._copy)
        self.copy_button.pack(side="left", padx=(0 if open_keys is not None else 6, 0))
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")

        self.area = Scrolled(self.body)
        self.area.pack(fill="both", expand=True)
        self.area.inner.columnconfigure(0, weight=1)
        self.groups: Dict[str, dict] = {name: self._group(name, row) for row, name in enumerate(GROUPS)}
        self.bind("<Destroy>", lambda event: self._stop.set() if event.widget is self else None, add="+")
        self.start()

    # ------------------------------------------------------------------
    # What the window is made of
    # ------------------------------------------------------------------
    def _banner(self) -> None:
        c = self.colours
        frame = tk.Frame(self.body, background=c["card"], highlightthickness=1, highlightbackground=c["line"])
        frame.pack(fill="x")
        self._bar = tk.Frame(frame, width=5, background=c["muted"])
        self._bar.pack(side="left", fill="y")
        self._sign = tk.Label(frame, background=c["card"], font=("TkDefaultFont", 24, "bold"), width=2)
        self._sign.pack(side="left", padx=(10, 4), pady=12)
        self.counts: Dict[str, tk.StringVar] = {}
        for state, words in reversed(_COUNTS):
            tile = tk.Frame(frame, background=c["card"])
            tile.pack(side="right", padx=(0, 18), pady=10)
            self.counts[state] = tk.StringVar(value="0")
            tk.Label(tile, textvariable=self.counts[state], background=c["card"], foreground=c[state],
                     font=("TkDefaultFont", 20, "bold")).pack()
            tk.Label(tile, text=words, background=c["card"], foreground=c["muted"], font=("TkDefaultFont", 10)).pack()
        words = tk.Frame(frame, background=c["card"])
        words.pack(side="left", fill="x", expand=True, padx=(4, 12), pady=10)
        self.title_text, self.detail = tk.StringVar(), tk.StringVar()
        tk.Label(words, textvariable=self.title_text, background=c["card"], foreground=c["ink"], anchor="w",
                 font=("TkDefaultFont", 16, "bold")).pack(fill="x")
        _sentence(words, textvariable=self.detail, background=c["card"], foreground=c["muted"]).pack(fill="x")

    def _group(self, name: str, row: int) -> dict:
        c = self.colours
        box = ttk.Frame(self.area.inner)
        box.grid(row=row, column=0, sticky="ew")
        box.grid_remove()  # shown with its first line
        head = ttk.Frame(box)
        head.pack(fill="x", pady=(10, 4))
        ttk.Label(head, text=name, style="Section.TLabel").pack(side="left")
        count = tk.StringVar()
        ttk.Label(head, textvariable=count, style="Muted.TLabel").pack(side="right", padx=(0, 8))
        card = tk.Frame(box, background=c["card"], highlightthickness=1, highlightbackground=c["line"])
        card.pack(fill="x", padx=(0, 8))
        card.columnconfigure(0, weight=1)
        return {"box": box, "count": count, "card": card}

    def _line(self, found: Finding) -> tk.Frame:
        c = self.colours
        line = tk.Frame(self.groups[found.group]["card"], background=c["card"])
        line.grid(row=len(self.rows), column=0, sticky="ew")
        inside = tk.Frame(line, background=c["card"])
        inside.pack(fill="x", padx=12, pady=6)
        tk.Label(inside, text=_SIGNS[found.state], background=c["card"], foreground=c[found.state], width=2,
                 font=("TkDefaultFont", 14, "bold")).grid(row=0, column=0, sticky="n")
        what = found.what if found.what.startswith("arXiv") else found.what[:1].upper() + found.what[1:]
        _sentence(inside, text=what, background=c["card"], foreground=c["ink"], width=26, wraplength=210,
                  font=("TkDefaultFont", 12, "bold")).grid(row=0, column=1, sticky="nw", padx=(6, 12))
        _sentence(inside, text=explain(found), background=c["card"],
                  foreground=c[PROBLEM] if found.state == PROBLEM else c["muted"]).grid(row=0, column=2, sticky="new")
        url = KEY_SIGNUP.get(found.key, "").partition(" → ")[0].strip()
        if url:
            ttk.Button(inside, text="Get a key ↗", command=lambda: webbrowser.open(url)).grid(
                row=0, column=3, sticky="ne", padx=(12, 0))
        elif self._open_keys is not None and (found.key or "key was refused" in found.said or "key is not valid" in found.said):
            ttk.Button(inside, text="API keys…", command=self._open_keys).grid(row=0, column=3, sticky="ne", padx=(12, 0))
        inside.columnconfigure(2, weight=1)
        tk.Frame(line, height=1, background=c["line"]).pack(fill="x")
        return line

    # ------------------------------------------------------------------
    # The check
    # ------------------------------------------------------------------
    def start(self) -> None:
        """Asks every service once, on a thread of its own; the lines come as the answers do."""
        if self.running:
            return
        for _, line in self.rows:
            line.destroy()
        for group in self.groups.values():
            group["box"].grid_remove()
        self.found, self.rows, self.running = [], [], True
        self.again.configure(state="disabled")
        self.copy_button.configure(state="disabled")
        self.progress.pack(side="right")
        turn(self.progress)
        self._say("muted", "…", "Checking the setup", "Each service of the job is asked one small question.")
        self._count()
        answers: "queue.SimpleQueue" = queue.SimpleQueue()
        stop = self._stop

        def work() -> None:
            try:
                for found in self._ask(self.job, self._output_dir):
                    if stop.is_set():
                        return
                    answers.put(found)
            except Exception as error:  # pylint: disable=broad-except  # a check must report, not crash
                answers.put(Finding(False, f"The check itself: it stopped ({type(error).__name__}: {error})", ESSENTIAL,
                                    essential=True))
            answers.put(None)
        threading.Thread(target=work, name="setup-check", daemon=True).start()
        self.after(60, self._take, answers)

    def _take(self, answers: "queue.SimpleQueue") -> None:
        """The answers come so far, shown. Tk stalls when wrapped text is added to a window that is not drawn (the
        main window minimised, say): they wait until this one can be seen."""
        if not self.winfo_exists():
            return
        if self.winfo_viewable():
            while not answers.empty():
                found = answers.get()
                if found is None:
                    self._ended()
                    return
                self._add(found)
        self.after(100, self._take, answers)

    def _add(self, found: Finding) -> None:
        self.found.append(found)
        self.rows.append((found, self._line(found)))
        self._place(*self.rows[-1])
        self._count()

    def _ended(self) -> None:
        self.running = False
        still(self.progress)
        self.progress.pack_forget()
        self.again.configure(state="normal")
        self.copy_button.configure(state="normal")
        state, title, detail = verdict(self.found)
        self._say(state, "✓" if state == WORKS else "!" if state == "warn" else "✕", title, detail)

    # ------------------------------------------------------------------
    def _say(self, state: str, sign: str, title: str, detail: str) -> None:
        self._bar.configure(background=self.colours[state])
        self._sign.configure(text=sign, foreground=self.colours[state])
        self.title_text.set(title)
        self.detail.set(detail)

    def _count(self) -> None:
        for state, _ in _COUNTS:
            self.counts[state].set(str(sum(found.state == state for found in self.found)))
        for name, group in self.groups.items():
            of = [found for found in self.found if found.group == name]
            group["count"].set(f"{sum(found.ok for found in of)} of {len(of)} work")

    def _filter(self) -> None:
        """The lines shown: all of them, or only those that do not work; a group with none is left out."""
        for found, line in self.rows:
            self._place(found, line)
        for name, group in self.groups.items():
            if not any(found.group == name and self._wanted(found) for found, _ in self.rows):
                group["box"].grid_remove()

    def _wanted(self, found: Finding) -> bool:
        return not (found.ok and self.only.get())

    def _place(self, found: Finding, line: tk.Frame) -> None:
        if self._wanted(found):
            line.grid()  # where it was: a grid keeps the row of what it hides
            self.groups[found.group]["box"].grid()
        else:
            line.grid_remove()

    def _copy(self) -> None:
        self.clipboard_clear()
        self.clipboard_append("\n".join(f"[{'ok' if found.ok else '!!'}] {found.text}" for found in self.found))
        self.copy_button.configure(text="Copied ✓")
        self.after(1500, lambda: self.winfo_exists() and self.copy_button.configure(text="Copy the report"))


__all__ = ["CheckDialog", "explain", "verdict"]
