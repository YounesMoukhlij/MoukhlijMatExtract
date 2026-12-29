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
or they are of two samples. These limits are conventions of this program, set wide around that estimate. Between them
and 10^2 to 10^7 the pair is possible but unusual: three quarters of the pairs measured in 29,700 papers on garnets and
NASICONs lie inside, around a median of 10^4.5 (docs/LIMITATIONS.md says what each of the two ranges finds).

So every value the paper gives something to set against has a verdict (`verdicts`), that of its partner that agrees best:

    agrees       a partner of it is inside the usual range
    unusual      none is, but one is inside the outer limits: worth a look when the value matters
    disagrees    none is inside the outer limits

Only what disagrees is flagged (`cross_check`). A flag says that one of the two numbers, or the material or temperature
of one, is worth a look: it does not say which, and nothing is left out because of it.

    python -m mme.extraction.physics WebScraping/web_output      # the summary, and the values that disagree"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence, Tuple

from .compare import MIN_PAPERS
from .conditions import condition
from .diffusion import CHEMICAL, PREFACTOR, diffusion_kind

K_B_EV, K_B_J, Q = 8.617333262e-5, 1.380649e-23, 1.602176634e-19  # CODATA 2018
CARRIERS = (19.0, 24.0)    # log10 of n/H, per cm³
PREFACTORS = (0.0, 10.0)   # log10 of σ0, S·K/cm
USUAL_PREFACTORS = (2.0, 7.0)
AGREES, UNUSUAL, DISAGREES = "agrees", "unusual", "disagrees"
SAME_K = 5.0               # two temperatures this close are the same
ROOM_K = (288.0, 308.0)
_CHARGE = {"Mg2+": 2, "Zn2+": 2, "Ca2+": 2, "Al3+": 3, "O2-": 2}


class _Value(NamedTuple):
    id: str
    number: float
    kelvin: Optional[float]
    component: str
    ion: str


class Verdict(NamedTuple):
    status: str   # agrees / unusual / disagrees
    text: str     # against what, and what the pair gives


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


def _judge(name: str, found: List[Tuple[float, str]], limits: Tuple[float, float],
           usual: Tuple[float, float]) -> Verdict:
    """The verdict of a value from all its partners (log10 of what each pair gives, the partner): that of the best."""
    def outside(x: float, bounds: Tuple[float, float]) -> float:
        return max(bounds[0] - x, x - bounds[1], 0.0)

    x, other = min(found, key=lambda f: (outside(f[0], usual), abs(f[0] - sum(usual) / 2)))
    exponent = f"10^{x:.1f}" if abs(x) < 1000 else "beyond any measure"
    text = name.format(other=other, value=exponent)
    if not outside(x, usual):
        return Verdict(AGREES, text)
    if not outside(x, limits):
        return Verdict(UNUSUAL, f"{text} (10^{usual[0]:g} to 10^{usual[1]:g} is usual)")
    return Verdict(DISAGREES, f"{text} (10^{limits[0]:g} to 10^{limits[1]:g} expected)")


def verdicts(folder: Path, prop) -> Dict[str, Verdict]:
    """The verdict of one property's values (`prop`: a Property of mme.extraction.verification), by value id. A value
    the paper gives nothing to set against is not in it. A value both checks judge has the worse of the two."""
    from .verification import DIFFUSION, ENERGY, IONIC
    folder = Path(folder)
    if prop not in (ENERGY, IONIC, DIFFUSION):
        return {}
    sigmas: Dict[Tuple[str, str], List[_Value]] = defaultdict(list)
    for key, value, _ in _values(folder, IONIC):
        if value.kelvin is not None:
            sigmas[key].append(value)
    judged: Dict[str, List[Verdict]] = defaultdict(list)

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
            judged[identity].append(_judge("with the paper's {other}, Nernst–Einstein gives {value} mobile ions per cm³",
                                           found, CARRIERS, CARRIERS))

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
            judged[identity].append(_judge("with the paper's {other}, the prefactor is {value} S·K/cm", found, PREFACTORS,
                                           USUAL_PREFACTORS))

    order = (AGREES, UNUSUAL, DISAGREES)
    result = {}
    for identity, each in judged.items():
        status = max((v.status for v in each), key=order.index)
        result[identity] = Verdict(status, "; ".join(v.text for v in each if v.status == status))
    return result


def cross_check(folder: Path, prop) -> Dict[str, str]:
    """The flags of one property's values, by value id: those that no other value of their paper agrees with."""
    return {identity: f"check: {verdict.text}" for identity, verdict in verdicts(folder, prop).items()
            if verdict.status == DISAGREES}


def _other_papers(folder: Path, prop) -> Tuple[int, int]:
    """How many of the papers' own values the other papers give something to set against (compare.py), and how many of
    those lie far from them."""
    from .compare import Comparison
    rows = {value.id: row for _, value, row in _values(folder, prop)}
    comparison = Comparison(rows, lambda identity: None, prop)
    return sum(comparison.place(i) is not None for i in rows), sum(comparison.far(i) for i in rows)


def main(argv: Optional[Sequence[str]] = None) -> int:
    from .verification import DIFFUSION, ENERGY, IONIC
    parser = argparse.ArgumentParser(prog="python -m mme.extraction.physics",
                                     description="Sets the conductivities, diffusion coefficients and activation "
                                                 "energies of one material in one paper against each other.")
    parser.add_argument("folder", help="a results folder (the tables of the values)")
    parser.add_argument("--all", action="store_true", help="list every value that disagrees, not the first ten of each table")
    args = parser.parse_args(argv)
    for prop in (ENERGY, IONIC, DIFFUSION):
        found = verdicts(Path(args.folder), prop)
        counts = Counter(verdict.status for verdict in found.values())
        own = {value.id for _, value, _ in _values(Path(args.folder), prop)}
        print(f"{prop.label}: {len(own):,} different values of the papers' own; {len(found):,} have a value of their paper "
              f"to be set against: {counts[AGREES]:,} agree, {counts[UNUSUAL]:,} are unusual, {counts[DISAGREES]:,} disagree.")
        compared, far = _other_papers(Path(args.folder), prop)
        print(f"  Set against the same material in {MIN_PAPERS} other papers or more: {compared:,}, of which {far:,} lie far "
              "from them.")
        shown: set = set()
        for key, value, _ in _values(Path(args.folder), prop):
            verdict = found.get(value.id)
            if verdict and verdict.status == DISAGREES and value.id not in shown and (args.all or len(shown) < 10):
                shown.add(value.id)
                print(f"  - {key[1]} ({key[0]}), {value.number:.3g} {prop.unit}: {verdict.text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
