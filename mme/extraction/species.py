# mme/extraction/species.py
"""Which species moves — and is the value plausible.

An activation energy, a conductivity or a diffusion coefficient belongs to one moving species: Li+ in a
lithium conductor — but a paper on LLZO also gives the activation energy of Co cross-diffusion from the
cathode, and a paper on Li6PS5Cl the barrier of electron transfer at an interface. Those are not the ion
transport of the electrolyte, and a ranking that takes them in is wrong. `mobile_species` reads the
species off the value's sentence ("Co diffusion", "electron transfer", "Na+ migration"), else answers
from the material's composition and the paper's main ion — saying "assumed" and why.

`plausibility` flags the values outside the range usual for ion conductors (0.05–1.5 eV, 1e-12–0.1 S/cm,
…) or carried by another species: "check: …", else "in range"."""

from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache
from typing import Iterable, List, Optional, Tuple

from .chemistry import _amounts

STATED = "stated"

# The conducting ions of solid electrolytes, the most common first: (symbol, name, ion as written).
CARRIERS: List[Tuple[str, str, str]] = [
    ("Li", "lithium", "Li+"), ("Na", "sodium", "Na+"), ("K", "potassium", "K+"), ("Ag", "silver", "Ag+"),
    ("Cu", "copper", "Cu+"), ("Mg", "magnesium", "Mg2+"), ("Zn", "zinc", "Zn2+"), ("Ca", "calcium", "Ca2+"),
    ("Al", "alumin(?:i)?um", "Al3+"), ("Cs", "c(?:a)?esium", "Cs+"), ("Rb", "rubidium", "Rb+"),
]
ANIONS = [("H+", r"\bprotons?\b|\bproton(?:ic)?\b|\bH\s?\+(?![\w+])|\bhydrogen(?:[- ]ion)?\s+(?:diffus|migrat|conduct|transport)"),
          ("O2-", r"\boxide[- ]ions?\b|\bO\s?2\s?[−-](?![\w])|\boxygen(?:[- ]ion)?\s+(?:diffus|migrat|conduct|transport|vacanc)"),
          ("F-", r"\bfluoride[- ]ions?\b|\bF\s?[−-](?=[\s),.;])")]
ELECTRON = "electron"
ION_SPECIES = {ion for _, _, ion in CARRIERS} | {ion for ion, _ in ANIONS}
# The conducting ions in the order they are listed wherever values are kept apart by ion (the classification by
# property, the rankings, the ML datasets): the cations, the most common first, then H+, O2-, F-.
ION_ORDER: Tuple[str, ...] = tuple(ion for _, _, ion in CARRIERS) + tuple(ion for ion, _ in ANIONS)
_ION_SPELLINGS = {**{symbol.casefold(): ion for symbol, _, ion in CARRIERS},
                  **{ion.casefold(): ion for ion in ION_ORDER}, "h": "H+", "o": "O2-", "f": "F-"}


def conducting_ion(species: str) -> str:
    """The conducting ion a value's `mobile_ion` names, in one spelling: "Li+", "li +", "Li" → "Li+", "O2−" → "O2-".
    "" for a species that is no conducting ion — "electron", an element said to move such as "Co" — or none."""
    text = re.sub(r"\s+", "", str(species or "")).replace("−", "-").replace("–", "-").casefold()
    return _ION_SPELLINGS.get(text, "")


def ion_position(ion: str) -> int:
    """Where an ion comes in ION_ORDER (an unknown one last): to list the ions always in the same order."""
    return ION_ORDER.index(ion) if ion in ION_ORDER else len(ION_ORDER)


def ion_folder(ion: str) -> str:
    """An ion as a folder or file name: "Li+" → "Li", "Mg2+" → "Mg2", "O2-" → "O2-"."""
    return ion.replace("+", "")

_MOVES = r"(?:diffus\w*|interdiffus\w*|cross[- ]diffus\w*|migrat\w*|conduct\w*|transport\w*|hopping|hops?|mobility|motion)"
# Other elements a sentence may say move — from a cathode, a dopant, a sintering aid — named or symbol.
_FOREIGN = {"Co": "cobalt", "Ni": "nickel", "Mn": "manganese", "Fe": "iron", "Ti": "titanium", "Zr": "zirconium",
            "La": "lanthanum", "Ta": "tantalum", "Ga": "gallium", "Cr": "chromium", "Nb": "niobium", "Ge": "germanium",
            "Sn": "tin", "Y": "yttrium", "In": "indium", "Si": "silicon", "P": "phosphorus", "S": "sulfur",
            "Se": "selenium", "Cl": "chlorine", "Br": "bromine", "I": "iodine", "B": "boron", "Sc": "scandium"}

