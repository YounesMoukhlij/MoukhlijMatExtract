# LocalExtraction/compare.py
"""One material across the papers: does a value agree with what the other papers report for the same thing?

Only like is compared with like. Two values are of the same thing when they have the same composition (and the same
dopant, when the paper names one without its share), mobile ion, transport component, origin (measured or computed)
and, for activation energies, kind; when both papers state the phase, it is the same one too. Conductivities and
diffusion coefficients are compared near room temperature only, on a log scale.

What the others report is the median of their own results, one per paper, so that a value cited ten times or a paper
with twenty rows weighs once. A value is "far" when at least MIN_PAPERS other papers give one, and it lies further
from their median than SPREADS times their own spread, and than a floor below which papers commonly differ
(FLOOR_EV; FLOOR_DECADES for conductivities). Values a person marked wrong take no part; corrected ones take part as
corrected.

Far does not mean wrong: the sample may be better, denser or purer. It is a value to look at first. Nothing is
changed or left out because of it."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import median
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .verification import ENERGY, Property, Verdict, _at_room_temperature, apply

MIN_PAPERS = 3
SPREADS = 3.0
FLOOR_EV, FLOOR_DECADES = 0.15, 1.0
_MAD = 1.4826  # the median absolute deviation of a normal distribution → its standard deviation
_DOPED = re.compile(r"^\s*(.+?)[-\s](?:doped|substituted|co-doped)\b", re.IGNORECASE)

Key = Tuple[str, ...]


@dataclass(frozen=True)
class Item:
    """One value as it is compared."""
    id: str
    paper: str
    value: float     # in the property's unit
    at: float        # where it lies on the scale of the comparison (log10 for a conductivity)
    phase: str
    own: bool        # the paper's own result, not one it cites


@dataclass(frozen=True)
class Place:
    """Where a value stands among the other papers."""
    papers: int      # other papers with a result of their own
    median: float
    low: float       # eight papers in ten lie between the two
    high: float
    distance: float  # from their median: eV, or decades
    limit: float     # beyond it, the value is far
    far: bool


@dataclass
class Group:
    """The values of one thing."""
    key: Key
    name: str
    items: List[Item]

    @property
    def papers(self) -> int:
        return len({i.paper for i in self.items if i.own})


def _usual(ats: List[float]) -> Tuple[float, float]:
    """Where most papers lie (eight in ten of many): the lowest and the highest are mostly misread values, so they are
    left out, and never averaged in. All of them when there are fewer than five."""
    ordered = sorted(ats)
    out = math.ceil(0.1 * (len(ordered) - 1)) if len(ordered) >= 5 else 0
    return ordered[out], ordered[-1 - out]


def _spread(ats: List[float], middle: float) -> float:
    """The papers' own spread, which one absurd value does not move."""
    return _MAD * median(abs(at - middle) for at in ats)


