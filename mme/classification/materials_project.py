# mme/classification/materials_project.py
"""The crystal family of each material from its experimentally observed structure in Materials Project — a check
beside the classification, never in place of it: the family the papers give stays in `crystal_structure`, this one
goes to columns of its own (`mp_family`, `mp_check`, `mp_id`, `mp_space_group`, `icsd_ids`) and to
materials_project.csv.

    mme-classify --materials-project          # after the classification; needs MP_API_KEY (free)

For each material with a plain whole-number formula (a doped or non-stoichiometric composition has no entry):

  1. its entries in Materials Project, matched by reduced composition; only those matched to a measured structure
     of the ICSD are kept (`theoretical` false) — a structure computed alone is no evidence of a family;
  2. the most stable of them is compared, with pymatgen's StructureMatcher at its default tolerances, with the
     reference structures of each family (REFERENCES: canonical compounds, each pinned by its formula and the space
     group of the right polymorph). What is compared is the arrangement, not the chemistry: every mobile cation
     (Li, Na, K, Rb, Cs, Ag, Cu) is one stand-in, every anion another, and every other cation one of three by its coordination (tetrahedral,
     octahedral, larger: CrystalNN) — so SrTiO3 and LaAlO3 match, and corundum (Fe2O3) does not pass for a
     perovskite, nor a wolframite or a rutile for a fluorite;
  3. a family is given only when exactly one family matches, and no other observed polymorph within 0.03 eV/atom is
     of another family (ZnSe, CdS: zinc blende and wurtzite alike — no family).

Measured on the materials whose family the papers state, it agreed for 117 of 128 materials; of the 11 others, 10
were mistakes of the classification (garnet silicates taken for NASICON, perovskites for garnets …) that it found. It
answers for few materials: most compositions of the literature are doped, and many compounds are of no family here.

A composition with no observed entry of its own — doped, non-stoichiometric — takes the family of its parent compound:
its dopants are set aside (each to the main element of its site: hosts), and the nearest observed compound of the
elements left is judged as above (Li6.4La3Zr1.4Ta0.6O12 → Li7La3Zr2O12, a garnet). What Materials Project leaves
without a family is then looked up in COD, through OPTIMADE (optimade.py).

The families found classify the materials their papers give none (database.classify, basis "observed structure …"),
and so go into the class folders, the ranking of a class and the ML export; a family the papers give is kept.

What was asked is kept in .materials_project_cache.json.gz in the classification folder: a second run asks nothing
again (entries older than CACHE_DAYS are asked again)."""

from __future__ import annotations

import csv
import gzip
import json
import logging
import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from mme.extraction import safefile
from .about import UNCLASSIFIED
from .classify import _ANIONS, _MOBILE, BY_FEW_PAPERS, NO_FAMILY, OF_NO_FAMILY  # the mobile cations and the anions, counted as classify.py does

STATES = ("amorphous", "glass-ceramic")  # what the papers may state in place of a structure

BASE = "https://api.materialsproject.org/materials/summary/"
PAGE = "https://next-gen.materialsproject.org/materials/"
KEY = "MP_API_KEY"
FIELDS = "material_id,formula_pretty,energy_above_hull,symmetry,theoretical,database_IDs"
FILE = "materials_project.csv"
CACHE = ".materials_project_cache.json.gz"
CACHE_DAYS = 180
WINDOW_EV = 0.03  # eV/atom: an observed polymorph this close to the most stable one is as likely the paper's
BATCH_FORMULAS, BATCH_IDS = 40, 25
SAVE_EVERY = 10  # requests of entries between two saves of the cache
BATCH_SYSTEMS = 10

# What the check says of a material (`mp_check`).
AGREES = "agrees"
DIFFERS = "differs: check it"
MP_ONLY = "found by the structure databases only"  # the papers give no family; Materials Project or COD does
STATED_STATE = "the papers state no crystal structure; Materials Project has a crystalline one"
OTHER_TYPE = "its observed structure is of none of the families"
AMBIGUOUS = "observed polymorphs of several families"
NO_ENTRY = "no observed structure in Materials Project"
NOT_LOOKED_UP = "doped, non-stoichiometric or no plain formula: not looked up"
NOT_ASKED = "not asked"
WITH_FAMILY = (AGREES, DIFFERS, MP_ONLY, STATED_STATE)  # the checks of a material that has a family in Materials Project
ADDED_COLUMNS = ("mp_family", "mp_check", "mp_id", "mp_space_group", "icsd_ids", "mp_structure_type")
COLUMNS = ("material", "material_key", "formula", "crystal_structure", "mp_family", "mp_check", "mp_like", "mp_id",
           "mp_url", "mp_space_group", "icsd_ids", "energy_above_hull_eV", "rivals", "parent", "source",
           "structure_type")
# A family found here goes into the classification for a material its papers give none (database.classify): its
# basis starts with this, and a doped variant of it takes it as it takes any family of its analogues.
OBSERVED = "observed structure"
MP_SOURCE = "Materials Project"

