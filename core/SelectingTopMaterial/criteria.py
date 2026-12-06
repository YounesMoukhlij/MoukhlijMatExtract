# SelectingTopMaterial/criteria.py
"""The rule of the selection: the classes a material falls into, read from a criteria file — by its activation energy
(criteria.toml, the default), the lower the better:

    Ea < 0.25 eV    Superionic
    Ea < 0.30 eV    Performant
    Ea < 0.40 eV    Acceptable
    otherwise       Rejected

every limit exclusive, so a value that sits exactly on one belongs to the class after it (0.25 eV is Performant,
0.40 eV is Rejected); or by its room-temperature ionic conductivity (criteria_conductivity.toml), the higher the
better:

    σ ≥ 1e-3 S/cm   Superionic
    σ ≥ 1e-4 S/cm   Performant
    σ ≥ 1e-5 S/cm   Acceptable
    otherwise       Rejected

a value on a limit reaching it (1e-3 S/cm is Superionic). Conductivities span orders of magnitude: they are compared,
weighed and called borderline on a log scale (decades)."""

from __future__ import annotations

import math
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CRITERIA = Path(__file__).with_name("criteria.toml")
# The criteria shipped for each kind of material a database can be about (LocalExtraction/scope.py).
DOMAIN_CRITERIA = {"electrolyte": DEFAULT_CRITERIA, "cathode": Path(__file__).with_name("criteria_cathode.toml"),
                   "anode": Path(__file__).with_name("criteria_anode.toml")}
CONDUCTIVITY_CRITERIA = Path(__file__).with_name("criteria_conductivity.toml")

# How one value is chosen for a material that has several, and what each choice means.
POLICIES = {
    "consensus": "confidence-weighted median of the material's values",
    "optimistic": "best value reported for the material (lowest Ea, highest conductivity)",
    "conservative": "worst value reported for the material (highest Ea, lowest conductivity)",
}


def format_conductivity(value: float) -> str:
    """A conductivity as the limits are written: two significant digits, the power of ten short (1.2e-3, 1.0e-4)."""
    return re.sub(r"e([+-])0*(\d)", lambda m: f"e{'-' if m.group(1) == '-' else ''}{m.group(2)}", f"{value:.1e}")


@dataclass(frozen=True, slots=True)
class Quantity:
    """What a ranking compares: the property, how the database and the tables written name it, and which way is
    better."""
    key: str                # activation_energy | ionic_conductivity
    name: str               # "activation energy"
    plural: str             # "activation energies"
    symbol: str             # "Ea"
    unit: str               # "eV"
    table: str              # the database's table of it
    columns: tuple          # its value column there (the first), and those of earlier versions
    column: str             # the column of the tables written
    min_column: str
    max_column: str
    best_column: str        # summary.csv's
    higher_is_better: bool  # conductivity: the higher the better, on a log scale
    margin_unit: str        # what the borderline margin is counted in

    @property
    def log(self) -> bool:
        return self.higher_is_better

    def score(self, value: float) -> float:
        """The value on the scale the ranking orders by, lower first: an Ea as it is, a conductivity as −log10 σ (a
        decade apart is one apart, whatever the decade)."""
        return -math.log10(value) if self.higher_is_better else value

    def from_score(self, score: float) -> float:
        return 10 ** -score if self.higher_is_better else score

    def settled(self, value: float) -> float:
        """Without the noise of floating-point arithmetic (past 6 decimals of an Ea, 6 significant digits of a
        conductivity), which must not move a value across a limit."""
        return float(f"{value:.6g}") if self.higher_is_better else round(value, _PRECISION)

    def fmt(self, value: float) -> str:
        return format_conductivity(value) if self.higher_is_better else format_energy(value)

    def text(self, value: float) -> str:
        """"0.25 eV", "1.2e-3 S/cm"."""
        return f"{self.fmt(value)} {self.unit}"


ACTIVATION_ENERGY = Quantity(
    key="activation_energy", name="activation energy", plural="activation energies", symbol="Ea", unit="eV",
    table="activation_energy.csv", columns=("activation_energy_eV", "activation_energy", "Ea_eV", "Ea"),
    column="activation_energy_eV", min_column="Ea_min_eV", max_column="Ea_max_eV", best_column="best_Ea_eV",
    higher_is_better=False, margin_unit="eV")
