# mme/web/averageScrap/gui/dialogs.py
"""The windows that open on top of the window of the web project: the API keys and contact address,
one card per organization (the ~/MoukhlijMatExtract/.env file), the question asked each time the
Web scraping window opens, the job. (The check of the setup is in check_dialog.py.)"""

import os
import re
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Dict, List, Optional, Sequence

from mme.extraction.gui import layout
from mme.extraction.gui.dialogs import Dialog

from ..job import ENV_SETTINGS, KEY_GROUPS, NOT_FREE, KeyGroup, read_env, save_env
from .job_dialog import JobDialog, open_job_settings  # noqa: F401  (the settings form lives in its own file)

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_SET, _NOT_SET = "✓ set", "not set"
# What the check of a key says on its card (keycheck.py): the words and their colour, by state.
_VERDICTS = {"works": ("✓ Accepted by the service", "#1a7f37"), "refused": ("✕ Refused by the service", "#d32f2f"),
             "limited": ("● Accepted, at its limit for now", "#b26a00"),
             "not checked": ("● Not checked: the service did not answer", "#6b7280"),
             "cannot be checked": ("● Set (this key has no quick check)", "#6b7280")}


from mme.extraction.gui.widgets import Scrolled as _Scrollable  # noqa: E402  (one scrolling area for every window)


