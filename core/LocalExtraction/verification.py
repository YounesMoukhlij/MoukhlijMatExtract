# LocalExtraction/verification.py
"""A person's check of the extracted values — activation energies, ionic and electronic conductivities, diffusion
coefficients: each marked correct, wrong, or corrected (its material, number, temperature, component, mobile ion,
origin, attribution or kind of energy put right).

    ~/MoukhlijMatExtract/Verification/<database folder>.csv                       the activation energies checked
    ~/MoukhlijMatExtract/Verification/<database folder>.ionic_conductivity.csv    … the conductivities, and so on

The checks are kept outside the database folder, so that rebuilding a database, or deleting its outputs, never
loses a person's work. A value is known by its value id — the paper, the page, the sentence, the number and the
material it was read from — which a new extraction of the same paper gives again. When a new extraction reads the same
value under another material, temperature or label, `follow` keeps what the person said of it.

The ranking and the ML datasets read them, each those of its property: a value marked wrong takes no part, a corrected
one takes part as corrected, and "verified values only" takes the checked values alone."""

from __future__ import annotations

import csv
import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from LocalExtraction.safefile import put_in_place

CORRECT, WRONG, CORRECTED = "correct", "wrong", "corrected"
VERDICTS = (CORRECT, WRONG, CORRECTED)
FOLDER = "Verification"


@dataclass(frozen=True)
class Property:
    """A property whose values are checked: its table and its column in the database."""
    table: str
    column: str
    label: str
    short: str
    unit: str

    @property
    def fields(self) -> Tuple[str, ...]:
        """What a correction may put right, as the columns of the table name it."""
        kind = ("energy_kind",) if self.table == "activation_energy" else ()
        ion = () if self.table == "electronic_conductivity" else ("mobile_ion",)  # carried by electrons
        return ("material_formula", self.column, *kind, "transport_component", "data_origin", "attribution",
                "temperature", *ion)

    @property
    def columns(self) -> Tuple[str, ...]:
        """The columns of its file of checks."""
        return ("value_id", "verdict", *(f"corrected_{f}" for f in self.fields), "note", "verified_at",
                # what the value was, for a person reading the file and for `follow`; "alike": how many values of the
                # table had this paper, page, sentence and number (empty: read from a table, whose rows share them)
                "paper_id", "page", *self.fields, "alike", "sentence")


ENERGY = Property("activation_energy", "activation_energy_eV", "Activation energy", "Ea", "eV")
IONIC = Property("ionic_conductivity", "ionic_conductivity_S_cm", "Ionic conductivity", "σ", "S/cm")
ELECTRONIC = Property("electronic_conductivity", "electronic_conductivity_S_cm", "Electronic conductivity", "σe", "S/cm")
DIFFUSION = Property("diffusion_coefficient", "diffusion_coefficient_cm2_s", "Diffusion coefficient", "D", "cm²/s")
PROPERTIES = (ENERGY, IONIC, ELECTRONIC, DIFFUSION)
FIELDS, COLUMNS = ENERGY.fields, ENERGY.columns


def of_table(table: str) -> Property:
    """The property of a table of the database: "ionic_conductivity" or "ionic_conductivity.csv" → IONIC."""
    name = table.removesuffix(".csv")
    return next(p for p in PROPERTIES if p.table == name)


def value_id(paper_id: str, page: str, sentence: str, energy: object, material: str = "") -> str:
    """The identity of an extracted value: its paper, page, sentence, number and material (a table gives its caption
    as the sentence of every row, so two of its materials may share the rest)."""
    try:
        number = f"{round(float(energy), 4):g}"
    except (TypeError, ValueError):
        number = str(energy).strip()
    text = "|".join((str(paper_id).strip(), str(page).strip(), " ".join(str(sentence).split()), number,
                     str(material or "").strip()))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def row_id(row: Dict[str, object], prop: Property = ENERGY) -> str:
    """The value id of a row of the property's table."""
    number = row.get(prop.column, "")
    if prop is not ENERGY:  # conductivities span decades: their digits count, not their decimals
        try:
            number = f"{prop.table} {float(number):.6g}"
        except (TypeError, ValueError):
            number = f"{prop.table} {number}"
    return value_id(row.get("paper_id", ""), row.get("page", ""), row.get("sentence", ""), number,
                    row.get("material_formula", ""))