# A symbol right after a number is a unit ("300 K conductivity"), not an ion.
_NOT_AFTER_NUMBER = r"(?<!\d)(?<!\d\s)"
_PATTERNS: List[Tuple[str, "re.Pattern"]] = []
for _symbol, _name, _ion in CARRIERS:
    charge = _ion[len(_symbol):-1]  # "" for Li+, "2" for Mg2+
    _PATTERNS.append((_ion, re.compile(
        rf"{_NOT_AFTER_NUMBER}\b{_symbol}\s?{charge}\+(?![\w+])"           # Li+, Mg2+
        rf"|{_NOT_AFTER_NUMBER}\b{_symbol}\s?{charge}\+?[- ]?ions?\b"       # Li-ion, Li+ ions
        rf"|\b(?i:{_name})[- ]ions?\b"                                       # lithium ion
        rf"|{_NOT_AFTER_NUMBER}\b(?:{_symbol}|(?i:{_name}))(?:[- ]ion)?\s+{_MOVES}")))  # Li diffusion
for _ion, _pattern in ANIONS:
    _PATTERNS.append((_ion, re.compile(_pattern, re.IGNORECASE)))
# Symbols as written (case matters: "CO" is no cobalt), names in any case. "In" and "I" are left out as
# symbols: "In conductivity measurements, …" is no indium.
_FOREIGN_SYMBOLS = sorted((s for s in _FOREIGN if s not in ("In", "I")), key=len, reverse=True)
_FOREIGN_MOVES = re.compile(rf"{_NOT_AFTER_NUMBER}\b(?:({'|'.join(_FOREIGN_SYMBOLS)})|(?i:({'|'.join(_FOREIGN.values())})))"
                            rf"(?:[- ](?:ion|atom|cation)s?)?\s+{_MOVES}")
_BY_NAME = {name: symbol for symbol, name in _FOREIGN.items()}
_ELECTRON = re.compile(r"\belectrons?\b(?![- ](?:microscop|diffraction|beam|energy[- ]loss|backscatter|probe|"
                       r"paramagnetic|spin|density|localization|configuration|structure|withdraw|donat|count))"
                       r"|\belectronic\s+(?:conduct|transport|leak)|\bpolarons?\b|\bholes?\s+(?:conduct|transport|"
                       r"carrier|mobility|polaron)", re.IGNORECASE)


def stated_species(sentence: str) -> List[Tuple[str, str]]:
    """Every species the sentence says moves, as (species, the words), in this order: an element said to
    move that is no conducting ion ("Co diffusion"), the conducting ions, the electron."""
    return list(_stated_species(sentence or ""))


@lru_cache(maxsize=256)  # each value of a sentence asks it again
def _stated_species(text: str) -> Tuple[Tuple[str, str], ...]:
    found: List[Tuple[str, str]] = []
    for match in _FOREIGN_MOVES.finditer(text):
        symbol = match.group(1) or _BY_NAME[match.group(2).lower()]
        found.append((symbol, match.group(0)))
    for ion, pattern in _PATTERNS:
        match = pattern.search(text)
        if match:
            found.append((ion, match.group(0)))
    match = _ELECTRON.search(text)
    if match:
        found.append((ELECTRON, match.group(0)))
    return tuple(found)


def carriers_of(formula: str) -> List[str]:
    """The conducting ions of a formula, the most common first: "Li6PS5Cl" -> ["Li+"]."""
    symbols = set(re.findall(r"[A-Z][a-z]?", formula or ""))
    return [ion for symbol, _, ion in CARRIERS if symbol in symbols]


# The ions of one charge are the carriers of a compound that holds one: the Al3+ of Li1.3Al0.3Ti1.7(PO4)3 and the Mg2+ of
# Li2.1Zr0.95Mg0.05Cl6 are dopants, however often the paper names them.
_ONE_CHARGE = frozenset(ion for _, _, ion in CARRIERS if ion[-2:-1].isalpha())
_SAID_TO_MOVE = {ion: re.compile(
    rf"\b(?:{symbol}(?:\s?\d?\s?\+)?|(?i:{name}))(?:[- ](?:ions?|cations?))?\s+(?:self-?)?{_MOVES}"
    rf"|{_MOVES}\s+(?:(?:barriers?|energ(?:y|ies)|coefficients?)\s+)?(?:of|for)\s+(?:the\s+)?(?:{symbol}(?![a-z])|(?i:{name}))")
    for symbol, name, ion in CARRIERS if ion not in _ONE_CHARGE}
