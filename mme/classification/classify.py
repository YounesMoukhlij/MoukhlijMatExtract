# mme/classification/classify.py
"""Which crystal-structure type and which chemical family a material belongs to.

    crystal structure   the known crystal family it belongs to — those of the solid electrolytes (NASICON,
                        LISICON, thio-LISICON, garnet, argyrodite, LGPS-type, Li3MX6-type, beta-alumina,
                        perovskite, anti-perovskite, ...), of the cathodes (layered, spinel, olivine,
                        tavorite, Prussian blue analogue, ...) and of the anodes (rutile, anatase,
                        Wadsley-Roth, ...): FAMILY_USES — or amorphous / glass-ceramic; a material of none
                        of them is "no known crystal family" (a type named after a compound that is none of
                        them — UCl3-type — is said in its basis)
    structure family    the family of compounds it belongs to, named after its anions: oxide,
                        sulfide, halide, oxyhalide, nitride, hydride, ...

The structure type is taken, in this order, from what settles it best:

    1. the composition, when it leaves no doubt (Li7La3Zr2O12 is a garnet, Li6PS5Cl an argyrodite):
       the rule of the extraction itself, mme.extraction.chemistry.ChemistryEngine.structure_family
    2. the same rule on a composition series taken at its nominal value (Li6+xP1-xGexS5I at x = 0.25)
    3. what the papers state about the material ("NASICON-type", "the garnet LLZO"), the type
       stated by the most papers winning — if at least a third of its papers state it
    4. a state instead of a structure ("glass", "amorphous", "glass-ceramic") — if most of its
       papers state it: a glassy sample in one paper does not make the material a glass
    5. the family its composition type belongs to: a lithium-rich orthooxide A3-4MX4 is LISICON,
       its sulfide thio-LISICON, a charge-balanced ABO3 of large A cations a perovskite
    6. a family or a state stated by fewer of its papers than above (the basis says how few), but not by
       hardly any: a family by more than a tenth of them, a state by more than a fifth and by more papers
       than describe a crystal. A measured structure (materials_project.identified) comes before it
    7. the family of the materials of the same composition type and family (an analogue)
    8. otherwise: no known crystal family — its composition type ("A3MX6 halide") is in a column
       of its own, and a type named after a compound its composition or its papers give
       (UCl3-type) is said in its basis

`crystal_structure_basis` says which of these steps decided — a family the papers state is told
apart from one inferred.

The chemical family always follows from the composition (ChemistryEngine.compound_class), so
every material with a known composition has one. Each answer says where it came from (`*_basis`)."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

from mme.extraction.chemistry import _VARIABLES, ChemistryEngine, _evaluate, _nominal
from mme.extraction.identity import composition, material_key
from mme.extraction.species import ion_position

from .about import UNCLASSIFIED

# The transport components an activation energy is told apart by (the extraction's
# `transport_component`): the barrier inside the grains, across their boundaries, or of the whole sample.
COMPONENTS = ("bulk", "grain_boundary", "total")
COMPONENT_WORDS = {"bulk": "bulk", "grain_boundary": "grain-boundary", "total": "total", "surface": "surface"}

# ---------------------------------------------------------------------------
# The labels of the structure column
# ---------------------------------------------------------------------------
# The structure column of the databases holds several kinds of label, "cubic | garnet | Ia-3d":
# the crystal system, the structure type, the space group, a polymorph, the state.
CRYSTAL_SYSTEMS = ("cubic", "tetragonal", "orthorhombic", "hexagonal", "trigonal", "rhombohedral", "monoclinic",
                   "triclinic")
_STATES = {"amorphous": "amorphous", "glass": "amorphous", "glassy": "amorphous", "glasses": "amorphous",
           "glass-ceramic": "glass-ceramic", "glass-ceramics": "glass-ceramic"}
# Every spelling of a structure type, folded (lower case, no space or hyphen) → its one name. The families of the
# solid electrolytes, the cathodes and the anodes of solid-state batteries (FAMILY_USES says which is which); a type
# named after its first compound is one where papers name it so ("LGPS-type", "Li3YCl6-type", "K2NiF4-type").
_TYPES = {
    "garnet": "garnet", "nasicon": "NASICON", "lisicon": "LISICON", "thiolisicon": "thio-LISICON",
    "argyrodite": "argyrodite", "perovskite": "perovskite", "antiperovskite": "anti-perovskite",
    "spinel": "spinel", "olivine": "olivine", "layered": "layered", "rocksalt": "rock-salt",
    "antifluorite": "anti-fluorite", "fluorite": "fluorite", "wurtzite": "wurtzite", "zincblende": "zinc-blende",
    "tavorite": "tavorite",
    # solid electrolytes
    "lgps": "LGPS-type", "lgpstype": "LGPS-type", "li10gep2s12type": "LGPS-type",
    "na3ps4type": "Na3PS4-type", "na3sbs4type": "Na3PS4-type", "na3pse4type": "Na3PS4-type",
    "li3mx6": "Li3MX6-type", "li3mx6type": "Li3MX6-type", "li3ycl6type": "Li3MX6-type",
    "li3incl6type": "Li3MX6-type", "li3ercl6type": "Li3MX6-type", "li3sccl6type": "Li3MX6-type",
    "li3ybr6type": "Li3MX6-type", "li2zrcl6type": "Li3MX6-type",
    "βalumina": "beta-alumina", "betaalumina": "beta-alumina", "β''alumina": "beta-alumina",
    "β″alumina": "beta-alumina", "β\"alumina": "beta-alumina", "β’’alumina": "beta-alumina",
    "beta''alumina": "beta-alumina", "betadoubleprimealumina": "beta-alumina", "betaaluminas": "beta-alumina",
    "li3ntype": "Li3N-type",
    "pyrochlore": "pyrochlore", "apatite": "apatite", "oxyapatite": "apatite", "melilite": "melilite",
    "brownmillerite": "brownmillerite",
    "ruddlesdenpopper": "Ruddlesden-Popper", "k2nif4type": "Ruddlesden-Popper",
    "tysonite": "tysonite", "laf3type": "tysonite",
    # cathodes (and the layered, spinel, olivine, tavorite, NASICON compounds above)
    "prussianblue": "Prussian blue analogue", "prussianblueanalogue": "Prussian blue analogue",
    "prussianblueanalog": "Prussian blue analogue", "prussianwhite": "Prussian blue analogue",
    "alluaudite": "alluaudite", "hollandite": "hollandite",
    "chevrel": "Chevrel", "chevrelphase": "Chevrel", "pyrite": "pyrite",
    "lirichlayered": "layered", "lithiumrichlayered": "layered",
    "disorderedrocksalt": "rock-salt", "cationdisorderedrocksalt": "rock-salt", "drx": "rock-salt",
    "doubleperovskite": "perovskite",
    # anodes (and the spinel Li4Ti5O12, the layered sulfides above)
    "rutile": "rutile", "trirutile": "rutile", "anatase": "anatase",
    "wadsleyroth": "Wadsley-Roth", "wadsleyrothphase": "Wadsley-Roth", "crystallographicshear": "Wadsley-Roth",
    "corundum": "corundum", "diamond": "diamond", "diamondcubic": "diamond",
}
# The classes of the crystal axis: the known crystal families, and the two states of no crystal structure.
KNOWN_FAMILIES = (*dict.fromkeys(_TYPES.values()), "amorphous", "glass-ceramic")
# What each family is a material of in a solid-state battery, as the papers use it: a solid electrolyte, a cathode,
# an anode (several where it is several: a NASICON is an electrolyte, Na3V2(PO4)3 a cathode, LiTi2(PO4)3 an anode).
FAMILY_USES = {
    "garnet": ("electrolyte",), "NASICON": ("electrolyte", "cathode", "anode"), "LISICON": ("electrolyte",),
    "thio-LISICON": ("electrolyte",), "argyrodite": ("electrolyte",), "LGPS-type": ("electrolyte",),
    "Na3PS4-type": ("electrolyte",), "Li3MX6-type": ("electrolyte",), "beta-alumina": ("electrolyte",),
    "Li3N-type": ("electrolyte",), "anti-perovskite": ("electrolyte",), "perovskite": ("electrolyte", "anode"),
    "pyrochlore": ("electrolyte",), "apatite": ("electrolyte",), "melilite": ("electrolyte",),
    "brownmillerite": ("electrolyte",), "Ruddlesden-Popper": ("electrolyte", "cathode"),
    "tysonite": ("electrolyte",), "fluorite": ("electrolyte",), "anti-fluorite": ("electrolyte", "cathode"),
    "layered": ("cathode", "anode"), "spinel": ("cathode", "anode"), "olivine": ("cathode",),
    "tavorite": ("cathode",), "Prussian blue analogue": ("cathode", "anode"), "alluaudite": ("cathode",),
    "hollandite": ("cathode", "anode"), "Chevrel": ("cathode",), "pyrite": ("cathode",),
    "rock-salt": ("cathode", "anode"), "rutile": ("anode",), "anatase": ("anode",), "Wadsley-Roth": ("anode",),
    "corundum": ("anode",), "diamond": ("anode",), "wurtzite": (), "zinc-blende": (),
    "amorphous": ("electrolyte",), "glass-ceramic": ("electrolyte",),
}
# What a material of none of them is.
NO_FAMILY = "no known crystal family"
# The stacking of a layered oxide ("P2-type", "O3-type") is a layered structure.
_STACKING = re.compile(r"^[OPT][1-3]-type$")
# What the extraction writes in place of a structure when only the kind of compound is known.
_COMPOUND_CLASSES = {"oxide", "phosphate", "silicate", "borate", "sulfate", "carbonate", "oxynitride", "sulfide",
                     "thiophosphate", "selenide", "selenophosphate", "telluride", "tellurophosphate", "fluoride",
                     "chloride", "bromide", "iodide", "mixed halide", "oxyhalide", "nitride", "hydride",
                     "borohydride", "closo-borate", "alloy", "element"}
_MISSING = {"", "none", "nan", "null", "n/a", "unspecified", "unknown", "open"}

# ---------------------------------------------------------------------------
# Composition types and prototypes
# ---------------------------------------------------------------------------
_MOBILE = {"Li", "Na", "K", "Rb", "Cs", "Ag", "Cu"}       # A: the mobile cations
_ANIONS = {"O", "S", "Se", "Te", "F", "Cl", "Br", "I", "N"}  # X
_TETRAHEDRAL = {"P", "Si", "Ge", "V", "As", "Sn", "Sb"}    # the centres of the XO4 / XS4 groups
# The centres of the polyanions of a framework — PO4, SiO4, PS4, GeS4, BO3, CO3, SO4, WO4, ...
_POLYANION_CENTRES = _TETRAHEDRAL | {"B", "C", "S", "Mo", "W"}
_HALIDES = {"F", "Cl", "Br", "I"}
# The M of the Li3MX6 halides: rare earths, Y, Sc, In, and the Zr, Hf, Fe … of their solid solutions.
_LI3MX6_METALS = {"La", "Ce", "Pr", "Nd", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu", "Sc", "Y", "In",
                  "Ga", "Al", "Zr", "Hf", "Ti", "Fe", "Sn", "Ta", "Nb", "Bi", "Cr", "V", "Mg", "Zn"}

# The perovskites ABO3: the charge of each cation of the large A site, and of the octahedral B site.
_PEROVSKITE_RARE_EARTHS = {"La": 3, "Pr": 3, "Nd": 3}
_PEROVSKITE_ALKALINE_EARTHS = {"Ca": 2, "Sr": 2, "Ba": 2}
_PEROVSKITE_A = {**_PEROVSKITE_RARE_EARTHS, **_PEROVSKITE_ALKALINE_EARTHS, "K": 1, "Na": 1, "Li": 1}
_PEROVSKITE_MAIN_B = {"Ti": 4, "Zr": 4, "Hf": 4, "Sn": 4, "Nb": 5, "Ta": 5}
_PEROVSKITE_ACCEPTORS = {"Sc": 3, "In": 3, "Y": 3, "Yb": 3, "Al": 3, "Ga": 3, "Fe": 3, "Co": 3, "Mn": 3, "Cr": 3,
                         "Mg": 2, "Ni": 2, "Zn": 2}


def has_open_shares(amounts: dict[str, float | str]) -> bool:
    """Whether the composition is a mixture whose shares the paper leaves open ("xLi2S-(100-x)SiS2"):
    its elements are known, their amounts are not."""
    return any(isinstance(amount, str) and amount.strip().casefold() == "open" for amount in amounts.values())


def _amounts(amounts: dict[str, float | str]) -> dict[str, float]:
    return {symbol: (amount if isinstance(amount, float) else _nominal(amount)) for symbol, amount in amounts.items()}


def _integral(counts: tuple[float, float, float]) -> tuple[int, int, int]:
    """Whole numbers for A, M and X: the smallest multiple that makes them whole (Li1.5Al0.5Ge1.5(PO4)3
    → A3M4X24 ...), else each rounded — a dopant-level share dropped — so that a doped variant is of
    the type of its parent (Li2.6Y0.8Zr0.2Cl6 is an A3MX6 halide like Li3YCl6)."""
    for k in (1, 2, 3, 4):
        scaled = [count * k for count in counts]
        if all(abs(v - round(v)) <= 0.12 and round(v) >= 1 for v in scaled if v > 0):
            return tuple(round(v) if v > 0 else 0 for v in scaled)  # type: ignore[return-value]
    return tuple(max(1, round(v)) if v > 0.3 else 0 for v in counts)  # type: ignore[return-value]


def composition_type(amounts: dict[str, float | str]) -> tuple[str, float, float, float] | None:
    """The formula a material shares with its kind — "A3MX6" for Li3YCl6, Na3YI6 and Li3InCl6 —
    with its A (mobile cation), M (other cation) and X (anion) contents per formula unit. None for
    a mixture whose shares are open: its formula is not known."""
    if has_open_shares(amounts):
        return None
    numbers = _amounts(amounts)
    anions = _ANIONS if numbers.keys() & _ANIONS else {"P", "As", "Sb"}  # a phosphide: Li3P, Li8SiP4
    a = sum(v for k, v in numbers.items() if k in _MOBILE)
    x = sum(v for k, v in numbers.items() if k in anions)
    m = sum(v for k, v in numbers.items() if k not in _MOBILE | anions and k != "H")
    if not x or not (a or m):
        return None
    unit = m if m else a
    a, m, x = a / unit, m / unit, x / unit
    whole = _integral((a, m, x))

    def part(symbol: str, count: int) -> str:
        return "" if count <= 0 else symbol + ("" if count == 1 else str(count))
    return part("A", whole[0]) + part("M", whole[1]) + part("X", whole[2]), round(a, 2), round(m, 2), round(x, 2)


def prototype(amounts: dict[str, float | str]) -> str | None:
    """The known family a material's composition type belongs to, where that settles it: a
    lithium-rich orthooxide A3-4MX4 (γ-Li3PO4, Li4SiO4) is LISICON, its sulfide (Li3PS4, Li4GeS4)
    thio-LISICON; a lithium halide A2-4MX6 is Li3MX6-type; an ABO3 of large A cations a perovskite (perovskite_composition). None elsewhere. (A sodium thiophosphate such as
    Na3PS4 is neither: chemistry.structure_family names it Na3PS4-type.)"""
    kind = composition_type(amounts)
    if not kind:
        return None
    _, a, m, x = kind
    present = set(amounts)
    anions = present & _ANIONS
    numbers = _amounts(amounts)
    lithium, sodium = numbers.get("Li", 0.0), numbers.get("Na", 0.0)
    centres = present & _TETRAHEDRAL
    others = {e for e in present - _MOBILE - _ANIONS - _TETRAHEDRAL if numbers.get(e, 0.0) >= 0.2}  # a dopant aside
    if lithium > sodium and centres and not others and 2.5 <= a <= 4.5 and abs(x - 4) <= 0.1 and m <= 1.05:
        if anions == {"O"}:
            return "LISICON"          # γ-Li3PO4, Li4SiO4, Li4GeO4 and their solid solutions
        if anions == {"S"}:
            return "thio-LISICON"     # Li3PS4, Li4GeS4, Li4SnS4
    # The Li3MX6 halides, trigonal or monoclinic: Li3YCl6, Li3InCl6, Li2ZrCl6, Li3-xEr1-xZrxCl6 (a little F at most).
    metals = present - _MOBILE - _ANIONS
    if lithium and numbers.get("Na", 0.0) + numbers.get("K", 0.0) <= 0.1 * lithium and anions and anions <= _HALIDES \
            and numbers.get("F", 0.0) <= 0.25 * sum(numbers[e] for e in anions) and metals and metals <= _LI3MX6_METALS \
            and 2.0 <= a <= 4.0 and 5.6 <= x <= 6.4:
        return "Li3MX6-type"
    # A series is also read near its start: Li3xLa2/3-xTiO3 at x = 0.25 has more A cations than sites.
    if perovskite_composition(numbers) or perovskite_composition(_amounts_at(amounts, 0.1)):
        return "perovskite"
    return None


def _amounts_at(amounts: dict[str, float | str], x: float) -> dict[str, float]:
    """The composition of a series with its variables at `x`; {} when a subscript cannot be read."""
    numbers: dict[str, float] = {}
    for symbol, amount in amounts.items():
        try:
            value = _evaluate(amount, dict.fromkeys(_VARIABLES, x)) if isinstance(amount, str) else amount
        except (ValueError, ZeroDivisionError):
            return {}
        if not isinstance(value, float) or value < 0:
            return {}
        numbers[symbol] = value
    return numbers


def perovskite_composition(numbers: dict[str, float]) -> bool:
    """Whether an oxide is a perovskite ABO3 by its composition: B (Ti, Zr, Hf, Sn, Nb, Ta and their dopants) for three
    O, the A site filled with large cations, and the charges balanced — Li0.33La0.56TiO3, Na0.25La0.25NbO3,
    Ba0.98Li0.02TiO2.99. An A site partly empty is one of La, Pr or Nd only (La0.67TiO3, La0.33NbO3): CaNb2O6 is a
    columbite, Ba6Nb9InO30 a tungsten bronze. Li alone does not hold the A site (LiNbO3 is none), and more O or more
    A cations than sites make another structure (Li2La2Ti3O10 is layered)."""
    if not numbers or min(numbers.values()) < 0 or not set(numbers) <= {"O", *_PEROVSKITE_A, *_PEROVSKITE_MAIN_B, *_PEROVSKITE_ACCEPTORS}:
        return False
    b_site = {s: n for s, n in numbers.items() if s in _PEROVSKITE_MAIN_B or s in _PEROVSKITE_ACCEPTORS}
    unit, oxygen = sum(b_site.values()), numbers.get("O", 0.0)
    if not unit or not 2.7 <= oxygen / unit <= 3.05:
        return False
    a_site = {s: numbers[s] for s in _PEROVSKITE_A if numbers.get(s)}
    filled = sum(a_site.values()) / unit
    rare = sum(a_site.get(s, 0.0) for s in _PEROVSKITE_RARE_EARTHS) / unit
    earths = sum(a_site.get(s, 0.0) for s in _PEROVSKITE_ALKALINE_EARTHS) / unit
    if not (0.32 if rare >= 0.2 and not earths else 0.7) <= filled <= 1.05 or a_site.get("Li", 0.0) / unit > 0.55 * filled:
        return False
    # Ba and Sr perovskites take acceptors in large amounts (BaSc0.7Sn0.3O3), written with their O3 as if full.
    acceptor_rich = earths >= 0.85
    main = sum(b_site.get(s, 0.0) for s in _PEROVSKITE_MAIN_B) / unit
    if main < (0.3 if acceptor_rich else 0.55):
        return False
    charges = {**_PEROVSKITE_A, **_PEROVSKITE_MAIN_B, **_PEROVSKITE_ACCEPTORS}
    excess = (sum(n * charges[s] for s, n in numbers.items() if s != "O") - 2 * oxygen) / unit
    return (-0.75 if acceptor_rich else -0.35) <= excess <= 0.25


@dataclass(frozen=True)
class Labels:
    """The labels of one structure cell, by kind."""
    types: tuple[str, ...] = ()
    systems: tuple[str, ...] = ()
    polymorphs: tuple[str, ...] = ()
    space_groups: tuple[str, ...] = ()
    states: tuple[str, ...] = ()
    prototypes: tuple[str, ...] = ()   # types named after a compound: not a family


def structure_labels(cell: str) -> Labels:
    """'cubic | garnet | Ia-3d' → the type garnet, the system cubic, the space group Ia-3d."""
    found: dict[str, list[str]] = {"types": [], "systems": [], "polymorphs": [], "space_groups": [], "states": [],
                                   "prototypes": []}
    for label in (part.strip() for part in str(cell or "").split("|")):
        lowered = label.casefold()
        if lowered in _MISSING or lowered in _COMPOUND_CLASSES or lowered == "crystalline":
            continue
        folded = re.sub(r"[\s\-–‐]", "", lowered)
        if lowered in CRYSTAL_SYSTEMS:
            found["systems"].append(lowered)
        elif lowered in _STATES:
            found["states"].append(_STATES[lowered])
        elif label.endswith("-phase"):
            found["polymorphs"].append(label)
        elif folded in _TYPES:
            found["types"].append(_TYPES[folded])
        elif _STACKING.match(label):
            found["types"].append("layered")
        elif label.endswith("-type"):  # a type named after a compound that is no family here: "UCl3-type"
            found["prototypes"].append(label)
        else:
            found["space_groups"].append(label)
    return Labels(**{kind: tuple(dict.fromkeys(labels)) for kind, labels in found.items()})


# ---------------------------------------------------------------------------
# Compositions
# ---------------------------------------------------------------------------
def type_from_composition(amounts: dict[str, float | str]) -> tuple[str | None, str]:
    """The structure type the composition alone settles, and how it was settled — nothing for a
    mixture whose shares are open."""
    if not amounts or has_open_shares(amounts):
        return None, ""
    if all(isinstance(amount, float) for amount in amounts.values()):
        found = ChemistryEngine.structure_family(amounts)
        return (found, "known for this composition") if found else (None, "")
    nominal = {symbol: _nominal(amount) for symbol, amount in amounts.items()}
    found = ChemistryEngine.structure_family(nominal)
    return (found, "known for this composition series (taken at x = 0.25)") if found else (None, "")


# ---------------------------------------------------------------------------
# Chemical families
# ---------------------------------------------------------------------------
# What part of its papers must state a type (or a state) for it to classify a material.
TYPE_SHARE, STATE_SHARE = 1 / 3, 1 / 2
# For want of anything better, a smaller part is enough — more than this one. Below it, the statement is of another
# phase, a coating or a slip of the extraction: ZrO2 is no glass because 2 of its 72 papers have an amorphous film.
FEW_TYPE_SHARE, FEW_STATE_SHARE = 1 / 10, 1 / 5

# The kind of compound the extraction names (after its anions) → the family it belongs to.
FAMILIES = {
    "oxide": ("oxide", "phosphate", "silicate", "borate", "sulfate", "carbonate", "oxynitride"),
    "sulfide": ("sulfide", "thiophosphate"),
    "selenide": ("selenide", "selenophosphate"),
    "telluride": ("telluride", "tellurophosphate"),
    "halide": ("fluoride", "chloride", "bromide", "iodide", "mixed halide"),
    "oxyhalide": ("oxyhalide",),
    "nitride": ("nitride",),
    "phosphide": ("phosphide", "arsenide"),
    "hydride": ("hydride", "borohydride", "closo-borate"),
    "element_or_alloy": ("element", "alloy"),
}
_FAMILY_OF = {kind: family for family, kinds in FAMILIES.items() for kind in kinds}
_ELECTROPOSITIVE = {"Li", "Na", "K", "Rb", "Cs", "Mg", "Ca", "Sr", "Ba"}


def chemical_family(amounts: dict[str, float | str], formula: str) -> tuple[str, str]:
    """The family and the kind of compound: ("sulfide", "thiophosphate") for Li6PS5Cl."""
    if not amounts and not re.search(r"[A-Z]", str(formula)):
        return UNCLASSIFIED, ""
    kind = ChemistryEngine.compound_class(amounts, str(formula))
    if kind in ("alloy", "element"):
        # No O, S, halogen or N: a pnictogen with an electropositive metal is its anion (Li3P, Li8SiP4).
        present = set(amounts) or set(re.findall(r"[A-Z][a-z]?", str(formula)))
        if present & _ELECTROPOSITIVE:
            kind = "phosphide" if "P" in present else "arsenide" if "As" in present else kind
    return _FAMILY_OF.get(kind, UNCLASSIFIED), kind


# ---------------------------------------------------------------------------
# One material, from all its rows
# ---------------------------------------------------------------------------
_STATE_CLASSES = {"amorphous", "glass-ceramic"}
# A formula with open shares — a variable x, y, z or δ beside an element or a number (Li3+xGexP1-xO4) — names a series
# of compositions; one that joins compounds with a dash (Li4SiO4-Li3PO4, 30Li2O-20TiO2-30P2O5) a mixture. "F-doped
# …" is neither.


def _has_variable(name: str) -> bool:
    """Whether a formula has an open share: a variable x, y, z or δ that is no part of an element symbol (Dy, Yb are
    elements; Li3+xGexP1-xO4, xLi2S-(100-x)P2S5 have variables), right after an element, a number, a sign or a bracket,
    and not inside a word ("oxide")."""
    from pymatgen.core import Element
    index, previous = 0, ""
    while index < len(name):
        char = name[index]
        if char.isupper():
            pair = name[index:index + 2]
            size = 2 if len(pair) == 2 and pair[1].islower() and Element.is_valid_symbol(pair) else 1
            valid = size == 2 or Element.is_valid_symbol(char)
            index, previous = index + size, "symbol" if valid else "word"
            continue
        if char in "xyzδ" and previous in ("", "symbol", "number", "sign") \
                and not (index + 1 < len(name) and name[index + 1].isalpha() and name[index + 1].islower()):
            return True
        previous = ("number" if char.isdigit() or char == "." else "sign" if char in "+-−()[]" else
                    "" if char.isspace() else "word")
        index += 1
    return False


_MIXTURE = re.compile(r"[A-Za-z0-9)\]]\s*[-–·]\s*\(?\d*(?:\.\d+)?\s*[A-Z](?![a-z]*-doped)")
# What classified a material well enough for it to stand as an analogue of another: its composition,
# what most of its papers state, or a prototype — not a type few papers state, nor a state.
# "observed structure": the family of its measured structure in Materials Project or COD (materials_project.py)
BY_COMPOSITION_TYPE = "inferred: the family of its composition type"
BY_FEW_PAPERS = "stated by only"
TOO_FEW = "too few of its papers state a structure"
OF_NO_FAMILY = "of none of the families"  # said of a measured structure (materials_project.identified)
_ESTABLISHED = ("known for this composition", "stated by ", "inferred: the family of its composition type",
                "observed structure")


def roles(amounts: dict[str, float | str]) -> tuple[frozenset, frozenset, frozenset]:
    """The mobile cations, the main framework cations (a dopant aside) and the anions of a
    composition."""
    numbers = _amounts(amounts)
    anions = _ANIONS if numbers.keys() & _ANIONS else {"P", "As", "Sb"}
    framework = {e: v for e, v in numbers.items() if e not in _MOBILE | anions and e != "H"}
    largest = max(framework.values(), default=0.0)
    main = {e for e, v in framework.items() if v >= 0.2 * largest}
    return (frozenset(e for e in numbers if e in _MOBILE), frozenset(main), frozenset(e for e in numbers if e in anions))


# Framework cations at least this large (pymatgen's average cationic radius, Å) sit on the large sites of a structure
# (the dodecahedra of a garnet, the A site of a perovskite): La, the rare earths, Y, Ca, Sr, Ba, Bi, Pb. The others
# (Al, Ga, In, Sc, Zr, Ti, Nb, Ta, the transition metals, Mg, Zn …) on its small sites.
LARGE_CATION = 0.98


@lru_cache(maxsize=None)
def _large(symbol: str) -> bool:
    try:
        from pymatgen.core import Element
        return float(Element(symbol).average_cationic_radius) >= LARGE_CATION
    except Exception:  # no radius known: taken as small
        return False


def site_contents(amounts: dict[str, float | str]) -> tuple[float, float]:
    """The large and the small framework cations per anion (mobile cations and H aside; the centres of the polyanions
    are small ones): 1/3 and 1/3 for DyGaO3, 1/4 and 5/12 for Gd3Ga5O12 — two compositions of one composition type
    (M2X3), two structures."""
    numbers = _amounts(amounts)
    mobile, _, anions = roles(amounts)
    x = sum(numbers[e] for e in anions)
    if not x:
        return 0.0, 0.0
    framework = {e: v for e, v in numbers.items() if e not in mobile | anions and e != "H"}
    large = sum(v for e, v in framework.items() if _large(e))
    return large / x, (sum(framework.values()) - large) / x


def analogous(a: "Material", b: "Material") -> bool:
    """Whether two materials are analogues — a doped or substituted variant of the other: the same
    composition type and family, the same stoichiometry (A, M and X per formula unit within 15%),
    the same large and small framework cations per anion (within 15%, or a tenth of the framework and at least
    0.03: a dopant aside), the same anions and mobile cations, the same polyanion centres (P, Si, Ge, ...) and a main
    framework cation in common. Na2.88Sb0.88W0.12S4 is one of Na3SbS4, Li3Er0.6Y0.4Cl6 of
    Li3ErCl6; ZrO2 is none of a zirconium phosphate, LiBiO2 none of a garnet, LixMn2O4 none of a
    perovskite titanate, DyGaO3 (a perovskite) none of the garnet Gd3Ga5O12 — and Li3ScCl6 none of Li3YCl6, as the
    Li3MX6 halides change structure with the size of M (only the symmetry their papers state tells them apart:
    step 5)."""
    return _Signature.of(a).analogous(_Signature.of(b))


@dataclass(frozen=True)
class _Signature:
    """What `analogous` compares of a material, worked out once: compared pair by pair, thousands of materials had it
    worked out millions of times."""
    key: tuple | None  # what must be the same: the composition type and family, the mobile cations, anions and centres
    stoichiometry: tuple[float, ...] = ()
    sites: tuple[float, float] = (0.0, 0.0)
    main: frozenset = frozenset()

    @classmethod
    def of(cls, m: "Material") -> "_Signature":
        kind = composition_type(m.amounts)
        if not kind:
            return cls(None)
        mobile, main, anions = roles(m.amounts)
        return cls((m.kind(), mobile, anions, (main & _POLYANION_CENTRES) - anions), kind[1:], site_contents(m.amounts), main)

    def analogous(self, other: "_Signature") -> bool:
        if self.key is None or self.key != other.key:
            return False
        if any(abs(u - v) > 0.15 * max(u, v, 0.1) for u, v in zip(self.stoichiometry, other.stoichiometry)):
            return False
        # The large and the small sites filled alike: CaFeSi2O6 (a pyroxene) has the cations of the garnet Ca3Fe2(SiO4)3,
        # and the composition type, but not their proportions.
        room = max(0.1 * max(sum(self.sites), sum(other.sites)), 0.03)  # a dopant: up to a tenth of the framework
        if any(abs(u - v) > max(0.15 * max(u, v), room) for u, v in zip(self.sites, other.sites)):
            return False
        return bool(self.main & other.main)


def classify_the_rest(materials: list["Material"]) -> None:
    """Steps 7 and 8, for the materials nothing about themselves classifies: the family of their
    analogues — when those agree on one — else no known crystal family."""
    established = [m for m in materials if m.structure_type not in (UNCLASSIFIED, *_STATE_CLASSES)
                   and m.structure_type_basis.startswith(_ESTABLISHED)
                   and not m.structure_type_basis.startswith(BY_FEW_PAPERS)
                   # A perovskite known by its composition alone speaks for itself only: the rule has already judged
                   # its variants, and what it left out (the layered Li2La2Ti3O10) is none.
                   and not (m.structure_type == "perovskite" and m.structure_type_basis.startswith(BY_COMPOSITION_TYPE))]
    # Only the materials of its own type, ions and anions can be its analogues: the others are not looked at.
    alike_by_key: dict[tuple, list[tuple[_Signature, "Material"]]] = {}
    for other in established:
        signature = _Signature.of(other)
        if signature.key is not None:
            alike_by_key.setdefault(signature.key, []).append((signature, other))
    for m in materials:
        if m.structure_type != UNCLASSIFIED:
            continue
        kind = m.kind()
        # nor from its analogues, for a material of a type named after a compound (see Material.classify)
        mine = _Signature.of(m)
        # nor when hardly any of its papers state a structure and the one measured is of none of the families: WO3,
        # amorphous in 3 of its 12 papers, is no Wadsley-Roth phase like Nb14W3O44.
        too_few = m.structure_type_basis if m.structure_type_basis.startswith(TOO_FEW) else ""
        alike = [] if m.prototypes or (too_few and OF_NO_FAMILY in m.observed) else \
            [other for signature, other in alike_by_key.get(mine.key, ()) if mine.analogous(signature)]
        votes = Counter(other.structure_type for other in alike)
        if votes:
            label, count = votes.most_common(1)[0]
            if count >= 2 * sum(votes.values()) / 3:
                names = ", ".join(sorted(other.name for other in alike if other.structure_type == label)[:3])
                m.structure_type = label
                m.structure_type_basis = (f"inferred: the type of its analogues, {kind}s of the same ions "
                                          f"({count} of {sum(votes.values())}: {names})")
                continue
        what = (f"its composition type is {kind}" if composition_type(m.amounts) else
                f"a {m.family} mixture whose shares are open" if has_open_shares(m.amounts) else
                "an element" if len(m.amounts) == 1 else "an intermetallic")
        named = m.prototypes.most_common()
        m.structure_type = NO_FAMILY
        m.structure_type_basis = (f"none of the known crystal families is stated by {'enough of ' if too_few else ''}"
                                  f"its papers, known for its composition or shared by its analogues; {what}"
                                  + (f"; {too_few}" if too_few else "")
                                  + (f"; a type named after a compound is given for it: "
                                     f"{', '.join(label for label, _ in named)}" if named else ""))


@dataclass
class Material:
    key: str
    amounts: dict[str, float | str]
    spellings: Counter = field(default_factory=Counter)
    occurrences: list[tuple[str, str]] = field(default_factory=list)   # (database, paper_id)
    stated_types: dict[str, set] = field(default_factory=dict)        # type → the papers that state it
    systems: Counter = field(default_factory=Counter)
    polymorphs: Counter = field(default_factory=Counter)
    space_groups: Counter = field(default_factory=Counter)
    states: dict[str, set] = field(default_factory=dict)
    # The papers that describe a crystal: a family, a crystal system, a space group, a phase or a type of it.
    crystalline: set = field(default_factory=set)
    prototypes: Counter = field(default_factory=Counter)  # types named after a compound: stated or known
    structure_type: str = UNCLASSIFIED
    structure_type_basis: str = ""
    # A measured structure of it (or of its parent compound) in a structure database, even of none of the families:
    # what it says (materials_project.identified), "" when none was found. It tells a crystalline material.
    observed: str = ""
    family: str = UNCLASSIFIED
    compound_class: str = ""
    # The conducting ions its transport values are of (mme.extraction.species.conducting_ion), with how many values each.
    mobile_ions: Counter = field(default_factory=Counter)

    @property
    def name(self) -> str:
        """Its most frequent spelling, the shortest one among equals."""
        return min(self.spellings, key=lambda spelling: (-self.spellings[spelling], len(spelling), spelling))

    @property
    def papers(self) -> list[str]:
        return list(dict.fromkeys(paper for _, paper in self.occurrences))

    @property
    def databases(self) -> list[str]:
        return list(dict.fromkeys(database for database, _ in self.occurrences))

    def add(self, database: str, paper: str, formula: str, structure: str) -> None:
        self.spellings[formula] += 1
        self.occurrences.append((database, paper))
        labels = structure_labels(structure)
        for label in labels.types:
            self.stated_types.setdefault(label, set()).add((database, paper))
        for label in labels.states:
            self.states.setdefault(label, set()).add((database, paper))
        if labels.types or labels.systems or labels.space_groups or labels.polymorphs or labels.prototypes:
            self.crystalline.add((database, paper))
        self.prototypes.update(labels.prototypes)
        self.systems.update(labels.systems)
        self.polymorphs.update(labels.polymorphs)
        self.space_groups.update(labels.space_groups)

    def votes(self) -> str:
        """What the papers state, most stated first: "NASICON 3 papers · garnet 1 paper"."""
        ranked = sorted(self.stated_types.items(), key=lambda item: (-len(item[1]), item[0]))
        return " · ".join(f"{label} {len(papers)} paper{'s' if len(papers) != 1 else ''}" for label, papers in ranked)

    def classify(self) -> None:
        """Steps 1 to 6: what the material itself settles. Steps 7 and 8 need the other materials:
        see `classify_the_rest`."""
        self.family, self.compound_class = chemical_family(self.amounts, self.name)
        if self.family == "halide":
            # "Layered" in a paper on a Li3MX6 halide describes the anion stacking its monoclinic and
            # trigonal phases share — not the family of the layered oxides.
            self.stated_types.pop("layered", None)
        found, basis = type_from_composition(self.amounts)
        if found and found not in KNOWN_FAMILIES:  # a type named after a compound that is no family here
            self.prototypes[found] += 1
            found = None
        if found:
            stated = set(self.stated_types) - {found}
            note = f"; the papers also state {', '.join(sorted(stated))}" if stated else ""
            self.structure_type, self.structure_type_basis = found, basis + note
            return
        self.structure_type, self.structure_type_basis = self._stated()
        if self.structure_type != UNCLASSIFIED:
            return
        # A material of a type named after a compound that is no family here (UCl3-type, Li7P3S11-type) has a
        # structure of its own: no family is inferred for it from its formula. Only papers stating a family
        # classify it.
        found = None if self.prototypes else prototype(self.amounts)
        if found:
            self.structure_type = found
            self.structure_type_basis = f"{BY_COMPOSITION_TYPE} ({self.kind()})"
            return
        few = self._stated_by_few()
        if few:
            label, papers = max(few, key=lambda item: (len(item[1]), item[0]))
            self.structure_type = label
            self.structure_type_basis = f"{BY_FEW_PAPERS} {len(papers)} of the {len(self.papers)} paper(s) of this material"

    def _stated_by_few(self) -> list[tuple[str, set]]:
        """The families and the states fewer of its papers state than `_stated` asks, but not hardly any of them. A
        state gives way to a crystal as many papers describe: monoclinic in 19 papers and amorphous in 2 is no glass."""
        total = len(self.papers)
        return [*((label, papers) for label, papers in self.stated_types.items() if len(papers) > FEW_TYPE_SHARE * total),
                *((label, papers) for label, papers in self.states.items()
                  if len(papers) > max(FEW_STATE_SHARE * total, len(self.crystalline)))]

    def nature(self) -> tuple[str, str]:
        """What kind of solid it is, and how that is known: crystalline, amorphous or glass, glass-ceramic (as its
        papers state), a metal or alloy, a hybrid organic-inorganic or molecular compound, a solid-solution series
        (Li3+xGexP1-xO4) or a mixture of compounds (Li4SiO4-Li3PO4, 30Li2O-20TiO2-…-30P2O5) — else not known.
        What its papers state comes first; a crystal family, a stated crystal system or space group, or a measured
        structure in a database (Materials Project, COD …) makes it crystalline."""
        label, basis = self.structure_type, self.structure_type_basis
        if label in _STATE_CLASSES:
            return ("glass-ceramic" if label == "glass-ceramic" else "amorphous or glass"), basis
        if label not in (UNCLASSIFIED, NO_FAMILY):
            return "crystalline", f"its crystal family, {label}: {basis}"
        if self.systems or self.space_groups:
            stated = [*(label for label, _ in self.systems.most_common()), *(g for g, _ in self.space_groups.most_common())]
            return "crystalline", f"its papers state a crystal system or space group ({', '.join(stated[:3])})"
        if self.observed:
            return "crystalline", self.observed
        if self.family == "element_or_alloy":
            return "metal or alloy", "an element or an intermetallic, by its composition"
        numbers = _amounts(self.amounts)
        if "C" in numbers and "H" in numbers:
            return "hybrid organic-inorganic or molecular", "carbon and hydrogen in its composition (an organic part)"
        name = self.name
        if has_open_shares(self.amounts) or _has_variable(name):
            return "solid-solution series", f"its formula has open shares ({name}): a series of compositions"
        if _MIXTURE.search(name):
            return "mixture of compounds", f"its formula joins compounds ({name}): a composite, a glass system or " \
                                           "a mixture"
        if self.states:
            label, papers = max(self.states.items(), key=lambda item: (len(item[1]), item[0]))
            return ("glass-ceramic" if label == "glass-ceramic" else "amorphous or glass"), \
                f"stated by only {len(papers)} of the {len(self.papers)} paper(s) of this material"
        return "not known", "its papers state neither a structure nor a state, and no measured structure was found"

    def kind(self) -> str:
        """Its composition type, "A3MX6 halide"."""
        found = composition_type(self.amounts)
        return f"{found[0]} {self.family}" if found else self.family

    def _stated(self) -> tuple[str, str]:
        """The class what the papers state gives, when enough of them state it; why not, otherwise."""
        total = len(self.papers)
        too_few = []
        if self.stated_types:
            ranked = sorted(self.stated_types.items(), key=lambda item: (-len(item[1]), item[0]))
            label, papers = ranked[0]
            if len(papers) >= TYPE_SHARE * total:
                basis = f"stated by {len(papers)} of the {total} paper(s) of this material"
                if len(ranked) > 1:
                    basis += f" (also stated: {', '.join(other for other, _ in ranked[1:])})"
                return label, basis
            too_few.append(f"{label} by {len(papers)} of {total}")
        if self.states:
            label, papers = max(self.states.items(), key=lambda item: (len(item[1]), item[0] == "amorphous"))
            if len(papers) > STATE_SHARE * total:
                return label, f"stated by {len(papers)} of the {total} paper(s): no crystal structure"
            too_few.append(f"{label} by {len(papers)} of {total}")
        if too_few:
            return UNCLASSIFIED, f"{TOO_FEW} ({'; '.join(too_few)})"
        return UNCLASSIFIED, "not stated by its papers and not known for this composition"

    def row(self, energies: list[float], conductivities: list[float],
            by_component: dict[str, list[float]] | None = None) -> dict[str, object]:
        """Its line in materials.csv of a classification folder. `by_component`: its activation
        energies by the transport component they describe (bulk, grain_boundary, total)."""
        def joined(counter: Counter) -> str:
            return " | ".join(label for label, _ in counter.most_common()) or "none stated by its papers"

        energies, conductivities = sorted(energies), sorted(conductivities)
        nature = self.nature()
        components: dict[str, object] = {}
        for component in COMPONENTS:
            values = sorted((by_component or {}).get(component, []))
            components[f"n_Ea_{component}"] = len(values)
            components[f"Ea_{component}_min_eV"] = values[0] if values else f"no {COMPONENT_WORDS[component]} value reported"
        return {
            "material": self.name,
            "spellings": " | ".join(s for s, _ in self.spellings.most_common()),
            "composition": json.dumps(self.amounts, ensure_ascii=False) if self.amounts else "its formula names no element",
            "crystal_structure": self.structure_type,
            "crystal_structure_basis": self.structure_type_basis,
            "structure_types_stated": self.votes() or "none stated by its papers",
            "nature": nature[0],
            "nature_basis": nature[1],
            "composition_type": self.kind(),
            "structure_family": self.family,
            "compound_class": self.compound_class or self.family,
            "mobile_ions": " | ".join(ion for ion, _ in sorted(self.mobile_ions.items(), key=lambda i: (-i[1], ion_position(i[0]))))
                           or "no transport value of a conducting ion",
            "crystal_systems": joined(self.systems),
            "polymorphs": joined(self.polymorphs),
            "space_groups": joined(self.space_groups),
            "n_papers": len(self.papers),
            "papers": " | ".join(self.papers),
            "databases": " | ".join(self.databases),
            "n_activation_energies": len(energies),
            "Ea_min_eV": energies[0] if energies else "no activation energy reported",
            "Ea_median_eV": _median(energies) if energies else "no activation energy reported",
            "Ea_max_eV": energies[-1] if energies else "no activation energy reported",
            **components,
            "n_ionic_conductivities": len(conductivities),
            "sigma_max_S_cm": conductivities[-1] if conductivities else "no ionic conductivity reported",
            "material_key": self.key,
        }


def _median(values: list[float]) -> float:
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else round((values[middle - 1] + values[middle]) / 2, 6)


def number(text: object) -> float | None:
    """The number at the start of a cell: "0.31 eV" → 0.31, "1e-3 S/cm" → 0.001."""
    match = re.match(r"\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)", str(text))
    if not match:
        return None
    value = float(match.group(1))
    return value if math.isfinite(value) else None
