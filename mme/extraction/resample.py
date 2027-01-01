# mme/extraction/resample.py
"""The values a database holds under a wrong material, found from the sentences it keeps (for reread.py).

An earlier version stored "1.46 mS/cm through Ga-doping" under Li7La3Zr2O12. The sentence alone says better, so today's
rules (dopants.py) are asked again: the value goes to "Ga-doped Li7La3Zr2O12", to the doped sample's own formula when the
sentence writes it, or, when the sentence does not say doped with what, to no material (unassigned_values.csv).

An earlier version also took any material a sentence names for that of its value. When the sentence names the stored one and
today's rules (bystanders.py) refuse it, for a reason that needs no more than the sentence — a composite with a polymer, a
table run into the text, an example, an impurity, what is absent —, the value has no material; when they give it to another
compound the sentence writes out, it has that one. Any other choice rests on the whole paper, which the database does not
keep: it stays as it is."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any, Collection, Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

import pandas as pd

from .bystanders import LIQUID, ONCE_CHANGED, TABLE_TEXT, WITH_POLYMER, bystanders, is_table_text, no_formula, of_none
from .chemistry import ChemistryEngine, beyond_count
from .context import comparison_clauses, pairs_off, without_type_labels
from .dopants import DOPED, UNNAMED, doped, sample_of, speaks_of_doping, written_out
from .exporter import StrictExporter
from .extractor import _CONTRAST, ExtractorEngine
from .models import Material
from .quantities import Quantity

Row = Dict[str, Any]
Span = Tuple[int, int]


class Named(NamedTuple):
    """The sample a value is of. "NONE": a doped one, and the sentence does not say which."""
    formula: str
    elements: Optional[Dict[str, Any]] = None  # of a formula of its own; None: the parent's
    another: bool = False  # another compound: it has not the structure of the one the value was stored under


UNTOLD = Named("NONE")
# Why a value is not of the material it is stored under, whatever the rest of the paper says. (A class of materials, or the
# second number of a "vs.", is of the material named in one sentence out of two: of 31 read, 2026-12-29.)
_FOR_SURE = {WITH_POLYMER: "it is of a composite with a polymer", TABLE_TEXT: "a table run into the text: what stands beside a number is chance",
             ONCE_CHANGED: "it is of the sample once changed, and the sentence does not say into what",
             LIQUID: "it is of a liquid electrolyte"}
_IN_PASSING = "the sentence names the material in passing (an example, an impurity, what is absent, another sentence)"


class Resampler:
    """Reads a sentence once, however many values it holds."""

    def __init__(self) -> None:
        self._read: Dict[str, Tuple[List[Row], Dict[Tuple[str, str], Set[str]]]] = {}
        self._named: Dict[str, List[Row]] = {}

    def _sentence(self, sentence: str) -> Tuple[List[Row], Dict[Tuple[str, str], Set[str]]]:
        """The materials the sentence names, and those an extraction of today gives its values: (property, value) -> names."""
        if sentence not in self._read:
            block = {"type": "Text", "text": sentence, "page": 1, "section": "Results", "is_table": False}
            given: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
            for prop, values in ExtractorEngine.extract_all([block])["ELECTROCHEMICAL"].items():
                for value in values:
                    given[prop, value.normalized_value].add(value.material_formula)
            self._read[sentence] = without_type_labels(sentence, ChemistryEngine.find_materials(sentence)), dict(given)
        return self._read[sentence]

    def sample(self, sentence: str, formula: str, elements: Dict[str, Any], quantity: Quantity, normalized: str,
               siblings: Sequence[Span]) -> Optional[Named]:
        """The sample a value stored under `formula` is of; None when nothing speaks against the material it has. `siblings`
        are the values of the same quantity in the sentence, this one included."""
        if not elements or "-doped " in formula or not speaks_of_doping(sentence):
            return None
        mentions, given = self._sentence(sentence)
        named = self._sample(sentence, formula, elements, quantity, given.get((quantity.prop, normalized), set()), mentions, siblings)
        return named if named and named.formula != formula else None

    def elsewhere(self, sentence: str, formula: str, quantity: Quantity, normalized: str, siblings: Sequence[Span]) -> Optional[Tuple[Named, str]]:
        """(the material a value stored under `formula` is of, why), when its sentence names `formula` for something else; None
        when nothing speaks against it."""
        if sentence not in self._named:
            self._named[sentence] = without_type_labels(sentence, ChemistryEngine.find_materials(sentence))
        mentions = self._named[sentence]
        stored = {j for j, m in enumerate(mentions) if m["formula"] == formula}
        if not stored:
            return None  # named by a label only the paper explains
        before = max((s for s in siblings if s[1] <= quantity.span[0]), default=None)
        why = _FOR_SURE.get(of_none(sentence, mentions, quantity.span, before, [m.span() for m in _CONTRAST.finditer(sentence)],
                                    comparison_clauses(sentence)), "")
        if not why and stored <= bystanders(sentence, mentions, quantity.span):
            why = _IN_PASSING
        if not why and len({m["formula"] for m in mentions}) < 2:
            return None
        given = self._sentence(sentence)[1].get((quantity.prop, normalized))
        if not given or formula in given or any(name.endswith(f"-doped {formula}") for name in given):
            return None
        chosen = next((m for m in mentions if {m["formula"]} == given and _is_definite(m.get("elements"))), None)
        if chosen is not None and not is_table_text(sentence):
            if _CARRIERS & set(mentions[min(stored)].get("elements") or ()) and not _CARRIERS & set(chosen["elements"]):
                return UNTOLD, _IN_PASSING  # the V2O5 beside the NaClO4 of a solution, the ZrO2 of a coating
            return Named(chosen["formula"], chosen["elements"], another=True), "the sentence gives it for that one"
        return (UNTOLD, why) if why and given == {"NONE"} else None

    @staticmethod
    def _sample(sentence: str, formula: str, elements: Dict[str, Any], quantity: Quantity, today: Set[str], mentions: Sequence[Row],
                siblings: Sequence[Span]) -> Optional[Named]:
        parent = min((m for m in mentions if m["formula"] == formula), key=lambda m: abs(m["start"] - quantity.span[0]),
                     default={"formula": formula, "elements": elements})
        if len(today) == 1 and "NONE" not in today:
            name = next(iter(today))
            if name.endswith(f"-doped {formula}") or any(m["formula"] == name and m.get("parent") == formula for m in mentions):
                return Named(name)
        if formula in today:
            return None
        if today and "NONE" not in today:  # another compound: only the doped sample's own formula is better than the parent
            chosen = next((m for m in mentions if {m["formula"]} == today and isinstance(m.get("elements"), dict)), None)
            put_in = [e for e in chosen["elements"] if e not in elements] if chosen else []
            written = written_out(parent, put_in, mentions)
            return Named(written["formula"], written["elements"]) if written and {written["formula"]} == today else None
        sample = sample_of(sentence, parent, mentions, quantity.span, siblings, pairs_off(sentence),
                           [m.span() for m in _CONTRAST.finditer(sentence)], comparison_clauses(sentence))
        if sample.state != DOPED:
            return UNTOLD if sample.state == UNNAMED else None
        written = written_out(parent, sample.dopants, mentions)
        return Named(written["formula"], written["elements"]) if written else Named(doped(parent, sample.dopants)["formula"])


_CARRIERS = {"Li", "Na", "K"}


def _is_definite(elements: object) -> bool:
    """Whether a composition is read whole: no "1-x" in it, and more than one element."""
    return isinstance(elements, dict) and len(elements) > 1 and all(isinstance(a, (int, float)) for a in elements.values())


class PaperMaterials:
    """The rows of materials.csv of some papers, and the doped samples added to them."""

    def __init__(self, materials: pd.DataFrame, papers: Collection[str]) -> None:
        self._columns = list(materials.columns)
        self._rows: Dict[str, List[Row]] = defaultdict(list)
        for row in materials[materials["paper_id"].isin(papers)].to_dict("records"):
            self._rows[row["paper_id"]].append(row)
        self.added: Dict[str, List[Row]] = defaultdict(list)
        # paper -> the materials it no longer has: a formula that counts atoms no compound does ("NaCrP2O742744")
        self.unsound: Dict[str, Set[str]] = defaultdict(set)
        for row in materials[materials["elements"].astype(str).str.contains(_LARGE_COUNT)].to_dict("records"):
            if beyond_count(elements_of(row["elements"])):
                self.unsound[row["paper_id"]].add(row["material_id"])
                if row["paper_id"] not in self._rows:
                    self._rows[row["paper_id"]] = materials[materials["paper_id"] == row["paper_id"]].to_dict("records")

    def names(self, paper: str) -> List[str]:
        return list(dict.fromkeys(row["normalized_formula"] for row in self._rows[paper]
                                  if row["material_id"] not in self.unsound.get(paper, ())))

    def sound(self, paper: str, material_id: str) -> Optional[Named]:
        """The compound a formula of `unsound` stands for, read again as the paper prints it; "NONE" when that does not tell. None
        for any other material."""
        if material_id not in self.unsound.get(paper, ()):
            return None
        written = next((r["raw_formula"] for r in self._rows[paper] if r["material_id"] == material_id), "")
        found = ChemistryEngine.find_materials(written)
        if len(found) == 1 and _is_definite(found[0].get("elements")):
            return Named(found[0]["formula"], found[0]["elements"], another=True)
        return UNTOLD

    def cells(self, value: Row, named: Named) -> Dict[str, str]:
        """What the row of a value says of its material, once that is `named` — a material of its paper from now on."""
        rows = self._rows[value["paper_id"]]
        row = next((r for r in rows if r["normalized_formula"] == named.formula), None) or self._add(value, named)
        cells = {"material_id": row["material_id"], "material_formula": named.formula, "composition": row["elements"],
                 "ionic_radii": row["ionic_radii"]}
        return {**cells, "structure": _structure(named)} if named.another else cells

    def _add(self, value: Row, named: Named) -> Row:
        rows = self._rows[value["paper_id"]]
        parent = next((r for r in rows if r["material_id"] == value["material_id"]), {})
        taken = [int(r["material_id"][4:]) for r in rows if re.fullmatch(r"MAT_\d+", r["material_id"])]
        row = {**{c: value.get(c, "NONE") for c in self._columns}, "elements": value["composition"], **parent,
               "material_id": f"MAT_{max(taken, default=0) + 1}", "raw_formula": named.formula, "normalized_formula": named.formula,
               "is_known_alias": "False",
               **{c: value[c] for c in ("confidence", "extracted_from", "page", "section") if c in value}}
        if named.elements is not None:
            material = Material(row["material_id"], named.formula, named.formula, named.elements, False, 0.0, "NONE", "NONE", "NONE",
                                "Text", ionic_radii=ChemistryEngine.ionic_radii(named.elements))
            row["elements"], row["elements_basis"] = StrictExporter.composition_of(material)
            row["ionic_radii"], row["ionic_radii_basis"] = StrictExporter.radii_of(material)
        if named.another:
            row["structure"], row["structure_basis"] = _structure(named), KNOWN
        row = {c: row[c] for c in self._columns}
        rows.append(row)
        self.added[value["paper_id"]].append(row)
        return row


_LARGE_COUNT = re.compile(r"\d{3}|e\+")


def elements_of(elements: str) -> Dict[str, Any]:
    """The composition a cell holds, {} when it holds none."""
    try:
        return dict(json.loads(elements))
    except (TypeError, ValueError):
        return {}


KNOWN = "known for this composition"


def _structure(named: Named) -> str:
    return ChemistryEngine.structure_family(named.elements) or ChemistryEngine.compound_class(named.elements, named.formula)


def with_added(piece: pd.DataFrame, added: Dict[str, List[Row]]) -> pd.DataFrame:
    """A piece of materials.csv, the new materials of a paper after its own. They leave `added`."""
    if not any(pid in added for pid in piece["paper_id"].unique()):
        return piece
    rows = piece.to_dict("records")
    last = {row["paper_id"]: i for i, row in enumerate(rows)}
    out = [new for i, row in enumerate(rows) for new in (row, *(added.pop(row["paper_id"], ()) if last[row["paper_id"]] == i else ()))]
    return pd.DataFrame(out, columns=list(piece.columns))


def of_no_material(row: Row) -> Row:
    """A row of properties.csv as one of unassigned_values.csv: what it says of a material goes."""
    said = ("material_id", "material_formula", "composition", "structure", "ionic_radii", "material_link")
    return {**{k: v for k, v in row.items() if k not in said}, "material_formula": no_formula(str(row.get("sentence", "")), str(row.get("raw_value", ""))),
            "basis": re.sub(r"^structure: .*? \| (?=\w+: )", "", str(row.get("basis", "")))}


def rehome(paper: Row, added: Sequence[Row], unsound: Collection[str] = ()) -> None:
    """A paper of database.json: its new materials, and each value under the material its `material_id` says. Those of `unsound`
    go, once they hold no value."""
    homes = {m["material_id"]: m for m in paper.get("materials") or ()}
    keys = list(next(iter(homes.values()), {}))
    for row in added:
        cells = {**row, "elements": json.loads(row["elements"]), "ionic_radii": json.loads(row["ionic_radii"]), "is_known_alias": False,
                 "confidence": float(row["confidence"]), "properties": []}
        homes[row["material_id"]] = {k: cells.get(k, "NONE") for k in keys}
    values = [(home, value) for home in homes for value in homes[home].get("properties", ())]
    for material in homes.values():
        material["properties"] = []
    for home, value in values:
        now = value.get("material_id", home)
        if now != "NONE":
            homes.get(now, homes[home])["properties"].append(value)
    paper["materials"] = [m for key, m in homes.items() if key not in unsound or m["properties"]]