class SettingsDialog(Dialog):
    """The API keys and the contact e-mail of the web project, one card per organization: what its
    key opens, which method uses it, whether it is set, and a link to get one. They live in
    ~/MoukhlijMatExtract/.env, readable by you alone; nothing here is ever written to a log."""

    def __init__(self, parent: tk.Misc, on_saved: Optional[Callable[[], None]] = None, path: Optional[str] = None,
                 groups: Optional[Sequence[KeyGroup]] = None, title: str = "API keys and contact e-mail",
                 heading: str = "API keys, one card per organization", intro: str = "", checker=None):
        """`groups`: the cards shown (every organization by default; the Classification window shows those of the
        crystal-structure databases), with their `title`, `heading` and `intro`. `checker`: the check of the keys of
        the window it opens from (keys_button.KeyChecker): each card then says whether its key is accepted."""
        super().__init__(parent, title, "880x760" if groups is None else "880x640" if len(groups) > 1 else "880x420")
        self._on_saved, self._path, self._checker = on_saved, path, checker
        self.verdicts: Dict[str, ttk.Label] = {}  # .env variable -> what the check of its key says
        stored = read_env(path)
        self._secret = {name: secret for name, _, secret in ENV_SETTINGS}
        self._vars: Dict[str, tk.StringVar] = {}
        self._secret_entries: List[ttk.Entry] = []
        self.status: Dict[str, tk.StringVar] = {}  # organization -> "✓ set" / "not set"
        ttk.Label(self.body, text=heading, font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        ttk.Label(self.body, wraplength=820, justify="left", foreground="#8c8c8c",
                  text=intro or "Every key is optional, and nearly all are free (The Lens comes with your institution's "
                       "subscription): the web search works without any of them, and each one opens more papers (a source whose key is missing is skipped, with a line saying so). They are "
                       "saved in ~/MoukhlijMatExtract/.env, readable by you alone, and never written to a log."
                  ).pack(fill="x", pady=(2, 8))
        cards = _Scrollable(self.body)
        cards.pack(fill="both", expand=True)
        for group in (KEY_GROUPS if groups is None else groups):
            self._card(cards.inner, group, stored)
        if checker is not None:
            self._check_line(cards)
        bottom = ttk.Frame(self.body)
        bottom.pack(fill="x", pady=(6, 0))
        self._show = tk.BooleanVar(value=False)
        ttk.Checkbutton(bottom, text="Show the keys", variable=self._show, command=self._toggle).pack(side="left")
        ttk.Button(bottom, text="Save", command=self._save).pack(side="right")
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        # Opened from a window that holds the mouse (the "Before you start" question), this one takes
        # it while it is open — else its buttons, boxes and scrolling would not answer the mouse — and
        # gives it back when it closes.
        self._held_by = self.grab_current()
        if self._held_by is not None:
            self.after_idle(self._take_mouse)
            self.bind("<Destroy>", self._give_mouse_back, add="+")

    def _take_mouse(self) -> None:
        try:
            if self.winfo_exists():
                self.grab_set()
        except tk.TclError:  # not on screen yet: a grab needs the window drawn
            if self.winfo_exists():
                self.after(100, self._take_mouse)

    def _give_mouse_back(self, event: "tk.Event") -> None:
        if event.widget is not self:
            return
        held = self._held_by
        try:
            if held is not None and held.winfo_exists():
                held.grab_set()
        except tk.TclError:
            pass

    def _card(self, parent: tk.Misc, group: KeyGroup, stored: Dict[str, str]) -> None:
        card = ttk.LabelFrame(parent, text=f" {group.organization} ", padding=layout.BOX)
        card.pack(fill="x", padx=(0, 4), pady=(0, 4))
        head = ttk.Frame(card)
        head.pack(fill="x")
        ttk.Label(head, text=group.opens, wraplength=620, justify="left").pack(side="left", fill="x", expand=True)
        status = tk.StringVar()
        badge = ttk.Label(head, textvariable=status, font=("TkDefaultFont", 11, "bold"))
        badge.pack(side="right", padx=(10, 0))
        ttk.Frame(card, height=6).pack(fill="x")
        boxes = ttk.Frame(card)
        boxes.pack(fill="x")
        for row, (name, label) in enumerate(group.fields):
            ttk.Label(boxes, text=label).grid(row=2 * row, column=0, sticky="w", padx=(0, 10), pady=2)
            var = tk.StringVar(value=stored.get(name) or os.environ.get(name, ""))
            secret = self._secret.get(name, True)
            entry = ttk.Entry(boxes, textvariable=var, show="•" if secret else "")
            entry.grid(row=2 * row, column=1, sticky="ew", pady=2)
            if secret:
                self._secret_entries.append(entry)
            self._vars[name] = var
            if self._checker is not None:
                self.verdicts[name] = ttk.Label(boxes, wraplength=560, justify="left", font=("TkDefaultFont", 10))
                self.verdicts[name].grid(row=2 * row + 1, column=1, sticky="w")
                self.verdicts[name].grid_remove()  # shown once there is something to say (_show_check)
        boxes.columnconfigure(1, weight=1)
        # The organization counts as set once its first box (its key) is filled.
        first = self._vars[group.fields[0][0]]

        def refresh(*_: object) -> None:
            filled = bool(first.get().strip())
            status.set(_SET if filled else _NOT_SET)
            badge.configure(foreground="#1a7f37" if filled else "#8a8a8a")
        first.trace_add("write", refresh)
        refresh()
        self.status[group.organization] = status
        if group.signup:
            link, _, how = group.signup.partition(" → ")
            row = ttk.Frame(card)
            row.pack(fill="x", pady=(6, 0))
            text = "How to get access ↗" if group.fields[0][0] in NOT_FREE else "Get a free key ↗"
            ttk.Button(row, text=text, command=lambda url=link.strip(): webbrowser.open(url)).pack(side="left")
            where = re.sub(r"^https?://", "", link.strip()).rstrip("/")
            ttk.Label(row, text=f"{where}" + (f" — {how}" if how else ""), foreground="#8c8c8c", wraplength=600,
                      justify="left", font=("TkDefaultFont", 10)).pack(side="left", padx=8)

    def _check_line(self, cards: tk.Misc) -> None:
        """Above the cards: how many keys their service refused, and which; “Check again”."""
        line = ttk.Frame(self.body)
        line.pack(fill="x", pady=(0, 8), before=cards)
        self.again = ttk.Button(line, text="Check again", command=self._checker.start)
        self.again.pack(side="right", padx=(10, 0))
        self.checked = ttk.Label(line, font=("TkDefaultFont", 12, "bold"), wraplength=680, justify="left")
        self.checked.pack(side="left", fill="x", expand=True)
        unlisten = self._checker.listen(self._show_check)
        self.bind("<Destroy>", lambda event: event.widget is self and unlisten(), add="+")
        self._show_check()

    def _show_check(self) -> None:
        """What the check of the keys found, on the line above the cards and on each card."""
        from mme.web.averageScrap.keycheck import WHY_REFUSED
        checker = self._checker
        self.again.configure(state="disabled" if checker.running else "normal")
        results = {status.name: status for status in checker.results or []}
        bad = [results[name].label for name in self.verdicts if name in results and results[name].state == "refused"]
        if checker.running:
            text, colour = "Checking the keys …", "#6b7280"
        elif checker.error is not None:
            text, colour = f"The keys could not be checked: {checker.error}", "#b26a00"
        elif checker.results is None:
            text, colour = "The keys were not checked yet.", "#6b7280"
        elif bad:
            text = f"{len(bad)} key{'s' if len(bad) != 1 else ''} refused: {', '.join(bad)}"
            colour = "#d32f2f"
        else:
            works = sum(results[name].state == "works" for name in self.verdicts if name in results)
            text = f"No key refused · {works} accepted" if results else "No key is set."
            colour = "#1a7f37" if results else "#6b7280"
        self.checked.configure(text=text, foreground=colour)
        for name, label in self.verdicts.items():
            status = results.get(name)
            if status is None:
                label.configure(text="")
                label.grid_remove()
                continue
            words, colour = _VERDICTS.get(status.state, (status.state, "#6b7280"))
            if status.state == "refused":
                words += (f" ({status.detail}): {WHY_REFUSED}. Press “Check again” later, or paste a new one above and "
                          "press Save.")
            label.configure(text=words, foreground=colour)
            label.grid()

    def _toggle(self) -> None:
        for entry in self._secret_entries:
            entry.configure(show="" if self._show.get() else "•")

    def _save(self) -> None:
        values = {name: var.get().strip() for name, var in self._vars.items()}
        email = values.get("MME_EMAIL", "")
        if email and not _EMAIL.fullmatch(email):
            messagebox.showerror("API keys", f"“{email}” does not look like an e-mail address.", parent=self)
            return
        try:
            save_env(values, self._path)
        except (OSError, ValueError) as error:
            messagebox.showerror("API keys", f"The keys could not be saved:\n{error}", parent=self)
            return
        if self._on_saved is not None:
            self._on_saved()
        if self._checker is not None:
            self._checker.start(automatic=True)  # the new keys: the badge and the cards follow
        self.destroy()


def open_structure_keys(parent: tk.Misc, on_saved: Optional[Callable[[], None]] = None,
                        checker=None) -> "SettingsDialog":
    """The API keys of the crystal-structure databases — Materials Project, MPDS (Pearson's Crystal Data), ICSD — as
    the Classification window opens them: the same cards and the same ~/MoukhlijMatExtract/.env as “API keys…” of the
    Web scraping window, whose other keys are kept."""
    from ..job import STRUCTURE_KEY_GROUPS
    from mme.extraction.gui.single import open_once
    return open_once("structure-keys", "The API keys of the structure databases", parent, lambda: SettingsDialog(
        parent, on_saved=on_saved, checker=checker, groups=STRUCTURE_KEY_GROUPS, title="API keys of the structure databases",
        heading="The structure databases of the Materials Project check",
        intro="Materials Project is free: its key is all the check needs. MPDS and ICSD are paid: with the key or "
              "the login of your subscription, the check also asks them for the materials Materials Project leaves "
              "without a crystal family. Without them, CIF files you exported go into Classification/structures/. "
              "The keys are saved in ~/MoukhlijMatExtract/.env, readable by you alone, and never written to a log."))


def open_materials_project_key(parent: tk.Misc, on_saved: Optional[Callable[[], None]] = None,
                               checker=None) -> "SettingsDialog":
    """The Materials Project key alone, as the Ranking window opens it: the same card and the same
    ~/MoukhlijMatExtract/.env as the other API keys windows, whose other keys are kept."""
    from ..job import STRUCTURE_KEY_GROUPS
    from mme.extraction.gui.single import open_once
    groups = [group for group in STRUCTURE_KEY_GROUPS if group.organization == "Materials Project"]
    return open_once("materials-project-key", "The Materials Project key", parent, lambda: SettingsDialog(
        parent, on_saved=on_saved, checker=checker, groups=groups, title="Materials Project key",
        heading="What the ranking does with a Materials Project key",
        intro="Optional: the ranking itself never uses it, and no rank changes with it. With a key and “write each "
              "material's entry” ticked, a file beside the ranking gives what computation says of each ranked material "
              "— is it stable, its band gap, its space group, a link to its page. The key is free, saved in "
              "~/MoukhlijMatExtract/.env, readable by you alone, and never written to a log."))


class StartDialog(Dialog):
    """Shown each time the Web scraping window opens: the contact e-mail, which it asks for and saves
    as MME_EMAIL, and the API keys, optional. Continue calls on_continue once a valid e-mail is given;
    closing it any other way calls on_cancel."""

    def __init__(self, parent: tk.Misc, on_continue: Callable[[], None], on_cancel: Callable[[], None],
                 path: Optional[str] = None, checker=None):
        super().__init__(parent, "Web scraping · before you start", keep_awake=False)
        self._on_continue, self._on_cancel, self._path, self._checker = on_continue, on_cancel, path, checker
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda event: self._cancel())
        self._stored = read_env(path).get("MME_EMAIL", "")
        self.email = tk.StringVar(value=self._stored or os.environ.get("MME_EMAIL", ""))

        ttk.Label(self.body, text="Before you start", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        mail = self._section("Your academic e-mail — required",
                             "OpenAlex and Crossref answer faster with it, and Unpaywall, which finds the free copies "
                             "of articles, needs it. Without it fewer articles are found, by keywords or by DOI."
                             " Use your university address; it is sent to these three services only.")
        row = ttk.Frame(mail)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text="E-mail:").pack(side="left")
        self.entry = ttk.Entry(row, textvariable=self.email, width=40)
        self.entry.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.entry.bind("<Return>", lambda event: self._continue())

        keys = self._section("API keys — optional",
                             "Every key opens more papers, and nearly all are free; the search works without them. "
                             "Check which ones you have and add them.")
        if checker is None:
            ttk.Button(keys, text="API keys…", command=self._keys).pack(anchor="w", pady=(6, 0))
        else:  # with the red badge of the window behind, which this question covers
            from .keys_button import add_keys_button
            add_keys_button(keys, checker, self._keys).pack(anchor="w", pady=(6, 0))

        buttons = ttk.Frame(self.body)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Continue", command=self._continue).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self._cancel).pack(side="right", padx=6)
        self.entry.focus_set()

    def _section(self, title: str, text: str) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(self.body, text=f" {title} ", padding=layout.BOX)
        frame.pack(fill="x", pady=(6, 0))
        ttk.Label(frame, text=text, wraplength=520, justify="left").pack(anchor="w")
        return frame

    def _keys(self) -> None:
        def saved() -> None:
            email = read_env(self._path).get("MME_EMAIL", "")
            if email and self.winfo_exists():
                self._stored = email
                self.email.set(email)
        from mme.extraction.gui.single import open_once  # the same API keys window as the Web scraping one's
        open_once("api-keys", "The API keys window", self,
                  lambda: SettingsDialog(self, on_saved=saved, path=self._path, checker=self._checker))

    def _continue(self) -> None:
        email = self.email.get().strip()
        if not _EMAIL.fullmatch(email):
            messagebox.showerror("Web scraping", "Enter your academic e-mail address to go on (for example "
                                 "name@university.edu)." if not email else
                                 f"“{email}” does not look like an e-mail address.", parent=self)
            return
        if email != self._stored:
            try:
                save_env({"MME_EMAIL": email}, self._path)
            except (OSError, ValueError) as error:
                os.environ["MME_EMAIL"] = email
                messagebox.showwarning("Web scraping", f"The e-mail could not be saved:\n{error}\n\n"
                                       "It is used until this window is closed.", parent=self)
        self.destroy()
        self._on_continue()

    def _cancel(self) -> None:
        self.destroy()
        self._on_cancel()


