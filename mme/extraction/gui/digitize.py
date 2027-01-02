# mme/extraction/gui/digitize.py
"""The plot digitizer: an activation energy read by hand from an Arrhenius plot, on the page of the PDF.

On the left, the papers whose figures tell of such a plot and that have no activation energy in the database; in the
middle, the page; on the right, the steps: what the axes show, two ticks clicked on each, the points of one sample,
the line fitted as they are clicked, and what the value is. mme.extraction.digitize does the sums and keeps the
values. The places clicked are kept in the PDF's own units, so zooming moves nothing."""

from __future__ import annotations

import base64
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .. import digitize
from . import busy, layout, theme
from .widgets import WrapLabel, short_path

_TICKS = ("a first tick of the horizontal axis", "a second tick of the horizontal axis, far from the first",
          "a first tick of the vertical axis", "a second tick of the vertical axis, far from the first")
_NAMES = ("X1", "X2", "Y1", "Y2")
_TICK, _POINT = "#1565c0", "#c62828"
_ZOOMS = (1.0, 1.5, 2.0, 3.0, 4.0)


class DigitizeWindow(tk.Toplevel):
    """`pdf_folders()`: the folders the PDFs are in; `on_change()`: a value was kept or deleted."""

    def __init__(self, parent: tk.Misc, database: Path, pdf_folders: Callable[[], Sequence[str]],
                 on_change: Callable[[], None], home: Optional[Path] = None):
        super().__init__(parent)
        self.title("Arrhenius plot — read an activation energy from it")
        layout.place(self, "1280x820", minsize=(900, 560), parent=parent)
        self.database, self._on_change, self._home = Path(database), on_change, home
        self._folders = [Path(folder) for folder in pdf_folders() or ()]  # asked here: the reading is on another thread
        self.paper, self.paper_title, self.page, self.pages = "", "", 1, 0
        self.ticks: List[Tuple[float, float]] = []   # X1, X2, Y1, Y2, in the PDF's units
        self.points: List[Tuple[float, float]] = []
        self.found: Optional[digitize.Fit] = None
        self._path: Optional[Path] = None
        self._picture: Optional[tk.PhotoImage] = None
        self._zoom = 1.5
        self._materials: List[Dict[str, str]] = []
        self._plots: List[Dict[str, str]] = []
        self._without_pdf: List[str] = []  # the papers with such a plot whose PDF is not in the folder
        self._loaded = threading.Event()
        colours = theme.palette(self)

        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=layout.EDGE, pady=layout.EDGE)

        # ---- the plots waiting
        left = ttk.Frame(panes)
        panes.add(left, weight=1)
        self.waiting = tk.StringVar(value="Looking for plots without a value …")
        WrapLabel(left, textvariable=self.waiting, wraplength=200).pack(fill="x", pady=(0, 4))
        self.list = ttk.Treeview(left, columns=("figure",), show="tree headings", selectmode="browse")
        self.list.heading("#0", text="paper")
        self.list.heading("figure", text="figure")
        self.list.column("#0", width=150)
        self.list.column("figure", width=50, stretch=False)
        bar = ttk.Scrollbar(left, orient="vertical", command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.list.pack(fill="both", expand=True)
        self.list.bind("<<TreeviewSelect>>", lambda event: self._chosen())

        # ---- the page
        middle = ttk.Frame(panes)
        panes.add(middle, weight=4)
        turn = ttk.Frame(middle)
        turn.pack(fill="x", pady=(0, 4))
        ttk.Button(turn, text="◀", width=3, command=lambda: self.turn(-1)).pack(side="left")
        self.where = tk.StringVar(value="")
        ttk.Label(turn, textvariable=self.where).pack(side="left", padx=6)
        ttk.Button(turn, text="▶", width=3, command=lambda: self.turn(1)).pack(side="left")
        ttk.Button(turn, text="+", width=3, command=lambda: self.zoom(1)).pack(side="right")
        ttk.Button(turn, text="−", width=3, command=lambda: self.zoom(-1)).pack(side="right", padx=(0, 4))
        ttk.Label(turn, text="Zoom").pack(side="right", padx=4)
        self.say = tk.StringVar(value="")
        WrapLabel(middle, textvariable=self.say, foreground=colours["accent"],
                  font=("TkDefaultFont", 12, "bold")).pack(fill="x", pady=(0, 4))
        page = ttk.Frame(middle)
        page.pack(fill="both", expand=True)
        page.rowconfigure(0, weight=1)
        page.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(page, highlightthickness=0, background="#e8e8e8", cursor="crosshair")
        down = ttk.Scrollbar(page, orient="vertical", command=self.canvas.yview)
        across = ttk.Scrollbar(page, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        self.canvas.bind("<Button-1>", self._clicked)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self.canvas.xview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))

        # ---- the steps
        right = ttk.Frame(panes, padding=(4, 0, 0, 0))
        panes.add(right, weight=0)
        self._steps(right, colours)

        self.bind("<BackSpace>", self._key_undo)
        self.bind("<Escape>", lambda event: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._guide()
        self._look_for_plots()

    def _steps(self, right: ttk.Frame, colours: Dict[str, str]) -> None:
        def head(text: str) -> None:
            ttk.Label(right, text=text, font=("TkDefaultFont", 12, "bold")).pack(anchor="w", pady=(8, 2))

        # The buttons first, at the bottom: in a short window the list above them gives way.
        foot = ttk.Frame(right)
        foot.pack(side="bottom", fill="x", pady=(4, 0))
        self.save_button = ttk.Button(foot, text="Save the value", command=self.save, state="disabled")
        self.save_button.pack(side="left")
        ttk.Button(foot, text="Close", command=self.close).pack(side="right")

        head("1 · The axes")
        axes = ttk.Frame(right)
        axes.pack(fill="x")
        self.x_axis, self.y_axis = tk.StringVar(value=next(iter(digitize.X_AXES))), \
            tk.StringVar(value=next(iter(digitize.Y_AXES)))
        self.tick_values = [tk.StringVar() for _ in _TICKS]
        for line, (name, var, choices) in enumerate((("Horizontal", self.x_axis, digitize.X_AXES),
                                                     ("Vertical", self.y_axis, digitize.Y_AXES))):
            ttk.Label(axes, text=name).grid(row=2 * line, column=0, sticky="w")
            box = ttk.Combobox(axes, textvariable=var, values=list(choices), state="readonly", width=24)
            box.grid(row=2 * line, column=1, columnspan=4, sticky="ew", pady=2)
            for n in (0, 1):
                ttk.Label(axes, text=f"{_NAMES[2 * line + n]} =", foreground=_TICK).grid(
                    row=2 * line + 1, column=1 + 2 * n, sticky="e")
                ttk.Entry(axes, textvariable=self.tick_values[2 * line + n], width=8).grid(
                    row=2 * line + 1, column=2 + 2 * n, sticky="w", padx=(2, 6), pady=(0, 4))
        for var in (self.x_axis, self.y_axis, *self.tick_values):
            var.trace_add("write", lambda *_: self._guide())

        head("2 · The points of one sample")
        tools = ttk.Frame(right)
        tools.pack(fill="x")
        for text, action in (("Undo click", self.undo), ("Clear points", self.clear_points),
                             ("Clear axes", self.clear_axes)):
            ttk.Button(tools, text=text, command=action).pack(side="left", padx=(0, 4))
        self.result = tk.StringVar(value="")
        WrapLabel(right, textvariable=self.result, wraplength=300).pack(fill="x", pady=(4, 0))

        head("3 · What it is")
        form = ttk.Frame(right)
        form.pack(fill="x")
        from .verify import ATTRIBUTIONS, COMPONENTS, IONS, ORIGINS
        self.vars = {name: tk.StringVar(value=value) for name, value in (
            ("figure", ""), ("material", ""), ("component", ""), ("ion", ""), ("origin", "experimental"),
            ("attribution", "this work"), ("note", ""))}
        self.boxes: Dict[str, ttk.Widget] = {}
        for line, (name, label, choices, state) in enumerate((
                ("figure", "Figure", None, ""), ("material", "Material", (), "normal"),
                ("component", "Component", COMPONENTS, "readonly"), ("ion", "Mobile ion", IONS, "readonly"),
                ("origin", "Origin", ORIGINS[1:], "readonly"), ("attribution", "Result of", ATTRIBUTIONS[1:], "readonly"),
                ("note", "Note", None, ""))):
            ttk.Label(form, text=label).grid(row=line, column=0, sticky="w", padx=(0, 8))
            self.boxes[name] = ttk.Entry(form, textvariable=self.vars[name], width=27) if choices is None else \
                ttk.Combobox(form, textvariable=self.vars[name], values=choices, state=state, width=25)
            self.boxes[name].grid(row=line, column=1, sticky="ew", pady=1)
        form.columnconfigure(1, weight=1)

        kept = ttk.Frame(right)
        kept.pack(fill="both", expand=True, pady=(6, 0))
        title = ttk.Frame(kept)
        title.pack(fill="x", pady=(0, 2))
        ttk.Label(title, text="Digitized in this paper", font=("TkDefaultFont", 12, "bold")).pack(side="left")
        self.delete_button = ttk.Button(title, text="Delete selected", command=self.delete, state="disabled")
        self.delete_button.pack(side="right")
        self.kept = ttk.Treeview(kept, columns=("value", "figure"), show="tree headings", height=3, selectmode="browse")
        for column, text, width in (("#0", "material", 150), ("value", "Ea (eV)", 60), ("figure", "figure", 50)):
            self.kept.heading(column, text=text)
            self.kept.column(column, width=width, stretch=column == "#0")
        self.kept.pack(fill="both", expand=True)
        self.kept.bind("<<TreeviewSelect>>", lambda event: self.delete_button.configure(
            state="normal" if self.kept.selection() else "disabled"))

    # ------------------------------------------------------------------ the plots waiting
    def _look_for_plots(self) -> None:
        """On a thread of its own: figures.csv is the largest table but one."""
        read: list = []

        def run() -> None:
            try:
                plots = digitize.plots_without_value(self.database, self._home)
                here = {paper: self._find_pdf(paper) is not None for paper in {p["paper_id"] for p in plots}}
                read.append((plots, here))
            except Exception as error:  # pylint: disable=broad-except  # said in the window, not lost on a thread
                read.append(error)

        def when_read() -> None:
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            if not read:
                self.after(50, when_read)
                return
            if isinstance(read[0], Exception):
                self.waiting.set(f"The figures could not be read: {read[0]}")
            else:
                plots, here = read[0]
                self._plots = [p for p in plots if here[p["paper_id"]]]
                for index, plot in enumerate(self._plots):
                    self.list.insert("", "end", iid=str(index), text=plot["title"] or plot["paper_id"],
                                     values=(plot["figure_number"],))
                self._without_pdf = [paper for paper, found in here.items() if not found]
                missing = len(self._without_pdf)
                self.waiting.set(f"Plots in papers without an activation energy: {len(self._plots):,}, papers: "
                                 f"{len(here) - missing:,}." + (f" Papers whose PDF is not in the folder: {missing:,}."
                                                                if missing else ""))
            self._loaded.set()
            if not self.paper and not self._plots:  # nothing to choose: why, and what to do
                self._draw()
                self._guide()

        thread = threading.Thread(target=run, name="plots-reader", daemon=True)
        thread.start()
        busy.during(self, thread.is_alive, "Looking for Arrhenius plots")
        self.after(50, when_read)

    def wait_loaded(self, timeout: float = 30.0) -> bool:
        """Turns the window's loop until the plots waiting are listed (for the tests)."""
        end = time.monotonic() + timeout
        while not self._loaded.is_set() and time.monotonic() < end:
            self.update()
            time.sleep(0.01)
        return self._loaded.is_set()

    def _find_pdf(self, paper: str) -> Optional[Path]:
        return next((path for path in (folder / paper for folder in self._folders) if path.is_file()), None)

    def _chosen(self) -> None:
        chosen = self.list.selection()
        if not chosen:
            return
        plot = self._plots[int(chosen[0])]
        if self.open(plot["paper_id"], plot["page"], plot["title"], figure=plot["figure_number"]):
            self.say.set(f"{plot['caption'][:220]}\n{self.say.get()}")
        else:
            self.list.selection_set(())

    # ------------------------------------------------------------------ the page
    def open(self, paper: str, page: object = 1, title: str = "", figure: str = "", material: str = "",
             ion: str = "") -> bool:
        """Shows a page of a paper, ready for its first tick; False when the person keeps the clicks under way."""
        if not self._may_leave():
            return False
        path = self._find_pdf(paper)
        self.ticks, self.points = [], []
        self.paper, self.paper_title, self._path = paper, title, path
        try:
            self.page = max(1, int(float(str(page) or 1)))
        except ValueError:
            self.page = 1
        self._materials = digitize.materials_of(self.database, paper)
        names = [m["material_formula"] for m in self._materials]
        self.boxes["material"].configure(values=names)
        for name, value in (("figure", figure if figure.strip().upper() != "NONE" else ""),
                            ("material", material or (names[0] if len(names) == 1 else "")), ("component", ""),
                            ("ion", ion), ("note", "")):
            self.vars[name].set(value)
        for var in self.tick_values:
            var.set("")
        self._draw()
        self._show_kept()
        self._guide()
        return True

    def turn(self, step: int) -> None:
        if self._path is None or not 1 <= self.page + step <= self.pages or not self._may_leave():
            return
        self.page += step
        self.ticks, self.points = [], []
        self._draw()
        self._guide()

    def zoom(self, step: int) -> None:
        at = min(max(_ZOOMS.index(self._zoom) + step, 0), len(_ZOOMS) - 1)
        if _ZOOMS[at] == self._zoom:
            return
        middle = [self.canvas.canvasx(self.canvas.winfo_width() / 2) / self._zoom,
                  self.canvas.canvasy(self.canvas.winfo_height() / 2) / self._zoom]
        self._zoom = _ZOOMS[at]
        self._draw()
        if self._picture is not None:  # what was in the middle stays there
            self.canvas.xview_moveto(max(0.0, middle[0] * self._zoom - self.canvas.winfo_width() / 2)
                                     / self._picture.width())
            self.canvas.yview_moveto(max(0.0, middle[1] * self._zoom - self.canvas.winfo_height() / 2)
                                     / self._picture.height())

    def _draw(self) -> None:
        self.canvas.delete("all")
        self._picture = None
        if self._path is None:
            self.where.set("")
            self.canvas.create_text(12, 12, anchor="nw", fill="#555555", width=max(self.canvas.winfo_width() - 24, 400),
                                    text=self._why_no_page())
            self.canvas.configure(scrollregion=(0, 0, 1, 1))
            return
        try:
            from mme.extraction.pdflib import pymupdf as fitz
            with fitz.open(str(self._path)) as document:
                self.pages = len(document)
                self.page = min(self.page, self.pages)
                picture = document[self.page - 1].get_pixmap(matrix=fitz.Matrix(self._zoom, self._zoom))
                self._picture = tk.PhotoImage(master=self, data=base64.b64encode(picture.tobytes("png")).decode("ascii"))
        except Exception as error:  # pylint: disable=broad-except  # a damaged PDF must not stop the work
            self.pages = 0
            self.where.set("")
            self.canvas.create_text(12, 12, anchor="nw", fill="#555555", width=400,
                                    text=f"The page cannot be shown: {error}")
            return
        self.where.set(f"page {self.page} of {self.pages}")
        self.canvas.create_image(0, 0, anchor="nw", image=self._picture)
        self.canvas.configure(scrollregion=(0, 0, self._picture.width(), self._picture.height()))
        self._marks()

    def _why_no_page(self) -> str:
        """What is said in the place of the page when there is none, with what to do."""
        folder = short_path(str(self._folders[0])) if self._folders else "the folder of the PDFs"
        if self.paper:
            return ("The PDF of this paper is not in its folder: its plots cannot be shown.\n\n"
                    f"To see them, put the PDF back in {folder}, named {self.paper}.")
        if not self._loaded.is_set() or self._plots:
            return ""
        if self._without_pdf:
            count = len(self._without_pdf)
            return (f"{count:,} paper{'s have' if count != 1 else ' has'} an Arrhenius plot and no activation energy, but "
                    f"no PDF of {'them' if count != 1 else 'it'} is in {folder}: there is no plot to show.\n\n"
                    f"Put a PDF back in that folder, under its name in the database (such as {self._without_pdf[0]}), then "
                    "open this window again.")
        return ("No plot is waiting: no paper of this database has an Arrhenius plot and no activation energy.\n\n"
                "For a plot of another paper, select one of its values in the Verify tab, then press “Arrhenius plot…”.")

    def _marks(self) -> None:
        self.canvas.delete("mark")
        for name, (x, y) in zip(_NAMES, self.ticks):
            x, y = x * self._zoom, y * self._zoom
            self.canvas.create_line(x - 8, y, x + 8, y, fill=_TICK, width=2, tags="mark")
            self.canvas.create_line(x, y - 8, x, y + 8, fill=_TICK, width=2, tags="mark")
            self.canvas.create_text(x + 10, y - 10, text=name, fill=_TICK, font=("TkDefaultFont", 11, "bold"), tags="mark")
        for x, y in self.points:
            x, y = x * self._zoom, y * self._zoom
            self.canvas.create_oval(x - 5, y - 5, x + 5, y + 5, outline=_POINT, width=2, tags="mark")

    # ------------------------------------------------------------------ the clicks
    def _clicked(self, event: "tk.Event") -> None:
        self.canvas.focus_set()
        if self._picture is None:
            return
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        if not (0 <= x <= self._picture.width() and 0 <= y <= self._picture.height()):
            return
        (self.ticks if len(self.ticks) < 4 else self.points).append((x / self._zoom, y / self._zoom))
        self._marks()
        self._guide()

    def _key_undo(self, event: "tk.Event") -> None:
        if not isinstance(event.widget, (tk.Entry, ttk.Entry)):  # there it deletes a letter
            self.undo()

    def undo(self) -> None:
        if self.points or self.ticks:
            (self.points or self.ticks).pop()
            self._marks()
            self._guide()

    def clear_points(self) -> None:
        self.points = []
        self._marks()
        self._guide()

    def clear_axes(self) -> None:
        self.ticks, self.points = [], []
        self._marks()
        self._guide()

    def _guide(self) -> None:
        """What to do next, and the line through the points so far."""
        self.found = None
        self.result.set("")
        if self._path is None:
            self.say.set("Choose a plot on the left." if self._plots or not self._loaded.is_set() else "No plot to show here yet.")
        elif len(self.ticks) < 4:
            self.say.set(f"Click {_TICKS[len(self.ticks)]} ({_NAMES[len(self.ticks)]}).")
        elif not all(var.get().strip() for var in self.tick_values):
            self.say.set("Type the numbers printed at the four ticks: X1, X2, Y1 and Y2.")
        else:
            self.say.set("Click the points of one sample, one by one.")
            try:
                across, up = digitize.scales(self.ticks, [v.get() for v in self.tick_values], self.y_axis.get())
                if self.points:
                    self.found = digitize.fit(self.points, across, up, self.x_axis.get(), self.y_axis.get())
                    self.result.set(self.found.text)
            except ValueError as error:
                self.result.set(str(error)[:1].upper() + str(error)[1:] + ".")
        self.save_button.configure(state="normal" if self.found is not None else "disabled")

    # ------------------------------------------------------------------ the values
    def save(self) -> None:
        if self.found is None:
            return
        said = {name: var.get().strip() for name, var in self.vars.items()}
        material = next((m for m in self._materials if m["material_formula"] == said["material"]),
                        {"material_formula": said["material"]})
        try:
            digitize.add(self.database, self.found, paper_id=self.paper, page=self.page, figure=said["figure"],
                         material=material, ticks=self.ticks, tick_values=[v.get() for v in self.tick_values],
                         points=self.points, title=self.paper_title, component=said["component"], ion=said["ion"],
                         origin=said["origin"], attribution=said["attribution"], note=said["note"], home=self._home)
        except (ValueError, OSError) as error:
            messagebox.showerror("Digitize", f"The value was not saved: {error}.", parent=self)
            return
        self.points = []  # the axes stay: the next sample of the same plot
        self.vars["material"].set("")
        self._marks()
        self._guide()
        self.say.set("Saved. Click the points of the next sample, or choose another plot.")
        self._show_kept()
        self._on_change()

    def _show_kept(self) -> None:
        self.kept.delete(*self.kept.get_children())
        for row in digitize.values(self.database, self._home):
            if row["paper_id"] == self.paper:
                self.kept.insert("", "end", iid=row["value_id"], text=row["material_formula"],
                                 values=(row["activation_energy_eV"], row["figure"]))
        self.delete_button.configure(state="disabled")

    def delete(self) -> None:
        chosen = self.kept.selection()
        if not chosen or not messagebox.askyesno("Digitize", "Delete this digitized value?", parent=self):
            return
        try:
            digitize.remove(self.database, chosen[0], self._home)
        except OSError as error:
            messagebox.showerror("Digitize", f"The value was not deleted: {error}.", parent=self)
            return
        self._show_kept()
        self._on_change()

    def _may_leave(self) -> bool:
        return not self.points or messagebox.askyesno(
            "Digitize", f"The {len(self.points)} points clicked are not saved. Leave them?", default="no", parent=self)

    def close(self) -> None:
        if self._may_leave():
            self.destroy()


__all__ = ["DigitizeWindow"]