# A compound mostly of these and oxygen conducts O2-, whatever is dissolved in it: Ce0.9Ca0.1O1.9, (La,Sr)(Ga,Mg)O3.
_OXIDE_ION_HOSTS = frozenset("Ce Zr Hf Bi Th Y Sc La Pr Nd Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Ga".split())
_ANION_ELEMENTS = frozenset("O F S Se Te Cl Br I N H".split())
_A_TRACE = 0.1  # of the cations: less than that of an element is a dopant, not the lattice an ion moves on


def _anion_carrier(formula: str) -> Tuple[str, str]:
    """(the anion that moves in a compound, why), when its composition says so: a fluoride with no cation of one charge to
    speak of (LaF3, Ce0.95Ca0.05F2.95), an oxide-ion conductor with a trace of Li or Ca in it. ("", "") otherwise."""
    amounts = _amounts(formula.split("-doped ")[-1], {}) or {}
    if not amounts or not all(isinstance(a, float) for a in amounts.values()):
        return "", ""
    anions = _ANION_ELEMENTS & set(amounts)
    cations = {e: a for e, a in amounts.items() if e not in _ANION_ELEMENTS}
    total = sum(cations.values())
    if not total or "C" in cations:
        return "", ""
    carriers = {e: cations[e] / total for e, _, ion in CARRIERS if e in cations and (ion in _ONE_CHARGE or anions == {"O"})}
    if anions == {"F"} and sum(carriers.values()) <= _A_TRACE and not {"B", "P"} & set(cations):
        return "F-", "a fluoride with no other mobile ion"
    if anions == {"O"} and carriers and sum(carriers.values()) <= _A_TRACE \
            and sum(a for e, a in cations.items() if e in _OXIDE_ION_HOSTS) / total >= 0.5:
        return "O2-", f"an oxide-ion conductor with a little {next(iter(carriers))} in it"
    return "", ""


def paper_ion(sentences: Iterable[str]) -> Tuple[Optional[str], int]:
    """The conducting ion a paper's values name most, and how many name it."""
    counts = Counter(ion for s in sentences for ion, _ in stated_species(s) if ion in ION_SPECIES)
    if not counts:
        return None, 0
    ion, n = counts.most_common(1)[0]
    return ion, n


def _quote(words: str) -> str:
    words = " ".join(words.split())
    return words if len(words) <= 60 else words[:57] + "…"


def mobile_species(prop: str, sentence: str, formula: str, main_ion: Optional[str] = None,
                   main_count: int = 0) -> Tuple[str, str]:
    """(the species, its basis) for a value of `prop` read from `sentence`, for the material `formula`.
    `main_ion`: the ion the paper's values name most (paper_ion)."""
    if prop == "Electronic_Conductivity":
        return ELECTRON, "the property (an electronic conductivity is carried by electrons and holes)"
    ions = carriers_of(formula)
    of_one_charge = [ion for ion in ions if ion in _ONE_CHARGE]
    stated = [(species, words) for species, words in stated_species(sentence)
              if not (of_one_charge and species in _SAID_TO_MOVE and not _SAID_TO_MOVE[species].search(sentence))]
    if of_one_charge and main_ion in _SAID_TO_MOVE:
        main_ion = None  # the dopant this paper is about
    if stated:
        foreign = [s for s in stated if s[0] not in ION_SPECIES and s[0] != ELECTRON]
        if foreign:
            # "Co diffusion" in a sentence about Li+: the value is Co's only if no conducting ion is said to move too.
            moving_ions = [s for s in stated if s[0] in ION_SPECIES]
            if not moving_ions:
                species, words = foreign[0]
                return species, f'{STATED} ("{_quote(words)}")'
        named = [s for s in stated if s[0] in ION_SPECIES]
        if named:
            own = [s for s in named if s[0] in ions] or named
            species, words = own[0]
            return species, f'{STATED} ("{_quote(words)}")'
        species, words = stated[0]
        return species, f'{STATED} ("{_quote(words)}")'
    anion, why = _anion_carrier(formula)
    if anion:
        return anion, f"assumed ({formula} is {why})"
    if len(ions) == 1:
        return ions[0], f"assumed (the only conducting-ion element of {formula})"
    if ions:
        if main_ion in ions:
            return main_ion, f"assumed (of the conducting ions of {formula}, the one this paper is about)"
        return ions[0], f"assumed (the first conducting ion of {formula}: {', '.join(ions)})"
    if main_ion:
        return main_ion, (f"assumed (the ion this paper is about: {main_count} of its values name it; "
                          f"{formula or 'the material'} names none)")
    return "NONE", "not stated (neither the paper nor the formula names a conducting ion)"


