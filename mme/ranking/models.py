# mme/ranking/models.py
"""What flows through the selection: a value as a paper reports it, a material with the class its
values earn it, and the whole ranking with what it was built from."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from mme.extraction.species import conducting_ion

from .criteria import Criteria, EnergyClass, Quantity

# What a cell says when the database does not answer it. The database's own word for that is
# NONE; the tables written here spell it out instead.
NOT_REPORTED = "not reported"

# The transport components an activation energy can describe, each ranked on its own: a bulk Ea and
# a total (bulk + grain boundary) Ea are not the same quantity, and are never compared.
COMPONENTS = ("bulk", "grain_boundary", "total")
_COMPONENT_WORDS = {"bulk": "bulk", "grain_boundary": "grain boundary", "total": "total",
                    "not_reported": "component not stated"}


def component_key(text: str) -> str:
    """One spelling of a component: "Grain boundary", "grain-boundary" → "grain_boundary"."""
    return re.sub(r"[\s\-]+", "_", (text or "").strip().casefold())


def ranking_key(ion: str, component: str) -> str:
    """Where one ranking goes, and its key: the ranking of the bulk Li+ transport → "Li/bulk" (results/Li/bulk/)."""
    from mme.extraction.species import ion_folder
    return f"{ion_folder(ion)}/{component}" if ion else component


def ranking_title(selection: "Selection") -> str:
    """A ranking in words: "Li+ · bulk transport"."""
    word = f"{component_word(selection.component)} transport" if selection.component else "every component"
    return f"{selection.mobile_ion} · {word}" if selection.mobile_ion else word


def component_word(key: str) -> str:
    """A component in words: "grain_boundary" → "grain boundary"."""
    key = component_key(key)
    return _COMPONENT_WORDS.get(key, key.replace("_", " "))


@dataclass(frozen=True, slots=True)
class Measurement:
    """One value of one material — an activation energy, or an ionic conductivity for a ranking by conductivity —
    with where it was read and what it holds for."""
    material: str                 # the formula as the database spells it
    material_key: str             # the same for every spelling of one composition
    elements: tuple[str, ...]
    energy_eV: float              # the value ranked: Ea in eV, or σ in S/cm in a ranking by ionic conductivity
    reported_as: str              # the paper's own word: "migration barrier", "Ea", ...
    structure: str
    polymorph: str                # "cubic", "β-phase", ... — empty when the structure names none
    temperature: str
    pressure: str
    data_origin: str              # experimental / simulation
    transport_component: str      # bulk / total / grain boundary / ...
    attribution: str              # this work / cited
    confidence: float
    paper_id: str
    paper_key: str                # the DOI when the database has it: one paper under two file names
    paper_title: str
    doi: str
    year: str
    database: str                 # the results folder the value was read from
    extracted_from: str           # Text / Figure / Table
    page: str
    source: str
    section: str
    sentence: str
    mobile_ion: str = "Li+"       # the species that moves (databases of earlier versions: not recorded)
    plausibility: str = "in range"  # "check: …" when outside the known range or carried by another species
    # What kind of energy it is (mme/extraction/energy.py: "arrhenius", "migration_barrier", ...); empty for a
    # database of an earlier version, which did not record it.
    energy_kind: str = ""
    value_id: str = ""            # mme.extraction.verification.value_id: the paper, page, sentence and number
    verification: str = ""        # a person's check of it: correct / corrected; "" when not checked
    arrhenius: str = ""           # the Arrhenius cross-check (mme.extraction.arrhenius): consistent / inconsistent / ""
    arrhenius_text: str = ""      # what the cross-check found, in words
    physics: str = ""             # "agrees: …", "unusual: …", "disagrees: …" (mme.extraction.physics); "" when its paper has nothing to compare
    temperature_assumed: bool = False  # no temperature given: taken to be room temperature (a conductivity)
    # The families 3 · Classification gave the material (mme/classification/link.py): "" when it was not classified.
    crystal_family: str = ""
    chemical_family: str = ""

    @property
    def holds_its_ion(self) -> bool:
        """Whether the element of the ion said to move is in the material."""
        ion = conducting_ion(self.mobile_ion)
        return bool(ion) and re.match(r"[A-Z][a-z]?", ion).group(0) in self.elements

    @property
    def not_stated(self) -> str:
        """What of its composition the paper does not say, in words; "" when it is definite. A doped sample named after
        its parent has no dopant amount, a series (Li1+xAlxTi2-x(PO4)3) no x. An oxygen content written with δ is that
        of one sample: definite enough."""
        composition, _, dopant = self.material_key.partition(" + ")
        if dopant and "%" not in dopant:
            return "dopant amount not stated"
        shares = re.findall(r"\[([^\]]*)\]", composition)
        return "composition not stated (a series)" if any(re.search(r"[^\W\dδ_]", share) for share in shares) else ""


@dataclass(frozen=True, slots=True)
class Filters:
    """Which values take part in the ranking. Left as it is, all of them do."""
    min_confidence: float = 0.0
    origin: str = ""              # "experimental" or "simulation"
    attribution: str = ""         # "this work" or "cited"
    component: str = ""           # "bulk", "total", ...
    elements: tuple[str, ...] = ()
    # One kind of energy only ("arrhenius", "migration_barrier", ...): values of different kinds are different
    # quantities — a static NEB barrier is lower than the Arrhenius activation energy of the same material.
    kind: str = ""
    # Values the extraction flagged ("check: outside 0.05–1.5 eV", "check: the transport of Co"): left out
    # unless asked for — a 0.01 eV misreading would otherwise rank first.
    include_flagged: bool = False
    # Only the values a person checked (correct or corrected: mme.extraction.verification).
    verified_only: bool = False
    # A conductivity: only those whose temperature the paper states, not those quoted without one (taken to be at room
    # temperature, which a value of a high-temperature phase is not).
    stated_temperature: bool = False
    # One conducting ion only ("Li+", "Na+": mme.extraction.species.conducting_ion): a Li+ conductor and a Na+ conductor
    # are ranked apart, as the components are. A value carried by no conducting ion (electron, Co) is in no ranking of one.
    mobile_ion: str = ""
    # One crystal family of 3 · Classification only ("garnet", "NASICON", "no known crystal family").
    crystal_family: str = ""
    # Only materials of a definite composition: no doped sample whose amount is not stated, no series.
    stated_composition: bool = False
    # Only materials that hold the ion said to move in them: a Li+ value of La2Zr2O7 is of another material, or wrong.
    ion_in_formula: bool = False
    # Only materials with this evidence or better (RankedMaterial.evidence_tier): "A", 3 values or more from 2 papers or
    # more. Asked of the materials, once their values are chosen (selection.select): `keeps` does not look at it.
    min_tier: str = ""

    def strict(self, quantity, electrode: bool = False) -> Filters:
        """These filters with the strict rules added, those of a ranking by default: materials that hold the ion (not
        asked of an electrode, whose host may hold none: graphite), with 3 values or more from 2 papers or more, of one
        kind of energy (the Arrhenius slope, unless another is chosen) or, for a conductivity, at a temperature the
        paper states."""
        return replace(self, ion_in_formula=not electrode, min_tier=self.min_tier or "A",
                       kind=self.kind or ("" if quantity.higher_is_better else "arrhenius"),
                       stated_temperature=self.stated_temperature or quantity.higher_is_better)

    def keeps(self, value: Measurement) -> bool:
        return ((self.include_flagged or not value.plausibility.startswith("check"))
                and value.confidence >= self.min_confidence
                and (not self.origin or value.data_origin.casefold() == self.origin.casefold())
                and (not self.attribution or value.attribution.casefold() == self.attribution.casefold())
                and (not self.component or component_key(value.transport_component) == component_key(self.component))
                and (not self.kind or value.energy_kind.casefold() == self.kind.casefold())
                and (not self.verified_only or bool(value.verification))
                and (not self.stated_temperature or not value.temperature_assumed)
                and (not self.stated_composition or not value.not_stated)
                and (not self.mobile_ion or conducting_ion(value.mobile_ion) == self.mobile_ion)
                and (not self.ion_in_formula or value.holds_its_ion)
                and (not self.crystal_family or value.crystal_family == self.crystal_family)
                and all(element in value.elements for element in self.elements))

    def describe(self) -> str:
        """The filters in words: "experimental values · confidence ≥ 0.5"; "all values in range" when none is set."""
        parts = []
        if self.mobile_ion:
            parts.append(f"{self.mobile_ion} transport")
        if self.crystal_family:
            parts.append(f"{self.crystal_family} materials")
        if self.origin:
            parts.append(f"{self.origin} values")
        if self.attribution:
            parts.append(f"{self.attribution} only")
        if self.component:
            parts.append(f"{component_word(self.component)} transport")
        if self.kind:
            parts.append(f"{self.kind.replace('_', ' ')} energies")
        if self.elements:
            parts.append(f"materials with {' + '.join(self.elements)}")
        if self.min_confidence > 0:
            parts.append(f"confidence ≥ {self.min_confidence:g}")
        if self.include_flagged:
            parts.append("flagged values included")
        if self.verified_only:
            parts.append("verified values only")
        if self.stated_temperature:
            parts.append("temperature stated by the paper")
        if self.stated_composition:
            parts.append("composition stated by the paper")
        if self.ion_in_formula:
            parts.append("materials that hold the mobile ion")
        if self.min_tier:
            parts.append({"A": "3 values or more from 2 papers or more", "B": "2 values or more"}.get(self.min_tier, ""))
        return " · ".join(filter(None, parts)) or "all values in range"


@dataclass(frozen=True, slots=True)
class RankedMaterial:
    """A material in the ranking: the value that stands for it (an activation energy, or a conductivity), the class
    that value earns, and every value behind it."""
    rank: int
    material: str
    energy_class: EnergyClass
    energy_eV: float                         # Ea in eV, or σ in S/cm (Selection.quantity)
    values: tuple[Measurement, ...]          # best first: lowest energy, highest conductivity
    votes: tuple[tuple[str, int], ...]       # (class, how many of the values fall in it), best class first
    checks: tuple[str, ...]                  # what to look at before trusting the class; empty when nothing
    confidence: float                        # mean extraction confidence of the values
    evidence: Measurement                    # the reported value closest to energy_eV
    # How sure the rank is (selection.rank_intervals): its 95 % interval over resamplings of the values, the share of
    # resamplings that put it in the top `Selection.top_n`, and the evidence it rests on (A: 3 values or more from 2
    # papers or more; B: 2 values or more; C: a single value). A single value has no interval: 0, 0 and None.
    rank_low: int = 0
    rank_high: int = 0
    p_top: float | None = None
    evidence_tier: str = ""

    @property
    def verified(self) -> int:
        """How many of its values a person checked."""
        return sum(1 for v in self.values if v.verification)

    @property
    def accepted(self) -> bool:
        return self.energy_class.accepted

    @property
    def energy_min_eV(self) -> float:
        """Its lowest value (Ea in eV, or σ in S/cm)."""
        return min(v.energy_eV for v in self.values)

    @property
    def energy_max_eV(self) -> float:
        return max(v.energy_eV for v in self.values)

    @property
    def papers(self) -> tuple[str, ...]:
        """The papers the values come from, each once, in the order of the values."""
        return tuple(dict.fromkeys(v.paper_key for v in self.values))


@dataclass(frozen=True, slots=True)
class DatabaseReport:
    """What one results folder gave: how much was read, and what was left aside and why."""
    name: str
    path: str
    values: int = 0                          # values that take part
    papers: int = 0
    rows: int = 0                            # rows of activation_energy.csv
    already_read: int = 0                    # rows of papers an earlier folder already gave
    repeated: int = 0                        # the same value given twice by one paper
    unreadable: int = 0                      # rows without a material or a usable number
    unassigned: int = 0                      # activation energies the extraction tied to no material
    problem: str = ""                        # why nothing could be read, when nothing could
    partial: bool = False                    # a rebuild of it was stopped part-way: it lacks papers
    verified: int = 0                        # values a person checked (correct or corrected)
    marked_wrong: int = 0                    # values a person marked wrong: they take no part
    inconsistent: int = 0                    # values the Arrhenius cross-check finds inconsistent
    quantity: str = "activation_energy"      # what was read: activation energies, or ionic conductivities
    other_temperature: int = 0               # conductivities not at room temperature: they take no part


@dataclass(frozen=True, slots=True)
class Selection:
    """The ranking: every material that has an activation energy, best first, the rejected ones
    last — with the rule and the data it was made from."""
    criteria: Criteria
    policy: str
    by_phase: bool
    filters: Filters
    materials: tuple[RankedMaterial, ...]
    databases: tuple[DatabaseReport, ...]
    values_read: int                         # before the filters
    generated_at: str
    notes: tuple[str, ...] = field(default=())
    bootstrap: int = 0                       # resamplings behind the rank intervals (0: none)
    top_n: int = 10                          # p_top is the share of resamplings in this top
    seed: int = 0

    @property
    def top(self) -> tuple[RankedMaterial, ...]:
        """The materials that pass: every class but the rejected one."""
        return tuple(m for m in self.materials if m.accepted)

    @property
    def rejected(self) -> tuple[RankedMaterial, ...]:
        return tuple(m for m in self.materials if not m.accepted)

    @property
    def values_used(self) -> int:
        return sum(len(m.values) for m in self.materials)

    @property
    def papers_used(self) -> int:
        return len({v.paper_key for m in self.materials for v in m.values})

    @property
    def component(self) -> str:
        """The transport component this ranking is of ("bulk", "grain_boundary", "total"); "" for all."""
        return component_key(self.filters.component)

    @property
    def mobile_ion(self) -> str:
        """The conducting ion this ranking is of ("Li+", "Na+"); "" for all."""
        return self.filters.mobile_ion

    @property
    def quantity(self) -> Quantity:
        """What the materials are ranked by: activation energy (lowest first) or ionic conductivity (highest first)."""
        return self.criteria.q

    def count(self, energy_class: EnergyClass) -> int:
        return sum(1 for m in self.materials if m.energy_class == energy_class)
