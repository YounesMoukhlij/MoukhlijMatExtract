# mme/extraction/gui/theme.py
"""How the buttons of every MoukhlijMatExtract window look and answer the mouse.

  - at rest      a quiet grey button
  - hover        it lights up (blue tint) and the pointer becomes a hand: this is the one you would click
  - pressed      deep blue while the mouse button is down
  - disabled     faded
  - main         what the window is for (Rank, Classify everything, 1 · Fetch DOIs, Start extraction …): blue, in
                 bold and a little larger, so that it is found at once; green while its step runs
  - current      any other button whose action is under way stays blue until it ends (Pause while paused)
  - next         the button that answers a dialog (I understand, Open the Options …): blue
  - must see     the button to look at before the others (the Options of the Web scraping window): dark red

Only the buttons change: the native look of every other widget stays. The native macOS button cannot
take a colour, so the buttons are drawn with the "default" theme's elements (which can), whatever theme
the rest uses. The colours follow the system's light or dark appearance when the window opens.

`apply(root)` once per Tk interpreter (every window frame calls it; calling again does nothing);
`style=MAIN` makes a main button; `mark(button)` / `unmark(button)` say that its step runs, or no longer;
`suggest(button, yes)` makes it the main one for now, where a window guides through steps (Evaluate…)."""

import sys
import tkinter as tk
from tkinter import ttk
from typing import Iterable, Optional

CURRENT = "Current.TButton"
NEXT = "Next.TButton"
MAIN = "Main.TButton"
MAIN_RUNNING = "Running.Main.TButton"
MAIN_FONT = "MmeMainButtonFont"
MUST_SEE = "MustSee.TButton"
_ELEMENT = "Mme.Button.fill"

# (at rest, text, hover, pressed, current, current hovered, disabled, disabled text)
_LIGHT = ("#ffffff", "#1f2328", "#cfe0ff", "#1e40af", "#2563eb", "#1d4ed8", "#e4e6e9", "#a0a6ad")
_DARK = ("#50555d", "#f1f3f4", "#34507a", "#1e40af", "#2563eb", "#3b6fe0", "#383b40", "#8a9097")

# (the step runs, hovered): green; white is read on it, in light and in dark
_RUNNING = ("#1a7f37", "#1f9341")

# (at rest, hover, pressed): dark red, the garnet of the design; white is read on it, in light and in dark
_MUST_SEE = ("#8c1d40", "#a82a52", "#651230")

# The colours of the windows' design (design.py): a deep navy band, a garnet accent, quiet greys; one set for the
# light appearance and one for the dark.
PALETTES = {
    "light": {"band": "#14325c", "band_text": "#ffffff", "band_muted": "#c3d1e6", "accent": "#1f4e79",
              "garnet": "#8c1d40", "ink": "#1f2328", "muted": "#6b7280", "line": "#d5dbe3", "stripe": "#f2f5f9",
              "chip": "#24477a", "selected": "#d6e4f7", "card": "#ffffff"},
    "dark": {"band": "#0e223f", "band_text": "#ffffff", "band_muted": "#9fb3cf", "accent": "#7fa8e0",
             "garnet": "#d76a8f", "ink": "#eef0f2", "muted": "#9ba3ad", "line": "#3b414a", "stripe": "#262a30",
             "chip": "#1c3a66", "selected": "#2f4a72", "card": "#2a2e35"},
}


def palette(widget: tk.Misc) -> dict:
    """The design colours for the appearance the windows opened in."""
    return PALETTES["dark" if is_dark(widget) else "light"]


def is_dark(root: tk.Misc) -> bool:
    """Is the system in dark mode? (macOS tells Tk; elsewhere the windows are light.)"""
    try:
        return bool(int(root.tk.call("tk::unsupported::MacWindowStyle", "isdark", root.winfo_toplevel())))
    except (tk.TclError, ValueError):
        return False


# DejaVu Sans, a usual font of Linux, has no “ⓘ” (an empty box is drawn); it has “ℹ”.
INFO = "ℹ" if sys.platform.startswith("linux") else "ⓘ"