# What earlier versions wrote when nothing named an ion: Li+, a guess. Read as no ion at all.
_GUESSED = "no conducting ion is named or in the formula"


def recorded_ion(ion, basis="") -> str:
    """The species a row of a value table names, "" when none is known — also where an earlier version of the program
    wrote Li+ because nothing named an ion (its `basis` says so): that value belongs to no ion's ranking."""
    text = str(ion if ion is not None else "").strip()
    return "" if text.casefold() in ("", "none", "nan") or _GUESSED in str(basis or "") else text


# The range usual for each quantity, in the unit of the database. Outside it, a value is more often a misreading (another
# property, a lost exponent, another species) than a record. These are conventions of this program, not limits of
# physics or of a paper: docs/LIMITATIONS.md, section 5, says what each rests on.
RANGES = {
    "Activation_Energy": (0.05, 1.5, "eV"),
    "Ionic_Conductivity": (1e-12, 0.1, "S/cm"),
    "Electronic_Conductivity": (1e-14, 1e4, "S/cm"),
    "Diffusion_Coefficient": (1e-16, 1e-3, "cm²/s"),
}
# An ionic conductivity grows with temperature: Na3Zr2Si2PO12 passes 0.1 S/cm near 300 °C. For a value stated at 100 °C
# or more the upper limit is 10 S/cm: Nernst-Einstein gives 6.5 S/cm at 573 K for 2e22 ions per cm³ that all move as fast
# as in a liquid (1e-4 cm²/s).
_HOT_K, _HOT_CONDUCTIVITY = 373.0, 10.0
_KELVIN = re.compile(r"\s*(\d+(?:\.\d+)?)\s*K\s*$")


def _number(value) -> Optional[float]:
    try:
        number = float(str(value).split(" ", 1)[0])
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def _short(x: float) -> str:
    return f"{x:g}"


# What the extraction appends to `reported_as` for an activation energy that is not of an ion's migration
# (extractor._ROTATION, extractor._NOT_MIGRATION): "activation energy (of a rotation)".
_NOT_MIGRATION_MARK = re.compile(r'\(of (a rotation|an interfacial charge transfer|an electron transfer|a reaction)\)\s*$')


def plausibility(prop: str, value, species: str, reported_as: str = "", material_note: str = "",
                 temperature: object = "") -> str:
    """"in range", or "check: <why>" for a value outside the usual range of its quantity (at the `temperature` the paper
    states, "573.1 K": it moves the upper limit of an ionic conductivity), carried by a
    species that is no conducting ion, (an activation energy) of something else than ion migration, or of a
    material that is no candidate electrolyte (`material_note`, from scope.material_scope)."""
    reasons = [f"it is {material_note}"] if material_note else []
    kind = _NOT_MIGRATION_MARK.search(str(reported_as or ""))
    if kind:
        reasons.append(f"it is the activation energy of {kind.group(1)}, not of ion migration")
    number = _number(value)
    low, high, unit = RANGES.get(prop, (None, None, ""))
    kelvin = _KELVIN.match(str(temperature or ""))
    if prop == "Ionic_Conductivity" and kelvin and float(kelvin.group(1)) >= _HOT_K:
        high = _HOT_CONDUCTIVITY
    if number is not None and low is not None and not (low <= number <= high):
        reasons.append(f"{_short(number)} {unit} is outside the {_short(low)}–{_short(high)} {unit} usual for ion "
                       f"conductors")
    if prop != "Electronic_Conductivity" and species not in ION_SPECIES and species not in ("", "NONE"):
        what = "electrons" if species == ELECTRON else species
        reasons.append(f"it is the transport of {what}, not of a conducting ion")
    return "check: " + "; ".join(reasons) if reasons else "in range"
