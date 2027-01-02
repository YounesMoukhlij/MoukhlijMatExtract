# mme/extraction/gui/compare.py
"""One material across the papers: every value of it side by side, on a scale and in a table, those far from the
others in colour. mme.extraction.compare says what is compared with what. The window belongs to the Verify tab and
shows the property that tab shows: "Check it" selects a value there, and a check made there is seen here."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Dict, List, Optional

from ..compare import Group, Item, Key
from ..conditions import shown
from ..verification import ENERGY
from . import layout, theme
from .widgets import Table, WrapLabel

if TYPE_CHECKING:
    from .verify import VerifyView

_FAR, _OWN = "#a05bd6", "#1f7a8c"
_COLUMNS = (("value", "value", 80), ("far", "", 40), ("temperature", "temperature", 120), ("phase", "phase", 90),
            ("result", "result of", 76), ("check", "checked", 76), ("page", "page", 44), ("title", "article", 260))
_WHAT = ("ion", "component", "origin", "kind")


class CompareWindow(tk.Toplevel):
    def __init__(self, view: "VerifyView"):
        super().__init__(view)
        self.view = view
        self.title("Compare papers")
        layout.place(self, "1180x740", minsize=(820, 520), parent=view)
        self.group: Optional[Group] = None
        self._groups: List[Group] = []
        self._dots: Dict[int, str] = {}
        self._prop = view.prop
        self.colours = theme.palette(self)
        self.bind("<Escape>", lambda event: self.destroy())
        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=layout.EDGE, pady=layout.EDGE)

        left = ttk.Frame(panes)
        panes.add(left, weight=2)
        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(0, 4))
        ttk.Label(bar, text="Find").pack(side="left", padx=(0, 4))
        self.search = tk.StringVar()
        ttk.Entry(bar, textvariable=self.search, width=14).pack(side="left", fill="x", expand=True)
        self.only_far = tk.BooleanVar(value=False)
        from .remember import Remembered
        Remembered("compare").follow("only_far", self.only_far)
        ttk.Checkbutton(bar, text="with far values", variable=self.only_far, command=self._list).pack(side="left", padx=(8, 0))
        self.search.trace_add("write", lambda *_: self._list())
        self.materials = Table(left, (("material", "material", 150), ("papers", "papers", 52), ("median", "median", 66),
                                      ("far", "far", 40), ("what", "of", 190)), stretch="what")
        self.materials.pack(fill="both", expand=True)
        self.materials.tree.bind("<<TreeviewSelect>>", lambda event: self._chosen())

        right = ttk.Frame(panes, padding=(4, 0, 0, 0))
        panes.add(right, weight=3)
        foot = ttk.Frame(right)
        foot.pack(side="bottom", fill="x", pady=(4, 0))
        self.check_button = ttk.Button(foot, text="Check it", command=self.check, state="disabled")
        self.check_button.pack(side="left")
        ttk.Label(foot, text="selects the value in the Verify tab, beside its page (or double-click it)",
                  foreground=self.colours["muted"]).pack(side="left", padx=8)
        self.head = tk.StringVar(value="Choose a material on the left.")
        WrapLabel(right, textvariable=self.head, font=("TkDefaultFont", 13, "bold")).pack(fill="x")
        self.said = tk.StringVar()
        WrapLabel(right, textvariable=self.said, foreground=self.colours["muted"]).pack(fill="x", pady=(2, 4))
        self.canvas = tk.Canvas(right, height=170, highlightthickness=0, background=self.colours["card"])
        self.canvas.pack(fill="x")
        self.canvas.bind("<Configure>", lambda event: self._draw())
        self.canvas.bind("<Button-1>", self._dot_clicked)
        self.values = Table(right, _COLUMNS, on_open=lambda key: self.check(), stretch="title")
        self.values.tag("far", foreground=_FAR)
        self.values.pack(fill="both", expand=True, pady=(4, 0))
        self.values.tree.bind("<<TreeviewSelect>>", lambda event: self._value_chosen())
        self.refresh()

    # ------------------------------------------------------------------ the materials
    def refresh(self) -> None:
        """What the Verify tab holds now: another property, or a value checked."""
        if self.view.prop is not self._prop:
            self._prop, self.group = self.view.prop, None
        self._groups = self.view.comparison.groups()
        self._list()
        self._show(self.view.comparison.group(self.group.key) if self.group is not None else None)

    def _list(self) -> None:
        said, far_of, rows = self.search.get().strip().lower(), self.view.comparison.far, []
        for index, group in enumerate(self._groups):
            far = sum(far_of(i.id) for i in group.items)
            if said not in group.name.lower() or (self.only_far.get() and not far):
                continue
            rows.append((str(index), [group.name, group.papers, self._number(self.view.comparison.summary(group.items)[0]),
                                      far or "", self._what(group.key)], ()))
        self.materials.fill(rows)
        self.title(f"Compare papers — {self._prop.label.lower()}: {len(rows):,} materials that two papers or more measured")

    @staticmethod
    def _what(key: Key) -> str:
        return " · ".join(part.replace("_", " ") for part in key[1:] if part)

    def _number(self, value: float) -> str:
        return f"{value:.3g}" if self._prop is ENERGY else f"{value:.2e}"

    def _chosen(self) -> None:
        chosen = self.materials.selected()
        if chosen and (self.group is None or self._groups[int(chosen[0])].key != self.group.key):
            self._show(self._groups[int(chosen[0])])

    def show_group(self, key: Key, value: str = "") -> None:
        """A material, and one value of it selected."""
        self._show(self.view.comparison.group(key))
        for index, group in enumerate(self._groups):
            if group.key == key and self.materials.tree.exists(str(index)):
                self.materials.tree.selection_set(str(index))
                self.materials.tree.see(str(index))
        if value and self.values.tree.exists(value):
            self.values.tree.selection_set(value)
            self.values.tree.see(value)

    # ------------------------------------------------------------------ one material
    def _show(self, group: Optional[Group]) -> None:
        self.group = group
        if group is None:
            self.head.set("Choose a material on the left.")
            self.said.set("")
            self.values.fill([])
            self._draw()
            self._value_chosen()
            return
        comparison, rows = self.view.comparison, []
        for item in sorted(group.items, key=lambda i: i.at):
            row = self.view.rows[item.id]
            rows.append((item.id, [self._number(item.value), "far" if comparison.far(item.id) else "",
                                   shown(row), item.phase or "–", "this work" if item.own else "cited",
                                   self.view.verdict_of(item.id) or "–", row.get("page", ""), row.get("title", "")],
                         ("far",) if comparison.far(item.id) else ()))
        self.values.fill(rows)
        self.head.set(f"{group.name} — {self._prop.label.lower()}, {self._what(group.key)}")
        middle = comparison.summary(group.items)
        far = sum(comparison.far(i.id) for i in group.items)
        said = f"{len(group.items)} values in {len({i.paper for i in group.items})} papers. "
        if middle is not None:
            said += (f"The {group.papers} papers that measured it themselves: median {self._number(middle[0])} "
                     f"{self._prop.unit}, most from {self._number(middle[1])} to {self._number(middle[2])}. ")
        said += (f"{far} far from the others: look at them first; the sample may differ, or the value was misread." if far
                 else "None is far from the others." if any(comparison.place(i.id) for i in group.items)
                 else "Too few papers to say whether a value is far from the others.")
        self.said.set(said)
        self._draw()
        self._value_chosen()

    def _draw(self) -> None:
        """The values on their scale: filled, a paper's own result; hollow, one it cites; the median, and between the
        shaded edges where most papers lie."""
        self.canvas.delete("all")
        self._dots = {}
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if self.group is None or width < 50:
            return
        log, items = self._prop is not ENERGY, sorted(self.group.items, key=lambda i: i.at)
        low, high = items[0].at, items[-1].at
        middle = self.view.comparison.summary(items)
        at = [math.log10(v) if log else v for v in middle] if middle is not None else []
        window = self.view.comparison.window(items)
        if window is not None:  # one value misread as 288 eV must not press all the others together: it stands at the edge
            low, high = max(low, window[0]), min(high, window[1])
            if low >= high:  # every value, cited ones only, is on one side
                low, high = items[0].at, items[-1].at
        if high - low < 1e-9:
            low, high = low - 0.5, high + 0.5
        margin, base = 30, height - 28

        def x_of(at: float) -> float:
            return margin + min(max((at - low) / (high - low), 0.0), 1.0) * (width - 2 * margin)
        if at:
            self.canvas.create_rectangle(x_of(at[1]), 18, x_of(at[2]), base, fill=self.colours["line"], outline="")
            self.canvas.create_line(x_of(at[0]), 18, x_of(at[0]), base, fill=self.colours["muted"], dash=(4, 3))
            self.canvas.create_text(min(max(x_of(at[0]), 50), width - 50), 9, text=f"median {self._number(middle[0])}",
                                    fill=self.colours["muted"])
        self.canvas.create_line(margin, base, width - margin, base, fill=self.colours["line"])
        for tick in _ticks(low, high, log):
            x = x_of(tick)
            self.canvas.create_line(x, base, x, base + 4, fill=self.colours["line"])
            self.canvas.create_text(x, base + 14, text=f"1e{tick:.0f}" if log else f"{tick:.4g}", fill=self.colours["muted"])
        for x, anchor, count, sign in ((4, "w", sum(i.at < low for i in items), "◀ {} lower"),
                                       (width - 4, "e", sum(i.at > high for i in items), "{} higher ▶")):
            if count:
                self.canvas.create_text(x, 9, anchor=anchor, text=sign.format(count), fill=_FAR)
        stacks: Dict[int, int] = {}
        room = max(1, int((base - 26) // 7))
        for item in items:  # one above the other where they fall together; a full pile starts again from below
            x = x_of(item.at)
            pile = int(x // 8)
            y = base - 7 - 7 * (stacks.get(pile, 0) % room)
            stacks[pile] = stacks.get(pile, 0) + 1
            self._dot(item, x, y)
        self._value_chosen()

    def _dot(self, item: Item, x: float, y: float) -> None:
        colour = _FAR if self.view.comparison.far(item.id) else _OWN
        dot = self.canvas.create_oval(x - 3.5, y - 3.5, x + 3.5, y + 3.5, outline=colour, width=1.5,
                                      fill=colour if item.own else self.colours["card"])
        self._dots[dot] = item.id

    def _dot_clicked(self, event: "tk.Event") -> None:
        near = [d for d in self.canvas.find_overlapping(event.x - 4, event.y - 4, event.x + 4, event.y + 4) if d in self._dots]
        if near:
            key = self._dots[near[-1]]
            self.values.tree.selection_set(key)
            self.values.tree.see(key)

    def _value_chosen(self) -> None:
        chosen = self.values.selected()
        self.check_button.configure(state="normal" if chosen else "disabled")
        self.canvas.delete("chosen")
        for dot, key in self._dots.items():
            if chosen and key == chosen[0]:
                x0, y0, x1, y1 = self.canvas.coords(dot)
                self.canvas.create_oval(x0 - 4, y0 - 4, x1 + 4, y1 + 4, outline=self.colours["accent"], width=2, tags="chosen")

    def check(self) -> None:
        chosen = self.values.selected()
        if chosen and self.view.go_to(chosen[0]):
            self.view.winfo_toplevel().lift()
            self.view.table.tree.focus_set()  # c, w, e and u work at once


def _ticks(low: float, high: float, log: bool) -> List[float]:
    """Five to ten round numbers of the scale (whole powers of ten on a log one)."""
    span = high - low
    if log:
        step = max(1, math.ceil(span / 10))
        return [float(t) for t in range(math.ceil(low), math.floor(high) + 1, step)]
    size = 10 ** math.floor(math.log10(span))
    step = next(size * share for share in (0.1, 0.2, 0.5, 1, 2) if span / (size * share) <= 10)
    return [n * step for n in range(math.ceil(low / step), math.floor(high / step) + 1)]


__all__ = ["CompareWindow"]
