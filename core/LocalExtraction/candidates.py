# LocalExtraction/candidates.py
"""The values behind the best-ranked materials, for the Verify tab: which ones a study rests on, to check them first.

The database is ranked as "Rank…" does it — one ranking for each ion and transport component, with the checks made so
far — by the settings of the last ranking saved of this database, else by the defaults. Nothing is written."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Candidate:
    rank: int
    material: str
    energy_eV: float
    values: Tuple[str, ...]  # their value ids (LocalExtraction.verification.row_id), the lowest first


@dataclass(frozen=True)
class Candidates:
    rankings: Dict[str, Tuple[Candidate, ...]] = field(default_factory=dict)  # "Li+ · total transport" → best first
    settings: str = ""  # what it was ranked with, in words

    def main(self) -> str:
        """The ranking of the most materials: the one shown first."""
        return max(self.rankings, key=lambda name: len(self.rankings[name]), default="")

    def behind(self, name: str, first: int) -> Dict[str, Tuple[str, Candidate]]:
        """The values behind the `first` materials of one ranking (of every ranking for a name that is none), in the
        order to check them: value id → (its ranking, its material)."""
        chosen = {name: self.rankings[name]} if name in self.rankings else self.rankings
        ranked = sorted(((c.rank, order, title, c) for order, (title, all_of) in enumerate(chosen.items())
                         for c in all_of[:first]), key=lambda item: item[:2])
        return {value: (title, c) for _, _, title, c in ranked for value in c.values}


def _last_ranking(folder: Path, results: Path) -> Optional[dict]:
    """What the last saved ranking of this database by activation energy was made with; None when there is none."""
    def date(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0
    for path in sorted(results.glob("**/selection.json"), key=date, reverse=True):
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["quantity"]["key"] == "activation_energy" and any(d["name"] == folder.name for d in saved["databases"]):
                return {"filters": saved["filters"], "policy": saved["criteria"]["policy"],
                        "by_phase": saved["one_material_is"] == "phase"}
        except (OSError, ValueError, KeyError, TypeError) as error:
            logging.debug(f"{path} is not a ranking that can be read: {error}")
    return None


def rank(folder: Path, home: Optional[Path] = None) -> Candidates:
    """Ranks the activation energies of a database; `home`: the main folder (~/MoukhlijMatExtract by default). Raises
    ValueError when the database has none that can be ranked."""
    from Classification.link import Link
    from SelectingTopMaterial.about import DEFAULT_RESULTS, NAME
    from SelectingTopMaterial.criteria import POLICIES, Criteria, criteria_file
    from SelectingTopMaterial.loader import load
    from SelectingTopMaterial.models import Filters, ranking_title
    from SelectingTopMaterial.selection import select_each
    folder = Path(folder)
    saved = _last_ranking(folder, DEFAULT_RESULTS if home is None else Path(home) / NAME / "results") or {}
    # One file is one ion and one component: every ranking is made here. The values not checked yet must be in it.
    known = {f.name for f in fields(Filters)} - {"component", "mobile_ion", "verified_only"}
    given = {name: tuple(value) if isinstance(value, list) else value
             for name, value in (saved.get("filters") or {}).items() if name in known}
    filters = Filters(**given)
    values, reports = load([folder], verifications=home,
                           classes=Link(Path(home) / "Classification" if home is not None else None))
    problem = next((report.problem for report in reports if report.problem), "")
    if problem:
        raise ValueError(problem)
    criteria = Criteria.load(criteria_file("activation_energy"))
    policy = saved.get("policy") if saved.get("policy") in POLICIES else None
    def ranked(filters: Filters) -> dict:
        return select_each(values, criteria, policy=policy, by_phase=saved.get("by_phase", False), filters=filters,
                           bootstrap=0)
    selections = ranked(filters if saved else filters.strict(criteria.q))  # as “Rank…” does by default
    if not saved and any(s.top for s in selections.values()):
        filters = filters.strict(criteria.q)
    elif not saved:  # a small database: nothing passes the strict rules, its materials are worth checking all the same
        selections = ranked(filters)
    rankings: Dict[str, Tuple[Candidate, ...]] = {}
    for selection in selections.values():
        best: List[Candidate] = [Candidate(m.rank, m.material, m.energy_eV, tuple(v.value_id for v in m.values))
                                 for m in selection.top]
        if best:
            rankings[ranking_title(selection)] = tuple(best)
    how = "the settings of your last ranking" if saved else "the default ranking settings"
    return Candidates(rankings, f"{how}: {filters.describe()}")