# There when the person asked not to see the window below again.
TIP_OFF = Path.home() / ".moukhlijmatextract" / "web_options_tip_off"


def tip_wanted() -> bool:
    """Whether the window that points to the Options is shown when the Web scraping window opens."""
    try:
        return not TIP_OFF.exists()
    except OSError:
        return True


def want_tip(yes: bool) -> None:
    """Remembers the choice, for this window and the next times."""
    try:
        if yes:
            TIP_OFF.unlink(missing_ok=True)
        else:
            TIP_OFF.parent.mkdir(parents=True, exist_ok=True)
            TIP_OFF.touch()
    except OSError:
        pass  # a read-only home: shown again next time, nothing worse


OPTIONS_TEXT = "Options “Must see” ▾"  # the button of the window that opens them, while they are folded away


class OptionsTip(Dialog):
    """Shown when the Web scraping window opens, once “Before you start” is answered: the Options button to press
    first, what is behind it, and what is on now. “Open the Options” opens them; closed any other way, the window is
    left as it is. Shown each time, until “Don't show this message again” is ticked; however the window is then closed,
    `on_never` is called. A box of the Options brings it back."""

    LINES = (("One after another", "Tick which steps start by themselves: fetch, search, download, extract."),
             ("Download at most", "Give a number for a first try. Left empty, every paper proposed is downloaded."),
             ("Articles filter", "On, it looks up the missing abstracts: more exact, but hours to days. "
                                 "Untick it for a quick search."),
             ("Results folder", "Where the values extracted from the papers are saved."),
             ("Tools", "Check setup says whether the services and your keys work. Delete outputs… starts over."))

    def __init__(self, parent: tk.Misc, on_open: Callable[[], None], options_on: str = "",
                 on_never: Optional[Callable[[], None]] = None):
        super().__init__(parent, "Web scraping · the options", keep_awake=False)
        from mme.extraction.gui import theme
        self.resizable(False, False)
        self._on_open, self._on_never = on_open, on_never
        ttk.Label(self.body, text="Look at the Options first", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        ttk.Label(self.body, wraplength=540, justify="left",
                  text=f"Click the button {OPTIONS_TEXT}, at the right of the four steps, before you start. "
                       "This is what you set there:").pack(anchor="w", pady=(4, 0))
        table = ttk.Frame(self.body)
        table.pack(fill="x", pady=(10, 0))
        for row, (name, text) in enumerate(self.LINES):
            ttk.Label(table, text=name, font=("TkDefaultFont", 11, "bold")).grid(row=row, column=0, sticky="nw",
                                                                                 padx=(0, 14), pady=4)
            ttk.Label(table, text=text, wraplength=400, justify="left").grid(row=row, column=1, sticky="w", pady=4)
        self.now = ttk.Label(self.body, text=options_on, wraplength=540, justify="left", style="Section.TLabel",
                             font=("TkDefaultFont", 11, "bold"))
        if options_on:
            self.now.pack(anchor="w", pady=(10, 0))
        ttk.Label(self.body, wraplength=540, justify="left", foreground="#8c8c8c",
                  text="Then press the steps in their order, 1 to 4. Stop keeps everything done so far. The boxes of "
                       "the Options can be ticked or unticked at any time, even while a step runs.").pack(anchor="w", pady=(10, 0))
        buttons = ttk.Frame(self.body)
        buttons.pack(fill="x", pady=(14, 0))
        self.never = tk.BooleanVar(self, value=False)
        self.never_box = ttk.Checkbutton(buttons, text="Don't show this message again", variable=self.never)
        self.never_box.pack(side="left")
        self.open_button = ttk.Button(buttons, text="Open the Options", style=theme.NEXT, command=self._open)
        self.open_button.pack(side="right")
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Return>", lambda event: self._open())
        self.open_button.focus_set()

    def destroy(self) -> None:
        """Closed by a button, Escape or its cross: the box counts each time."""
        told, self._on_never = self._on_never, None  # once
        try:
            never = bool(self.never.get())
        except tk.TclError:
            never = False
        super().destroy()
        if never and told is not None:
            told()

    def _open(self) -> None:
        self.destroy()
        self._on_open()


# The colour of each reason a paper was not downloaded (by_hand.REASONS), in the dialog below.
_REASON_COLOURS = {"Site refuses programs": "#d97706", "Subscription needed": "#2563eb", "No open copy found": "#b3261e",
                   "Not found at the sources": "#6b7280", "Site busy or not answering": "#2e9e5b",
                   "OpenAlex has it (daily limit)": "#2e9e5b"}
_OPEN_AT_ONCE = 10  # links opened in the browser at once, at most: more asks first


class RetryDialog(Dialog):
    """Which papers given up on are put back in line: failed, closed, rejected. `counts` are Harvest.to_put_back;
    `on_yes(kinds, hand)` is called with those ticked."""

    def __init__(self, parent: tk.Misc, counts: Dict[str, int], on_yes: Callable[[List[str], bool], None]):
        from mme.extraction.gui import theme
        super().__init__(parent, "Test papers again", keep_awake=False)
        self.resizable(False, False)
        self._on_yes = on_yes
        grey = "#8c8c8c"
        ttk.Label(self.body, text="Which papers to test again?", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        copies, hand = counts.get("copies", 0), counts.get("hand", 0)
        kinds = (("failed", "Failed", "A site refused them or did not answer. Their tries start again from zero."),
                 ("closed", "Closed", "No free copy was found, or three tries failed. Left alone, they are tried again by themselves later: after 30 days at the most."),
                 ("rejected", "Rejected", "They are checked again with your settings of now. "
                  + (f"{copies:,} of them are a second copy of a paper that could not be downloaded: that copy is tried. "
                     if copies else "")
                  + "Copies of papers you already have, and retracted papers, stay out."))
        self.ticks: Dict[str, tk.BooleanVar] = {}
        self.boxes: Dict[str, ttk.Checkbutton] = {}
        for kind, name, text in kinds:
            count = counts.get(kind, 0)
            some = bool(count or (kind == "rejected" and hand))  # (a No just given is not filed as rejected yet)
            self.ticks[kind] = tk.BooleanVar(self, value=some)
            self.boxes[kind] = ttk.Checkbutton(self.body, text=f"{name} ({count:,})", variable=self.ticks[kind],
                                               command=self._changed, state="normal" if some else "disabled")
            self.boxes[kind].pack(anchor="w", pady=(12, 0))
            ttk.Label(self.body, text=text, wraplength=480, justify="left", foreground=grey).pack(anchor="w", padx=(24, 0))
        self.hand = tk.BooleanVar(self, value=False)
        self.hand_box = ttk.Checkbutton(self.body, text=f"Also those you answered No to ({hand:,})", variable=self.hand)
        if hand:
            self.hand_box.pack(anchor="w", padx=(24, 0), pady=(4, 0))
        ttk.Label(self.body, wraplength=500, justify="left",
                  text="Nothing is downloaded now: “3 · Download” takes them. Papers downloaded or extracted are not "
                       "touched.").pack(anchor="w", pady=(14, 0))
        buttons = ttk.Frame(self.body)
        buttons.pack(fill="x", pady=(14, 0))
        self.yes_button = ttk.Button(buttons, text="Put them back in line", style=theme.NEXT, command=self._yes)
        self.yes_button.pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        self._changed()

    def _chosen(self) -> List[str]:
        return [kind for kind, tick in self.ticks.items() if tick.get()]

    def _changed(self) -> None:
        self.yes_button.configure(state="normal" if self._chosen() else "disabled")
        rejected = self.ticks["rejected"].get()
        self.hand_box.configure(state="normal" if rejected else "disabled")

    def _yes(self) -> None:
        kinds = self._chosen()
        hand = "rejected" in kinds and bool(self.hand.get())
        self.destroy()
        self._on_yes(kinds, hand)


class MissedDialog(Dialog):
    """The papers a download could not get, in one window: how many and why (one line per reason, with what
    to do about it), the papers themselves (double-click opens a paper's page in the browser), and how to
    add their PDFs by hand. `rows` are by_hand.missed_rows; `asked` how many papers the download tried
    (None: the whole list, not one download)."""

    def __init__(self, parent: tk.Misc, rows: Sequence[Dict[str, str]], asked: Optional[int], list_path: str,
                 by_hand_folder: str, helper: Optional[Callable[[], None]] = None):
        from mme.extraction.gui.widgets import Table, WrapLabel
        from ..by_hand import REASONS
        super().__init__(parent, "Papers not downloaded automatically", "1000x720")
        layout.minimum(self, 800, 620)
        self.rows = {row["key"]: row for row in rows}
        self.list_path, self.folder = list_path, by_hand_folder
        grey = "#8c8c8c"

        # Head: the count, and that these papers can still be had.
        head = ttk.Frame(self.body)
        head.pack(fill="x")
        ttk.Label(head, text="!", foreground="#d97706", font=("TkDefaultFont", 22, "bold")).pack(side="left", padx=(2, 12))
        titles = ttk.Frame(head)
        titles.pack(side="left", fill="x", expand=True)
        count = len(rows)
        ttk.Label(titles, font=("TkDefaultFont", 15, "bold"), text=(
            f"{count:,} of the {asked:,} paper(s) could not be downloaded automatically" if asked else
            f"{count:,} paper(s) not downloaded automatically")).pack(anchor="w")
        WrapLabel(titles, foreground=grey, justify="left", text=(
            "Most of them can still be had: the reason of each says how. They are all listed, with their link, in "
            f"{os.path.basename(list_path)}.")).pack(fill="x", anchor="w")

        # Why: one line per reason, with its count and what to do.
        reasons = ttk.LabelFrame(self.body, text="  Why, and what to do  ", padding=(10, 6))
        reasons.pack(fill="x", pady=(12, 8))
        counts: Dict[str, int] = {}
        for row in rows:
            counts[row["reason"]] = counts.get(row["reason"], 0) + 1
        for line, reason in enumerate(r for r in REASONS if counts.get(r)):
            colour = _REASON_COLOURS.get(reason, grey)
            ttk.Label(reasons, text="●", foreground=colour).grid(row=line, column=0, sticky="w", padx=(0, 6), pady=2)
            ttk.Label(reasons, text=f"{counts[reason]:,}", font=("TkDefaultFont", 11, "bold"), width=6,
                      anchor="e").grid(row=line, column=1, sticky="e", padx=(0, 10))
            ttk.Label(reasons, text=reason, font=("TkDefaultFont", 11, "bold")).grid(row=line, column=2, sticky="w",
                                                                                     padx=(0, 16))
            WrapLabel(reasons, text=REASONS[reason], foreground=grey, justify="left").grid(row=line, column=3, sticky="ew")
        reasons.columnconfigure(3, weight=1)

        # The papers.
        self.table = Table(self.body, [("title", "Title", 420), ("journal", "Journal", 180), ("year", "Year", 56),
                                       ("access", "Open access", 92), ("reason", "Reason", 170)],
                           on_open=lambda key: self._open([key]), stretch="title", height=12)
        for reason, colour in _REASON_COLOURS.items():
            self.table.tag(reason, foreground=colour)
        self.table.fill([(row["key"], (row["title"] or row["doi"], row["journal"], row["year"], row["open_access"],
                                       row["reason"]), (row["reason"],)) for row in rows])
        hint = ttk.Label(self.body, foreground=grey, text="Double-click a paper to open its page in your browser · "
                                                         "click a heading to sort")

        # How to add them by hand.
        steps = ttk.LabelFrame(self.body, text="  Adding a PDF by hand  ", padding=(10, 6))
        for number_, text in enumerate((
                "Open the paper's page (double-click it, or select papers and press “Open in browser”).",
                f"Save its PDF into the by_hand folder ({by_hand_folder}), under any file name.",
                "Run “3 · Download” again: each PDF is checked (its DOI and its title) and taken in, with its source "
                "recorded like any downloaded paper."), 1):
            WrapLabel(steps, justify="left", text=f"{number_}.  {text}").pack(fill="x", anchor="w", pady=1)

        buttons = ttk.Frame(self.body)
        # The rows under the table are given their room first: the table takes what is left.
        buttons.pack(side="bottom", fill="x", pady=(12, 0))
        steps.pack(side="bottom", fill="x", pady=(10, 0))
        hint.pack(side="bottom", anchor="w", pady=(4, 0))
        self.table.pack(fill="both", expand=True)
        if helper is not None:  # the browser helper: pages opened in batches, PDFs taken in as they arrive
            ttk.Button(buttons, text="Get them with my browser…", command=lambda: (self.destroy(), helper())).pack(
                side="left", padx=(0, 6))
        ttk.Button(buttons, text="Open in browser", command=lambda: self._open(self.table.selected())).pack(side="left")
        ttk.Button(buttons, text="Copy the links", command=self._copy).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Open the list (CSV)", command=lambda: self._reveal(list_path)).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Open the by_hand folder", command=lambda: self._reveal(by_hand_folder)).pack(
            side="left", padx=(6, 0))
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        self.focus_set()

    def _links(self, keys: Sequence[str]) -> List[str]:
        return [self.rows[key]["link"] for key in keys if key in self.rows and self.rows[key]["link"]]

    def _open(self, keys: Sequence[str]) -> None:
        links = self._links(keys)
        if not links:
            messagebox.showinfo("Open in browser", "Select one or more papers first (click, Shift-click, ⌘/Ctrl-click).",
                                parent=self)
            return
        if len(links) > _OPEN_AT_ONCE and not messagebox.askyesno(
                "Open in browser", f"Open {len(links):,} pages in your browser at once?", parent=self):
            return
        for link in links:
            webbrowser.open(link)

    def _copy(self) -> None:
        links = self._links(self.table.selected() or list(self.rows))
        self.clipboard_clear()
        self.clipboard_append("\n".join(links))
        messagebox.showinfo("Copy the links", f"{len(links):,} link(s) copied, one per line.", parent=self)

    def _reveal(self, path: str) -> None:
        from mme.extraction.gui.widgets import open_path
        if not os.path.exists(path):
            messagebox.showinfo("MoukhlijMatExtract", f"{path} does not exist yet.", parent=self)
            return
        open_path(path)


class CoverageDialog(Dialog):
    """How far each job's papers went (found → proposed → downloaded → extracted) and the same by publisher
    (coverage.py). Opening it writes the tables and the report into WebScraping/coverage/ of the main folder."""

    def __init__(self, parent: tk.Misc, folder: str = os.path.join("WebScraping", "coverage")):
        from mme.extraction.gui.widgets import Table, WrapLabel, open_path
        from .. import coverage
        super().__init__(parent, "Coverage of the corpus", "1100x720")
        layout.minimum(self, 820, 560)
        families, publishers = coverage.by_family(), coverage.by_publisher()
        self.folder = coverage.write(folder)
        grey = "#8c8c8c"
        WrapLabel(self.body, foreground=grey, text=(
            "How far the papers of each job went: found by the searches, screened, proposed for download, downloaded "
            "(a legal copy), without a legal copy, and extracted. By publisher, a low share downloaded means that "
            "publisher's papers are under-represented in the corpus — worth saying in the article's limitations.")
                  ).pack(fill="x", pady=(0, 8))

        def pct(rate) -> str:
            return "—" if rate is None else f"{100 * rate:.0f} %"
        self.families = Table(self.body, [("job", "Job", 150), ("found", "Found", 70), ("screened", "Screened", 80),
                                          ("proposed", "Proposed", 80), ("downloaded", "Downloaded", 110),
                                          ("no_copy", "No copy", 70), ("papers", "Papers extracted", 120),
                                          ("energies", "Activation energies", 140)], stretch="job", height=9)
        self.families.fill([(r["job"], (r["job"], r["found"], r["screened"], r["proposed"],
                                        f"{r['downloaded']} ({pct(r['download_rate'])})", r["no_copy"],
                                        r["extracted_papers"], r["activation_energies"]), ())
                            for r in families])
        self.families.pack(fill="both", expand=True)
        ttk.Label(self.body, text="By publisher, every job together — the most proposed first").pack(
            anchor="w", pady=(10, 4))
        self.publishers = Table(self.body, [("publisher", "Publisher", 280), ("found", "Found", 70),
                                            ("proposed", "Proposed", 80), ("downloaded", "Downloaded", 110),
                                            ("no_copy", "No copy", 70)], stretch="publisher", height=9)
        self.publishers.fill([(r["publisher"], (r["publisher"], r["found"], r["proposed"],
                                                f"{r['downloaded']} ({pct(r['download_rate'])})", r["no_copy"]), ())
                              for r in publishers])
        self.publishers.pack(fill="both", expand=True)
        bar = ttk.Frame(self.body)
        bar.pack(fill="x", pady=(8, 0))
        ttk.Button(bar, text="Open the report folder", command=lambda: open_path(self.folder)).pack(side="left")
        ttk.Label(bar, foreground=grey, text=f"coverage.md and two CSV tables in {self.folder}").pack(
            side="left", padx=10)
        ttk.Button(bar, text="Close", command=self.destroy).pack(side="right")