def _place(row: Dict[str, object], prop: Property) -> str:
    """Where a value is printed, whatever the material it was given."""
    return row_id({**row, "material_formula": ""}, prop)


def store_path(database: Path, home: Optional[Path] = None, prop: Property = ENERGY) -> Path:
    """Where the checks of a database are kept: <home>/Verification/<name of the database folder>.csv, and
    <name>.<table>.csv for the properties other than the activation energy."""
    if home is None:
        from .about import PROJECT_HOME as home
    name = Path(database).resolve().name
    return Path(home) / FOLDER / (f"{name}.csv" if prop is ENERGY else f"{name}.{prop.table}.csv")


_ONE_T = r"(-?\d+(?:\.\d+)?)"
_TEMPERATURE = re.compile(rf"^{_ONE_T}(?:\s*(?:-|–|—|to)\s*{_ONE_T})?\s*(K|[°º◦˚]?\s*C)$", re.IGNORECASE)


def temperature_text(text: str) -> str:
    """A temperature a person typed, as the database writes it: "450 °C" → "723.1 K", "25-200 C" → "298.1-473.1 K".
    ValueError when it has no unit or is no temperature."""
    text = " ".join(str(text).split())
    if text.lower() in ("room temperature", "room", "rt"):
        return "room temperature"
    found = _TEMPERATURE.match(text)
    if not found:
        raise ValueError("The temperature must have its unit: 298 K, 450 °C, 25-200 °C or room temperature.")
    shift = 0.0 if found.group(3).upper() == "K" else 273.15
    kelvins = [float(t) + shift for t in found.groups()[:2] if t is not None]
    if min(kelvins) < 0:
        raise ValueError("The temperature is below absolute zero.")
    return "-".join(f"{int(t * 10 + 1e-6) / 10:g}" for t in kelvins) + " K"


def _checked_corrections(corrections: Dict[str, str], prop: Property) -> Dict[str, str]:
    """The corrections as the database writes them; ValueError, saying why, for one that cannot be."""
    fixed = dict(corrections)
    if prop.column in fixed:
        try:
            positive = 0 < float(fixed[prop.column]) < float("inf")
        except ValueError:
            positive = False
        if not positive:
            example = "0.31" if prop is ENERGY else "4.5e-4"
            raise ValueError(f"The {prop.label.lower()} must be a number above zero in {prop.unit} (for example {example}).")
    if "temperature" in fixed:
        fixed["temperature"] = temperature_text(fixed["temperature"])
    return fixed


@dataclass(frozen=True)
class Verdict:
    verdict: str
    corrections: Dict[str, str]   # field → corrected value (only those put right)
    note: str = ""
    verified_at: str = ""


