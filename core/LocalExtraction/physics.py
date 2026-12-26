"""Do the values one paper gives of one material agree with each other? Two checks from the physics of hopping ions.

Nernst–Einstein: a conductivity and a diffusion coefficient at the same temperature give the density of the ions that
carry the charge,

    n / H = σ·kB·T / (q²·D)          (H, the Haven ratio: about 0.1 to 1)

No solid holds more than about 10^23 mobile ions per cm³ (Li2O, among the densest in lithium, holds 8·10^22), so n/H
above 10^24 is impossible, and below 10^19 almost none of the ions of the material would move. A chemical diffusion
coefficient holds the thermodynamic factor and is not compared, nor is a prefactor D0.

Prefactor: an activation energy and the conductivity near room temperature give the prefactor of σT = σ0·exp(-Ea/kBT).
For n = 10^22 cm⁻³, a jump of 3 Å and an attempt frequency of 10^13 Hz it is

    σ0 = n·q²·a²·ν / (6·kB) ≈ 10^4.4 S·K/cm

and the entropy of migration moves it by some decades each way. Outside 10^0 to 10^10 one of the two numbers is misread,
or they are of two samples. These limits are conventions of this program, set wide around that estimate.

A value is flagged only when no partner of it in the paper agrees with it. A flag says that one of the two numbers, or
the material or temperature of one, is worth a look: it does not say which, and nothing is left out because of it.

    python -m LocalExtraction.physics WebScraping/web_output      # the summary, and the values that disagree"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence, Tuple

from .conditions import condition
from .diffusion import CHEMICAL, PREFACTOR, diffusion_kind

K_B_EV, K_B_J, Q = 8.617333262e-5, 1.380649e-23, 1.602176634e-19  # CODATA 2018
CARRIERS = (19.0, 24.0)    # log10 of n/H, per cm³
PREFACTORS = (0.0, 10.0)   # log10 of σ0, S·K/cm
SAME_K = 5.0               # two temperatures this close are the same
ROOM_K = (288.0, 308.0)
_CHARGE = {"Mg2+": 2, "Zn2+": 2, "Ca2+": 2, "Al3+": 3, "O2-": 2}


class _Value(NamedTuple):
    id: str
    number: float
    kelvin: Optional[float]
    component: str
    ion: str


def carriers(sigma: float, diffusion: float, kelvin: float, charge: int = 1) -> float:
    """n/H in cm⁻³ from σ (S/cm), D (cm²/s) and T (K)."""
    return sigma * K_B_J * kelvin / ((charge * Q) ** 2 * diffusion)


def log_prefactor(sigma: float, energy: float, kelvin: float) -> float:
    """log10 of σ0 (S·K/cm) in σT = σ0·exp(-Ea/kBT)."""
    return math.log10(sigma * kelvin) + energy / (K_B_EV * kelvin * math.log(10))


def _rows(path: Path) -> Iterator[Dict[str, str]]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            yield from csv.DictReader(f)
    except OSError:
        return


def _values(folder: Path, prop) -> Iterator[Tuple[Tuple[str, str], _Value, Dict[str, str]]]:
    """The paper's own values of a table, each with its (paper, material)."""
    from .arrhenius import kelvin
    from .verification import row_id
    for row in _rows(folder / f"{prop.table}.csv"):
        try:
            number = float(row.get(prop.column, ""))
        except ValueError:
            continue
        if not 0 < number < math.inf or "cited" in (row.get("attribution") or "").lower():
            continue
        yield ((row.get("paper_id", ""), row.get("material_formula", "")),
               _Value(row_id(row, prop), number, kelvin(condition(row)[0])[0], row.get("transport_component", ""),
                      row.get("mobile_ion", "")), row)


def _einstein(sigma: _Value, diffusion: _Value) -> Optional[float]:
    if sigma.kelvin is None or diffusion.kelvin is None or abs(sigma.kelvin - diffusion.kelvin) > SAME_K or \
            sigma.ion != diffusion.ion:
        return None
    return math.log10(carriers(sigma.number, diffusion.number, sigma.kelvin, _CHARGE.get(sigma.ion, 1)))


