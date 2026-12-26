# mme/extraction/digitize.py
"""Activation energies read by hand from a plot: many papers give theirs only as the slope of an Arrhenius plot, which
the extraction does not read (it reads a figure's caption, not its points).

A person clicks two known ticks of each axis, then the points of one sample (gui/digitize.py). Here the clicks become
numbers, a straight line is fitted, and its slope is the activation energy:

    ln(sigma T) = ln A - Ea / (kB T)      or      ln(sigma) = ln A - Ea / (kB T)

whichever of the two the figure plots: the paper's own convention is kept, and said in the value's sentence.

    ~/MoukhlijMatExtract/Verification/<database folder>.digitized.csv

The values are kept beside the checks by hand, outside the database: a rebuild never loses them. Each keeps its
points and the ticks clicked, so that it can be worked out again. The ranking reads them (mme.ranking.loader),
but only where the paper prints no value of its own for that material: one result is never counted twice."""

from __future__ import annotations

import csv
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from . import safefile
from .arrhenius import K_B
from .verification import CORRECT, ENERGY, FOLDER, Verifications, row_id

Point = Tuple[float, float]
MIN_POINTS = 3
SOURCE = "Figure (digitized)"  # `extracted_from` of these values
_LN10 = math.log(10)

# What the horizontal axis shows → the temperature in K.
X_AXES: Dict[str, Callable[[float], float]] = {
    "1000/T (1/K)": lambda v: 1000 / v,
    "10000/T (1/K)": lambda v: 10000 / v,
    "1/T (1/K)": lambda v: 1 / v,
    "T (K)": lambda v: v,
    "T (°C)": lambda v: v + 273.15,
}


@dataclass(frozen=True)
class YAxis:
    """What the vertical axis shows. `log_ticks`: its ticks are printed as σ itself (10⁻⁴, 10⁻³ …), evenly spaced in
    log; else they are printed as the logarithm. `to_ln`: from log10 to ln."""
    quantity: str
    log_ticks: bool
    to_ln: float


Y_AXES: Dict[str, YAxis] = {
    "log10(σT)": YAxis("σT", False, _LN10), "ln(σT)": YAxis("σT", False, 1.0),
    "log10(σ)": YAxis("σ", False, _LN10), "ln(σ)": YAxis("σ", False, 1.0),
    "σT, ticks in powers of ten": YAxis("σT", True, _LN10), "σ, ticks in powers of ten": YAxis("σ", True, _LN10),
}


@dataclass(frozen=True)
class Scale:
    """One axis: two ticks, each where it is on the page and the number printed at it."""
    at1: float
    value1: float
    at2: float
    value2: float

    def value(self, at: float) -> float:
        return self.value1 + (at - self.at1) * (self.value2 - self.value1) / (self.at2 - self.at1)


@dataclass(frozen=True)
class Fit:
    energy_eV: float
    error_eV: float       # the standard error of the slope: the scatter of the points, not the clicks' accuracy
    r_squared: float
    points: int
    t_min: float
    t_max: float
    x_axis: str
    y_axis: str

    @property
    def text(self) -> str:
        return (f"Ea = {self.energy_eV:.3f} ± {self.error_eV:.3f} eV · R² = {self.r_squared:.4f} · {self.points} points, "
                f"{self.t_min:.0f}–{self.t_max:.0f} K")


def number(text: str) -> float:
    """A tick as a person types it: 2.5, 2,5, 1e-4, 10^-4, −3."""
    said = "".join(str(text).split()).replace("−", "-").replace("–", "-").replace(",", ".")
    power = re.fullmatch(r"(?:([-+]?\d*\.?\d+)[x×*·])?10\^\(?([-+]?\d+(?:\.\d+)?)\)?", said)
    try:
        value = float(power.group(1) or 1) * 10 ** float(power.group(2)) if power else float(said)
    except (ValueError, OverflowError):
        raise ValueError(f"“{text}” is not a number (2.5, -3, 1e-4 or 10^-4)") from None
    if not math.isfinite(value):
        raise ValueError(f"“{text}” is not a number (2.5, -3, 1e-4 or 10^-4)")
    return value


def scales(ticks: Sequence[Point], values: Sequence[str], y_axis: str) -> Tuple[Scale, Scale]:
    """The two axes, from the four ticks clicked (two of the horizontal axis, two of the vertical one) and the
    numbers printed at them."""
    x1, x2, y1, y2 = (number(v) for v in values)
    if Y_AXES[y_axis].log_ticks:
        if min(y1, y2) <= 0:
            raise ValueError("the ticks of a vertical axis in powers of ten are above zero (1e-4, 10^-3 …)")
        y1, y2 = math.log10(y1), math.log10(y2)
    for name, at, (one, two) in (("horizontal", 0, (x1, x2)), ("vertical", 1, (y1, y2))):
        first, second = ticks[2 * at][at], ticks[2 * at + 1][at]
        if abs(first - second) < 5:
            raise ValueError(f"the two ticks of the {name} axis are at the same place: click two far apart")
        if one == two:
            raise ValueError(f"the two ticks of the {name} axis have the same number")
    return Scale(ticks[0][0], x1, ticks[1][0], x2), Scale(ticks[2][1], y1, ticks[3][1], y2)