class Verifications:
    """The checks of one property of a database, read from and written to its file."""

    def __init__(self, path: Path, prop: Property = ENERGY):
        self.path, self.prop = Path(path), prop
        self._rows: Dict[str, Dict[str, str]] = {}
        if self.path.is_file():
            with open(self.path, encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    if row.get("value_id") and row.get("verdict") in VERDICTS:
                        self._rows[row["value_id"]] = {c: row.get(c, "") or "" for c in prop.columns}

    @classmethod
    def of(cls, database: Path, home: Optional[Path] = None, prop: Property = ENERGY) -> "Verifications":
        return cls(store_path(database, home, prop), prop)

    def __len__(self) -> int:
        return len(self._rows)

    def __contains__(self, value: str) -> bool:
        return value in self._rows

    def get(self, value: str) -> Optional[Verdict]:
        row = self._rows.get(value)
        if row is None:
            return None
        corrections = {f: row[f"corrected_{f}"] for f in self.prop.fields if row.get(f"corrected_{f}", "").strip()}
        return Verdict(row["verdict"], corrections, row.get("note", ""), row.get("verified_at", ""))

    def papers(self) -> set:
        """The ids of the papers with a value checked."""
        return {row["paper_id"] for row in self._rows.values()}

    def counts(self) -> Dict[str, int]:
        return {verdict: sum(r["verdict"] == verdict for r in self._rows.values()) for verdict in VERDICTS}

    def set(self, row: Dict[str, object], verdict: str, corrections: Optional[Dict[str, str]] = None,
            note: str = "", alike: int = 0) -> str:
        """Records a check of the value of `row` (a row of the property's table); returns its value id. A correction
        that changes nothing is no correction: the value is then simply correct. `alike`: how many values of the table
        have its paper, page, sentence and number (0: not known), for `follow`."""
        if verdict not in VERDICTS:
            raise ValueError(f"unknown verdict {verdict!r}: {', '.join(VERDICTS)}")
        corrections = {f: str(v).strip() for f, v in (corrections or {}).items()
                       if f in self.prop.fields and str(v).strip() and str(v).strip() != str(row.get(f, "")).strip()}
        corrections = {f: v for f, v in _checked_corrections(corrections, self.prop).items()
                       if v != str(row.get(f, "")).strip()}
        if verdict == CORRECTED and not corrections:
            verdict = CORRECT
        key = row_id(row, self.prop)
        record = {c: "" for c in self.prop.columns}
        record.update({"value_id": key, "verdict": verdict, "note": note.strip(),
                       "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "paper_id": str(row.get("paper_id", "")), "page": str(row.get("page", "")),
                       "alike": str(alike) if alike and row.get("extracted_from") != "Table" else "",
                       "sentence": " ".join(str(row.get("sentence", "")).split())})
        for f in self.prop.fields:
            record[f] = str(row.get(f, ""))
            record[f"corrected_{f}"] = corrections.get(f, "") if verdict == CORRECTED else ""
        self._rows[key] = record
        self._save()
        return key

    def clear(self, value: str) -> None:
        if self._rows.pop(value, None) is not None:
            self._save()

    # ------------------------------------------------------------------ after a new extraction
    def follow(self, rows: Iterable[Dict[str, str]]) -> int:
        """Keeps the checks true to what the person said when a new extraction reads the values differently (`rows`:
        the property's table now); returns how many were brought up to date.

        A value found correct, now read with another temperature, component, … or under another material, becomes a
        corrected one: what the person confirmed, or typed, against what is read now. It is known again under another
        material only when its place (paper, page, sentence and number) held one value then and holds one now; the
        others, and a value marked wrong as another material, are left to check again (`earlier` tells what was said).
        No check is ever dropped: one of a value no longer read stays in the file."""
        now = {row_id(row, self.prop): row for row in rows}
        places: Dict[str, List[str]] = defaultdict(list)
        for key, row in now.items():
            places[_place(row, self.prop)].append(key)
        changed = 0
        for key, record in list(self._rows.items()):
            if record["verdict"] == WRONG:
                continue
            target = key
            if key not in now:
                here = places.get(_place(record, self.prop), [])
                if record.get("alike") != "1" or len(here) != 1 or here[0] in self._rows:
                    continue
                target = here[0]
            row = now[target]
            said = {f: record.get(f"corrected_{f}") or record.get(f, "") for f in self.prop.fields}
            fixes = {f: v for f, v in said.items() if v and v != str(row.get(f, "")).strip()}
            if target == key and fixes == self.get(key).corrections:
                continue
            fresh = {**record, "value_id": target, "verdict": CORRECTED if fixes else CORRECT}
            for f in self.prop.fields:
                fresh[f], fresh[f"corrected_{f}"] = str(row.get(f, "")), fixes.get(f, "")
            del self._rows[key]
            self._rows[target] = fresh
            changed += 1
        if changed:
            self._save()
        return changed

    def earlier(self, row: Dict[str, str]) -> List[str]:
        """What was said of the value printed at this place when it was read as another material."""
        place, key = _place(row, self.prop), row_id(row, self.prop)
        return [f"{r['verdict']}, as {r['material_formula'] or 'no material'}" for k, r in self._rows.items()
                if k != key and r["paper_id"] == row.get("paper_id") and _place(r, self.prop) == place]

    def digest(self) -> str:
        """A fingerprint of the checks (a ranking made with other checks is another ranking)."""
        text = "\n".join(f"{k}:{r['verdict']}:{','.join(r[f'corrected_{f}'] for f in self.prop.fields)}"
                         for k, r in sorted(self._rows.items()))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] if self._rows else ""

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".part")
        with open(temporary, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=self.prop.columns)
            writer.writeheader()
            writer.writerows(sorted(self._rows.values(), key=lambda r: (r["paper_id"], r["page"], r["value_id"])))
        put_in_place(temporary, self.path)  # hours of checks by hand


