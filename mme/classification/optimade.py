# mme/classification/optimade.py
"""The other structure databases, asked through OPTIMADE — the query standard most of them serve
(https://www.optimade.org) — for what Materials Project left without a family (materials_project.py).

Only databases of measured structures are asked by default: COD, the Crystallography Open Database (free, no key),
which also holds the refined structures of doped compositions, their sites partly occupied. A computed structure alone
is no evidence of a family, as in materials_project.py; a database of OPTIMADE is added to PROVIDERS by its name and
the address of its OPTIMADE service.

For each composition: the entries of COD of exactly its elements (then of its parent's: materials_project.hosts), the
nearest within the room materials_project.ROOM allows, and the family its structure matches — each site taken as the
element that fills most of it. A family is given when the entries of that composition match one family only.

A database that does not answer is said in the log and left for the rest of the check; what was asked is kept in the
cache of the check (`optimade` in .materials_project_cache.json.gz). The licensed databases and your own CIF files are
asked beside it: sources.py."""

from __future__ import annotations

import logging
from typing import Callable, Dict, List, Optional, Tuple

PROVIDERS: Dict[str, Tuple[str, str]] = {
    # name → (the address of its OPTIMADE service, the page of an entry: {id})
    "COD": ("https://www.crystallography.net/cod/optimade/v1", "https://www.crystallography.net/cod/{id}.html"),
}
FIELDS = ("chemical_formula_reduced,chemical_formula_descriptive,lattice_vectors,cartesian_site_positions,"
          "species_at_sites,species,nelements")
PAGE_LIMIT = 100
MAX_PAGES = 3      # per chemical system: the nearest compositions are among the first hundreds
TIMEOUT = 60.0


def composition_of(entry: dict) -> Optional[Dict[str, float]]:
    """The composition of an OPTIMADE entry, each site counted by how much of it each element fills; its reduced
    formula when it has no sites."""
    attributes = entry.get("attributes", entry)
    species = {s.get("name"): s for s in attributes.get("species") or []}
    amounts: Dict[str, float] = {}
    for name in attributes.get("species_at_sites") or []:
        kind = species.get(name) or {"chemical_symbols": [name], "concentration": [1.0]}
        for symbol, share in zip(kind.get("chemical_symbols") or [], kind.get("concentration") or [1.0]):
            if symbol not in ("vacancy", "X"):
                amounts[symbol] = amounts.get(symbol, 0.0) + float(share)
    if amounts:
        return amounts
    from .materials_project import fractional
    return fractional(attributes.get("chemical_formula_reduced") or "")


def structure_of(entry: dict):
    """The pymatgen Structure of an OPTIMADE entry, each site the element that fills most of it (two sites at one
    place, as a partly occupied site is often written: the fuller kept). None when it has no sites."""
    from pymatgen.core import Lattice, Structure
    attributes = entry.get("attributes", entry)
    vectors, positions = attributes.get("lattice_vectors"), attributes.get("cartesian_site_positions")
    names = attributes.get("species_at_sites")
    if not vectors or not positions or not names or len(positions) != len(names):
        return None
    species = {s.get("name"): s for s in attributes.get("species") or []}
    sites = []
    for name, position in zip(names, positions):
        kind = species.get(name) or {"chemical_symbols": [name], "concentration": [1.0]}
        pairs = [(float(c), s) for s, c in zip(kind.get("chemical_symbols") or [], kind.get("concentration") or [1.0])
                 if s not in ("vacancy", "X")]
        if pairs:
            share, symbol = max(pairs)
            sites.append((share, symbol, position))
    if not sites:
        return None
    sites.sort(key=lambda site: -site[0])
    try:
        structure = Structure(Lattice(vectors), [s for _, s, _ in sites], [p for _, _, p in sites],
                              coords_are_cartesian=True)
        structure.merge_sites(tol=0.5, mode="delete")
    except Exception as error:  # a cell pymatgen cannot build
        logging.debug(f"OPTIMADE entry {entry.get('id')}: no structure ({error})")
        return None
    return structure


class Others:
    """The databases of PROVIDERS alone (sources.Optimade), as sources.Sources asks them: kept for what asks
    OPTIMADE only. `cache`: a dict, saved with the check's cache by `save`."""

    def __init__(self, client, cache: dict, save: Optional[Callable[[], None]] = None,
                 providers: Optional[Dict[str, Tuple[str, str]]] = None):
        from .sources import Optimade, Sources
        chosen = PROVIDERS if providers is None else providers
        self.by_name = {name: Optimade(cache, client, name, base, page) for name, (base, page) in chosen.items()}
        self.sources = Sources(list(self.by_name.values()), save)

    @property
    def down(self) -> Dict[str, str]:
        return self.sources.down

    @property
    def asked(self) -> int:
        return sum(source.asked for source in self.by_name.values())

    def entries(self, provider: str, system: str) -> List[dict]:
        """The raw OPTIMADE entries of `provider` of exactly the elements of `system` ("La-Li-O-Zr")."""
        source = self.by_name[provider]
        if source.down:
            return []
        try:
            return source.raw(system)
        except Exception as error:  # the site down, too slow, refusing: said once, not asked again in this check
            source.down = f"{type(error).__name__}: {error}"
            logging.warning(f"{provider} (OPTIMADE) did not answer — {source.down}: left for this check.")
            return []

    def identify(self, compositions, families, progress=None):
        return self.sources.identify(compositions, families, progress)
