# Classification/totals.py
"""The summary of a classification (“📋 Summary…”, LocalExtraction/totals.py): the share of each family, drawn as a
ring — one for the known crystal families (NASICON, garnet, argyrodite …), one for the structure families (oxide,
sulfide, halide …). Each family with its materials, the papers they come from and its lowest activation energy.
Read from Classification/all_materials.csv, never changed.

A ring holds the largest families, each in a hue of its own (the eight of LocalExtraction/charts.py, told apart by
colour-blind readers too); the smaller ones are summed up as “Other families”, and the materials of no known crystal
family are a grey slice of their own — they belong to no family, so they are not given a family's colour."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Dict, List

from LocalExtraction.charts import HUES
from LocalExtraction.stats import number, rows
from LocalExtraction.totals import GOOD, MUTED, Item, Section

from .classify import NO_FAMILY

CRYSTAL, STRUCTURE = "Crystal families", "Structure families"
OTHERS = "Other families"
UNCLASSIFIED = "unclassified"
# The hues of the slices, in their fixed order (the state colours left out: a family is no state).
SLICE_HUES = [name for name in HUES if name not in ("good", "warning", "serious", "critical")]
# The smaller families together: a darker grey than that of the materials of no known crystal family, told apart.
OTHERS_GREY = "#7d8590"


def family_section(materials: List[Dict[str, str]], column: str, title: str, note: str) -> Section:
    """The ring of one axis: a slice per family (the largest first), the rest as “Other families”."""
    groups: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for row in materials:
        groups[(row.get(column) or "").strip() or UNCLASSIFIED].append(row)
    outside = {NO_FAMILY, UNCLASSIFIED}
    families = sorted((name for name in groups if name not in outside), key=lambda n: (-len(groups[n]), n.lower()))
    shown, rest = families[:len(SLICE_HUES)], families[len(SLICE_HUES):]
    items = [Item(name, len(groups[name]), GOOD, _about(groups[name]), SLICE_HUES[index])
             for index, name in enumerate(shown)]
    if rest:
        members = [row for name in rest for row in groups[name]]
        named = ", ".join(f"{name} {len(groups[name]):,}" for name in rest)
        items.append(Item(OTHERS, len(members), MUTED, f"{len(rest)} smaller families: {named}.", OTHERS_GREY))
    for name in (NO_FAMILY, UNCLASSIFIED):
        if groups.get(name):
            why = ("Of none of the known crystal families: a type named after a compound (LGPS-type, Li3YCl6-type …) "
                   "or no structure stated — their composition type is in all_materials.csv."
                   if name == NO_FAMILY else "No class could be given.")
            items.append(Item(name.capitalize(), len(groups[name]), MUTED, f"{why} {_about(groups[name])}", "grey"))
    return Section(title, "materials in all", items, note, donut=True)


def _about(members: List[Dict[str, str]]) -> str:
    """What a family holds: the papers its materials come from, and its lowest activation energy (whose)."""
    papers = {p.strip() for row in members for p in str(row.get("papers", "")).split(" | ") if p.strip()}
    said = f"From {len(papers):,} paper(s)" if papers else "No paper recorded"
    energies = [(value, row.get("material", "")) for row in members
                for value in [number(row.get("Ea_min_eV"))] if value is not None]
    if energies:
        value, material = min(energies)
        said += f" · lowest activation energy {value:.3g} eV ({material})"
    return said + "."


def classification_sections(folder: Path) -> List[Section]:
    """The summary of a classification folder: the crystal families, then the structure families. Empty sections
    when it holds no classification yet."""
    folder = Path(folder)
    materials = rows(folder / "all_materials.csv")
    source = f"From {folder / 'all_materials.csv'}"
    return [family_section(materials, "crystal_structure", CRYSTAL,
                           f"The known crystal family of each material. {source}."),
            family_section(materials, "structure_family", STRUCTURE,
                           f"The family of compounds of each material, after its anions. {source}.")]