def apply(row: Dict[str, str], verdict: Optional[Verdict]) -> Optional[Dict[str, str]]:
    """The row as the ranking takes it: None when marked wrong, corrected when corrected. A corrected material loses
    the composition read for the old one (the formula given is read instead)."""
    if verdict is None or verdict.verdict == CORRECT:
        return row
    if verdict.verdict == WRONG:
        return None
    fixed = dict(row)
    fixed.update(verdict.corrections)
    if "material_formula" in verdict.corrections:
        fixed["composition"] = ""
    if "temperature" in verdict.corrections and fixed.get("basis"):  # no longer an assumed one
        fixed["basis"] = re.sub(r"temperature: [^|]*?(?=\s*\||$)", "temperature: stated (checked by hand)", fixed["basis"])
    return fixed


def summary(verifications: Iterable[Verifications]) -> str:
    totals = {v: 0 for v in VERDICTS}
    for store in verifications:
        for verdict, n in store.counts().items():
            totals[verdict] += n
    return (f"{sum(totals.values())} checked by hand: {totals[CORRECT]} correct, {totals[CORRECTED]} corrected, "
            f"{totals[WRONG]} wrong")


# ---------------------------------------------------------------------------------------------- which values to check
ROOM_K = (288.0, 308.0)  # as the ML datasets and the clean tables of the classification take it


def _at_room_temperature(row: Dict[str, str]) -> bool:
    from .arrhenius import kelvin
    from .conditions import condition
    temperature, _ = kelvin(condition(row)[0])
    return temperature is not None and ROOM_K[0] <= temperature <= ROOM_K[1]


def is_clean(row: Dict[str, str], prop: Property) -> bool:
    """A value a publication would use: the paper's own, measured, not flagged by the extraction (needs_check); an
    Arrhenius activation energy, or a conductivity or diffusion coefficient near room temperature (15–35 °C)."""
    return ("this work" in row.get("attribution", "") and row.get("data_origin") == "experimental"
            and not row.get("needs_check", "").lower().startswith("yes")
            and (row.get("energy_kind") == "arrhenius" if prop is ENERGY else _at_room_temperature(row)))


def pairs(energies: Iterable[Dict[str, str]], conductivities: Iterable[Dict[str, str]]) -> set:
    """The (paper, material, component) with both a clean activation energy and a clean ionic conductivity: what a
    study of the prefactor against the activation energy (Meyer–Neldel) rests on."""
    return ({pair(row) for row in energies if is_clean(row, ENERGY)}
            & {pair(row) for row in conductivities if is_clean(row, IONIC)})


def pair(row: Dict[str, str]) -> Tuple[str, str, str]:
    return row.get("paper_id", ""), row.get("material_formula", ""), row.get("transport_component", "")