IONIC_CONDUCTIVITY = Quantity(
    key="ionic_conductivity", name="ionic conductivity", plural="ionic conductivities", symbol="σ", unit="S/cm",
    table="ionic_conductivity.csv", columns=("ionic_conductivity_S_cm",), column="ionic_conductivity_S_cm",
    min_column="sigma_min_S_cm", max_column="sigma_max_S_cm", best_column="best_sigma_S_cm",
    higher_is_better=True, margin_unit="decade")
QUANTITIES = {q.key: q for q in (ACTIVATION_ENERGY, IONIC_CONDUCTIVITY)}


def criteria_file(quantity: str, domain: str = "electrolyte") -> Path:
    """The criteria shipped for a ranking by this quantity (and, by activation energy, this kind of material)."""
    return CONDUCTIVITY_CRITERIA if quantity == IONIC_CONDUCTIVITY.key else DOMAIN_CRITERIA[domain]

# Activation energies are printed with two or three decimals; anything past the sixth is the
# arithmetic of floating-point numbers, not physics, and must not move a value across a limit.
_PRECISION = 6


class CriteriaError(ValueError):
    """The criteria file cannot be used; the message says what to change in it."""


def format_energy(value: float) -> str:
    """An energy as the limits are written: at least two decimals, no trailing noise (0.25, 0.305)."""
    text = f"{value:.4f}".rstrip("0")
    whole, _, decimals = text.partition(".")
    return f"{whole}.{decimals.ljust(2, '0')}"


@dataclass(frozen=True, slots=True)
class EnergyClass:
    """One class of the selection: its name and the interval of values it holds, `lower` included and `below`
    excluded — of activation energies, or of ionic conductivities (`quantity`)."""
    name: str
    lower: float
    below: float
    accepted: bool
    quantity: str = ACTIVATION_ENERGY.key

    @property
    def rule(self) -> str:
        """The interval in words: "Ea < 0.25 eV", "0.25 ≤ Ea < 0.30 eV", "Ea ≥ 0.40 eV"; "σ ≥ 1.0e-3 S/cm"."""
        q = QUANTITIES[self.quantity]
        if math.isinf(self.below):
            return f"{q.symbol} ≥ {q.text(self.lower)}"
        if self.lower <= 0:
            return f"{q.symbol} < {q.text(self.below)}"
        return f"{q.fmt(self.lower)} ≤ {q.symbol} < {q.text(self.below)}"


