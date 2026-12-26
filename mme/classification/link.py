# mme/classification/link.py
"""The classes of every value, for the parts that come after the classification: 4 · Ranking and 5 · ML datasets.

The extraction does not know the crystal family of every material: a paper states it, or the composition settles
it, for some only. The classification gives each material its families — from its papers, its composition, its
analogues and the measured structures of the Materials Project check — so a material of no family in the database
has one after it. It writes `material_links.csv` beside all_materials.csv: one line per material of each database
(the database, the paper, the material's id there) with the material's crystal family, chemical family and nature.
The ranking and the ML datasets read it, so each value they take carries the families the classification gave, and
they say when there is no classification yet or when a database changed after it (`Link.status`)."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

LINKS = "material_links.csv"
COLUMNS = ("database", "paper_id", "material_id", "material", "material_key", "crystal_structure", "structure_family",
           "nature")
# A database is changed after the classification when one of these is newer than the links.
_TABLES = ("materials.csv", "activation_energy.csv", "ionic_conductivity.csv")
OK, MISSING, STALE = "ok", "missing", "stale"


@dataclass(frozen=True)
class Classes:
    """What the classification says of one material."""
    crystal_structure: str   # garnet, NASICON, … or "no known crystal family", amorphous, glass-ceramic
    structure_family: str    # oxide, sulfide, halide, …
    nature: str = ""         # crystalline, amorphous or glass, …
    material: str = ""       # its name in the classification (one per composition)


def write_links(classified, out_dir: Path) -> Path:
    """material_links.csv: every (database, paper, material id) the classification read, with its classes."""
    path = Path(out_dir) / LINKS
    natures = {}
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for (database, paper, material_id), key in sorted(classified.link.items()):
            material = classified.materials.get(key)
            if material is None:
                continue
            if key not in natures:
                natures[key] = material.nature()[0]
            writer.writerow((database, paper, material_id, material.name, key, material.structure_type,
                             material.family, natures[key]))
    return path


def stamp(folder: Optional[Path] = None) -> Optional[float]:
    """When the links in `folder` were written (None: no classification): a ranking or a dataset made from other
    classes is another one."""
    if folder is None:
        from .about import DEFAULT_OUT
        folder = DEFAULT_OUT
    try:
        return (Path(folder) / LINKS).stat().st_mtime
    except OSError:
        return None


@lru_cache(maxsize=4)
def _read(path: str, stamp: float) -> tuple[dict, frozenset]:
    by: dict[tuple[str, str, str], Classes] = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            by[(row.get("database", ""), row.get("paper_id", ""), row.get("material_id", ""))] = Classes(
                row.get("crystal_structure", ""), row.get("structure_family", ""), row.get("nature", ""),
                row.get("material", ""))
    return by, frozenset(database for database, _, _ in by)


class Link:
    """The classes of the last classification written in `folder` (~/MoukhlijMatExtract/Classification by default)."""

    def __init__(self, folder: Optional[Path] = None):
        if folder is None:
            from .about import DEFAULT_OUT
            folder = DEFAULT_OUT
        self.folder = Path(folder)
        self.path = self.folder / LINKS
        try:
            self.written: Optional[float] = self.path.stat().st_mtime
            self._by, self.databases = _read(str(self.path), self.written)
        except (OSError, csv.Error, UnicodeDecodeError):
            self.written, self._by, self.databases = None, {}, frozenset()

    @property
    def available(self) -> bool:
        return self.written is not None

    def __len__(self) -> int:
        return len({c.material for c in self._by.values()})

    def of(self, database: str, paper_id: str, material_id: str) -> Optional[Classes]:
        """The classes of the material `material_id` of the paper `paper_id` in the database `database` (the name
        of its folder); None when the classification did not read it."""
        return self._by.get((database, paper_id, material_id))

    def stale(self, folders: Iterable[Path]) -> list[str]:
        """The databases among `folders` the classification did not read, or that changed after it."""
        found = []
        for folder in folders:
            folder = Path(folder)
            if not (folder / "materials.csv").is_file() or (folder / "crystal_structure").exists():
                continue  # no database, or a class folder of the classification itself
            if folder.name not in self.databases:
                found.append(folder.name)
                continue
            newest = max((os.path.getmtime(folder / t) for t in _TABLES if (folder / t).is_file()), default=0.0)
            if self.written is not None and newest > self.written + 1.0:
                found.append(folder.name)
        return found

    def status(self, folders: Iterable[Path] = ()) -> tuple[str, str]:
        """(level, what to tell): OK — the classes are those of the last classification; MISSING — none yet; STALE —
        a database was not classified, or changed after the classification."""
        if not self.available:
            return MISSING, ("No classification yet: run 3 · Classification first, so that every material has its "
                             "crystal family (the extraction knows it for some materials only).")
        import time
        when = time.strftime("%d %b %Y %H:%M", time.localtime(self.written))
        changed = self.stale(folders)
        if changed:
            return STALE, (f"Classified on {when}, but {', '.join(changed)} changed since or was not classified: "
                           "run 3 · Classification again, so that its materials have their families.")
        return OK, f"The families of 3 · Classification ({len(self):,} materials, classified on {when})."
