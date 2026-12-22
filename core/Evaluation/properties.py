# Evaluation/properties.py
"""Every property an extraction can be asked for — not only the four ion-transport quantities of about.PROPERTIES.

A workbook lists the values of every property chosen in the extraction settings (and of every one in the database),
and its Missed sheet offers each of them. The four of about.PROPERTIES keep their own tables, units and tolerances;
any other property (Ionic_Radius, Band_Gap, Space_Group, …) is read from properties.csv, in the unit the extraction
normalizes it to (LocalExtraction.normalizer: Å, eV, GPa, …), and compared within 1 % — or, for a property that is
text (a space group, a functional), as the same text.

A property is named in the workbook as the extraction's name in lower case: "ionic_radius" for Ionic_Radius."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .about import PROPERTIES

TEXT, COUNT = "string", ("count", "dimensionless")
RELATIVE_TOLERANCE = 0.01  # a property other than the four: the same value within 1 %


def _plain_key(name) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")


@lru_cache(maxsize=1)
def _aliases() -> Dict[str, str]:
    from LocalExtraction.config import PROPERTY_ALIASES
    return {_plain_key(alias): _plain_key(name) for alias, name in PROPERTY_ALIASES.items()}


def key(name) -> str:
    """The workbook's name of a property: "Ionic_Radius" → "ionic_radius" (the four are named so already); an older
    name of a property is its present one ("Migration_Barrier" → "activation_energy")."""
    plain = _plain_key(name)
    return _aliases().get(plain, plain)


@lru_cache(maxsize=1)
def _schema() -> Dict[str, Tuple[str, str]]:
    """key → (the extraction's name, its kind of value: 'energy', 'length', 'string', …), in the schema's order."""
    from LocalExtraction.config import SchemaConfig
    found: Dict[str, Tuple[str, str]] = {}
    for fields in SchemaConfig.SCHEMA.values():
        for name, (_pattern, what) in fields.items():
            found.setdefault(key(name), (name, what))
    return found


def kind(prop: str) -> str:
    """The kind of value of a property ('energy', 'length', 'string', …); '' when the schema does not know it."""
    return _schema().get(prop, ("", ""))[1]


def is_text(prop: str) -> bool:
    """A property whose value is a word, not a number (a space group, a functional, a software)."""
    return prop not in PROPERTIES and kind(prop) == TEXT


def unit_of(prop: str) -> str:
    """The unit the database holds a property in, as shown in the workbook ("" for a count, a ratio or a text)."""
    if prop in PROPERTIES:
        return PROPERTIES[prop][1]
    from LocalExtraction.normalizer import CANONICAL_UNITS
    what = kind(prop)
    if what == "percent":
        return "%"
    return _shown(CANONICAL_UNITS.get(what, ""))


def _shown(unit: str) -> str:
    return unit.replace("angstrom", "Å").replace("**", "").replace("kelvin", "K").replace("degree", "°")


def order(props: Iterable[str]) -> List[str]:
    """The properties, each once: the four first (as about.PROPERTIES lists them), then in the schema's order, then
    any other in the order given."""
    given = list(dict.fromkeys(p for p in props if p))
    schema = list(_schema())
    rank = {p: n for n, p in enumerate(list(PROPERTIES) + [s for s in schema if s not in PROPERTIES])}
    return sorted(given, key=lambda p: (rank.get(p, len(rank)), given.index(p)))


def wished(folder: Path) -> List[str]:
    """The properties chosen in the extraction settings of a results folder (every extraction run its manifest
    records), as workbook names; [] when it records none."""
    try:
        manifest = json.loads((Path(folder) / "run_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    runs = manifest.get("runs") if isinstance(manifest, dict) else None
    found: List[str] = []
    for run in runs if isinstance(runs, list) else []:
        settings = run.get("settings") if isinstance(run, dict) else None
        chosen = settings.get("properties") if isinstance(settings, dict) else None
        if isinstance(chosen, list):
            found += [key(p) for p in chosen if isinstance(p, str)]
    return list(dict.fromkeys(found))


def number_and_unit(text: str) -> Tuple[Optional[float], str]:
    """"0.53 angstrom" → (0.53, "angstrom"); "12.50 %" → (12.5, "%"); (None, "") when it starts with no number."""
    found = re.match(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*(.*)$", str(text or ""))
    if not found:
        return None, ""
    return float(found.group(1)), found.group(2).strip()


def to_database_unit(prop: str, value, unit: str = "") -> Tuple[Optional[object], str]:
    """A property other than the four, as the annotator wrote it, in the unit of the database: (number, "") — or,
    for a text property, (the text, "") — or (None, why not). No unit: the database's unit."""
    text = str(value if value is not None else "").strip()
    if is_text(prop):
        return (text, "") if text else (None, "no value")
    from LocalExtraction.normalizer import CANONICAL_UNITS, DataNormalizer
    from .compare import parse_number
    what = kind(prop) or "dimensionless"
    number = parse_number(text)
    if number is None:
        return None, f"“{value}” is not a number"
    if what in COUNT or what == "percent" or what not in CANONICAL_UNITS:
        return number, ""
    written = (unit or "").strip() or CANONICAL_UNITS[what]
    try:
        normalized = DataNormalizer._convert(number, written, what)
    except Exception:  # pint refuses the unit
        normalized = "NONE"
    converted, landed = number_and_unit(normalized)
    if landed != CANONICAL_UNITS[what]:  # the extraction keeps a unit of another dimension as it is: not this one
        converted = None
    if converted is None:
        return None, f"the unit “{unit}” is not known for {prop.replace('_', ' ')} (the database holds it in " \
                     f"{unit_of(prop) or 'no unit'})"
    return converted, ""


def same_text(a, b) -> bool:
    def plain(x) -> str:
        return re.sub(r"\s+", " ", str(x or "")).strip().casefold()
    return bool(plain(a)) and plain(a) == plain(b)


def same_number(a: float, b: float) -> bool:
    return abs(a - b) <= RELATIVE_TOLERANCE * abs(b) + 1e-12


def listed(databases: Sequence) -> List[str]:
    """The properties a workbook offers: the four, every one chosen in the extraction settings of its databases, and
    every one with values in them."""
    props = list(PROPERTIES)
    for database in databases:
        props += wished(database.folder)
        values = getattr(database, "values", None)
        if values is not None and len(values):
            props += list(values["property"].unique())
    return order(props)
