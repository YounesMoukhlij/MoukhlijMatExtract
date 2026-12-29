# mme/extraction/resample.py
"""The doped samples a database holds under their parent compound, found from the sentences it keeps (for reread.py).

An earlier version stored "1.46 mS/cm through Ga-doping" under Li7La3Zr2O12. The sentence alone says better, so today's
rules (dopants.py) are asked again: the value goes to "Ga-doped Li7La3Zr2O12", to the doped sample's own formula when the
sentence writes it, or, when the sentence does not say doped with what, to no material (unassigned_values.csv). Any other
choice of a material rests on the whole paper, which the database does not keep: it stays as it is."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any, Collection, Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

import pandas as pd

from .chemistry import ChemistryEngine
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


UNTOLD = Named("NONE")


class Resampler:
    """Reads a sentence once, however many values it holds."""

    def __init__(self) -> None:
        self._read: Dict[str, Tuple[List[Row], Dict[Tuple[str, str], Set[str]]]] = {}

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


class PaperMaterials:
    """The rows of materials.csv of some papers, and the doped samples added to them."""

    def __init__(self, materials: pd.DataFrame, papers: Collection[str]) -> None:
        self._columns = list(materials.columns)
        self._rows: Dict[str, List[Row]] = defaultdict(list)
        for row in materials[materials["paper_id"].isin(papers)].to_dict("records"):
            self._rows[row["paper_id"]].append(row)
        self.added: Dict[str, List[Row]] = defaultdict(list)

    def names(self, paper: str) -> List[str]:
        return list(dict.fromkeys(row["normalized_formula"] for row in self._rows[paper]))

    def cells(self, value: Row, named: Named) -> Dict[str, str]:
        """What the row of a value says of its material, once that is `named` — a material of its paper from now on."""
        rows = self._rows[value["paper_id"]]
        row = next((r for r in rows if r["normalized_formula"] == named.formula), None) or self._add(value, named)
        return {"material_id": row["material_id"], "material_formula": named.formula, "composition": row["elements"],
                "ionic_radii": row["ionic_radii"]}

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
        row = {c: row[c] for c in self._columns}
        rows.append(row)
        self.added[value["paper_id"]].append(row)
        return row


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
    return {**{k: v for k, v in row.items() if k not in said},
            "basis": re.sub(r"^structure: .*? \| (?=\w+: )", "", str(row.get("basis", "")))}


def rehome(paper: Row, added: Sequence[Row]) -> None:
    """A paper of database.json: its new materials, and each value under the material its `material_id` says."""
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
    paper["materials"] = list(homes.values())