def apply(root: tk.Misc) -> None:
    style = ttk.Style(root)
    if _ELEMENT in style.element_names():
        return  # this interpreter's buttons are styled already
    from . import tkthreads
    tkthreads.install(root)  # the window and the threads that work beside it
    from .design import app_icon
    app_icon(root)  # the program's icon in the Dock / taskbar, once for this Tk and every window it opens
    for part in ("fill", "padding", "label"):
        style.element_create(f"Mme.Button.{part}", "from", "default")
    style.layout("TButton", [(_ELEMENT, {"sticky": "nswe", "children": [
        ("Mme.Button.padding", {"sticky": "nswe", "children": [("Mme.Button.label", {"sticky": "nswe"})]})]})])
    rest, text, hover, pressed, current, current_hover, disabled, disabled_text = _DARK if is_dark(root) else _LIGHT
    style.configure("TButton", background=rest, foreground=text, padding=(12, 5), anchor="center")
    style.map("TButton",
              background=[("disabled", disabled), ("pressed", pressed), ("active", hover)],
              foreground=[("disabled", disabled_text), ("pressed", "white")])
    style.configure(CURRENT, background=current, foreground="white")
    style.map(CURRENT, background=[("pressed", pressed), ("active", current_hover)],
              foreground=[("disabled", "white"), ("pressed", "white")])
    style.configure(NEXT, background=current, foreground="white")
    style.map(NEXT, background=[("disabled", disabled), ("pressed", pressed), ("active", current_hover)],
              foreground=[("disabled", disabled_text), ("pressed", "white")])
    _main_font(root)
    # Where the text is wider (Linux), bold takes the room of the margins: the row of the Web scraping window stays whole.
    from .layout import text_factor
    style.configure(MAIN, background=current, foreground="white", font=MAIN_FONT,
                    padding=(8 if text_factor(root) > 1.05 else 14, 7))
    style.map(MAIN, background=[("disabled", disabled), ("pressed", pressed), ("active", current_hover)],
              foreground=[("disabled", disabled_text), ("pressed", "white")])
    running, running_hover = _RUNNING  # the same size as at rest: nothing moves when the step starts
    style.configure(MAIN_RUNNING, background=running, foreground="white")
    style.map(MAIN_RUNNING, background=[("disabled", running), ("pressed", running), ("active", running_hover)],
              foreground=[("disabled", "white"), ("pressed", "white")])
    red, red_hover, red_pressed = _MUST_SEE
    style.configure(MUST_SEE, background=red, foreground="white")
    style.map(MUST_SEE, background=[("disabled", disabled), ("pressed", red_pressed), ("active", red_hover)],
              foreground=[("disabled", disabled_text), ("pressed", "white")])
    # The tables, tabs and frames of every window: a little more air, bold headings, the accent colour.
    colours = palette(root)
    from tkinter import font as tkfont
    line = tkfont.nametofont("TkDefaultFont", root=root).metrics("linespace")
    style.configure("Treeview", rowheight=max(25, line + 7))  # a larger text (Linux, a scaled screen) is not cut
    style.configure("Treeview.Heading", font=("TkDefaultFont", 11, "bold"), padding=(6, 4))
    style.map("Treeview", background=[("selected", colours["accent"])], foreground=[("selected", "white")])
    style.configure("TNotebook.Tab", padding=(14, 4))
    if root.tk.call("tk", "windowingsystem") == "aqua":
        # macOS draws a box round what the tabs hold, 27 pixels in from each side: left out, they have the whole width.
        style.element_create("Mme.Notebook.client", "from", "default")
        style.layout("TNotebook", [("Mme.Notebook.client", {"sticky": "nswe"})])
        style.configure("TNotebook", padding=(0, 4, 0, 0), borderwidth=0, tabmargins=(0, 2, 0, 0))
    # A bar neither empty nor full shimmers on macOS: ten pictures a second of its whole window, a third of a core for as
    # long as a step runs. Its length says how far the step is (a bar that has to move: progress.turn).
    style.configure("TProgressbar", period=0, maxphase=0)
    style.configure("Sash", sashthickness=6, gripcount=12)  # the lines between areas: thin, and easy to catch
    style.configure("TLabelframe.Label", font=("TkDefaultFont", 11, "bold"), foreground=colours["accent"])
    style.configure("Muted.TLabel", foreground=colours["muted"])
    style.configure("Section.TLabel", font=("TkDefaultFont", 13, "bold"), foreground=colours["accent"])
    # A hand over a button that can be pressed (added to the class's own bindings, which do the hover colour).
    root.bind_class("TButton", "<Enter>", _hand, add="+")
    root.bind_class("TButton", "<Leave>", _arrow, add="+")
    root.bind_class("Treeview", "<Map>", lambda event: fit_headings(event.widget), add="+")