@dataclass(frozen=True, slots=True)
class Criteria:
    """The classes, best first and the rejected one last, with what the checks are held to."""
    classes: tuple[EnergyClass, ...]
    policy: str = "consensus"
    borderline_margin: float = 0.01   # eV; for a conductivity, decades
    low_confidence: float = 0.5
    source: str = "criteria.toml"
    quantity: str = ACTIVATION_ENERGY.key
    # A ranking by conductivity compares the values at room temperature only: this range, in °C (a value stated, or
    # assumed, to be at room temperature is in it).
    room_temperature_C: tuple[float, float] = (20.0, 30.0)

    @property
    def q(self) -> Quantity:
        return QUANTITIES[self.quantity]

    @property
    def limits(self) -> tuple[float, ...]:
        """The energies at which one class ends and the next begins."""
        return tuple(c.below for c in self.classes if not math.isinf(c.below))

    @property
    def rejected(self) -> EnergyClass:
        return self.classes[-1]

    def classify(self, energy_eV: float) -> EnergyClass:
        """The class of one value (an activation energy, or a conductivity for a ranking by conductivity)."""
        value = self.q.settled(energy_eV)
        return next((c for c in self.classes if c.lower <= value < c.below), self.rejected)

    def position(self, name: str) -> int:
        """Where a class stands, 0 being the best."""
        return next(i for i, c in enumerate(self.classes) if c.name == name)

    def nearest_limit(self, energy_eV: float) -> float | None:
        """The limit a value is within the borderline margin of, if any (a conductivity: in decades)."""
        q = self.q
        value = q.settled(energy_eV)
        if value <= 0:
            return None
        apart = {limit: abs(q.score(value) - q.score(limit)) for limit in self.limits}
        near = [limit for limit, gap in apart.items() if gap <= self.borderline_margin + 10 ** -_PRECISION]
        return min(near, key=lambda limit: apart[limit]) if near else None

    def at_room_temperature(self, kelvin: float) -> bool:
        low, high = self.room_temperature_C
        return low + 273.15 - 0.1 <= kelvin <= high + 273.15 + 0.1

    def room_temperature_text(self) -> str:
        low, high = self.room_temperature_C
        return f"{low:g}–{high:g} °C"

    @classmethod
    def load(cls, path: str | Path | None = None) -> Criteria:
        """The criteria of a TOML file; those shipped with the program when no file is named."""
        path = Path(path) if path else DEFAULT_CRITERIA
        try:
            with path.open("rb") as handle:
                data = tomllib.load(handle)
        except FileNotFoundError:
            raise CriteriaError(f"criteria file not found: {path}") from None
        except tomllib.TOMLDecodeError as error:
            raise CriteriaError(f"{path} is not valid TOML ({error}). "
                                f"Decimals are written with a point: 0.25, not 0,25.") from None
        return cls.from_mapping(data, source=path.name)

    @classmethod
    def from_mapping(cls, data: dict, source: str = "criteria") -> Criteria:
        """The criteria of an already parsed file; everything a wrong file can hold is refused
        here, with the reason, so that a ranking is never built on a rule nobody meant."""
        quantity = str(data.get("quantity", ACTIVATION_ENERGY.key)).strip().lower()
        if quantity not in QUANTITIES:
            raise CriteriaError(f"{source}: unknown quantity {quantity!r} — choose one of {', '.join(QUANTITIES)}")
        conductivity = quantity == IONIC_CONDUCTIVITY.key
        limit_key = "above" if conductivity else "below"
        entries = data.get("class")
        if not isinstance(entries, list) or not entries:
            raise CriteriaError(f"{source}: at least one [[class]] with a name and an `{limit_key}` limit is needed")

        classes: list[EnergyClass] = []
        edge = math.inf if conductivity else 0.0  # where the class before ends
        for entry in entries:
            name = str(entry.get("name", "")).strip() if isinstance(entry, dict) else ""
            limit = entry.get(limit_key) if isinstance(entry, dict) else None
            if not name:
                raise CriteriaError(f"{source}: every [[class]] needs a name")
            if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not math.isfinite(limit):
                raise CriteriaError(f"{source}: class {name!r} needs a number for `{limit_key}` (its "
                                    + ("lower limit in S/cm)" if conductivity else "upper limit in eV)"))
            if conductivity:
                if not 0 < limit < edge:
                    raise CriteriaError(f"{source}: the limit of class {name!r} ({limit} S/cm) must be above 0 and "
                                        "below the limit of the class before — classes are listed best first, limits "
                                        "falling")
                classes.append(EnergyClass(name=name, lower=float(limit), below=edge, accepted=True, quantity=quantity))
            else:
                if limit <= edge:
                    raise CriteriaError(f"{source}: the limit of class {name!r} ({limit} eV) must be above "
                                        f"{format_energy(edge)} eV — classes are listed best first, limits rising")
                classes.append(EnergyClass(name=name, lower=edge, below=float(limit), accepted=True))
            edge = float(limit)

        rejected = str((data.get("rejected") or {}).get("name", "Rejected")).strip() or "Rejected"
        classes.append(EnergyClass(name=rejected, lower=0.0, below=edge, accepted=False, quantity=quantity)
                       if conductivity else EnergyClass(name=rejected, lower=edge, below=math.inf, accepted=False))
        names = [c.name.casefold() for c in classes]
        if len(set(names)) != len(names):
            raise CriteriaError(f"{source}: two classes share a name")

        policy = str((data.get("material") or {}).get("policy", "consensus")).strip().lower()
        if policy not in POLICIES:
            raise CriteriaError(f"{source}: unknown policy {policy!r} — choose one of {', '.join(POLICIES)}")

        checks = data.get("checks") or {}
        margin = checks.get("borderline_margin", 0.1 if conductivity else 0.01)
        low_confidence = checks.get("low_confidence", 0.5)
        for label, value in (("borderline_margin", margin), ("low_confidence", low_confidence)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise CriteriaError(f"{source}: [checks] {label} must be a number, zero or above")
        room = (data.get("temperature") or {}).get("room_temperature_C", [20, 30])
        if not (isinstance(room, list) and len(room) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                                                    for v in room) and room[0] <= room[1]):
            raise CriteriaError(f"{source}: [temperature] room_temperature_C must be [lowest, highest] in °C, "
                                "e.g. [20, 30]")
        return cls(classes=tuple(classes), policy=policy, borderline_margin=float(margin),
                   low_confidence=float(low_confidence), source=source, quantity=quantity,
                   room_temperature_C=(float(room[0]), float(room[1])))
