# SelectingTopMaterial/stats.py
"""The statistics of a ranking, as charts (LocalExtraction/stats.py): for each mobile ion and transport component (Li+
bulk, Li+ total, Na+ total, …), how many materials fall in each class, the best materials, and how much evidence each
rank rests on. Read from the ranking's results folder (results/<ion>/<component>/all_materials.csv), never changed — a ranking by
activation energy (the lowest first) or by ionic conductivity (results_ionic_conductivity/, the highest first)."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

from LocalExtraction.stats import Chart, number, rows, share

COMPONENTS = (("bulk", "bulk"), ("grain_boundary", "grain boundary"), ("total", "total"))
_TIERS = (("A", "A · 3+ values, 2+ papers"), ("B", "B · 2+ values"), ("C", "C · a single value"))


def ranking_charts(results: Path) -> List[Chart]:
    """The charts of a ranking's results folder; [] when it holds no ranking yet."""
    from LocalExtraction.species import ION_ORDER, ion_folder
    results = Path(results)
    charts: List[Chart] = []
    places = [(f"{ion_folder(ion)}/{key}", f"{ion} {name}") for ion in ION_ORDER for key, name in COMPONENTS]
    places += [(key, name) for key, name in COMPONENTS]  # a ranking of earlier versions: every ion at once
    for key, name in places:
        materials = rows(results / key / "all_materials.csv")
        if not materials:
            continue
        note = f"From the ranking, {name} component ({results / key / 'all_materials.csv'})"
        key = key.replace("/", "-")
        conductivity = "ionic_conductivity_S_cm" in materials[0]
        column = "ionic_conductivity_S_cm" if conductivity else "activation_energy_eV"
        energies: Dict[str, List[float]] = defaultdict(list)
        for r in materials:
            energy = number(r.get(column))
            if energy is not None:
                energies[r.get("class") or "?"].append(energy)
        # The best class first: the lowest energies, the highest conductivities.
        classes = sorted(energies, key=lambda c: statistics.median(energies[c]), reverse=conductivity)
        counts = [float(len(energies[c])) for c in classes]
        if classes:
            charts.append(Chart(f"classes-{key}", f"{counts[0]:,.0f} of {len(materials):,} materials are "
                                                  f"{classes[0].lower()} ({name}, {share(counts[0], len(materials))})",
                                "bar", classes, counts, unit="materials", accent=0, note=note))
        best = sorted(((e, r.get("material") or "?") for r in materials
                       for e in [number(r.get(column))] if e is not None), reverse=conductivity)[:15]
        if best and conductivity:
            charts.append(Chart(f"best-{key}", f"{best[0][1]} has the highest {name} ionic conductivity "
                                               f"({best[0][0]:.1e} S/cm)",
                                "barh", [m for _, m in best], [e * 1000 for e, _ in best],
                                unit="ionic conductivity at room temperature (mS/cm)", accent=0,
                                note=note + "; the 15 highest"))
        elif best:
            charts.append(Chart(f"best-{key}", f"{best[0][1]} has the lowest {name} activation energy "
                                               f"({best[0][0]:.2f} eV)",
                                "barh", [m for _, m in best], [e for e, _ in best], unit="activation energy (eV)",
                                accent=0, note=note + "; the 15 lowest"))
        tiers = Counter(r.get("evidence") or "?" for r in materials)
        if any(tiers.get(t) for t, _ in _TIERS):
            values = [float(tiers.get(t, 0)) for t, _ in _TIERS]
            charts.append(Chart(f"evidence-{key}", f"{share(values[2], len(materials))} of the {name} ranks rest on "
                                                   "a single value", "bar", [label for _, label in _TIERS], values,
                                unit="materials", accent=2, note=note + " (evidence)"))
    return charts