# The reference structures of each family: (formula, the space groups of the right polymorph). The entry of
# Materials Project of that composition and one of those space groups — measured if there is one, else the most
# stable computed one (Li6PS5Cl and Li3OCl are disordered: only their ordered models are computed) — is taken.
REFERENCES: Dict[str, List[Tuple[str, str]]] = {
    "garnet": [("Ca3Al2(SiO4)3", "Ia-3d"), ("Y3Al5O12", "Ia-3d"), ("Li5La3Ta2O12", "Ia-3d I4_1/acd"),
               ("Li7La3Zr2O12", "I4_1/acd Ia-3d"), ("Li3Nd3Te2O12", "Ia-3d"), ("Li5La3Nb2O12", "Ia-3d I4_1/acd"),
               ("Gd3Ga5O12", "Ia-3d")],
    "NASICON": [("LiTi2(PO4)3", "R-3c"), ("NaZr2(PO4)3", "R-3c"), ("Na3Zr2Si2PO12", "C2/c R-3c"),
                ("LiGe2(PO4)3", "R-3c"), ("Na3V2(PO4)3", "R-3c C2/c"), ("LiZr2(PO4)3", "R-3c C2/c"),
                ("NaTi2(PO4)3", "R-3c"), ("Na4Zr2(SiO4)3", "R-3c"), ("Nb2(PO4)3", "R-3c")],
    "perovskite": [("SrTiO3", "Pm-3m"), ("CaTiO3", "Pnma"), ("BaTiO3", "P4mm R3m Pm-3m Amm2"), ("LaAlO3", "R-3c"),
                   ("KNbO3", "Amm2 R3m P4mm Pm-3m"), ("NaNbO3", "Pbcm Pnma R3c"), ("KMgF3", "Pm-3m"),
                   ("LaGaO3", "Pnma"), ("GdFeO3", "Pnma"), ("CsPbI3", "Pm-3m Pnma")],
    "anti-perovskite": [("Li3OCl", "Pm-3m"), ("Li3OBr", "Pm-3m"), ("Na3OCl", "Pm-3m"), ("Na3OBr", "Pm-3m")],
    "spinel": [("MgAl2O4", "Fd-3m"), ("LiMn2O4", "Fd-3m"), ("LiTi2O4", "Fd-3m"), ("ZnAl2O4", "Fd-3m"),
               ("Co3O4", "Fd-3m"), ("Fe3O4", "Fd-3m"), ("Li4Ti5O12", "Fd-3m C2/m P4_332"), ("MgCr2O4", "Fd-3m")],
    "olivine": [("LiFePO4", "Pnma"), ("Mg2SiO4", "Pnma"), ("LiMnPO4", "Pnma"), ("LiCoPO4", "Pnma"),
                ("Fe2SiO4", "Pnma"), ("LiNiPO4", "Pnma")],
    "rock-salt": [("NaCl", "Fm-3m"), ("MgO", "Fm-3m"), ("LiF", "Fm-3m"), ("LiCl", "Fm-3m"), ("NiO", "Fm-3m R-3m"),
                  ("KCl", "Fm-3m"), ("LiBr", "Fm-3m"), ("CaO", "Fm-3m")],
    "fluorite": [("CaF2", "Fm-3m"), ("CeO2", "Fm-3m"), ("SrF2", "Fm-3m"), ("BaF2", "Fm-3m"), ("UO2", "Fm-3m"),
                 ("ThO2", "Fm-3m"), ("ZrO2", "Fm-3m"), ("HfO2", "Fm-3m")],
    "anti-fluorite": [("Li2O", "Fm-3m"), ("Li2S", "Fm-3m"), ("Na2S", "Fm-3m"), ("Na2O", "Fm-3m"),
                      ("Li2Se", "Fm-3m"), ("K2O", "Fm-3m")],
    "zinc-blende": [("ZnS", "F-43m"), ("GaAs", "F-43m"), ("CuCl", "F-43m"), ("CdTe", "F-43m"), ("AlP", "F-43m")],
    "wurtzite": [("ZnO", "P6_3mc"), ("GaN", "P6_3mc"), ("AlN", "P6_3mc"), ("CdS", "P6_3mc"), ("ZnS", "P6_3mc")],
    "argyrodite": [("Li6PS5Cl", "F-43m"), ("Li6PS5Br", "F-43m"), ("Li6PS5I", "F-43m"), ("Li7PS6", "F-43m Pna2_1"),
                   ("Ag8GeS6", "Pna2_1"), ("Li7PSe6", "F-43m Pna2_1")],
    "LISICON": [("Li3PO4", "Pnma Pmn2_1"), ("Li14Zn(GeO4)4", "Pnma"), ("Li4GeO4", "Cmcm Pnma"),
                ("Li3VO4", "Pmn2_1 Pnma"), ("Li3AsO4", "Pmn2_1 Pnma")],
    "thio-LISICON": [("Li3PS4", "Pnma Pmn2_1"), ("Li4GeS4", "Pnma"), ("Li4SnS4", "Pnma"), ("Li3AsS4", "Pmn2_1 Pnma")],
    "tavorite": [("LiFeSO4F", "P-1"), ("LiVPO4F", "P-1 C2/c"), ("LiAlPO4F", "P-1"), ("LiFePO4OH", "P-1"),
                 ("LiVPO4O", "P-1")],
    "layered": [("LiCoO2", "R-3m"), ("LiNiO2", "R-3m C2/m"), ("NaCoO2", "P6_3/mmc R-3m"), ("NaFeO2", "R-3m"),
                ("LiCrO2", "R-3m"), ("LiVO2", "R-3m"), ("NaCrO2", "R-3m"), ("LiTiS2", "P-3m1"),
                ("Li2MnO3", "C2/m"), ("NiO2", "R-3m"), ("TiS2", "P-3m1"), ("MoS2", "P6_3/mmc R3m"),
                ("SnS2", "P-3m1")],
    # The solid electrolytes. LGPS and the Li3MX6 halides are disordered: only their ordered models are computed.
    "LGPS-type": [("Li10GeP2S12", "P4_2mc"), ("Li10SnP2S12", "P4_2mc"), ("Li10SiP2S12", "P4_2mc")],
    "Na3PS4-type": [("Na3PS4", "P-42_1c I-43m"), ("Na3SbS4", "I-43m P-42_1c")],
    "Li3MX6-type": [("Li3InCl6", "C2/m C2"), ("Li3ScCl6", "C2/m C2"), ("Li3ErCl6", "P-3m1 P321"),
                    ("Li3YBr6", "C2/m C2/c")],
    "beta-alumina": [("NaAl11O17", "P6_3/mmc"), ("KAl11O17", "P6_3/mmc")],
    "Li3N-type": [("Li3N", "P6/mmm")],
    "pyrochlore": [("Y2Ti2O7", "Fd-3m"), ("La2Zr2O7", "Fd-3m")],
    "apatite": [("Ca5(PO4)3F", "P6_3/m"), ("Ca5(PO4)3Cl", "P6_3/m")],
    "melilite": [("Ca2MgSi2O7", "P-42_1m")],
    "brownmillerite": [("Ca2Fe2O5", "Pnma"), ("Ba2In2O5", "Ima2"), ("Sr2Fe2O5", "Ima2 Pbcm")],
    "Ruddlesden-Popper": [("Sr2TiO4", "I4/mmm"), ("K2NiF4", "I4/mmm"), ("La2NiO4", "I4/mmm Cmce P4_2/ncm"),
                          ("La2CuO4", "I4/mmm Cmce"), ("Sr3Ti2O7", "I4/mmm")],
    "tysonite": [("LaF3", "P-3c1"), ("CeF3", "P-3c1"), ("NdF3", "P-3c1")],
    # The cathodes (and the layered, spinel, olivine, tavorite and NASICON compounds above).
    "alluaudite": [("NaCdIn2(PO4)3", "C2/c")],
    "hollandite": [("K2Mn8O16", "I4/m"), ("MnO2", "I4/m")],
    "Chevrel": [("Mo3S4", "R-3"), ("PbMo6S8", "R-3")],
    "pyrite": [("FeS2", "Pa-3")],
    # The anodes (and the spinel Li4Ti5O12, the layered sulfides above).
    "rutile": [("TiO2", "P4_2/mnm"), ("SnO2", "P4_2/mnm"), ("MnO2", "P4_2/mnm")],
    "anatase": [("TiO2", "I4_1/amd")],
    "Wadsley-Roth": [("Nb12O29", "Cmcm"), ("Nb12WO33", "C2"), ("PNb9O25", "I-4"), ("TiNb2O7", "C2/m Cm")],
    "corundum": [("Al2O3", "R-3c"), ("Fe2O3", "R-3c"), ("Cr2O3", "R-3c")],
}
# A family that holds some kinds of anion only: LISICON is an oxide, thio-LISICON a sulfide or selenide.
FAMILY_ANIONS = {"LISICON": {"O"}, "thio-LISICON": {"S", "Se"}, "LGPS-type": {"S", "Se"}, "Na3PS4-type": {"S", "Se"},
                 "Li3MX6-type": {"Cl", "Br", "I"}, "tysonite": {"F"}, "Chevrel": {"S", "Se", "Te"}}