def _main_font(root: tk.Misc) -> None:
    """The font of the main buttons: the system's own, in bold. Made in Tk itself: a Font object would take it away
    once Python lets go of it."""
    from tkinter import font as tkfont
    if MAIN_FONT not in tkfont.names(root):
        plain = tkfont.nametofont("TkDefaultFont", root=root).actual()
        root.tk.call("font", "create", MAIN_FONT, "-family", plain["family"], "-size", plain["size"], "-weight", "bold")


def fit_headings(tree: ttk.Treeview) -> None:
    """The columns of a table wide enough for their titles (the text of Windows and Ubuntu is wider than that of
    macOS); the room is taken from the widest column that stretches, so that the table keeps its width."""
    from tkinter import font as tkfont
    try:
        if "headings" not in str(tree.cget("show")):
            return
        measure = tkfont.Font(root=tree, font=ttk.Style(tree).lookup("Treeview.Heading", "font")).measure
        shown = tree.cget("displaycolumns")
        columns = list(tree.cget("columns")) if "#all" in str(shown) else list(shown)
        if "tree" in str(tree.cget("show")):
            columns.insert(0, "#0")
        added = 0
        for column in columns:
            title = tree.heading(column, "text")
            need, width = measure(title) + 26, int(tree.column(column, "width"))
            if title and width < need:
                tree.column(column, width=need)
                added += need - width
        stretching = [c for c in columns if int(tree.column(c, "stretch"))]
        if added and stretching:
            widest = max(stretching, key=lambda c: int(tree.column(c, "width")))
            width = int(tree.column(widest, "width"))
            floor = max(int(tree.column(widest, "minwidth")), measure(tree.heading(widest, "text")) + 26, width // 2)
            tree.column(widest, width=max(width - added, floor))
    except (tk.TclError, ValueError, TypeError):  # a table being closed: its columns stay as they are
        pass


def _hand(event: tk.Event) -> None:
    try:
        if not event.widget.instate(["disabled"]):
            event.widget.configure(cursor="hand2")
    except (tk.TclError, AttributeError):
        pass


def _arrow(event: tk.Event) -> None:
    try:
        event.widget.configure(cursor="")
    except (tk.TclError, AttributeError):
        pass


def mark(button: Optional[ttk.Button], others: Iterable[ttk.Button] = ()) -> None:
    """`button` is the one whose step runs: a main button turns green, another stays blue; `others` go back to what
    they are at rest."""
    for other in others:
        unmark(other)
    if button is not None:
        try:
            button.configure(style=MAIN_RUNNING if _is_main(button) else CURRENT)
        except tk.TclError:
            pass


def unmark(button: Optional[ttk.Button]) -> None:
    if button is not None:
        try:
            button.configure(style=MAIN if _is_main(button) else "TButton")
        except tk.TclError:
            pass


def _is_main(button: ttk.Button) -> bool:
    return str(button.cget("style")) in (MAIN, MAIN_RUNNING)


def suggest(button: Optional[ttk.Button], yes: bool = True) -> None:
    """`button` is (or is no longer) the one to press next: it looks like the main button of a window."""
    if button is not None:
        try:
            button.configure(style=MAIN if yes else "TButton")
        except tk.TclError:
            pass


def label_hover(label: tk.Label, color: "callable") -> None:
    """A coloured label used as a button (the hub's Manual): lighter under the mouse, darker when
    pressed. `color()` gives its colour at rest (it may change)."""
    def shade(factor: float) -> str:
        r, g, b = (v // 256 for v in label.winfo_rgb(color()))
        mix = (lambda c: int(c + (255 - c) * factor)) if factor > 0 else (lambda c: int(c * (1 + factor)))
        return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, mix(c))) for c in (r, g, b)))
    label.bind("<Enter>", lambda e: label.configure(background=shade(0.22)), add="+")
    label.bind("<Leave>", lambda e: label.configure(background=color()), add="+")
    label.bind("<ButtonPress-1>", lambda e: label.configure(background=shade(-0.25)), add="+")
