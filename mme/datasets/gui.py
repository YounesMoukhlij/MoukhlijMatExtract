# mme/datasets/gui.py
"""The window of part 5: a dataset for machine learning, chosen step by step. Each step appears once the one before is
answered — ① the family, ② the property, ③ the transport component, ④ measured or computed, ⑤ the filters, with the
count of what will be kept, updated as they change — then ⑥ the big button that writes the dataset into
~/MoukhlijMatExtract/Ready for ML/. Changing an earlier step clears the later ones."""

from __future__ import annotations

import collections
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Dict, List, Optional

from mme.extraction import crashlog
from mme.extraction.gui import design, logline, theme
from mme.extraction.gui.logpane import Activity, keep_strip
from mme.extraction.gui.remember import Remembered
from mme.extraction.gui.widgets import Scrolled, WrapLabel, open_path, short_path

from . import export
from .export import ANY, PROPERTIES, Settings

_WORDS = {"bulk": "Bulk", "grain_boundary": "Grain boundary", "total": "Total (stated or assumed)", "surface": "Surface",
          export.TOTAL_STATED: "stated in the paper",
          export.TOTAL_ASSUMED: "assumed: no component named, a measured value taken as total (a pellet)",
          "experimental": "Experimental (measured)", "simulation": "Simulation (computed)", ANY: "Any"}
_STEP = ("①", "②", "③", "④", "⑤", "⑥")
_QUIET = "#6b7280"
_EACH = "each (one dataset per ion)"
_ALL = "all ions in one dataset"
_ION_CHOICES = {_EACH: export.EACH, _ALL: export.ALL}  # any other choice is the ion itself


