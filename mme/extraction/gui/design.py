# mme/extraction/gui/design.py
"""The look every window of MoukhlijMatExtract shares: a header band (the emblem, the program's name, the window's
title and what it does, the version), a thin garnet rule under it, and a footer that says what the program
commits to. The colours are theme.palette's, for the light or the dark appearance.

    header(root, "Web scraping", "search the literature, download the legal copies, extract them")
    footer(root)          # packed at the bottom before the window's body
    website_line(window)  # the website and “Keep the computer awake” at the bottom of a smaller window (a dialog, a table, a guide)
    stripes(treeview)     # every other row of a table shaded"""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from typing import Callable, Optional

from . import brand, theme

# The program's icon: brand/mme-icon.svg, drawn by scripts/make_icon.py.
ICON = Path(__file__).resolve().parent / "assets" / "mme_icon.png"

KICKER = "MoukhlijMatExtract (MME)"
# What the program commits to, in the footer of every window: each claim is what the code does (legal sources
# only, the sentence and page of each value, a record of each run).
PROMISE = "legal sources only · each value traced to its sentence and page · each run recorded"


def app_icon(root: tk.Misc) -> None:
    """The program's icon for every window of this Tk: in the Dock (macOS), the taskbar (Windows) and the title bar
    (Linux), in place of Tk's blank one. Without its file, the windows keep Tk's own icon."""
    try:
        large = tk.PhotoImage(master=root, file=str(ICON))
        small = tk.PhotoImage(master=root)
        small.tk.call(small, "copy", large, "-subsample", 8, 8)  # 64 × 64: a title bar, a taskbar
        root.winfo_toplevel().iconphoto(True, large, small)
        root.winfo_toplevel()._mme_icon = (large, small)  # kept: an image Python lets go of is gone from the Dock
    except (tk.TclError, OSError):
        pass
    from .appname import set_app_name
    set_app_name()  # “MME” (the app: “MoukhlijMatExtract”) in the Dock, the app switcher and the menu bar of macOS, not “python”


def emblem(parent: tk.Misc, background: str, size: int = 42) -> tk.Canvas:
    """The program's mark (brand.py), in its colours for a light or a dark background."""
    canvas = tk.Canvas(parent, width=size, height=size, background=background, highlightthickness=0, borderwidth=0)
    red, green, blue = canvas.winfo_rgb(background)
    brand.draw(canvas, size, dark=(0.299 * red + 0.587 * green + 0.114 * blue) / 65535 < 0.5)
    return canvas


# ---------------------------------------------------------------------------------------------------------------------
# Back: every window opened from another one has a way back to it, besides the title bar's close button
# ---------------------------------------------------------------------------------------------------------------------
BACK_TO_MAIN = "‹  Back to the main window"
BACK = "‹  Back"
BACK_KEY = "<Command-bracketleft>" if sys.platform == "darwin" else "<Alt-Left>"  # the usual “go back” shortcut


def opener_of(window: tk.Misc) -> Optional[tk.Misc]:
    """The window a window was opened from (None for a window of its own, started alone)."""
    window = window.winfo_toplevel()
    if not isinstance(window, tk.Toplevel) or window.master is None:
        return None
    return window.master.winfo_toplevel()


def back_text(window: tk.Misc) -> str:
    opener = opener_of(window)
    return BACK_TO_MAIN if opener is not None and getattr(opener, "_mme_hub", False) else BACK


