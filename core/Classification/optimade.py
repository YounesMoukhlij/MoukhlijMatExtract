# Classification/optimade.py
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
cache of the check (`optimade` in .materials_project_cache.json.gz)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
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
    """The databases of PROVIDERS, asked through the polite client, with every answer kept in `cache` (a dict, saved
    with the check's cache by `save`)."""

    def __init__(self, client, cache: dict, save: Optional[Callable[[], None]] = None,
                 providers: Optional[Dict[str, Tuple[str, str]]] = None):
        self.client, self.save = client, save or (lambda: None)
        self.providers = dict(PROVIDERS if providers is None else providers)
        self.cache = cache.setdefault("optimade", {})
        self.down: Dict[str, str] = {}  # the databases that did not answer: why
        self.asked = 0

    def entries(self, provider: str, system: str) -> List[dict]:
        """The entries of `provider` of exactly the elements of `system` ("La-Li-O-Zr")."""
        known = self.cache.setdefault(provider, {})
        record = known.get(system)
        if record is not None:
            return record.get("entries", [])
        if provider in self.down:
            return []
        base = self.providers[provider][0]
        elements = system.split("-")
        query = (f'elements HAS ALL {",".join(chr(34) + e + chr(34) for e in elements)} '
                 f'AND nelements={len(elements)}')
        url, params, found = f"{base}/structures", {"filter": query, "response_fields": FIELDS,
                                                     "page_limit": PAGE_LIMIT}, []
        try:
            for _ in range(MAX_PAGES):
                self.asked += 1
                data = self.client.get_json(url, params=params, timeout=TIMEOUT) or {}
                found.extend(data.get("data") or [])
                following = ((data.get("links") or {}).get("next"))
                if isinstance(following, dict):
                    following = following.get("href")
                if not following:
                    break
                url, params = following, None
        except Exception as error:  # the site down, too slow, refusing: said once, not asked again in this check
            self.down[provider] = f"{type(error).__name__}: {error}"
            logging.warning(f"{provider} (OPTIMADE) did not answer — {self.down[provider]}: left for this check.")
            return []
        known[system] = {"asked": datetime.now(timezone.utc).isoformat(timespec="seconds"), "entries": found}
        return found

    def identify(self, compositions: Dict[str, Dict[str, float]], families,
                 progress: Optional[Callable[[int, int], None]] = None) -> Dict[str, "object"]:
        """key → Verdict, for the compositions an entry of these databases is near enough to."""
        from .materials_project import hosts
        out: Dict[str, object] = {}
        keys = list(compositions)
        for index, key in enumerate(keys):
            amounts = compositions[key]
            systems = [("-".join(sorted(amounts)), amounts), *hosts(amounts)]
            seen = set()
            for system, merged in systems:
                if system in seen:
                    continue
                seen.add(system)
                verdict = self._judge(system, merged, families)
                if verdict is not None:
                    out[key] = verdict
                    if verdict.family:
                        break
            if progress and (index % 10 == 0 or index == len(keys) - 1):
                progress(index + 1, len(keys))
            if index % 50 == 49:
                self.save()
        self.save()
        return out

    def _judge(self, system: str, composition: Dict[str, float], families):
        from .materials_project import AMBIGUOUS, OTHER_TYPE, Verdict, distance
        for provider, (_, page) in self.providers.items():
            near: List[Tuple[float, dict]] = []
            for entry in self.entries(provider, system):
                amounts = composition_of(entry)
                far = distance(composition, amounts) if amounts else None
                if far is not None:
                    near.append((far, entry))
            if not near:
                continue
            near.sort(key=lambda item: item[0])
            matched: Dict[str, Tuple[str, dict]] = {}
            for _, entry in near[:5]:  # the nearest few: one entry alone may be badly refined
                structure = structure_of(entry)
                if structure is None:
                    continue
                for family, like in families.match(structure).items():
                    matched.setdefault(family, (like, entry))
            entry = near[0][1]
            attributes = entry.get("attributes", entry)
            formula = attributes.get("chemical_formula_descriptive") or attributes.get("chemical_formula_reduced", "")
            identifier = str(entry.get("id", ""))
            verdict = Verdict(mp_id=identifier, source=provider, parent=formula,
                              url=page.format(id=identifier) if identifier else "")
            if len(matched) == 1:
                family, (like, chosen) = next(iter(matched.items()))
                identifier = str(chosen.get("id", ""))
                verdict.family, verdict.like, verdict.mp_id = family, like, identifier
                verdict.url = page.format(id=identifier) if identifier else ""
                return verdict
            verdict.why = AMBIGUOUS if matched else OTHER_TYPE
            return verdict
        return None