class MLWindow:
    def __init__(self, root: tk.Misc, home: Optional[Path] = None):
        self.root, self.home = root, Path(home or export.home())
        root.title("MoukhlijMatExtract (MME) · ML datasets")
        theme.apply(root)
        from mme.extraction.gui import layout
        layout.place(root, (1120, 940), (760, 600))
        design.header(root, "ML datasets", "filter the extracted data and prepare datasets for machine learning")
        design.footer(root).pack(side="bottom", fill="x")
        style = ttk.Style(root)
        style.configure("Big.Main.TButton", font=("TkDefaultFont", 16, "bold"), padding=(28, 14))
        # The steps above; below, what was written, line by line, as in the other windows (a line to drag between them).
        split = ttk.PanedWindow(root, orient="vertical")
        split.pack(fill="both", expand=True)
        body = Scrolled(split)
        split.add(body, weight=1)
        self.activity = Activity(split, ("datasets",), height=4, empty="Nothing yet: each dataset written is said here.")
        split.add(self.activity, weight=0)
        keep_strip(split, tall=170, short=110, least=110)  # the row of its buttons too
        self.frame = ttk.Frame(body.inner, padding=(24, 14, 24, 18))
        self.frame.pack(fill="both", expand=True)
        WrapLabel(self.frame, foreground=_QUIET, justify="left", text=(
            f"{theme.INFO}  Choose step by step what the dataset holds; each choice shows how many values it keeps. The dataset is "
            "written into ~/MoukhlijMatExtract/Ready for ML/ with one row per material, every value with its sentence "
            "and page, what was left out and why, and a datasheet. The families are the classes of 3 · Classification "
            "(run it again after new extractions), and the databases themselves.")).pack(fill="x", pady=(0, 10))

        self.families = export.families(self.home)
        self.family: Optional[export.Family] = None
        self.rows: List[Dict[str, str]] = []
        self.vars: Dict[str, tk.Variable] = {}
        self.steps: List[ttk.LabelFrame] = []
        self._pending: Optional[str] = None
        self.result = tk.StringVar()
        self.preview = tk.StringVar()
        self.folder: Optional[Path] = None
        self.remember = Remembered("ml-datasets")  # the choices, from one time to the next
        self._made_name = ""  # the dataset name made from the settings: follows them until another is typed
        self._family_step()
        self._last_choices()

    def _last_choices(self) -> None:
        """The steps as they were left the last time, as far as the data still holds what they name."""
        chosen, name = self.remember.get("choices"), self.remember.get("name")
        keys = [f.key for f in self.families]
        if not isinstance(chosen, list) or not chosen or chosen[0] not in keys:
            return
        self.choose_family(keys.index(chosen[0]))
        for value, choose in zip(chosen[1:], (self.choose_target, self.choose_component, self.choose_origin)):
            if value not in self._offered:
                return
            choose(value)
        if len(chosen) == 4 and isinstance(name, str) and name:  # the name typed for this dataset
            self.vars["name"].set(name)

    def _chosen(self, *values: str) -> None:
        """The choices made so far, from the family on: those of the later steps are to be made again."""
        self.remember.set("choices", [self.family.key, *values])

    # ------------------------------------------------------------------ the steps
    def _new_step(self, number: int, title: str) -> ttk.LabelFrame:
        """A step's frame; every later step is removed first (an earlier answer changed)."""
        if self._pending is not None:  # a count waiting for the filters about to go: not made
            self.root.after_cancel(self._pending)
            self._pending = None
        for frame in self.steps[number:]:
            frame.destroy()
        del self.steps[number:]
        frame = ttk.LabelFrame(self.frame, text=f"  {_STEP[number]}  {title}  ", padding=(12, 8))
        frame.pack(fill="x", pady=(0, 10))
        self.steps.append(frame)
        return frame

    def _family_step(self) -> None:
        step = self._new_step(0, "Family of materials")
        if not self.families:
            WrapLabel(step, foreground="#b3261e", text="No family yet: run 3 · Classification (or extract a database) "
                                                       "first.").pack(fill="x")
            return
        labels = [f"{f.label}" for f in self.families]
        self.vars["family"] = tk.StringVar()
        row = ttk.Frame(step)
        row.pack(fill="x")
        ttk.Label(row, text="Family:").pack(side="left")
        self.family_box = ttk.Combobox(row, values=labels, textvariable=self.vars["family"], state="readonly", width=48)
        self.family_box.pack(side="left", padx=8)
        self.family_box.bind("<<ComboboxSelected>>", lambda event: self.choose_family(self.family_box.current()))
        WrapLabel(step, foreground=_QUIET, justify="left", text="Crystal structures (garnet, NASICON …) and structure "
                  "families (oxide, sulfide …) come from 3 · Classification; a database is every material of one results "
                  "folder.").pack(fill="x", anchor="w", pady=(6, 0))
        # Whether the families are those of an up-to-date classification: a database takes them from it.
        self.classes_status = tk.StringVar()
        self.classes_label = WrapLabel(step, textvariable=self.classes_status, justify="left")
        self.classes_label.pack(fill="x", anchor="w", pady=(6, 0))
        self._show_classes(export.classification(root=self.home).status(
            [f.folder for f in self.families if f.kind == "database"]))

    def _show_classes(self, status) -> None:
        from mme.classification.link import OK
        level, text = status
        self.classes_status.set(("✓ " if level == OK else "⚠ ") + text)
        self.classes_label.configure(foreground="#2e7d32" if level == OK else "#c45f00")

    def choose_family(self, index: int) -> None:
        self.family = self.families[index]
        self.vars["family"].set(self.family.label)
        self._chosen()
        self._show_classes(export.classification_status(self.family, self.home))
        step = self._new_step(1, "Property")
        self.vars["target"] = tk.StringVar()
        found = export.counts(self.family)
        self._offered = {key for key in PROPERTIES if found[key]}  # what the step in front can be answered
        for key, prop in PROPERTIES.items():
            button = ttk.Radiobutton(step, text=f"{prop.label}  ({found[key]:,} values, {prop.unit})", value=key,
                                     variable=self.vars["target"], command=lambda k=key: self.choose_target(k))
            button.pack(anchor="w", pady=1)
            if not found[key]:
                button.state(["disabled"])

    def choose_target(self, key: str) -> None:
        self.vars["target"].set(key)
        self._chosen(key)
        self.rows = export.read_rows(self.family, key)
        step = self._new_step(2, "Transport component")
        self.vars["component"] = tk.StringVar()
        self._radios(step, "component", "transport_component", export.COMPONENT_CHOICES, self.rows,
                     self.choose_component, key=lambda r, value: export.component_matches(r, value),
                     indented=tuple(export.SPLITS))

    def choose_component(self, value: str) -> None:
        self.vars["component"].set(value)
        self._chosen(self.vars["target"].get(), value)
        step = self._new_step(3, "Measured or computed")
        self.vars["origin"] = tk.StringVar()
        rows = [r for r in self.rows if export.component_matches(r, value)]
        self._radios(step, "origin", "data_origin", ("experimental", "simulation"), rows, self.choose_origin)

    def _radios(self, step: ttk.Frame, name: str, column: str, values, rows, then, key=None, indented=()) -> None:
        """One choice per value, with how many rows it holds. `key(row, value)`: whether a row belongs to a value,
        when a column alone does not say (total stated / assumed); `indented`: the values shown under the one
        before."""
        count = collections.Counter(r.get(column, "") for r in rows)
        self._offered = set()
        for value in (*values, ANY):
            if value == ANY:
                n = len(rows)
            elif key is not None:
                n = sum(1 for r in rows if key(r, value))
            else:
                n = count.get(value, 0)
            button = ttk.Radiobutton(step, text=f"{_WORDS[value]}  ({n:,} values)", value=value,
                                     variable=self.vars[name], command=lambda v=value: then(v))
            button.pack(anchor="w", pady=1, padx=(24, 0) if value in indented else 0)
            if n:
                self._offered.add(value)
            else:
                button.state(["disabled"])

    def choose_origin(self, value: str) -> None:
        self.vars["origin"].set(value)
        target = self.vars["target"].get()
        self._chosen(target, self.vars["component"].get(), value)
        step = self._new_step(4, "Filters")
        v = self.vars
        grid = ttk.Frame(step)
        grid.pack(fill="x")
        line = 0

        def label(text: str) -> None:
            ttk.Label(grid, text=text).grid(row=line, column=0, sticky="nw", padx=(0, 12), pady=4)

        v["attribution"] = tk.StringVar(value="this work")
        label("Result of")
        box = ttk.Frame(grid)
        box.grid(row=line, column=1, sticky="w")
        for value_, text in (("this work", "the paper's own work"), ("cited", "values it cites"), (ANY, "any")):
            ttk.Radiobutton(box, text=text, value=value_, variable=v["attribution"]).pack(side="left", padx=(0, 10))
        line += 1
        if target == "Ea":
            kinds = sorted({r.get("energy_kind", "") for r in self.rows if r.get("energy_kind")})
            v["energy_kind"] = tk.StringVar(value="arrhenius" if "arrhenius" in kinds else ANY)
            label("Kind of energy")
            ttk.Combobox(grid, values=(*kinds, ANY), textvariable=v["energy_kind"], state="readonly", width=20).grid(
                row=line, column=1, sticky="w")
            line += 1
            WrapLabel(grid, foreground=_QUIET, justify="left", text="arrhenius: long-range transport (impedance, MD); "
                      "migration_barrier: one hop (NEB). They are different quantities: keep one kind per dataset.").grid(
                row=line, column=1, columnspan=2, sticky="ew", pady=(0, 4))
            line += 1
        else:
            v["temperature"] = tk.StringVar(value="room")
            v["t_low"], v["t_high"] = tk.StringVar(value="290"), tk.StringVar(value="400")
            label("Temperature")
            box = ttk.Frame(grid)
            box.grid(row=line, column=1, columnspan=2, sticky="w")
            ttk.Radiobutton(box, text="room temperature", value="room", variable=v["temperature"]).pack(side="left")
            ttk.Radiobutton(box, text="any", value=ANY, variable=v["temperature"]).pack(side="left", padx=10)
            ttk.Radiobutton(box, text="from", value="range", variable=v["temperature"]).pack(side="left")
            ttk.Entry(box, textvariable=v["t_low"], width=6).pack(side="left", padx=4)
            ttk.Label(box, text="to").pack(side="left")
            ttk.Entry(box, textvariable=v["t_high"], width=6).pack(side="left", padx=4)
            ttk.Label(box, text="K").pack(side="left")
            line += 1
        # One dataset per conducting ion (Li+, Na+, …), one of them only, or all in one dataset.
        v["mobile_ion"] = tk.StringVar(value=_EACH)
        label("Mobile ion")
        if target == export.ELECTRONIC:
            ttk.Label(grid, foreground=_QUIET, text="does not apply: electrons carry it (one dataset)").grid(
                row=line, column=1, columnspan=2, sticky="w")
            line += 1
        else:
            line = self._ion_choice(grid, line)
        unit = PROPERTIES[target].unit
        v["value_min"], v["value_max"] = tk.StringVar(), tk.StringVar()
        label("Value range")
        box = ttk.Frame(grid)
        box.grid(row=line, column=1, columnspan=2, sticky="w")
        ttk.Label(box, text="from").pack(side="left")
        ttk.Entry(box, textvariable=v["value_min"], width=10).pack(side="left", padx=4)
        ttk.Label(box, text="to").pack(side="left")
        ttk.Entry(box, textvariable=v["value_max"], width=10).pack(side="left", padx=4)
        ttk.Label(box, text=f"{unit}  (empty: no limit)", foreground=_QUIET).pack(side="left")
        line += 1
        label("Quality")
        box = ttk.Frame(grid)
        box.grid(row=line, column=1, columnspan=2, sticky="w")
        v["plausible_only"], v["no_needs_check"] = tk.BooleanVar(value=True), tk.BooleanVar(value=False)
        v["verified_only"], v["keep_duplicates"] = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="leave out the values the extraction flagged (plausibility)",
                        variable=v["plausible_only"]).pack(anchor="w")
        ttk.Checkbutton(box, text="leave out the values marked worth a look (needs_check)",
                        variable=v["no_needs_check"]).pack(anchor="w")
        ttk.Checkbutton(box, text="only the values checked by hand (Verify tab)",
                        variable=v["verified_only"]).pack(anchor="w")
        ttk.Checkbutton(box, text="keep a value repeated in its paper or quoted from another (else counted once)",
                        variable=v["keep_duplicates"]).pack(anchor="w")
        row = ttk.Frame(box)
        row.pack(anchor="w", pady=(4, 0))
        v["min_confidence"], v["min_values"] = tk.StringVar(value="0"), tk.StringVar(value="1")
        ttk.Label(row, text="confidence at least").pack(side="left")
        ttk.Spinbox(row, from_=0, to=1, increment=0.05, width=5, textvariable=v["min_confidence"]).pack(side="left", padx=4)
        ttk.Label(row, text="· values per material at least").pack(side="left", padx=(8, 0))
        ttk.Spinbox(row, from_=1, to=20, width=4, textvariable=v["min_values"]).pack(side="left", padx=4)
        line += 1
        v["per_material"] = tk.BooleanVar(value=True)
        label("Rows")
        box = ttk.Frame(grid)
        box.grid(row=line, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(box, text="one per material (median of its values)", value=True,
                        variable=v["per_material"]).pack(side="left")
        ttk.Radiobutton(box, text="one per value", value=False, variable=v["per_material"]).pack(side="left", padx=10)
        line += 1
        v["name"] = tk.StringVar()
        label("Dataset name")
        ttk.Entry(grid, textvariable=v["name"], width=50).grid(row=line, column=1, columnspan=2, sticky="w")
        grid.columnconfigure(2, weight=1)
        self._keep_filters(target)
        ttk.Label(step, textvariable=self.preview, font=("TkDefaultFont", 12, "bold")).pack(anchor="w", pady=(10, 0))
        for name in ("attribution", "energy_kind", "temperature", "t_low", "t_high", "mobile_ion", "value_min", "value_max",
                     "plausible_only", "no_needs_check", "verified_only", "keep_duplicates", "min_confidence", "min_values",
                     "per_material"):
            if name in v:
                v[name].trace_add("write", lambda *a: self._later())
        self._generate_step()
        self.update_preview()

    def _keep_filters(self, target: str) -> None:
        """The filters as they were left the last time. The range of values is that of one property: 0.1 to 0.5 eV is
        no range of conductivities."""
        v, keep = self.vars, self.remember

        def number(text: str) -> bool:
            return not text.strip() or float(text) is not None  # a ValueError: not a number (yet)
        ions = (_EACH, _ALL, *export.ions_of(self.rows))
        kinds = {r.get("energy_kind", "") for r in self.rows if r.get("energy_kind")} | {ANY}
        keep.follow("attribution", v["attribution"], among=("this work", "cited", ANY))
        if "energy_kind" in v and target == "Ea":
            keep.follow("energy_kind", v["energy_kind"], among=kinds)
        if "temperature" in v and target != "Ea":
            keep.follow("temperature", v["temperature"], among=("room", ANY, "range"))
            for name in ("t_low", "t_high"):
                keep.follow(name, v[name], valid=lambda text: float(text) >= 0)
        if target != export.ELECTRONIC:
            keep.follow("mobile_ion", v["mobile_ion"], among=ions)
        for name in ("value_min", "value_max"):
            keep.follow(f"{name}:{target}", v[name], valid=number)
        for name in ("plausible_only", "no_needs_check", "verified_only", "keep_duplicates", "per_material"):
            keep.follow(name, v[name])
        for name in ("min_confidence", "min_values"):
            keep.follow(name, v[name], valid=number)
        # The name made from the settings follows them: only one typed is kept.
        v["name"].trace_add("write", lambda *_: keep.set(
            "name", "" if v["name"].get().strip() == self._made_name else v["name"].get().strip()))

    def _ion_choice(self, grid: ttk.Frame, line: int) -> int:
        """The choice of the mobile ion, from this line of the filters; returns the next line."""
        ttk.Combobox(grid, values=(_EACH, _ALL, *export.ions_of(self.rows)), textvariable=self.vars["mobile_ion"], state="readonly",
                     width=30).grid(row=line, column=1, sticky="w")
        line += 1
        WrapLabel(grid, foreground=_QUIET, justify="left", text="all ions in one dataset: the mobile_ion column says "
                  "which ion each row is of; a material with values of two ions has a row for each.").grid(
            row=line, column=1, columnspan=2, sticky="ew", pady=(0, 4))
        return line + 1

    def _generate_step(self) -> None:
        step = self._new_step(5, "Generate")
        self.generate_button = ttk.Button(step, text="Generate the dataset for ML", style="Big.Main.TButton",
                                          command=self.generate)
        self.generate_button.pack(fill="x", pady=(4, 6))
        ttk.Label(step, foreground=_QUIET, text=f"Saved in {self.home / export.READY}/<dataset name>/").pack(anchor="w")
        WrapLabel(step, textvariable=self.result, justify="left").pack(fill="x", pady=(6, 0))
        self.open_row = ttk.Frame(step)
        self.open_row.pack(anchor="w", pady=(4, 0))

    # ------------------------------------------------------------------ settings, preview, generate
    def settings(self) -> Settings:
        v = self.vars
        temperature = ANY
        if "temperature" in v:
            temperature = v["temperature"].get()
            if temperature == "range":
                temperature = f"{float(v['t_low'].get())}-{float(v['t_high'].get())}"

        def optional(name: str) -> Optional[float]:
            text = v[name].get().strip()
            return float(text) if text else None
        return Settings(
            family=self.family.key, target=v["target"].get(), component=v["component"].get(), origin=v["origin"].get(),
            attribution=v["attribution"].get(), energy_kind=v["energy_kind"].get() if "energy_kind" in v else ANY,
            mobile_ion=_ION_CHOICES.get(v["mobile_ion"].get(), v["mobile_ion"].get()), temperature=temperature,
            value_min=optional("value_min"),
            value_max=optional("value_max"), plausible_only=v["plausible_only"].get(),
            no_needs_check=v["no_needs_check"].get(), verified_only=v["verified_only"].get(),
            keep_duplicates=v["keep_duplicates"].get(),
            min_confidence=float(v["min_confidence"].get() or 0), min_values=int(float(v["min_values"].get() or 1)),
            per_material=bool(v["per_material"].get()), name=v["name"].get().strip())

    def _later(self) -> None:
        if self._pending is not None:
            self.root.after_cancel(self._pending)
        self._pending = self.root.after(250, self.update_preview)

    def update_preview(self) -> None:
        self._pending = None
        if len(self.steps) < 6 or not self.generate_button.winfo_exists():  # the filters are not shown (any more)
            return
        try:
            settings = self.settings()
            chosen = export.select(settings, self.home)
        except (ValueError, tk.TclError) as error:
            self.preview.set(f"⚠ {error}")
            self.generate_button.state(["disabled"])
            return
        if self.vars["name"].get().strip() in ("", self._made_name):
            self._made_name = export.default_name(settings, self.family)
            self.vars["name"].set(self._made_name)
        ok = bool(chosen.kept)
        ions = export.ions_of(chosen.kept)
        each = f"  — one dataset per mobile ion: {', '.join(ions)}" if settings.mobile_ion == export.EACH and ions else ""
        if settings.mobile_ion == export.ALL and ions:
            each = f"  — all in one dataset: {', '.join(ions)}"
        self.preview.set(f"→ {chosen.materials():,} materials · {len(chosen.kept):,} values from {chosen.papers():,} "
                         f"papers  ({len(chosen.excluded):,} left out){each}" if ok else
                         f"→ no value passes these settings ({len(chosen.excluded):,} left out): loosen a filter")
        self.generate_button.state(["!disabled"] if ok else ["disabled"])

    def generate(self) -> Optional[Path]:
        """Writes the datasets (one per mobile ion, or one of them all); returns the first, whose buttons are shown."""
        started = time.time()
        self.activity.begin("Dataset for machine learning", self.vars["name"].get().strip())
        try:
            self.folders = export.generate(self.settings(), self.home)
        except (ValueError, OSError) as error:
            said = crashlog.plainly(error) if crashlog.refusal(error) else str(error)
            self.activity.end("The dataset could not be written", said, logline.ERROR)
            messagebox.showerror("ML datasets", said, parent=self.root)
            return None
        self.folder = self.folders[0]
        written = "\n".join(f"   {export.written_counts(f)['ion']}: {f}" for f in self.folders)
        heading = (f"✓ {len(self.folders)} datasets written, one per mobile ion:" if len(self.folders) > 1
                   else "✓ Dataset written:")
        self.result.set(f"{heading}\n{written}\n— dataset.csv, values.csv, excluded.csv, README.md, "
                        "settings.json" + (". The buttons open the first." if len(self.folders) > 1 else ""))
        for child in self.open_row.winfo_children():
            child.destroy()
        ttk.Button(self.open_row, text="Open the folder", command=lambda: open_path(self.folder)).pack(side="left")
        ttk.Button(self.open_row, text="Open dataset.csv",
                   command=lambda: open_path(self.folder / "dataset.csv")).pack(side="left", padx=6)
        ttk.Button(self.open_row, text="Read the datasheet",
                   command=lambda: open_path(self.folder / "README.md")).pack(side="left")
        from mme.extraction.gui.statistics import statistics_button
        from .stats import dataset_charts
        folder = self.folder
        statistics_button(self.open_row, "5 · ML datasets",
                          lambda: (f"ml-{folder.name}", lambda: dataset_charts(folder)), side="left")
        self._show_result(started)
        return self.folder

    def _show_result(self, started: float) -> None:
        """The window of the result: what the datasets hold, and their files."""
        from mme.extraction.gui.result_card import GREY, Outcome, Stat, number
        from mme.extraction.gui.result_window import show_result
        counts, folder = [export.written_counts(f) for f in self.folders], self.folder
        for count in counts:
            self.activity.say(f"{count['ion']}: {number(int(count['materials']))} materials, {number(int(count['values']))} values",
                              f"{number(int(count['excluded']))} values left out (excluded.csv)", logline.DONE)
        self.activity.end(f"{len(counts)} dataset{'s' if len(counts) != 1 else ''} written",
                          f"in {short_path(str(folder.parent if len(counts) > 1 else folder))}")
        many = len(counts) > 1
        stats = [Stat(number(len(counts)), "datasets", hint="one per mobile ion")] if many else []
        stats += [Stat(number(sum(int(c[key]) for c in counts)), word, *look) for key, word, look in (
            ("materials", "materials", ()), ("values", "values", ()), ("excluded", "values left out", (GREY, "see excluded.csv")))]
        if not many:  # (a paper can be in several datasets: not added up)
            stats.insert(2, Stat(number(int(counts[0]["papers"])), "papers"))
        lines = [f"{c['ion']}: {number(int(c['materials']))} materials, {number(int(c['values']))} values" for c in counts]
        show_result(self.root, Outcome(
            f"{len(counts)} datasets written" if many else "Dataset written", detail=f"Saved in {folder.parent if many else folder}.",
            stats=stats, highlights=lines, started=started, step="ML datasets", actions=[
                ("Open the folder", lambda: open_path(folder.parent if many else folder)),
                ("Open dataset.csv" + (" (the first)" if many else ""), lambda: open_path(folder / "dataset.csv"))]))


def main(argv=None) -> int:
    """`mme-ml-export gui`: the window. --help and --version answer without opening it."""
    import argparse
    import os
    from mme.extraction.about import PROJECT_HOME, command_name, require_tk, version_text
    parser = argparse.ArgumentParser(prog=f"{command_name('mme-ml-export', 'mme.datasets')} gui",
                                     description="The window of the ML datasets: choose the family, the property, the "
                                                 "component, the origin and the filters step by step, then generate the "
                                                 "dataset into ~/MoukhlijMatExtract/Ready for ML/.",
                                     epilog="MoukhlijMatExtract (MME) — Created by Younes Moukhlij.")
    parser.add_argument("--version", action="version", version=version_text("mme-ml-export"))
    parser.parse_args(argv)
    require_tk("mme-ml-export gui")
    if PROJECT_HOME.is_dir():
        os.chdir(PROJECT_HOME)
    root = tk.Tk()
    from mme.extraction.crashlog import watch
    watch(root)  # a window's own errors: written to a crash file, and said
    from mme.extraction.gui.layout import complete
    with complete(root):
        MLWindow(root)
    from mme.extraction.crashlog import run
    run(root)  # the loop, then the window closed cleanly
    return 0