class Comparison:
    """`rows`: the property's table, by value id; `verdict`: what a person said of a value, or None."""

    def __init__(self, rows: Dict[str, Dict[str, str]], verdict: Callable[[str], Optional[Verdict]], prop: Property):
        self.rows, self.verdict, self.prop, self.log = rows, verdict, prop, prop is not ENERGY
        self.floor = FLOOR_DECADES if self.log else FLOOR_EV
        self._keys: Dict[Tuple[str, str], str] = {}
        self._in: Dict[str, Key] = {}
        self._items: Dict[Key, Dict[str, Item]] = defaultdict(dict)
        self._places: Dict[str, Place] = {}
        for identity in rows:
            self._put(identity)
        for key in self._items:
            self._judge(key)

    # ------------------------------------------------------------------ what is asked of it
    def place(self, identity: str) -> Optional[Place]:
        """None when the value is compared with nothing (too few papers, not at room temperature, marked wrong)."""
        return self._places.get(identity)

    def far(self, identity: str) -> bool:
        place = self._places.get(identity)
        return place is not None and place.far

    def group_of(self, identity: str) -> Optional[Group]:
        key = self._in.get(identity)
        return self._group(key) if key is not None else None

    def group(self, key: Key) -> Optional[Group]:
        return self._group(key) if self._items.get(key) else None

    def groups(self, papers: int = 2) -> List[Group]:
        """The things at least that many papers measured, the most studied first."""
        found = [self._group(key) for key, items in self._items.items() if len(items) >= papers]
        return sorted((g for g in found if g.papers >= papers), key=lambda g: (-g.papers, g.name, g.key))

    def changed(self, identity: str) -> None:
        """A person checked a value, or took the check back: its group (and the one it left) is judged again."""
        before = self._in.pop(identity, None)
        if before is not None:
            self._items[before].pop(identity, None)
        self._places.pop(identity, None)
        self._put(identity)
        for key in {before, self._in.get(identity)} - {None}:
            self._judge(key)

    def summary(self, items: Iterable[Item]) -> Optional[Tuple[float, float, float]]:
        """(median, low, high) of the papers' own results, one per paper, in the property's unit; eight papers in ten
        lie between the two."""
        ats = list(self._per_paper(items).values())
        return tuple(self._unit(at) for at in (median(ats), *_usual(ats))) if ats else None

    def window(self, items: Iterable[Item]) -> Optional[Tuple[float, float]]:
        """The part of the scale worth drawing, around the median: a value misread as 288 eV lies outside it."""
        ats = list(self._per_paper(items).values())
        if not ats:
            return None
        middle = median(ats)
        room = max(4 * self.floor, 2 * SPREADS * _spread(ats, middle))
        return middle - room, middle + room

    # ------------------------------------------------------------------ how
    def _unit(self, at: float) -> float:
        return 10 ** at if self.log else at

    def _group(self, key: Key) -> Group:
        items = list(self._items[key].values())
        names = Counter(self._row(i.id).get("material_formula", "") for i in items)
        return Group(key, names.most_common(1)[0][0] if names else "", items)

    def _row(self, identity: str) -> Dict[str, str]:
        return apply(self.rows[identity], self.verdict(identity)) or self.rows[identity]

    def _put(self, identity: str) -> None:
        from SelectingTopMaterial.loader import polymorph
        row = apply(self.rows[identity], self.verdict(identity)) if identity in self.rows else None
        if row is None:  # marked wrong, or no longer there
            return
        try:
            value = float(row.get(self.prop.column, ""))
        except ValueError:
            return
        formula = row.get("material_formula", "")
        if not (0 < value < math.inf) or not formula or formula.upper() == "NONE" or \
                (self.log and not _at_room_temperature(row)):
            return
        key = (self._material(formula, row.get("composition", "")), row.get("mobile_ion", ""),
               row.get("transport_component", ""), row.get("data_origin", ""),
               row.get("energy_kind", "") if self.prop is ENERGY else "")
        self._in[identity] = key
        self._items[key][identity] = Item(identity, row.get("paper_id", ""), value, math.log10(value) if self.log else value,
                                          polymorph(row.get("structure", "")), "cited" not in row.get("attribution", "").lower())

    def _material(self, formula: str, composition: str) -> str:
        """The composition; a doped sample whose share is not stated has its parent's, and is not its parent."""
        known = self._keys.get((formula, composition))
        if known is None:
            from SelectingTopMaterial.loader import material_key
            doped = _DOPED.match(formula)
            known = material_key(formula, "" if composition.upper() == "NONE" else composition)[0]
            if doped:
                known += f" + {doped.group(1).strip()}"
            self._keys[(formula, composition)] = known
        return known

    @staticmethod
    def _per_paper(items: Iterable[Item]) -> Dict[str, float]:
        by_paper: Dict[str, List[float]] = defaultdict(list)
        for item in items:
            if item.own:
                by_paper[item.paper].append(item.at)
        return {paper: median(ats) for paper, ats in by_paper.items()}

    def _judge(self, key: Key) -> None:
        items = list(self._items[key].values())
        for item in items:
            self._places.pop(item.id, None)
        others: Dict[Tuple[str, str], Optional[tuple]] = {}
        per_phase: Dict[str, Dict[str, float]] = {}
        for item in items:
            if item.phase not in per_phase:  # a phase one of the two does not state may be the same
                per_phase[item.phase] = self._per_paper(i for i in items if not item.phase or i.phase in ("", item.phase))
            asked = (item.paper, item.phase)
            if asked not in others:
                ats = [at for paper, at in per_phase[item.phase].items() if paper != item.paper]
                others[asked] = None
                if len(ats) >= MIN_PAPERS:
                    middle = median(ats)
                    others[asked] = (len(ats), middle, *_usual(ats), max(self.floor, SPREADS * _spread(ats, middle)))
            if others[asked] is None:
                continue
            count, middle, low, high, limit = others[asked]
            distance = item.at - middle
            self._places[item.id] = Place(count, self._unit(middle), self._unit(low), self._unit(high), distance, limit,
                                          abs(distance) > limit)