def go_back(window: tk.Misc) -> bool:
    """Closes a window and brings back the one it was opened from. A window whose step is still running
    (`window._mme_busy()`) asks first: going back stops the step, keeping what it finished. The window closes by its
    own `window._mme_close` when it has one (it stops its step and lets go of its files), else it is destroyed.
    A window whose work cannot be stopped half-way (`window._mme_finish_first`: a classification, a ranking — seconds,
    their files written in one go) asks nothing: it says it goes back when the work is done, then does.
    Returns whether it went back now."""
    window = window.winfo_toplevel()
    busy = getattr(window, "_mme_busy", None)

    def running() -> bool:
        try:
            return bool(busy and busy())
        except Exception:
            return False
    if running() and getattr(window, "_mme_finish_first", False):
        if getattr(window, "_mme_going_back", False):
            return False  # already waiting to go back
        window._mme_going_back = True
        pill = getattr(window, "_mme_back_pill", None)
        if pill is not None:
            pill.configure(text="‹  Going back when it's done …", cursor="watch")

        def when_done() -> None:
            try:
                if not window.winfo_exists():
                    return
                if running():
                    window.after(150, when_done)
                    return
            except tk.TclError:
                return
            window._mme_going_back = False
            go_back(window)
        when_done()
        return False
    if running():
        from tkinter import messagebox
        if not messagebox.askyesno(
                "Go back?", "A step is still running in this window.\n\nGoing back stops it. Everything it has "
                "finished is saved, and the next run goes on from there.\n\nStop it and go back?",
                icon="warning", parent=window):
            return False
    opener = opener_of(window)
    close = getattr(window, "_mme_close", None) or window.destroy
    close()
    if opener is not None:
        try:
            opener.deiconify()
            opener.lift()
            opener.focus_force()
        except tk.TclError:
            pass
    return True


def go_back_later(window: tk.Misc) -> None:
    """go_back, once Tk has finished with the event that asked for it (a click, a key).

    Closing a window from inside a mouse event crashed Tk 8.6 on macOS (a segmentation fault): when the mouse moved a
    pixel while pressed on the back pill, Tk had taken the pill as the target of a drag; destroying the window freed
    the pill, then Tk looked up the window of that freed pill. Let go of first, the event over, nothing is left
    pointing at it."""
    def now() -> None:
        try:
            if window.winfo_exists():
                go_back(window)
        except tk.TclError:  # closed meanwhile
            pass
    try:
        window.after_idle(now)
    except tk.TclError:
        pass


def _released_over(widget: tk.Misc, event: "tk.Event") -> bool:
    """Whether the mouse was let go over `widget` (pressed on it, then moved off: nothing, as a real button)."""
    try:
        return 0 <= event.x < widget.winfo_width() and 0 <= event.y < widget.winfo_height()
    except tk.TclError:
        return False


def back_button(parent: tk.Misc, window: Optional[tk.Misc] = None):
    """A “‹ Back” button for the bottom bar of a window without a header band (it replaces “Close”). Not packed."""
    from tkinter import ttk
    window = (window or parent).winfo_toplevel()
    button = ttk.Button(parent, text=back_text(window), command=lambda: go_back(window))
    window.bind(BACK_KEY, lambda event: go_back_later(window))
    button.back = True  # for the tests
    return button


def _back_pill(band: tk.Frame, window: tk.Misc, colours: dict, compact: bool) -> tk.Label:
    """The back button of a header band: a quiet chip that lights up under the pointer, at the band's left."""
    rest, lit = colours["chip"], colours["garnet"]
    pill = tk.Label(band, text=back_text(window), background=rest, foreground=colours["band_text"], cursor="hand2",
                    font=("TkDefaultFont", 11 if compact else 12, "bold"), padx=12, pady=3 if compact else 6,
                    takefocus=1)
    pill.bind("<Enter>", lambda event: pill.configure(background=lit))
    pill.bind("<Leave>", lambda event: pill.configure(background=rest))
    # On release over the pill, as a real button, and after the event (go_back_later): closing the window while
    # the mouse is still pressed on the pill crashed Tk on macOS.
    pill.bind("<ButtonRelease-1>", lambda event: go_back_later(window) if _released_over(pill, event) else None)
    for sequence in ("<Return>", "<space>"):
        pill.bind(sequence, lambda event: go_back_later(window))
    window.bind(BACK_KEY, lambda event: go_back_later(window))
    pill.back = True  # for the tests
    window._mme_back_pill = pill  # its words change while it waits for work that cannot be stopped
    return pill


