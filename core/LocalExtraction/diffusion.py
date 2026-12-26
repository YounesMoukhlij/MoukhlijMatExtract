"""Which diffusion coefficient a value is: tracer, self, jump or chemical. They are different quantities.

    self       the random walk of the ion with no gradient: pulsed-field-gradient NMR, the mean-square displacement of a
               molecular-dynamics run
    tracer     that of a labelled atom (isotope exchange, SIMS profiles), D* = f·D with the correlation factor f
    jump       from the jump rate and distance (NMR relaxation, QENS), D = Γ·a²/6, without correlation
    chemical   under a gradient of composition: titration (GITT, PITT), Warburg impedance, interdiffusion. It holds the
               thermodynamic factor, which reaches decades in an electrode, and cannot be set against the others or used
               in the Nernst–Einstein relation
    prefactor  the D0 of D = D0·exp(-Ea/kT): no diffusion coefficient at a temperature

`diffusion_kind` reads it from the words next to the value, then from the sentence; "unspecified" when neither says."""
from __future__ import annotations

import re
from typing import Optional, Tuple

TRACER, SELF, JUMP, CHEMICAL, PREFACTOR, UNSPECIFIED = "tracer", "self", "jump", "chemical", "prefactor", "unspecified"
KINDS = (TRACER, SELF, JUMP, CHEMICAL, PREFACTOR, UNSPECIFIED)

# In the order they are asked: the name of the quantity before the method that gives it.
_NAMED = (
    (PREFACTOR, re.compile(r"(?i:\bpre-?\s?exponential|\bpre-?factors?\b|\bfrequency\s+factor)")),
    (CHEMICAL, re.compile(r"(?i)\bchemical\s+(?:\w+\s+)?diffusi|\binter-?diffusi|D̃|\bDchem\b|\bcoupled\s+diffusi|\bambipolar")),
    (TRACER, re.compile(r"(?i:\btracer\b|\bisotop(?:e|ic)\s+(?:exchange|diffusi|profile))|\bD\s?\*")),
    (SELF, re.compile(r"(?i)\bself-?\s?diffusi|\bDself\b")),
    (JUMP, re.compile(r"(?i:\bjump\s+diffusi|\bdiffusi\w+\s+from\s+the\s+jump)|\bD\s?J\b")),
)
# "D0" is the prefactor where an activation energy or the exponential stands beside it; alone, papers also write it
# for a coefficient at zero time, at infinite dilution, or in free solution.
_D0 = re.compile(r"\bD\s?[0₀](?![\w.,])")
_WITH_ENERGY = re.compile(r"(?i)\bactivation\s+energ|\bE\s?a\b|\bexp\b|\barrhenius\b")
_METHOD = (
    (CHEMICAL, re.compile(r"\b(?:GITT|PITT)\b|(?i:\bgalvanostatic\s+intermittent|\bpotentiostatic\s+intermittent|\bwarburg\b"
                          r"|\brandles|\bcyclic\s+voltamm|\bCV\s+curves?\b)")),
    (SELF, re.compile(r"\b(?:PFG|PGSE|AIMD|MSD)\b|(?i:\bpulsed[- ]field[- ]gradient|\bmean[- ]squared?[- ]displacement"
                      r"|\bmolecular\s+dynamics)")),
    (JUMP, re.compile(r"\bQENS\b|(?i:\bquasi-?elastic\s+neutron|\bspin[- ]lattice\s+relaxation|\bjump\s+rate)")),
    (TRACER, re.compile(r"\bSIMS\b|(?i:\bsecondary\s+ion\s+mass)")),
)
_CLAUSE = re.compile(r"[;]|\.\s|,\s|\b(?:and|while|whereas|but)\s")


def diffusion_kind(sentence: str, at: Optional[int] = None) -> Tuple[str, str]:
    """(the kind, its basis) of the diffusion coefficient whose number stands at `at` in its sentence."""
    text = sentence or ""
    clause = text
    if at is not None and 0 <= at <= len(text):
        start = max((m.end() for m in _CLAUSE.finditer(text) if m.end() <= at), default=0)
        end = min((m.start() for m in _CLAUSE.finditer(text) if m.start() > at), default=len(text))
        clause = text[start:end]
    named = _D0.search(clause)
    if named and _WITH_ENERGY.search(text):
        return PREFACTOR, f'stated ("{named.group(0)}")'
    for where in dict.fromkeys((clause, text)):
        found = [(kind, m.group(0)) for kind, pattern in _NAMED if (m := pattern.search(where))]
        if where is text and clause is not text:
            found = [f for f in found if f[0] != PREFACTOR]  # a D0 named elsewhere in the sentence is another number
        if len({kind for kind, _ in found}) == 1:
            return found[0][0], f'stated ("{found[0][1].strip()}")'
        if found:
            if where is clause and clause != text:
                return found[0][0], f'stated ("{found[0][1].strip()}")'
            return UNSPECIFIED, "the sentence names several kinds"
    methods = [(kind, m.group(0)) for kind, pattern in _METHOD if (m := pattern.search(text))]
    if len({kind for kind, _ in methods}) == 1:
        return methods[0][0], f'the method ("{methods[0][1].strip()}")'
    return UNSPECIFIED, "not stated" if not methods else "the sentence names several methods"
