# mme/classification/stats.py
"""The statistics of a classification, as charts (mme/extraction/stats.py): the share of each crystal family and
structure family as rings (grouped as the 📋 Summary groups them: mme/classification/totals.py), the materials of each
crystal-structure type and structure family, and the activation energy each family reaches. Read from Classification/all_materials.csv,
never changed."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

from mme.extraction.stats import Chart, number, ordered, rows


def classification_charts(folder: Path) -> List[Chart]:
    """The charts of a classification folder; [] when it holds no classification yet."""
    folder = Path(folder)
    materials = rows(folder / "all_materials.csv")
    if not materials:
        return []
    note = f"From the classification ({folder / 'all_materials.csv'})"
    charts: List[Chart] = [_ring(materials, column, title, key, note)
                           for key, column, title in (("crystal-families-share", "crystal_structure", "crystal family"),
                                                      ("structure-families-share", "structure_family",
                                                       "structure family"))]
    for key, column, name in (("crystal-structures", "crystal_structure", "crystal-structure type"),
                              ("structure-families", "structure_family", "structure family")):
        counts = Counter((r.get(column) or "").strip() or "unclassified" for r in materials)
        labels, values = ordered(counts, top=14)
        if values:
            charts.append(Chart(key, f"{labels[0]}: the largest {name} ({values[0]:,.0f} of {len(materials):,} "
                                     "materials)", "barh", labels, values, unit="materials", accent=0, note=note))
    energies: Dict[str, List[float]] = defaultdict(list)
    for r in materials:
        energy = number(r.get("Ea_median_eV"))
        if energy is not None:
            energies[(r.get("structure_family") or "").strip() or "unclassified"].append(energy)
    families = sorted((statistics.median(v), f, len(v)) for f, v in energies.items() if len(v) >= 3)
    if families:
        charts.append(Chart("family-energies", f"{families[0][1]} has the lowest median activation energy "
                                               f"({families[0][0]:.2f} eV over {families[0][2]} materials)",
                            "barh", [f"{f} ({n})" for _, f, n in families], [e for e, _, _ in families],
                            unit="median activation energy of its materials (eV)", accent=0,
                            note=note + "; families with 3 materials or more, (n) = materials"))
    return charts


def _ring(materials: List[Dict[str, str]], column: str, name: str, key: str, note: str) -> Chart:
    """The share of each family of an axis as a ring: the slices of the Summary (the largest families in a hue each,
    the smaller ones together, no known crystal family grey); its title says the largest family's share — and, when
    the materials of no known crystal family outnumber every family, how many they are."""
    from .totals import SLICE_HUES, family_section
    section = family_section(materials, column, name, "")
    families = [item for item in section.items if item.colour in SLICE_HUES]
    outside = [item for item in section.items if item.label not in {f.label for f in families} and
               item.label != "Other families"]
    total = section.total
    lead = families[0] if families else None
    title = (f"{lead.label}: the largest {name} ({100 * lead.count / total:.0f} % of {total:,} materials)"
             if lead else f"No {name} among {total:,} materials")
    if lead and outside and outside[0].count > lead.count:
        title = (f"{100 * outside[0].count / total:.0f} % of {total:,} materials are of {outside[0].label.lower()}; "
                 f"{lead.label} leads the families ({100 * lead.count / total:.0f} %)")
    return Chart(key, title, "donut", [item.label for item in section.items],
                 [float(item.count) for item in section.items], unit="materials", note=note,
                 colours=[item.colour or "grey" for item in section.items])