def _said(name: str, found: List[Tuple[float, str]], limits: Tuple[float, float]) -> str:
    """The flag of a value whose every partner is out of the limits; "" when one agrees, or there is none."""
    if not found or any(limits[0] <= x <= limits[1] for x, _ in found):
        return ""
    x, other = min(found, key=lambda f: min(abs(f[0] - limits[0]), abs(f[0] - limits[1])))
    exponent = f"10^{x:.1f}" if abs(x) < 1000 else "beyond any measure"
    return f"check: {name.format(other=other, value=exponent)} (10^{limits[0]:g} to 10^{limits[1]:g} expected)"


def cross_check(folder: Path, prop) -> Dict[str, str]:
    """The flags of one property's values (`prop`: a Property of LocalExtraction.verification), by value id. A value
    with no flag is not in it: it agrees, or the paper gives nothing to set it against."""
    from .verification import DIFFUSION, ENERGY, IONIC
    folder = Path(folder)
    if prop not in (ENERGY, IONIC, DIFFUSION):
        return {}
    sigmas: Dict[Tuple[str, str], List[_Value]] = defaultdict(list)
    for key, value, _ in _values(folder, IONIC):
        if value.kelvin is not None:
            sigmas[key].append(value)
    notes: Dict[str, List[str]] = defaultdict(list)

    if prop is not ENERGY:
        partners: Dict[str, List[Tuple[float, str]]] = defaultdict(list)
        for key, value, row in _values(folder, DIFFUSION):
            kind = row.get("diffusion_kind") or diffusion_kind(row.get("sentence", ""))[0]
            if kind in (CHEMICAL, PREFACTOR):
                continue
            for sigma in sigmas.get(key, ()):
                x = _einstein(sigma, value)
                if x is not None:
                    mine, other = (value.id, f"σ = {sigma.number:.2g} S/cm") if prop is DIFFUSION else \
                        (sigma.id, f"D = {value.number:.2g} cm²/s")
                    partners[mine].append((x, other))
        for identity, found in partners.items():
            note = _said("with the paper's {other}, Nernst–Einstein gives {value} mobile ions per cm³", found, CARRIERS)
            if note:
                notes[identity].append(note)

    if prop is not DIFFUSION:
        partners = defaultdict(list)
        for key, value, row in _values(folder, ENERGY):
            if row.get("energy_kind", "arrhenius") != "arrhenius":
                continue
            for sigma in sigmas.get(key, ()):
                if sigma.component != value.component or not ROOM_K[0] <= sigma.kelvin <= ROOM_K[1]:
                    continue
                mine, other = (value.id, f"σ = {sigma.number:.2g} S/cm") if prop is ENERGY else \
                    (sigma.id, f"Ea = {value.number:.3g} eV")
                partners[mine].append((log_prefactor(sigma.number, value.number, sigma.kelvin), other))
        for identity, found in partners.items():
            note = _said("with the paper's {other}, the prefactor is {value} S·K/cm", found, PREFACTORS)
            if note:
                notes[identity].append(note)
    return {identity: "; ".join(said) for identity, said in notes.items()}


def main(argv: Optional[Sequence[str]] = None) -> int:
    from .verification import DIFFUSION, ENERGY, IONIC
    parser = argparse.ArgumentParser(prog="python -m LocalExtraction.physics",
                                     description="Sets the conductivities, diffusion coefficients and activation "
                                                 "energies of one material in one paper against each other.")
    parser.add_argument("folder", help="a results folder (the tables of the values)")
    parser.add_argument("--all", action="store_true", help="list every value flagged, not the first ten of each table")
    args = parser.parse_args(argv)
    for prop in (ENERGY, IONIC, DIFFUSION):
        found = cross_check(Path(args.folder), prop)
        print(f"{prop.label}: {len(found)} values that no other value of their paper agrees with.")
        shown = 0
        for key, value, _ in _values(Path(args.folder), prop):
            if value.id in found and (args.all or shown < 10):
                shown += 1
                print(f"  - {key[1]} ({key[0]}), {value.number:.3g} {prop.unit}: {found[value.id]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
