# mme/extraction/identity.py
"""When two rows are of one material: the one answer for the duplicates, the comparison of papers, the classification,
the ranking and the ML datasets.

The composition decides, not the spelling: Li1.3Al0.3Ti1.7(PO4)3 and Li1.3Ti1.7Al0.3(PO4)3 are one material. A sample
named after its parent ("Ga-doped Li7La3Zr2O12", whose composition is written as the parent's) is another one: its
dopant is added to the key. The phase is kept apart (`polymorph`): whoever compares decides whether two phases of one
composition are one material."""

from __future__ import annotations

import json
import re
from typing import Dict, Tuple, Union

from .chemistry import dopant_suffix, doping

ELEMENTS = frozenset(
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y "
    "Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re "
    "Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg "
    "Cn Nh Fl Mc Lv Ts Og".split())
Amount = Union[float, str]  # a number, or the open subscript of a series ("1-x")

_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")
_CRYSTAL_SYSTEMS = ("cubic", "tetragonal", "orthorhombic", "monoclinic", "hexagonal", "trigonal",
                    "rhombohedral", "triclinic")
_DISORDERED = ("amorphous", "glass-ceramic", "glass", "glassy")
_GREEK = {"α": "α", "alpha": "α", "β": "β", "ꞵ": "β", "beta": "β", "γ": "γ", "gamma": "γ", "δ": "δ", "delta": "δ"}
_GREEK_PHASE = re.compile(rf"({'|'.join(_GREEK)})(?:[\s\-−‐–]*(?:phase|form|type|polymorph))?", re.IGNORECASE)


def polymorph(structure: str) -> str:
    """The phase a structure names — "cubic | garnet" → "cubic", "β-phase" → "β-phase" — and
    nothing when it only names a family (garnet, NASICON): two phases of one composition are two
    materials to whoever asks for them apart, a family is not."""
    for label in (part.strip() for part in structure.split("|")):
        lowered = label.casefold()
        if lowered in _CRYSTAL_SYSTEMS or lowered in _DISORDERED:
            return lowered
        greek = _GREEK_PHASE.fullmatch(label)
        if greek:
            return f"{_GREEK[greek.group(1).casefold()]}-phase"
    return ""


def composition(cell: object) -> Dict[str, Amount]:
    """The composition of the `elements` / `composition` column: {"Li": 7.0, "La": 3.0, ...};
    an open subscript of a series stays text ("1-x"). {} when the cell holds none."""
    try:
        amounts = json.loads(str(cell)) if cell and str(cell).strip().startswith("{") else {}
    except ValueError:
        return {}
    if not isinstance(amounts, dict):
        return {}
    return {symbol: (float(amount) if isinstance(amount, (int, float)) and not isinstance(amount, bool) else str(amount))
            for symbol, amount in amounts.items()}


def spelled(formula: str) -> str:
    return "".join(str(formula).translate(_SUBSCRIPTS).split())


def material_key(amounts: Dict[str, Amount], formula: str) -> str:
    """What makes two rows one material: the composition when there is one, with the dopant of a sample named after its
    parent ("La3 Li7 O12 Zr2 + Ga"); otherwise the formula as it is spelled."""
    if not amounts:
        return f"formula:{spelled(formula)}"
    return " ".join(f"{symbol}{round(amount, 4):g}" if isinstance(amount, float) else f"{symbol}[{''.join(amount.split())}]"
                    for symbol, amount in sorted(amounts.items())) + dopant_suffix(str(formula))


def elements(amounts: Dict[str, Amount], formula: str) -> Tuple[str, ...]:
    """The elements a material is made of, its dopants included."""
    if amounts:
        return tuple(sorted({*amounts, *doping(formula)[0]}))
    return tuple(sorted({symbol for symbol in re.findall(r"[A-Z][a-z]?", spelled(formula)) if symbol in ELEMENTS}))