def fit(points: Sequence[Point], across: Scale, up: Scale, x_axis: str, y_axis: str) -> Fit:
    """The activation energy of the points clicked: the least-squares line of what the figure plots against 1/T."""
    if len(points) < MIN_POINTS:
        raise ValueError(f"{MIN_POINTS} points or more are needed ({len(points)} so far)")
    axis, temperatures, ys = Y_AXES[y_axis], [], []
    for x, y in points:
        try:
            kelvin = X_AXES[x_axis](across.value(x))
        except ZeroDivisionError:
            kelvin = -1.0
        if not 0 < kelvin < 5000:
            raise ValueError("a point is at an impossible temperature: check the horizontal axis and its two ticks")
        temperatures.append(kelvin)
        ys.append(up.value(y) * axis.to_ln)
    xs = [1 / t for t in temperatures]
    mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mean_x) ** 2 for x in xs)
    syy = sum((y - mean_y) ** 2 for y in ys)
    if max(temperatures) - min(temperatures) < 1:
        raise ValueError("the points are all at one temperature")
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / sxx
    if slope >= 0:
        raise ValueError("the conductivity falls with temperature here: check the axes and their ticks")
    left = max(0.0, syy - slope ** 2 * sxx)
    return Fit(-K_B * slope, K_B * math.sqrt(left / (len(points) - 2) / sxx), 1 - left / syy, len(points),
               min(temperatures), max(temperatures), x_axis, y_axis)


# ---------------------------------------------------------------------- the values kept
COLUMNS = ("value_id", "paper_id", "title", "material_formula", "activation_energy_eV", "reported_as", "extracted_from",
           "page", "figure", "plausibility", "needs_check", "energy_kind", "composition", "structure", "temperature",
           "data_origin", "transport_component", "mobile_ion", "attribution", "basis", "confidence", "source", "section",
           "sentence", "material_id", "error_eV", "r_squared", "x_axis", "y_axis", "ticks", "points", "note",
           "digitized_at")


def store_path(database: Path, home: Optional[Path] = None) -> Path:
    if home is None:
        from .about import PROJECT_HOME as home
    return Path(home) / FOLDER / f"{Path(database).resolve().name}.digitized.csv"


def values(database: Path, home: Optional[Path] = None) -> List[Dict[str, str]]:
    """The digitized activation energies of a database, as rows of its activation-energy table."""
    path = store_path(database, home)
    if not path.is_file():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{c: row.get(c) or "" for c in COLUMNS} for row in csv.DictReader(f) if row.get("value_id")]