def header(parent: tk.Misc, title: str, subtitle: str = "", kicker: str = KICKER,
           version: Optional[str] = None, compact: bool = False, back: bool = True, flow: bool = True) -> tk.Frame:
    """The band at the top of a window. Packed here (top, full width); returns the band. `version` None: the
    installed version. `compact`: one line, for a window whose tables need the height. `back`: a window opened from
    another one gets “‹ Back” at the band's left (“‹ Back to the main window” when opened from it). `flow`: the
    floating “⇄ Flow” button at the window's bottom right, which opens the process flow from scratch."""
    colours = theme.palette(parent)
    if version is None:
        from ..about import version as installed
        version = installed()
    band = tk.Frame(parent, background=colours["band"], padx=14 if compact else 16, pady=5 if compact else 10)
    band.pack(side="top", fill="x")
    if back and opener_of(parent) is not None:
        band.back = _back_pill(band, parent.winfo_toplevel(), colours, compact)
        band.back.pack(side="left", padx=(0, 14 if compact else 16))
    emblem(band, colours["band"], size=30 if compact else 42).pack(side="left", padx=(0, 12 if compact else 14))
    texts = tk.Frame(band, background=colours["band"])
    texts.pack(side="left", fill="x", expand=True)
    if kicker and not compact:
        tk.Label(texts, text=kicker.upper(), background=colours["band"], foreground=colours["band_muted"],
                 font=("TkDefaultFont", 9, "bold")).pack(anchor="w")
    title_label = tk.Label(texts, text=title, background=colours["band"], foreground=colours["band_text"],
                           font=("TkDefaultFont", 15 if compact else 18, "bold"))
    title_label.pack(side="left" if compact else "top", anchor="w")
    if subtitle:
        tk.Label(texts, text=subtitle, background=colours["band"], foreground=colours["band_muted"],
                 font=("TkDefaultFont", 11), justify="left", anchor="w").pack(
            side="left" if compact else "top", anchor="w", fill="x", padx=(12, 0) if compact else 0)
    if version:
        tk.Label(band, text=f"v{version}", background=colours["chip"], foreground=colours["band_text"],
                 font=("TkDefaultFont", 10, "bold"), padx=8, pady=2).pack(side="right", anchor="n")
    tk.Frame(parent, background=colours["garnet"], height=3).pack(side="top", fill="x")
    band.title_text = title  # what the tests and the hub read back
    if flow:
        try:
            from mme.app.process_flow import add_flow_button
            band.flow = add_flow_button(parent.winfo_toplevel(), title)
        except Exception:  # a button is never worth a window that does not open
            band.flow = None
    return band


def footer(parent: tk.Misc, about: Optional[Callable[[], None]] = None) -> tk.Frame:
    """The line at the bottom of a window: the version and licence, what the program commits to, and “About &
    methods” when given (who made the program is said there, not here). Pack it (side bottom) before the window's
    body, so that it keeps its room."""
    from ..about import LICENSE_NAME, version
    colours = theme.palette(parent)
    bar = tk.Frame(parent)
    tk.Frame(bar, background=colours["line"], height=1).pack(side="top", fill="x")
    line = tk.Frame(bar, padx=12, pady=4)
    line.pack(fill="x")
    # The right-hand items first: when the window narrows, the sentence is what gets cut.
    if about is not None:
        link = tk.Label(line, text="About & methods", foreground=colours["accent"], cursor="hand2",
                        font=("TkDefaultFont", 9, "underline"))
        link.pack(side="right")
        link.bind("<Button-1>", lambda event: about())
    website_button(line).pack(side="right", padx=(0, 12))
    keep_awake_switch(line).pack(side="right", padx=(12, 16))
    number = version()
    text = f"MoukhlijMatExtract{f' v{number}' if number else ''} · {LICENSE_NAME} · {PROMISE}"
    words = tk.Label(line, text=text, foreground=colours["muted"], font=("TkDefaultFont", 9), anchor="w", width=1)
    words.pack(side="left", fill="x", expand=True)
    words.bind("<Configure>", lambda event: words.configure(text=_that_fits(text, words, event.width)), add="+")
    bar.words = words  # for the tests
    return bar


def _that_fits(text: str, label: tk.Label, width: int) -> str:
    """As many whole parts of “a · b · c” as the width holds: a sentence never stops in the middle of a word."""
    from tkinter import font
    measure = font.Font(root=label, font=label.cget("font")).measure
    parts = text.split(" · ")
    while len(parts) > 1 and measure(" · ".join(parts)) > width - 6:
        parts.pop()
    return " · ".join(parts)


KEEP_AWAKE_TEXT = "☕ Keep the computer awake"


