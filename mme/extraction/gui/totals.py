# mme/extraction/gui/totals.py
"""The “📋 Summary…” button of a part's window, and the window it opens: how many papers stand where, one section per
stage of the part (mme/extraction/totals.py) — for 1 · Local extraction the extraction; for 2 · Web scraping the
downloads (downloaded, damaged, to download by hand, missed …) then the extraction; for both, then, the values in the
database (activation energy, ionic and electronic conductivity, diffusion coefficient). Each count with its share of
the section's total and what it means. A section that asks for it (Section.donut) is drawn as a ring too, each
item a slice of its share in its own colour — 3 · Classification: the share of each family.

    totals_button(bar, part, source)   source() → (name, function giving the sections)

The counts are read on a working thread, again every few seconds while the window is open (a running download or
extraction is followed as it goes), less often where counting takes long (busy.Pace). “Copy the summary” puts it on the clipboard as text. Nothing the part wrote is
changed. One window per part: asked again, the open one comes to the front."""

from __future__ import annotations

import math
import threading
import tkinter as tk
from datetime import datetime
from tkinter import font as tkfont, ttk
from typing import Callable, List, Optional, Tuple

from ..totals import Item, Section, Summary, as_text, percent
from . import busy, design, layout, theme
from .tracking import TONES
from .widgets import Scrolled, WrapLabel

BUTTON_TEXT = "📋 Summary…"
DONUT = 196  # the ring's side, in pixels
LIVE_MS = 5000
_POLL_MS = 100


SUBTITLE = "how many papers stand where"


def totals_button(bar: tk.Misc, part: str, source: Callable[[], Summary], side: str = "right",
                  subtitle: str = SUBTITLE) -> ttk.Button:
    """The button, packed in `bar`. `source` () → (name, sections) is asked at each reading: the window may have
    another job or folder by then. `subtitle`: what the window shows, under its title."""
    button = ttk.Button(bar, text=BUTTON_TEXT,
                        command=lambda: open_totals(bar.winfo_toplevel(), part, source, subtitle))
    button.pack(side=side, padx=(6, 0))
    return button


def open_totals(parent: tk.Misc, part: str, source: Callable[[], Summary],
                subtitle: str = SUBTITLE) -> Optional[tk.Misc]:
    from .single import open_once
    return open_once(f"totals:{part}", f"The summary of {part}", parent,
                     lambda: TotalsWindow(parent, part, source, subtitle=subtitle))


class TotalsWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, part: str, source: Callable[[], Summary], live: bool = True,
                 subtitle: str = SUBTITLE):
        super().__init__(parent)
        self.part, self.source = part, source
        self.title(f"MoukhlijMatExtract · Summary — {part}")
        layout.place(self, (760, 720), (560, 420), parent=parent)
        theme.apply(self)
        self.dark = theme.is_dark(self)
        self.colours = theme.palette(self)
        design.header(self, "Summary", f"{part} — {subtitle}", flow=False)
        self.sections: List[Section] = []
        self.name = ""
        self._label_width = 0
        self._shown = ""  # the text of what is shown: drawn again only when it changes
        self._busy, self._pace = False, busy.Pace()
        self._result: Optional[Tuple[str, object]] = None
        self._closed = False
        self.bind("<Destroy>", lambda event: setattr(self, "_closed", True) if event.widget is self else None, add="+")

        # The buttons first, at the bottom: a short window shrinks the sections' area, never cuts them off.
        buttons = ttk.Frame(self, padding=(layout.EDGE, 4))
        buttons.pack(side="bottom", fill="x")
        ttk.Button(buttons, text="⟳ Refresh", command=lambda: self.refresh(asked=True)).pack(side="left")
        self.copy_button = ttk.Button(buttons, text="Copy the summary", command=self.copy)
        self.copy_button.pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        self.status = tk.StringVar(value="Counting …")
        ttk.Label(buttons, textvariable=self.status, foreground=self.colours["muted"]).pack(side="left", padx=(12, 0))
        self.area = Scrolled(self)
        self.area.pack(side="top", fill="both", expand=True, padx=(layout.EDGE, 0), pady=(4, 0))
        self.live = live
        self.refresh(asked=True)
        if live:
            self.after(LIVE_MS, self._tick)

    # ------------------------------------------------------------------------------------------- reading
    def _tick(self) -> None:
        if self._closed:
            return
        if self._pace.rested():
            self.refresh()
        self.after(LIVE_MS, self._tick)

    def refresh(self, asked: bool = False) -> None:
        """The counts read again from the part's records, on a working thread. `asked`: by the person, not by the
        window itself, which then says that it works."""
        if self._busy or self._closed:
            return
        try:
            self.name, count = self.source()
        except Exception as error:  # the window has no job or folder to read
            self.status.set(f"Nothing to show: {error}")
            return
        self._busy = True
        self._pace.begin()

        def run() -> None:
            try:
                self._result = ("ok", count())
            except Exception as error:  # a record that cannot be read: said, the window stays
                self._result = ("error", error)
        thread = threading.Thread(target=run, daemon=True, name="totals-read")
        thread.start()
        if asked:
            busy.during(self, thread.is_alive, "Counting")
        self.after(_POLL_MS, self._poll)

    def _poll(self) -> None:
        if self._closed:
            return
        if self._result is None:
            self.after(_POLL_MS, self._poll)
            return
        kind, value = self._result
        self._result, self._busy = None, False
        self._pace.end()
        if kind == "error":
            self.status.set(f"The records could not be read: {value}")
            return
        self.show(value)

    # ------------------------------------------------------------------------------------------- showing
    def show(self, sections: List[Section]) -> None:
        self.sections = list(sections)
        self.status.set(f"Updated {datetime.now():%H:%M:%S}" + (" · follows the work as it goes" if self.live else ""))
        text = as_text(self.part, self.sections)
        if text == self._shown:
            return
        self._shown = text
        for child in self.area.inner.winfo_children():
            child.destroy()
        if not any(section.total for section in self.sections):
            WrapLabel(self.area.inner, text=f"Nothing counted yet: run {self.part} first.",
                      foreground=self.colours["muted"]).pack(fill="x", pady=8)
        # The labels' column as wide in every section: the notes of all sections start at the same place.
        bold = tkfont.Font(self, family="TkDefaultFont", size=11, weight="bold")
        self._label_width = max((bold.measure(f"● {item.label}" if section.donut else item.label)
                                 for section in self.sections for item in section.items), default=0) + 8
        for section in self.sections:
            self._section(section)

    def _section(self, section: Section) -> None:
        c = self.colours
        card = tk.Frame(self.area.inner, background=c["card"], highlightthickness=1, highlightbackground=c["line"],
                        padx=16, pady=12)
        card.pack(fill="x", pady=(0, 14), padx=(0, 8))
        card.section = section  # for the tests
        top = tk.Frame(card, background=c["card"])
        top.pack(fill="x")
        tk.Label(top, text=section.title, background=c["card"], foreground=c["ink"],
                 font=("TkDefaultFont", 14, "bold")).pack(side="left")
        tk.Label(top, text=f"{section.total:,} {section.total_label}", background=c["card"], foreground=c["muted"],
                 font=("TkDefaultFont", 11)).pack(side="right")
        if section.note:
            tk.Label(card, text=section.note, background=c["card"], foreground=c["muted"], anchor="w", justify="left",
                     font=("TkDefaultFont", 9)).pack(fill="x", pady=(2, 6))
        body = tk.Frame(card, background=c["card"])
        body.pack(fill="x")
        if section.donut and section.total:
            ring = self._donut(body, section)
            ring.pack(side="left", anchor="n", padx=(0, 18), pady=(8, 0))
        rows = tk.Frame(body, background=c["card"])
        rows.pack(side="left", fill="x", expand=True, anchor="n", pady=(4, 0))
        rows.columnconfigure(1, minsize=self._label_width)
        rows.columnconfigure(2, weight=1)
        for index, item in enumerate(section.items):
            colour = self._colour(item) if item.count else c["muted"]
            tk.Label(rows, text=f"{item.count:,}", background=c["card"], foreground=colour, anchor="e", width=7,
                     font=("TkDefaultFont", 18, "bold")).grid(row=index, column=0, sticky="ne", padx=(0, 12), pady=3)
            head = tk.Frame(rows, background=c["card"])
            head.grid(row=index, column=1, sticky="nw", pady=(7, 3))
            tk.Label(head, text=f"● {item.label}" if section.donut else item.label, background=c["card"],
                     foreground=c["ink"], font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
            if section.donut:  # the dot: the colour of its slice
                head.winfo_children()[-1].configure(foreground=colour)
            tk.Label(head, text=percent(item.count, section.total), background=c["card"], foreground=c["muted"],
                     font=("TkDefaultFont", 9)).pack(anchor="w")
            note = tk.Label(rows, text=item.note, background=c["card"], foreground=c["muted"], anchor="nw",
                            justify="left", wraplength=360, font=("TkDefaultFont", 10))
            note.grid(row=index, column=2, sticky="new", padx=(14, 0), pady=(8, 3))
            note.bind("<Configure>", lambda event, label=note: label.configure(wraplength=max(event.width - 6, 160)))

    def _colour(self, item: Item) -> str:
        """The colour of an item: its own hue (a slice of a ring), a "#rrggbb", else the colour of its tone."""
        from ..charts import HUES, THEMES
        if item.colour in HUES:
            return HUES[item.colour][1 if self.dark else 0]
        if item.colour.startswith("#"):
            return item.colour
        if item.colour == "grey":
            return THEMES["dark" if self.dark else "light"]["grey"]
        return TONES[item.tone][1 if self.dark else 0]

    def _donut(self, parent: tk.Misc, section: Section) -> tk.Canvas:
        """The ring of a section: a slice per item, clockwise from the top, the largest first as listed; the total in
        its middle."""
        c = self.colours
        canvas = tk.Canvas(parent, width=DONUT, height=DONUT, background=c["card"], highlightthickness=0)
        canvas.section = section  # for the tests
        pad, hole = 4, DONUT * 0.31
        box = (pad, pad, DONUT - pad, DONUT - pad)
        shown = [item for item in section.items if item.count]
        start = 90.0
        for item in shown:
            extent = 360.0 * item.count / section.total
            if len(shown) == 1:  # a whole ring: an arc of 360° is drawn as nothing
                canvas.create_oval(*box, fill=self._colour(item), outline="")
            else:
                canvas.create_arc(*box, start=start, extent=-extent, fill=self._colour(item), outline=c["card"],
                                  width=2, style="pieslice", tags=("slice",))
            start -= extent
        middle = DONUT / 2
        canvas.create_oval(middle - hole, middle - hole, middle + hole, middle + hole, fill=c["card"], outline="")
        canvas.create_text(middle, middle - 9, text=f"{section.total:,}", fill=c["ink"],
                           font=("TkDefaultFont", 20, "bold"))
        canvas.create_text(middle, middle + 15, text=section.total_label.split(" ")[0], fill=c["muted"],
                           font=("TkDefaultFont", 10))
        # The share of each slice large enough to hold it, written on the ring.
        start = 90.0
        for item in shown:
            extent = 360.0 * item.count / section.total
            if extent >= 22 and len(shown) > 1:
                angle = math.radians(start - extent / 2)
                radius = (DONUT / 2 - pad + hole) / 2
                canvas.create_text(middle + radius * math.cos(angle), middle - radius * math.sin(angle),
                                   text=percent(item.count, section.total).replace(" ", ""), fill="#ffffff",
                                   font=("TkDefaultFont", 9, "bold"))
            start -= extent
        return canvas

    # ------------------------------------------------------------------------------------------- actions
    def copy(self) -> None:
        if not self.sections:
            return
        self.clipboard_clear()
        self.clipboard_append(as_text(self.part, self.sections))
        self.status.set("✓ The summary is on the clipboard.")