def add(database: Path, found: Fit, *, paper_id: str, page: int, figure: str, material: Dict[str, str],
        ticks: Sequence[Point], tick_values: Sequence[str], points: Sequence[Point], title: str = "",
        component: str = "", ion: str = "", origin: str = "experimental", attribution: str = "this work",
        note: str = "", home: Optional[Path] = None) -> str:
    """Keeps a digitized value, and marks it checked (a person read it); returns its value id. `material`: a row of
    `materials_of`, or {"material_formula": …} alone for one typed."""
    formula = " ".join(material.get("material_formula", "").split())
    if not formula:
        raise ValueError("say which material the points are of")
    if not ion:
        raise ValueError("say which ion moves (Li+, Na+ …): the ranking never mixes two ions")
    if not material.get("composition"):
        material = {**material, **read_formula(formula)}
        formula = material["material_formula"]
    figure = " ".join(figure.split())
    quantity = f"{found.y_axis.split(',')[0]} against {found.x_axis.split(' (')[0]}"
    of = f"{formula}{f' ({component.replace(chr(95), chr(32))})' if component else ''}"
    where = f"Figure {figure}" if figure else "a figure"
    row = {c: "" for c in COLUMNS}
    row.update({c: material.get(c, "") for c in ("composition", "structure", "material_id")})
    row.update({
        "paper_id": paper_id, "title": title, "material_formula": formula,
        "activation_energy_eV": f"{found.energy_eV:.3f}", "reported_as": "slope of an Arrhenius plot",
        "extracted_from": SOURCE, "page": str(page), "figure": figure, "needs_check": "no",
        "plausibility": "in range" if 0.05 <= found.energy_eV <= 1.5 else
        f"check: {found.energy_eV:.3f} eV is outside the 0.05–1.5 eV usual for ion conductors",
        "energy_kind": "arrhenius", "temperature": f"{found.t_min:.1f}-{found.t_max:.1f} K", "data_origin": origin,
        "transport_component": component, "mobile_ion": ion, "attribution": attribution,
        "basis": "every answer: given by the person who digitized the plot", "source": f"{where}, points clicked by hand",
        "section": "figure",
        "sentence": f"Digitized from {where}: {of}, {found.points} points from {found.t_min:.0f} to {found.t_max:.0f} K, "
                    f"{quantity}, R² = {found.r_squared:.4f}.",
        "error_eV": f"{found.error_eV:.4f}", "r_squared": f"{found.r_squared:.5f}", "x_axis": found.x_axis,
        "y_axis": found.y_axis, "note": note.strip(),
        "ticks": json.dumps([[round(x, 2), round(y, 2), str(v)] for (x, y), v in zip(ticks, tick_values)]),
        "points": json.dumps([[round(x, 2), round(y, 2)] for x, y in points]),
        "digitized_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    row["value_id"] = row_id(row)
    _save(store_path(database, home), [r for r in values(database, home) if r["value_id"] != row["value_id"]] + [row])
    Verifications.of(database, home, ENERGY).set(row, CORRECT, note="read from the plot by hand")
    return row["value_id"]


def remove(database: Path, value: str, home: Optional[Path] = None) -> None:
    """Forgets a digitized value, and the check that came with it."""
    _save(store_path(database, home), [r for r in values(database, home) if r["value_id"] != value])
    Verifications.of(database, home, ENERGY).clear(value)


def _save(path: Path, rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    with open(temporary, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r["paper_id"], r["page"], r["value_id"])))
    safefile.replace(temporary, path)


# ---------------------------------------------------------------------- what is there to digitize
_PLOT = re.compile(r"arrhenius|activation energ|conductivit.{0,80}(?:1000\s*/\s*T|(?:inverse|reciprocal) (?:of )?(?:the )?temp)"
                   r"|temperature[- ]dependen\w+ (?:of )?.{0,40}conductivit", re.IGNORECASE | re.DOTALL)


def _rows(path: Path) -> Iterator[Dict[str, str]]:
    """A table row by row: figures.csv of a large database does not fit beside the rest in memory."""
    if not path.is_file():
        return
    csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))
    with open(path, encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def plots_without_value(database: Path, home: Optional[Path] = None) -> List[Dict[str, str]]:
    """The figures whose caption tells of an Arrhenius plot, in the papers that have no activation energy in the
    database, printed or digitized: where a digitized value adds the most."""
    database = Path(database)
    have = {row.get("paper_id", "") for row in _rows(database / "activation_energy.csv")}
    have |= {row["paper_id"] for row in values(database, home)}
    return [{name: row.get(name) or "" for name in ("paper_id", "title", "figure_number", "caption", "page")}
            for row in _rows(database / "figures.csv")
            if row.get("paper_id") not in have and _PLOT.search(row.get("caption") or "")]


def read_formula(formula: str) -> Dict[str, str]:
    """A formula typed by hand, with its composition as the extraction reads it (LLZO → Li7La3Zr2O12): the ranking
    knows a material by its composition. One it cannot read whole is kept as it was typed."""
    from .chemistry import ChemistryEngine
    found = ChemistryEngine.find_materials(formula)
    if len(found) != 1 or found[0]["raw"].strip() != formula:
        return {"material_formula": formula}
    amounts = found[0]["elements"]
    return {"material_formula": found[0]["formula"],
            "composition": json.dumps({e: amounts[e] for e in sorted(amounts)}, ensure_ascii=False) if amounts else ""}


def materials_of(database: Path, paper_id: str) -> List[Dict[str, str]]:
    """The materials the extraction found in a paper, each once, the surest first."""
    found: Dict[str, Tuple[float, Dict[str, str]]] = {}
    for row in _rows(Path(database) / "materials.csv"):
        formula = (row.get("normalized_formula") or "").strip()
        if row.get("paper_id") != paper_id or not formula or formula.upper() == "NONE":
            continue
        try:
            sure = float(row.get("confidence") or 0)
        except ValueError:
            sure = 0.0
        if formula not in found or sure > found[formula][0]:
            found[formula] = (sure, {"material_formula": formula, "composition": row.get("elements") or "",
                                     "structure": row.get("structure") or "", "material_id": row.get("material_id") or ""})
    return [about for _, about in sorted(found.values(), key=lambda one: -one[0])]