_STAND_IN = {"tet": "Si", "oct": "Al", "big": "Ca"}
_PLAIN = re.compile(r"(?:[A-Z][a-z]?(?:\d+(?:\.\d+)?)?|[()\[\]](?:\d+(?:\.\d+)?)?)+")


def whole_formula(material: str) -> Optional[str]:
    """The reduced formula of a compound written with whole numbers ("Li12P2S10Cl2" → "Li6PS5Cl"); None for a doped
    or non-stoichiometric composition, an element, a name or a mixture."""
    text = "".join(str(material or "").split())
    if not _PLAIN.fullmatch(text):
        return None
    try:
        from pymatgen.core import Composition, Element
        if not all(Element.is_valid_symbol(s) for s in re.findall(r"[A-Z][a-z]?", text)):
            return None
        composition = Composition(text)
    except Exception:  # pymatgen raises several kinds for a text that is not a formula
        return None
    if composition.num_atoms == 0 or len(composition.elements) < 2 \
            or any(abs(v - round(v)) > 1e-6 for v in composition.values()):
        return None
    return composition.reduced_formula


def _canonical(formula: str) -> str:
    from pymatgen.core import Composition
    return Composition(formula).reduced_formula


# ---------------------------------------------------------------------------------------------------- asking
class Lookup:
    """Materials Project, asked through the polite client (spaced, retried), with every answer kept in the cache."""

    def __init__(self, client, key: str, cache_path: Optional[Path] = None):
        self.client, self.key = client, key
        self.cache_path = Path(cache_path) if cache_path else None
        self.cache = {"summaries": {}, "structures": {}}
        if self.cache_path and self.cache_path.exists():
            try:
                with gzip.open(self.cache_path, "rt", encoding="utf-8") as f:
                    self.cache.update(json.load(f))
            except (OSError, ValueError) as error:
                logging.info(f"The Materials Project cache {self.cache_path} could not be read ({error}): asked again.")
        self.asked = 0

    def save(self) -> None:
        if not self.cache_path:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        part = self.cache_path.with_name(self.cache_path.name + ".part")
        with gzip.open(part, "wt", encoding="utf-8") as f:
            json.dump(self.cache, f)
        safefile.replace(part, self.cache_path)

    def _get(self, params: Dict[str, str]) -> List[dict]:
        self.asked += 1
        data = self.client.get_json(BASE, params=params, headers={"X-API-KEY": self.key})
        return (data or {}).get("data") or []

    @staticmethod
    def _fresh(record: dict) -> bool:
        try:
            when = datetime.fromisoformat(record["asked"])
        except (KeyError, ValueError):
            return False
        return (datetime.now(timezone.utc) - when).days < CACHE_DAYS

    def summaries(self, formulas: Iterable[str],
                  progress: Optional[Callable[[int, int], None]] = None) -> Dict[str, List[dict]]:
        """The entries of each composition (by reduced formula)."""
        wanted = list(dict.fromkeys(_canonical(f) for f in formulas))
        known = self.cache["summaries"]
        todo = [f for f in wanted if not (f in known and self._fresh(known[f]))]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for start in range(0, len(todo), BATCH_FORMULAS):
            chunk = todo[start:start + BATCH_FORMULAS]
            found: Dict[str, List[dict]] = {f: [] for f in chunk}
            for entry in self._get({"formula": ",".join(chunk), "_fields": FIELDS, "_limit": 1000}):
                name = _canonical(entry.get("formula_pretty") or "")
                if name in found:
                    found[name].append(entry)
            for name, entries in found.items():
                known[name] = {"asked": now, "entries": entries}
            if (start // BATCH_FORMULAS) % SAVE_EVERY == SAVE_EVERY - 1:
                self.save()  # a check stopped half-way (the window closed) keeps what it was told
            if progress:
                progress(min(start + BATCH_FORMULAS, len(todo)), len(todo))
        return {f: known.get(f, {}).get("entries", []) for f in wanted}

    def systems(self, systems: Iterable[str],
                progress: Optional[Callable[[int, int], None]] = None) -> Dict[str, List[dict]]:
        """Every entry of each chemical system ("La-Li-O-Zr": the compounds of exactly these elements)."""
        known = self.cache.setdefault("systems", {})
        wanted = list(dict.fromkeys(systems))
        todo = [s for s in wanted if not (s in known and self._fresh(known[s]))]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for start in range(0, len(todo), BATCH_SYSTEMS):
            chunk = todo[start:start + BATCH_SYSTEMS]
            found: Dict[str, List[dict]] = {name: [] for name in chunk}
            for entry in self._get({"chemsys": ",".join(chunk), "_fields": FIELDS + ",chemsys", "_limit": 1000}):
                name = "-".join(sorted((entry.get("chemsys") or "").split("-")))
                if name in found:
                    found[name].append(entry)
            for name, entries in found.items():
                known[name] = {"asked": now, "entries": entries}
            if (start // BATCH_SYSTEMS) % SAVE_EVERY == SAVE_EVERY - 1:
                self.save()
            if progress:
                progress(min(start + BATCH_SYSTEMS, len(todo)), len(todo))
        return {s: known.get(s, {}).get("entries", []) for s in wanted}

    def structures(self, ids: Iterable[str]) -> Dict[str, Optional[dict]]:
        known = self.cache["structures"]
        wanted = list(dict.fromkeys(ids))
        todo = [i for i in wanted if i not in known]
        for start in range(0, len(todo), BATCH_IDS):
            chunk = todo[start:start + BATCH_IDS]
            for entry in self._get({"material_ids": ",".join(chunk), "_fields": "material_id,structure",
                                    "_limit": str(len(chunk))}):
                known[entry["material_id"]] = entry.get("structure")
        return {i: known.get(i) for i in wanted}


# --------------------------------------------------------------------------------------------------- matching
def coordination(structure) -> List[str]:
    """The coordination class of every site — tetrahedral (≤4 neighbours), octahedral (5–6) or larger (≥7) — by
    CrystalNN, worked out once per set of symmetry-equivalent sites."""
    from pymatgen.analysis.local_env import CrystalNN
    from pymatgen.symmetry.analyzer import SpacegroupAnalyzer
    finder = CrystalNN()
    try:
        symmetric = SpacegroupAnalyzer(structure, symprec=0.1).get_symmetrized_structure()
        groups, base = symmetric.equivalent_indices, symmetric
    except Exception:  # symmetry not found: every site on its own
        groups, base = [[i] for i in range(len(structure))], structure
    classes = ["oct"] * len(structure)
    for group in groups:
        try:
            with warnings.catch_warnings():  # no oxidation states on the sites: CrystalNN says so for each one
                warnings.simplefilter("ignore")
                n = finder.get_cn(base, group[0])
        except Exception:
            n = 6
        for index in group:
            classes[index] = "tet" if n <= 4 else "oct" if n <= 6 else "big"
    return classes


def arrangement(structure):
    """The structure with its chemistry replaced by roles: mobile cations → Li, anions → O, other cations → Si, Al or
    Ca by their coordination; hydrogen left out. None when fewer than two roles are left."""
    from pymatgen.core import Structure
    symbols = {e.symbol for e in structure.composition.elements}
    anions = (_ANIONS & symbols) or ({"P", "As", "Sb"} & symbols)  # a phosphide: Li3P
    classes = coordination(structure)
    species, coords = [], []
    for site, kind in zip(structure, classes):
        symbol = site.specie.symbol
        if symbol == "H":
            continue
        species.append("O" if symbol in anions else "Li" if symbol in _MOBILE else _STAND_IN[kind])
        coords.append(site.frac_coords)
    if len(set(species)) < 2:
        return None
    return Structure(structure.lattice, species, coords)


class Families:
    """The reference structures, as arrangements, ready to be compared with."""

    def __init__(self, references: Dict[str, List[Tuple[str, object]]]):
        from pymatgen.analysis.structure_matcher import StructureMatcher
        self.matcher = StructureMatcher(primitive_cell=True, scale=True, attempt_supercell=True)
        self.by_formula: Dict[str, List[Tuple[str, str, object]]] = {}
        for family, items in references.items():
            for formula, structure in items:
                shape = arrangement(structure)
                if shape is not None:
                    self.by_formula.setdefault(shape.composition.reduced_formula, []).append((family, formula, shape))

    def match(self, structure) -> Dict[str, str]:
        """The families whose references the structure matches → the reference matched first."""
        shape = arrangement(structure)
        if shape is None:
            return {}
        anions = {e.symbol for e in structure.composition.elements} & _ANIONS
        found: Dict[str, str] = {}
        for family, formula, reference in self.by_formula.get(shape.composition.reduced_formula, []):
            if family in found or (FAMILY_ANIONS.get(family) and not FAMILY_ANIONS[family] & anions):
                continue
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    if self.matcher.fit(shape, reference):
                        found[family] = formula
            except Exception as error:  # a structure the matcher cannot handle: no match
                logging.debug(f"StructureMatcher failed on {formula}: {error}")
        return found


def reference_structures(lookup: Lookup) -> Dict[str, List[Tuple[str, object]]]:
    """family → [(formula, Structure)] for the references Materials Project has."""
    from pymatgen.core import Structure
    entries = lookup.summaries(f for items in REFERENCES.values() for f, _ in items)
    chosen: Dict[str, List[Tuple[str, dict]]] = {}
    for family, items in REFERENCES.items():
        for formula, groups in items:
            fitting = [e for e in entries.get(_canonical(formula), [])
                       if (e.get("symmetry") or {}).get("symbol") in groups.split()]
            if fitting:
                best = min(fitting, key=lambda e: (bool(e.get("theoretical")), e.get("energy_above_hull") or 0.0))
                chosen.setdefault(family, []).append((formula, best))
    structures = lookup.structures(e["material_id"] for items in chosen.values() for _, e in items)
    return {family: [(formula, Structure.from_dict(structures[e["material_id"]])) for formula, e in items
                     if structures.get(e["material_id"])]
            for family, items in chosen.items()}


# ------------------------------------------------------------------------------------------------- the check
@dataclass
class Verdict:
    family: str = ""         # the family of its observed structure ("" when none)
    why: str = ""            # when there is no family: NO_ENTRY, OTHER_TYPE, AMBIGUOUS, NOT_LOOKED_UP …
    like: str = ""           # the reference it matched
    mp_id: str = ""
    space_group: str = ""
    icsd: str = ""
    above_hull: Optional[float] = None
    rivals: str = ""
    parent: str = ""         # the compound whose structure was used, when it is not the material's own formula
    source: str = ""         # the database it comes from: Materials Project, COD, ICSD, MPDS, your CIF files …
    url: str = ""
    structure_type: str = ""  # the name of its structure type: the database's own (MPDS prototype, ICSD structure
                              # type, a CIF file's), else the AFLOW prototype it matches (prototypes)


def check_text(crystal_structure: str, verdict: Verdict) -> str:
    """What the check says, beside the family the classification gave."""
    if not verdict.family:
        return verdict.why
    if crystal_structure == verdict.family:
        return AGREES
    if crystal_structure in ("", NO_FAMILY, UNCLASSIFIED):
        return MP_ONLY
    if crystal_structure in STATES:
        return STATED_STATE
    return DIFFERS


def judge(formula: str, entries: List[dict], structures: Dict[str, Optional[dict]], families: Families) -> Verdict:
    """The family of a composition from its observed entries (see the module's steps 2 and 3)."""
    from pymatgen.core import Structure
    observed = [e for e in entries if not e.get("theoretical") and structures.get(e["material_id"])]
    if not observed:
        return Verdict(why=NO_ENTRY)
    observed.sort(key=lambda e: e.get("energy_above_hull") or 0.0)
    best = observed[0]
    verdict = Verdict(mp_id=best["material_id"], space_group=(best.get("symmetry") or {}).get("symbol", ""),
                      icsd="; ".join(str(i) for i in ((best.get("database_IDs") or {}).get("icsd") or [])[:3]),
                      above_hull=best.get("energy_above_hull"))
    found = families.match(Structure.from_dict(structures[best["material_id"]]))
    if len(found) != 1:
        verdict.why = OTHER_TYPE if not found else AMBIGUOUS
        return verdict
    family, like = next(iter(found.items()))
    lowest = best.get("energy_above_hull") or 0.0
    rivals = []
    for other in observed[1:]:
        if (other.get("energy_above_hull") or 0.0) - lowest > WINDOW_EV:
            break
        theirs = families.match(Structure.from_dict(structures[other["material_id"]]))
        if theirs and set(theirs) != {family}:
            rivals.append(f"{'/'.join(theirs)} ({other['material_id']}, "
                          f"{(other.get('symmetry') or {}).get('symbol', '')})")
    if rivals:
        verdict.why, verdict.rivals = AMBIGUOUS, "; ".join(rivals)
        return verdict
    verdict.family, verdict.like = family, like
    return verdict


# ------------------------------------------------------------------------------------------ naming the rest
_MATCHER = []


def _matcher():
    """pymatgen's matcher on its library of AFLOW prototypes, made once; None (said once) when this pymatgen has none."""
    if not _MATCHER:
        try:
            try:
                import pandas as pd
                from pymatgen.analysis.prototypes import AFLOW_PROTOTYPE_LIBRARY, PrototypeDatabaseMatcher
                _MATCHER.append(PrototypeDatabaseMatcher(pd.DataFrame(AFLOW_PROTOTYPE_LIBRARY)))
            except ImportError:  # an earlier pymatgen: the same matcher, under its earlier name
                from pymatgen.analysis.prototypes import AflowPrototypeMatcher
                _MATCHER.append(AflowPrototypeMatcher())
        except Exception as error:
            logging.warning(f"The structure types of no family are not named: pymatgen's AFLOW prototypes cannot be "
                            f"used ({error}).")
            _MATCHER.append(None)
    return _MATCHER[0]


def prototype_name(structure) -> str:
    """The AFLOW prototype a structure matches, offline (pymatgen's library of AFLOW prototypes, compared as a
    framework, whatever its elements): "Corundum (D5_1, A2B3_hR10_167_c_e)"; "" when it matches none. It names the
    structure type of what is of none of the families — it never gives a family."""
    matcher = _matcher()
    if matcher is None:
        return ""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            matches = matcher.get_prototypes(structure) or []
    except Exception as error:  # a structure the matcher cannot handle: no name
        logging.debug(f"AFLOW prototypes: {error}")
        return ""
    if not matches:
        return ""
    tags = matches[0].get("tags", {})
    label = tags.get("mineral") or tags.get("pearson", "")
    extra = ", ".join(x for x in (tags.get("strukturbericht"), tags.get("aflow")) if x and x != "None")
    return f"{label} ({extra})" if extra else label


def named(cache: dict, key: str, structure) -> str:
    """prototype_name, kept in the check's cache under `key` (an entry's id) — not when there is no matcher to name it:
    it is then asked again the next time."""
    names = cache.setdefault("prototypes", {})
    if key not in names:
        if structure is not None and _matcher() is None:
            return ""
        names[key] = prototype_name(structure) if structure is not None else ""
    return names[key]


# ------------------------------------------------------------------------------------------------ the parents
# A doped or non-stoichiometric composition has no entry of its own: its parent compound has (Li6.4La3Zr1.4Ta0.6O12 →
# Li7La3Zr2O12, Li1.3Al0.3Ti1.7(PO4)3 → LiTi2(PO4)3). A dopant is a cation that shares a site with a larger amount
# of another (the large sites of a garnet or a perovskite, the small ones, the mobile ions) or a minor anion; its
# amount goes to that other element, and the compounds of the elements left are asked for.
DOPANT_SHARE = 0.5     # a framework cation below half the amount of the main one of its site is a dopant
MINOR_SHARE = 0.2      # an anion or a mobile ion below a fifth of the main one is a dopant (K0.01Li1.98…)
# How far a compound may be from the composition, element by element (relative), as for two analogues in classify.py
# (15 %); the mobile ions vary most (Li6.4 of Li7, Li1.3 of Li1).
ROOM = {"mobile": 0.3, "framework": 0.15, "centre": 0.15, "anion": 0.15}


def fractional(material: str) -> Optional[Dict[str, float]]:
    """The composition of a formula written with numbers, whole or not ("Li6.4La3Zr1.4Ta0.6O12"); None for a name, a
    formula with x, an element alone."""
    text = "".join(str(material or "").split())
    if not _PLAIN.fullmatch(text):
        return None
    try:
        from pymatgen.core import Composition, Element
        if not all(Element.is_valid_symbol(s) for s in re.findall(r"[A-Z][a-z]?", text)):
            return None
        amounts = {e.symbol: float(v) for e, v in Composition(text).items() if v > 1e-9}
    except Exception:
        return None
    return amounts if len(amounts) >= 2 else None


def _role(symbol: str, anions: set) -> str:
    from .classify import _POLYANION_CENTRES, _large
    if symbol in anions:
        return "anion"
    if symbol in _MOBILE:
        return "mobile"
    if symbol in _POLYANION_CENTRES:
        return "centre"
    return "large" if _large(symbol) else "small"


def hosts(amounts: Dict[str, float]) -> List[Tuple[str, Dict[str, float]]]:
    """The chemical systems to look for a parent compound in, each with the composition its dopants merged into the
    main element of their site: first with the dopants alone set aside, then with every framework site down to its
    main element (Li3Er0.6Y0.4Cl6: Er-Y-Li-Cl, then Cl-Er-Li). The anions and the mobile ions are never brought down
    further: Li3OCl is not Li2O, CsLi3Cl4 not LiCl. A composition with hydrogen has none: H⁻, OH⁻ and water make
    structures of their own (Na3HS, Li2OHCl)."""
    if "H" in amounts:
        return []
    anions = (set(amounts) & _ANIONS) or ({"P", "As", "Sb"} & set(amounts))
    groups: Dict[str, Dict[str, float]] = {}
    for symbol, value in amounts.items():
        groups.setdefault(_role(symbol, anions), {})[symbol] = value
    found: List[Tuple[str, Dict[str, float]]] = []
    for strict in (False, True):
        merged: Dict[str, float] = {}
        for role, members in groups.items():
            main = max(members, key=lambda e: (members[e], e))
            share = MINOR_SHARE if role in ("anion", "mobile") else DOPANT_SHARE
            collapse = strict and role in ("large", "small")  # the second pass: framework sites only
            for symbol, value in members.items():
                if role == "centre":  # P, Si, Ge … of the polyanions: each is the structure's
                    merged[symbol] = merged.get(symbol, 0.0) + value
                elif symbol == main or (not collapse and value >= share * members[main]):
                    merged[symbol] = merged.get(symbol, 0.0) + value
                else:
                    merged[main] = merged.get(main, 0.0) + value
        system = "-".join(sorted(merged))
        if len(merged) >= 2 and system not in [s for s, _ in found]:
            found.append((system, merged))
    return found


def distance(composition: Dict[str, float], compound: Dict[str, float]) -> Optional[float]:
    """How far a compound is from a composition of the same elements, both per anion: the sum of the relative
    differences, element by element; None when one element is further off than ROOM allows."""
    if set(composition) != set(compound):
        return None
    anions = (set(composition) & _ANIONS) or ({"P", "As", "Sb"} & set(composition)) or set(composition)
    per_a = sum(composition[e] for e in anions) or 1.0
    per_b = sum(compound[e] for e in anions) or 1.0
    total = 0.0
    for symbol in composition:
        a, b = composition[symbol] / per_a, compound[symbol] / per_b
        off = abs(a - b) / max(a, b)
        role = _role(symbol, anions)
        if off > ROOM.get(role, ROOM["framework"]):
            return None
        total += off
    return total


# The charge of each anion, and of the mobile cations, for the charge balance of a parent compound.
_ANION_CHARGE = {"O": 2, "S": 2, "Se": 2, "Te": 2, "F": 1, "Cl": 1, "Br": 1, "I": 1, "N": 3, "P": 3, "As": 3, "Sb": 3}


def _valence(symbol: str) -> Optional[int]:
    """The usual charge of a cation: its highest common oxidation state (Gd 3, Ca 2, Ta 5, Ce 4)."""
    from pymatgen.core import Element
    try:
        states = [s for s in Element(symbol).common_oxidation_states if s > 0]
    except ValueError:
        return None
    return max(states) if states else None


def balanced(amounts: Dict[str, float], merged: Dict[str, float]) -> List[Dict[str, float]]:
    """The composition of the parent a dopant is set in, charge-balanced: a dopant merged into the main element of
    its site takes that element's charge, and the anions — or else the mobile ions — make up the difference. Gd³⁺ in
    CeO2 leaves oxygen vacancies (Ce0.8Gd0.2O1.9), whose parent is CeO2, not the reduced Ce11O20; Ta⁵⁺ in Li7La3Zr2O12
    leaves lithium vacancies (Li6.4La3Zr1.4Ta0.6O12). Nothing when it cannot be told: no dopant merged, dopants
    merged into more than one element, a charge not known."""
    anions = (set(amounts) & _ANIONS) or ({"P", "As", "Sb"} & set(amounts))
    gone = [s for s in amounts if s not in merged]  # the dopants merged into another element
    if not gone or not anions or set(gone) & anions:  # an anion merged into another (F in a chloride): not this
        return []
    grown = [s for s in merged if s not in anions and merged[s] > amounts.get(s, 0.0) + 1e-9]
    if len(grown) != 1:
        return []
    host = grown[0]
    charges = {s: _valence(s) for s in amounts if s not in anions and s != host}
    if any(v is None for v in charges.values()):
        return []
    negative = sum(amounts[s] * _ANION_CHARGE[s] for s in anions)
    others = sum(amounts[s] * charges[s] for s in charges)
    if not amounts.get(host):
        return []
    valence = (negative - others) / amounts[host]  # what the host's charge must be for the composition to balance
    if not 0.5 <= valence <= 8:
        return []
    shift = sum(amounts[s] * (valence - charges[s]) for s in gone)  # the charge the merged dopants gain
    if abs(shift) < 1e-6:
        return []
    found = [{s: (v * (negative + shift) / negative if s in anions else v) for s, v in merged.items()}]
    mobile = [s for s in merged if s in _MOBILE]
    if len(mobile) == 1 and merged[mobile[0]] - shift > 0:
        found.append({**merged, mobile[0]: merged[mobile[0]] - shift})
    return found


def _closest(composition: Dict[str, float], entries: List[dict]) -> Optional[Tuple[float, float, str]]:
    """(distance, energy above the hull, reduced formula) of the observed compound nearest the composition."""
    best: Optional[Tuple[float, float, str]] = None
    for entry in entries:
        if entry.get("theoretical"):
            continue
        try:
            from pymatgen.core import Composition
            compound = {e.symbol: float(v) for e, v in Composition(entry.get("formula_pretty") or "").items()}
        except Exception:
            continue
        far = distance(composition, compound)
        if far is None:
            continue
        key = (far, entry.get("energy_above_hull") or 0.0, _canonical(entry["formula_pretty"]))
        best = key if best is None or key < best else best
    return best


def nearest(composition: Dict[str, float], entries: List[dict], amounts: Optional[Dict[str, float]] = None) -> Optional[str]:
    """The reduced formula of the observed compound nearest the composition, among entries of its system; with the
    material's own `amounts`, its charge-balanced parents (`balanced`) are tried too, and the nearest of all wins."""
    tries = [composition, *(balanced(amounts, composition) if amounts else [])]
    found = [best for best in (_closest(c, entries) for c in tries) if best]
    return min(found)[2] if found else None


# ------------------------------------------------------------------------------------------------- a series
SERIES_SPLIT = "a series whose end members are of different families"


def series_ends(cell: str) -> Optional[Tuple[str, List[Tuple[float, Dict[str, float]]]]]:
    """The end members of a series of one variable, from its composition ({"Li": "3+x", "Ge": "x", "P": "1-x",
    "O": 4.0}): the variable, and (x, composition) at x = 0 and where a share first falls to nothing (x = 1:
    Li3PO4 and Li4GeO4). None for a plain composition, a series of two variables, a mixture whose shares are open, or
    one whose shares never fall to nothing (Li2+xZrCl6+x has one end only)."""
    from mme.extraction.chemistry import _VARIABLES, _evaluate
    try:
        amounts = json.loads(cell) if cell and str(cell).strip().startswith("{") else {}
    except ValueError:
        return None
    texts = {s: a for s, a in amounts.items() if isinstance(a, str)}
    if not isinstance(amounts, dict) or not texts:
        return None
    variables = {v for text in texts.values() for v in _VARIABLES if v in text}
    if len(variables) != 1:
        return None
    variable = variables.pop()

    def at(x: float) -> Optional[Dict[str, float]]:
        found = {}
        for symbol, amount in amounts.items():
            value = amount if isinstance(amount, (int, float)) else _evaluate(str(amount), {variable: x})
            if not isinstance(value, (int, float)):
                return None
            found[symbol] = float(value)
        return found
    start, slope = at(0.0), at(1.0)
    if start is None or slope is None:
        return None
    falling = [start[s] / (start[s] - slope[s]) for s in amounts if slope[s] < start[s] - 1e-9 and start[s] > 1e-9]
    if not falling or min(falling) <= 0:
        return None
    top = round(min(falling), 6)
    points = []
    for x in (0.0, top):
        composition = at(x)
        if composition is None or any(v < -1e-6 for v in composition.values()):
            return None
        points.append((x, {s: round(v, 6) for s, v in composition.items() if v > 1e-6}))
    return variable, points


def series_verdict(variable: str, ends: List[Tuple[float, "Verdict", str]]) -> Optional["Verdict"]:
    """The verdict of a series from those of its end members (x, verdict, formula): their family when both are of
    the same one, measured on both; SERIES_SPLIT when they are of two; None when one of them has no family."""
    if len(ends) != 2 or not all(verdict.family for _, verdict, _ in ends):
        return None
    on = " and ".join(f"{verdict.parent or formula} ({variable} = {x:g})" for x, verdict, formula in ends)
    first = ends[0][1]
    if len({verdict.family for _, verdict, _ in ends}) != 1:
        return Verdict(why=SERIES_SPLIT, parent=on, rivals="; ".join(f"{v.family} ({f})" for _, v, f in ends))
    joined = {name: "; ".join(dict.fromkeys(str(getattr(v, name)) for _, v, _ in ends if getattr(v, name)))
              for name in ("mp_id", "space_group", "icsd", "source")}
    return Verdict(**{**first.__dict__, **joined, "parent": on})


# ------------------------------------------------------------------------------------------------- the check
def check(materials: List[Dict[str, str]], lookup: Lookup,
          progress: Optional[Callable[[str, int, int], None]] = None, others=None) -> List[Dict[str, object]]:
    """One row per material of all_materials.csv: its family in Materials Project — its own entry, else that of its
    parent compound — else in the other databases (`others`: an optimade.Others, COD), and how it stands beside the
    classification's."""
    say = progress or (lambda *args: None)
    formulas = {row.get("material_key", ""): whole_formula(row.get("material", "")) for row in materials}
    compositions = {row.get("material_key", ""): fractional(row.get("material", "")) for row in materials}
    keys = list(formulas)
    # A series (Li3+xGexP1-xO4) is looked up by its end members (Li3PO4 at x = 0, Li4GeO4 at x = 1), each as a
    # composition of its own; it is of their family when both are of the same one.
    ends: Dict[str, Tuple[str, List[Tuple[float, str]]]] = {}
    for row in materials:
        key = row.get("material_key", "")
        found = None if formulas.get(key) or compositions.get(key) else series_ends(row.get("composition", ""))
        if not found:
            continue
        variable, points = found
        ends[key] = (variable, [])
        for x, amounts in points:
            end = f"{key}\x00{variable}={x:g}"
            text = "".join(f"{symbol}{amount:g}" for symbol, amount in amounts.items())
            formulas[end], compositions[end] = whole_formula(text), fractional(text)
            ends[key][1].append((x, end))
            keys.append(end)
    say("references", 0, 1)
    families = Families(reference_structures(lookup))
    names = sorted({f for f in formulas.values() if f})
    entries = lookup.summaries(names, lambda done, total: say("entries", done, total))
    # The parents of the compositions that have no entry of their own: doped, non-stoichiometric, or not observed.
    candidates = {key: hosts(amounts) for key, amounts in compositions.items() if amounts
                  and (not formulas.get(key) or not any(not e.get("theoretical") for e in entries.get(formulas[key], [])))}
    systems = lookup.systems(sorted({system for found in candidates.values() for system, _ in found}),
                             lambda done, total: say("parents", done, total))
    parents: Dict[str, str] = {}
    for key, found in candidates.items():
        for system, merged in found:
            parent = nearest(merged, systems.get(system, []), compositions[key])
            if parent and parent != formulas.get(key):
                parents[key] = parent
                break
    parent_names = set(parents.values())
    for system_entries in systems.values():  # the parents' entries, as those of a formula (copies: the cache's stay)
        for entry in system_entries:
            name = _canonical(entry.get("formula_pretty") or "")
            if name in parent_names:
                have = entries[name] = list(entries.get(name, []))
                if entry["material_id"] not in {e["material_id"] for e in have}:
                    have.append(entry)
    judged = sorted({*names, *parents.values()})
    wanted = [e["material_id"] for f in judged for e in entries.get(f, []) if not e.get("theoretical")]
    structures: Dict[str, Optional[dict]] = {}
    for start in range(0, len(wanted), 250):  # in parts: the progress shows, the cache is saved as it goes
        structures.update(lookup.structures(wanted[start:start + 250]))
        say("structures", min(start + 250, len(wanted)), len(wanted))
        lookup.save()
    verdicts: Dict[str, Verdict] = {}
    cache = getattr(lookup, "cache", {})
    for index, name in enumerate(judged):
        verdicts[name] = verdict = judge(name, entries.get(name, []), structures, families)
        if verdict.mp_id:
            verdict.source, verdict.url = MP_SOURCE, PAGE + verdict.mp_id
            if not verdict.family and structures.get(verdict.mp_id):  # of none of the families: its type named
                from pymatgen.core import Structure
                verdict.structure_type = named(cache, verdict.mp_id, Structure.from_dict(structures[verdict.mp_id]))
        if index % 25 == 0:
            say("comparing", index, len(judged))
    found: Dict[str, Verdict] = {}
    for key in keys:
        formula, parent = formulas.get(key), parents.get(key)
        verdict = verdicts.get(formula) if formula else None
        if parent and parent in verdicts and (verdict is None or verdict.why == NO_ENTRY):
            verdict = Verdict(**{**verdicts[parent].__dict__, "parent": parent})
        found[key] = verdict or Verdict(why=NOT_LOOKED_UP)
    if others is not None:  # what Materials Project left without a family: the other databases (COD …)
        left = {key: compositions[key] for key, v in found.items()
                if not v.family and v.why in (NO_ENTRY, NOT_LOOKED_UP) and compositions.get(key)}
        for key, verdict in others.identify(left, families, lambda done, total: say("others", done, total)).items():
            if verdict.family or found[key].why == NOT_LOOKED_UP:
                found[key] = verdict
    for key, (variable, points) in ends.items():
        found[key] = series_verdict(variable, [(x, found[end], formulas.get(end) or end.split("\x00")[0])
                                               for x, end in points]) or found[key]
    rows = []
    for row in materials:
        key = row.get("material_key", "")
        verdict = found[key]
        rows.append({"material": row.get("material", ""), "material_key": key,
                     "formula": formulas.get(key) or "", "crystal_structure": row.get("crystal_structure", ""),
                     "mp_family": verdict.family, "mp_check": check_text(row.get("crystal_structure", ""), verdict),
                     "mp_like": verdict.like, "mp_id": verdict.mp_id, "mp_url": verdict.url,
                     "mp_space_group": verdict.space_group, "icsd_ids": verdict.icsd,
                     "energy_above_hull_eV": "" if verdict.above_hull is None else f"{verdict.above_hull:.4f}",
                     "rivals": verdict.rivals, "parent": verdict.parent, "source": verdict.source,
                     "structure_type": verdict.structure_type})
    return rows


def _read(path: Path) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _write(path: Path, columns: Iterable[str], rows: List[Dict[str, object]]) -> None:
    part = path.with_name(path.name + ".part")
    with open(part, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    safefile.replace(part, path)


def identified(out_dir: Optional[Path]) -> Dict[str, Tuple[str, str]]:
    """material_key → (family, basis): what the last check found in a measured structure, for the classification —
    the family, given to the materials its papers give none (database.classify), or "" when the structure is of none
    of the families, which still tells a crystalline material (its nature)."""
    path = Path(out_dir) / FILE if out_dir else None
    if path is None or not path.exists():
        return {}
    found = {}
    for row in _read(path):
        family = row.get("mp_family", "")
        if not family and not row.get("mp_id"):
            continue
        where = row.get("source") or MP_SOURCE
        ids = ", ".join(x for x in (row.get("mp_id", ""), row.get("mp_space_group", "")) if x)
        basis = f"{OBSERVED}: {family or OF_NO_FAMILY} in {where}" + (f" ({ids})" if ids else "")
        if row.get("structure_type"):
            basis += f", structure type {row['structure_type']}"
        if row.get("parent"):
            basis += f", measured on {row['parent']}"
        found[row.get("material_key", "")] = (family, basis)
    return found


def families_found(out_dir: Optional[Path]) -> Dict[str, Tuple[str, str]]:
    """identified(), the entries with a family only."""
    return {key: value for key, value in identified(out_dir).items() if value[0]}


def pending(out_dir: Path) -> int:
    """How many materials of the classification in `out_dir` a new classification would change with the families
    the last check found: a family found for a material classified without one or by few of its papers, or a family taken from an earlier
    check that this one no longer gives the same. 0: the classes already hold what the check found."""
    every = Path(out_dir) / "all_materials.csv"
    found = families_found(out_dir)
    if not every.exists():
        return 0
    count = 0
    for row in _read(every):
        key, family = row.get("material_key", ""), row.get("crystal_structure", "")
        if _given_here(row):
            count += found.get(key, ("",))[0] != family
        elif key in found and (family in ("", NO_FAMILY, UNCLASSIFIED) or (
                str(row.get("crystal_structure_basis", "")).startswith(("inferred: the type of its analogues", BY_FEW_PAPERS))
                and found[key][0] != family)):
            count += 1
    return count


def _given_here(row: Dict[str, str]) -> bool:
    """Whether the classification took the material's family from the check (its basis says so)."""
    return str(row.get("crystal_structure_basis", "")).startswith(OBSERVED)


def merge(out_dir: Path) -> int:
    """The columns of the check added to all_materials.csv, from materials_project.csv — after every classification
    too, so that classifying again keeps them (the check is said again for the family the classification gives now).
    Returns how many materials have a family in Materials Project; 0 when there is no check yet."""
    out_dir = Path(out_dir)
    checked, every = out_dir / FILE, out_dir / "all_materials.csv"
    if not checked.exists() or not every.exists():
        return 0
    found = {row["material_key"]: row for row in _read(checked)}
    rows = _read(every)
    if not rows:
        return 0
    columns = [c for c in rows[0] if c not in ADDED_COLUMNS]
    columns[columns.index("crystal_structure") + 1:columns.index("crystal_structure") + 1] = list(ADDED_COLUMNS)
    with_family = 0
    for row in rows:
        mine = found.get(row.get("material_key", ""))
        if mine is None:
            row.update({c: "" for c in ADDED_COLUMNS})
            row["mp_check"] = NOT_ASKED  # a material new since the check: the next check asks
            continue
        verdict = Verdict(family=mine.get("mp_family", ""),
                          why=mine.get("mp_check", "") if not mine.get("mp_family") else "")
        said = MP_ONLY if verdict.family and _given_here(row) else check_text(row.get("crystal_structure", ""), verdict)
        row.update({"mp_family": verdict.family, "mp_check": said,
                    "mp_id": mine.get("mp_id", ""), "mp_space_group": mine.get("mp_space_group", ""),
                    "icsd_ids": mine.get("icsd_ids", ""), "mp_structure_type": mine.get("structure_type", "")})
        with_family += bool(verdict.family)
    _write(every, columns, rows)
    return with_family


@dataclass
class History:
    """What the checks done before left in a classification folder, as the classification there stands now."""
    when: Optional[datetime] = None                     # when materials_project.csv was written; None: never checked
    rows: List[Dict[str, str]] = field(default_factory=list)  # each material checked that is still classified
    counts: Dict[str, int] = field(default_factory=dict)      # mp_check → how many of them
    total: int = 0      # the materials of the classification
    new: int = 0        # of them, classified since the last check: not asked yet
    gone: int = 0       # checked, but no longer in the classification
    cached: bool = False  # what Materials Project said is kept: a new check asks only for what it was not asked

    @property
    def with_family(self) -> int:
        return sum(self.counts.get(k, 0) for k in WITH_FAMILY)


def history(out_dir: Path) -> History:
    """The checks done before in `out_dir`: materials_project.csv, each material's check said for the family the
    classification gives now (as merge() writes it into all_materials.csv), and what is not asked yet."""
    out_dir = Path(out_dir)
    checked_file, every_file = out_dir / FILE, out_dir / "all_materials.csv"
    every = _read(every_file) if every_file.exists() else []
    now = {row.get("material_key", ""): row for row in every}
    found = History(total=len(every), new=len(every), cached=(out_dir / CACHE).exists())
    if not checked_file.exists():
        return found
    checked = _read(checked_file)
    found.when = datetime.fromtimestamp(checked_file.stat().st_mtime)
    keys = set()
    for row in checked:
        key = row.get("material_key", "")
        keys.add(key)
        current = now.get(key)
        if current is None:
            found.gone += 1
            continue
        family = current.get("crystal_structure", row.get("crystal_structure", ""))
        verdict = Verdict(family=row.get("mp_family", ""), why="" if row.get("mp_family") else row.get("mp_check", ""))
        said = MP_ONLY if verdict.family and _given_here(current) else check_text(family, verdict)
        mine = dict(row, crystal_structure=family, mp_check=said)
        found.rows.append(mine)
        found.counts[mine["mp_check"]] = found.counts.get(mine["mp_check"], 0) + 1
    found.new = sum(1 for key in now if key not in keys)
    return found


def run(out_dir: Path, client=None, key: Optional[str] = None,
        progress: Optional[Callable[[str, int, int], None]] = None,
        providers: Optional[Dict[str, Tuple[str, str]]] = None) -> Optional[Dict[str, int]]:
    """The check of the classification in `out_dir`: materials_project.csv written, its columns added to
    all_materials.csv. Returns how many materials stand how (mp_check → count); None — nothing asked — without a key
    or a classification."""
    out_dir = Path(out_dir)
    key = os.environ.get(KEY, "") if key is None else key
    if not key:
        logging.warning(f"Materials Project: no {KEY} — set one (free: https://next-gen.materialsproject.org/api) in "
                        "the API keys window or ~/MoukhlijMatExtract/.env; nothing was asked.")
        return None
    every = out_dir / "all_materials.csv"
    if not every.exists():
        logging.warning(f"Materials Project: no classification in {out_dir} (all_materials.csv): classify first.")
        return None
    if client is None:
        from mme.web.averageScrap.http import PoliteClient
        client = PoliteClient(os.environ.get("MME_EMAIL", ""))
    lookup = Lookup(client, key, out_dir / CACHE)
    # The other databases — your CIF files, ICSD, MPDS (with their licences), COD — for what Materials Project leaves
    # without a family.
    from .sources import Sources, available
    others = Sources(available(client, lookup.cache, out_dir, providers), lookup.save, lookup.cache)
    try:
        rows = check(_read(every), lookup, progress, others)
    finally:
        lookup.save()
    _write(out_dir / FILE, COLUMNS, rows)
    merge(out_dir)
    counts: Dict[str, int] = {}
    for row in rows:
        counts[str(row["mp_check"])] = counts.get(str(row["mp_check"]), 0) + 1
    logging.info(f"Materials Project: {sum(1 for r in rows if r['mp_family'])} of {len(rows)} materials have a family "
                 f"in their observed structure ({lookup.asked} request(s)) — {out_dir / FILE}")
    return counts