def keep_awake_switch(parent: tk.Misc):
    """The “Keep the computer awake” switch (keep_awake.py): one state for the whole program, so ticking it in any
    window ticks it in every other. Not packed. Disabled, with a hint, where this computer offers no way."""
    from tkinter import ttk
    from ..keep_awake import AWAKE
    from .remember import Remembered
    remember = Remembered("program")
    if not AWAKE.asked:  # the first window of the program: the switch as it was left the last time
        AWAKE.asked = True
        if remember.get("keep_awake") is True and AWAKE.supported():
            AWAKE.set(True)
    var = tk.BooleanVar(master=parent, value=AWAKE.on)

    def switched() -> None:
        var.set(AWAKE.set(var.get()))
        remember.set("keep_awake", var.get())
    switch = ttk.Checkbutton(parent, text=KEEP_AWAKE_TEXT, variable=var, command=switched)
    if not AWAKE.supported():
        switch.state(["disabled"])

    def follow(on: bool) -> None:  # another window's switch changed it
        if switch.winfo_exists() and var.get() != on:
            var.set(on)
    forget = AWAKE.listen(follow)
    switch.bind("<Destroy>", lambda event: forget() if event.widget is switch else None, add="+")
    switch.var = var  # for the tests
    return switch


def open_website() -> None:
    """The website in the default browser."""
    import webbrowser
    from ..about import WEBSITE
    webbrowser.open(WEBSITE)


WEBSITE_BUTTON = "Project Website  ↗"
WEBSITE_LABEL = "See the documentation online:"


def website_button(parent: tk.Misc, size: int = 9, label: bool = True) -> tk.Frame:
    """“See the documentation online: [Project Website ↗]”: a click on the button opens the website in the browser.
    `label`: with the words before the button. Not packed; the frame carries `.button`."""
    colours = theme.palette(parent)
    try:
        background = parent.cget("background")
    except tk.TclError:  # a ttk frame has no colour of its own to ask for
        from tkinter import ttk
        background = ttk.Style(parent).lookup("TFrame", "background") or parent.winfo_toplevel().cget("background")
    holder = tk.Frame(parent, background=background)
    button = tk.Label(holder, text=WEBSITE_BUTTON, background=colours["chip"], foreground="white", cursor="hand2",
                      font=("TkDefaultFont", size, "bold"), padx=size, pady=max(2, size // 3))
    button.pack(side="right")
    if label:  # packed after the button: in a narrow window, the words are what gets cut
        tk.Label(holder, text=WEBSITE_LABEL, background=background, foreground=colours["muted"],
                 font=("TkDefaultFont", size)).pack(side="left", padx=(0, 6))
    button.bind("<Button-1>", lambda event: open_website())
    button.bind("<Enter>", lambda event: button.configure(background=colours["garnet"]))
    button.bind("<Leave>", lambda event: button.configure(background=colours["chip"]))
    button.website = True  # what the tests look for
    holder.button = button
    return holder


def website_line(window: tk.Misc, keep_awake: bool = True) -> tk.Frame:
    """The website's button and “Keep the computer awake” at the bottom of a window that has no footer of its own (a dialog, a table of results,
    a guide). Packed at the bottom, before what the window holds already, so that it keeps its room however small
    the window is made. `keep_awake`: False leaves its switch out (a message soon closed). A window whose content is laid out with grid keeps it as it is (Tk mixes no two)."""
    colours = theme.palette(window)
    bar = tk.Frame(window)
    tk.Frame(bar, background=colours["line"], height=1).pack(side="top", fill="x")
    line = tk.Frame(bar, padx=12, pady=4)
    line.pack(fill="x")
    if keep_awake:
        keep_awake_switch(line).pack(side="right", padx=(12, 0))
    website_button(line).pack(side="left")
    if window.grid_slaves():
        bar.destroy()
        return bar
    packed = window.pack_slaves()
    bar.pack(side="bottom", fill="x", **({"before": packed[0]} if packed else {}))
    return bar


def stripes(tree, tag: str = "stripe") -> None:
    """Every other row of a table shaded (the rows given `tag`)."""
    tree.tag_configure(tag, background=theme.palette(tree)["stripe"])
