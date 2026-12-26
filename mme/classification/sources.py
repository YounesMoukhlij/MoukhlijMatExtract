# mme/classification/sources.py
"""The structure databases the check asks after Materials Project (materials_project.py), for the materials it leaves
without a family. Each is asked only when it can be: a free one always, a licensed one with the user's own licence.

  1. Your CIF files — Classification/structures/: CIF files you exported yourself from a database you have a licence
     for (ICSD, Pearson's Crystal Data, SpringerMaterials …) or from anywhere else. One folder per database
     (structures/ICSD/, structures/SpringerMaterials/ …): its name is the source each file is said to come from.
     SpringerMaterials has no programming interface: its CIF files come in this way.
  2. ICSD (FIZ Karlsruhe) — its API, with an ICSD licence and the API agreement FIZ Karlsruhe concludes for it
     (ICSD_LOGIN, ICSD_PASSWORD).
  3. MPDS — the Pauling File, the data of Pearson's Crystal Data — its API, with a key of an MPDS subscription
     (MPDS_API_KEY).
  4. COD, the Crystallography Open Database — free, through OPTIMADE (optimade.py).

Only measured structures are taken. For each composition: the entries of exactly its elements (then of its parent's:
materials_project.hosts), the nearest within the room materials_project.ROOM allows, and the family their structures
match — each site taken as the element that fills most of it; the database's own name of the structure type is kept
(MPDS: its prototype; ICSD: its structure type). A database that does not answer is said in the log and left for the
rest of the check. What was asked is kept in the cache of the check (.materials_project_cache.json.gz)."""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

STRUCTURES_FOLDER = "structures"   # in the classification folder: your own CIF files
MPDS_URL = "https://api.mpds.io/v0/download/facet"
MPDS_PAGE = "https://mpds.io/#entry/{id}"
ICSD_URL = "https://icsd.fiz-karlsruhe.de/ws"
NEAREST = 5        # the nearest entries whose structures are compared: one entry alone may be badly refined
TIMEOUT = 60.0


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ordered(structure):
    """The structure with each site the element that fills most of it (a site shared by Li and Al: Li), the
    vacancies left out, two sites at one place kept once — what materials_project.arrangement compares."""
    from pymatgen.core import Structure
    species, coords = [], []
    for site in structure:
        if site.is_ordered:
            species.append(site.specie.symbol)
        else:
            amounts = {getattr(sp, "symbol", str(sp)): occupancy for sp, occupancy in site.species.items()}
            species.append(max(amounts, key=lambda symbol: (amounts[symbol], symbol)))
        coords.append(site.frac_coords)
    tidy = Structure(structure.lattice, species, coords)
    tidy.merge_sites(tol=0.5, mode="delete")
    return tidy


@dataclass
class Found:
    """One entry of a database: what is needed to compare it, its structure read when it is compared."""
    id: str
    composition: Dict[str, float]
    url: str = ""
    structure_type: str = ""          # the database's own name of its structure type
    load: Optional[Callable[[], object]] = field(default=None, repr=False)
    source: str = ""                  # where it comes from, when not the source's name (a CIF file's folder)

    def structure(self):
        try:
            return self.load() if self.load else None
        except Exception as error:  # a file or an answer pymatgen cannot read
            logging.debug(f"{self.id}: no structure ({error})")
            return None


class Source:
    """A database the check may ask. `ready()`: whether it can be asked (its key, its licence, its folder);
    `needs`: what it needs, as the window says it."""
    name = ""
    needs = ""

    def __init__(self, cache: dict):
        self.cache = cache.setdefault("sources", {}).setdefault(self.name, {})
        self.down = ""

    def ready(self) -> bool:
        return True

    def entries(self, system: str) -> List[Found]:
        """Its measured entries of exactly the elements of `system` ("La-Li-O-Zr")."""
        if self.down or not self.ready():
            return []
        try:
            return self._entries(system)
        except Exception as error:  # down, too slow, refused, a licence expired: said once, left for this check
            self.down = f"{type(error).__name__}: {error}"
            logging.warning(f"{self.name} did not answer — {self.down}: left for this check.")
            return []

    def _entries(self, system: str) -> List[Found]:
        raise NotImplementedError

    def close(self) -> None:
        pass


# ------------------------------------------------------------------------------------------- your CIF files
class CifFolder(Source):
    """CIF files in Classification/structures/, one folder per database they come from."""
    name = "your CIF files"
    needs = "CIF files in Classification/structures/ (one folder per database: ICSD/, SpringerMaterials/ …)"

    def __init__(self, cache: dict, folder: Path):
        super().__init__({})  # read again at every check: nothing kept
        self.folder = Path(folder)
        self._index: Optional[Dict[str, List[Found]]] = None

    def ready(self) -> bool:
        return self.folder.is_dir() and any(self.folder.rglob("*.cif"))

    def count(self) -> int:
        return sum(1 for _ in self.folder.rglob("*.cif")) if self.folder.is_dir() else 0

    def index(self) -> Dict[str, List[Found]]:
        if self._index is None:
            self._index = {}
            for path in sorted(self.folder.rglob("*.cif")):
                for found in self._read(path):
                    self._index.setdefault("-".join(sorted(found.composition)), []).append(found)
        return self._index

    def _read(self, path: Path) -> List[Found]:
        import warnings
        from pymatgen.io.cif import CifParser
        where = path.parent.name if path.parent != self.folder else "your CIF files"
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parser = CifParser(str(path), occupancy_tolerance=1.1)
                structures = parser.parse_structures(primitive=False)
                blocks = list(parser.as_dict().values())
        except Exception as error:
            logging.info(f"{path.name}: not read as a CIF file ({error})")
            return []
        found = []
        for index, structure in enumerate(structures):
            block = blocks[index] if index < len(blocks) else {}
            kind = str(block.get("_chemical_name_structure_type", "")).strip("'\" ")
            amounts = {e.symbol: float(v) for e, v in structure.composition.items() if v > 1e-9}
            identifier = path.stem + (f" #{index + 1}" if len(structures) > 1 else "")
            found.append(Found(identifier, amounts, path.as_uri(), kind.replace("#", " "),
                               load=lambda s=structure: ordered(s),
                               source=f"{where} (CIF file)" if where != "your CIF files" else where))
        return found

    def _entries(self, system: str) -> List[Found]:
        return self.index().get(system, [])


# --------------------------------------------------------------------------------------------------- ICSD
class Icsd(Source):
    """ICSD through its API (https://icsd.fiz-karlsruhe.de/ws): a login gives a token for an hour, sent with every
    request; the search gives collection codes, their sum formulas and structure types; a CIF file is fetched only for
    the nearest entries (the API counts the CIF files). It logs out at the end of the check."""
    name = "ICSD"
    needs = "an ICSD licence with its API agreement (ICSD_LOGIN, ICSD_PASSWORD)"

    def __init__(self, cache: dict, client):
        super().__init__(cache)
        self.client = client
        self.login, self.password = os.environ.get("ICSD_LOGIN", "").strip(), os.environ.get("ICSD_PASSWORD", "")
        self.token = ""

    def ready(self) -> bool:
        return bool(self.login and self.password)

    def _headers(self, accept: str) -> Dict[str, str]:
        if not self.token:
            response = self.client.session.post(f"{ICSD_URL}/auth/login", data={"loginid": self.login,
                                                                              "password": self.password},
                                                headers={"accept": "text/plain"}, timeout=TIMEOUT)
            self.token = response.headers.get("ICSD-Auth-Token", "") if response.status_code == 200 else ""
            if not self.token:
                raise PermissionError(f"the ICSD login was refused (HTTP {response.status_code})")
        return {"accept": accept, "ICSD-Auth-Token": self.token}

    def _get(self, path: str, params, accept: str) -> str:
        response = self.client.get(f"{ICSD_URL}/{path}", params=params, headers=self._headers(accept), timeout=TIMEOUT)
        if response.status_code != 200:
            raise ConnectionError(f"ICSD {path}: HTTP {response.status_code}")
        return response.text

    def _entries(self, system: str) -> List[Found]:
        from .materials_project import fractional
        record = self.cache.get(system)
        if record is None:
            elements = system.split("-")
            query = " and ".join([*(f"composition : {e}" for e in elements), f"numberofelements : {len(elements)}"])
            answer = self._get("search/expert", {"query": query, "content type": "EXPERIMENTAL_INORGANIC"},
                               "application/xml")
            ids = re.findall(r"\d+", " ".join(re.findall(r"<idnums>(.*?)</idnums>", answer, re.S)))[:500]
            rows = []
            if ids:
                table = self._get("csv", [("idnum", i) for i in ids] + [
                    ("windowsclient", "false"),
                    ("listSelection", "CollectionCode"), ("listSelection", "SumFormula"),
                    ("listSelection", "StructureType")], "application/csv")
                dialect = csv.Sniffer().sniff(table[:2000], delimiters="\t;,")
                for row in csv.DictReader(io.StringIO(table), dialect=dialect):
                    rows.append({k.strip().lower(): (v or "").strip() for k, v in row.items() if k})
            record = self.cache[system] = {"asked": now(), "rows": rows}
        found = []
        for row in record["rows"]:
            code = row.get("collectioncode") or row.get("collection code", "")
            amounts = fractional(row.get("sumformula") or row.get("sum formula", ""))
            if code and amounts:
                found.append(Found(f"ICSD {code}", amounts, "",
                                   (row.get("structuretype") or row.get("structure type", "")).replace("#", " "),
                                   load=lambda c=code: self._structure(c)))
        return found

    def _structure(self, code: str):
        import warnings
        from pymatgen.io.cif import CifParser
        cifs = self.cache.setdefault("cif", {})
        if code not in cifs:
            cifs[code] = self._get(f"cif/{code}", {"celltype": "experimental", "windowsclient": "false"},
                                   "application/cif")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            structures = CifParser(io.StringIO(cifs[code]), occupancy_tolerance=1.1).parse_structures(primitive=False)
        return ordered(structures[0]) if structures else None

    def close(self) -> None:
        if self.token:
            try:
                self.client.get(f"{ICSD_URL}/auth/logout", headers={"accept": "text/plain",
                                                                    "ICSD-Auth-Token": self.token}, timeout=TIMEOUT)
            except Exception:  # the token lapses by itself within the hour
                pass
            self.token = ""


# --------------------------------------------------------------------------------------------------- MPDS
class Mpds(Source):
    """MPDS (the Pauling File, the data of Pearson's Crystal Data) through its API: the peer-reviewed crystal
    structures of a chemical system, each with its prototype (`Ca3Al2[SiO4]3,cI160,230`)."""
    name = "MPDS"
    needs = "a key of an MPDS subscription (MPDS_API_KEY)"
    FIELDS = ("entry", "phase_id", "chemical_formula", "prototype", "sg_n", "cell_abc", "basis_noneq", "els_noneq",
              "occs_noneq")

    def __init__(self, cache: dict, client):
        super().__init__(cache)
        self.client, self.key = client, os.environ.get("MPDS_API_KEY", "").strip()

    def ready(self) -> bool:
        return bool(self.key)

    def _entries(self, system: str) -> List[Found]:
        from .materials_project import fractional
        record = self.cache.get(system)
        if record is None:
            rows, page = [], 0
            while page < 5:
                data = self.client.get_json(MPDS_URL, params={
                    "q": json.dumps({"elements": system, "props": "atomic structure"}), "dtype": 1,
                    "pagesize": 1000, "page": page}, headers={"Key": self.key}, timeout=TIMEOUT) or {}
                if data.get("error"):
                    if "nothing found" in str(data["error"]).lower():
                        break
                    raise ConnectionError(f"MPDS: {data['error']}")
                rows += [{k: item.get(k) for k in self.FIELDS} for item in data.get("out") or []
                         if isinstance(item, dict) and item.get("cell_abc") and item.get("basis_noneq")]
                page += 1
                if page >= int(data.get("npages") or 0):
                    break
            record = self.cache[system] = {"asked": now(), "rows": rows}
        found = []
        for row in record["rows"]:
            amounts = fractional(str(row.get("chemical_formula") or ""))
            if amounts:
                found.append(Found(f"MPDS {row.get('entry', '')}", amounts, MPDS_PAGE.format(id=row.get("entry", "")),
                                   str(row.get("prototype") or ""), load=lambda r=row: self._structure(r)))
        return found

    @staticmethod
    def _structure(row: dict):
        from pymatgen.core import Lattice, Structure
        sites = sorted(zip(row.get("occs_noneq") or [1.0] * len(row["els_noneq"]), row["els_noneq"],
                           row["basis_noneq"]), key=lambda site: -float(site[0] or 0))
        structure = Structure.from_spacegroup(int(row["sg_n"]), Lattice.from_parameters(*row["cell_abc"]),
                                              [symbol for _, symbol, _ in sites], [xyz for _, _, xyz in sites],
                                              tol=0.01)
        return ordered(structure)


# ----------------------------------------------------------------------------------------- COD (OPTIMADE)
class Optimade(Source):
    """A database of measured structures served through OPTIMADE (COD)."""
    PAGE_LIMIT, MAX_PAGES = 100, 3

    def __init__(self, cache: dict, client, name: str, base: str, page: str):
        self.name, self.needs = name, "nothing (free, through OPTIMADE)"
        Source.__init__(self, {})
        self.cache = cache.setdefault("optimade", {}).setdefault(name, {})  # where the first checks kept it
        self.client, self.base, self.page = client, base, page
        self.asked = 0

    def raw(self, system: str) -> List[dict]:
        record = self.cache.get(system)
        if record is not None:
            return record.get("entries", [])
        from .optimade import FIELDS
        elements = system.split("-")
        query = (f'elements HAS ALL {",".join(chr(34) + e + chr(34) for e in elements)} '
                 f'AND nelements={len(elements)}')
        url, params, found = f"{self.base}/structures", {"filter": query, "response_fields": FIELDS,
                                                          "page_limit": self.PAGE_LIMIT}, []
        for _ in range(self.MAX_PAGES):
            self.asked += 1
            data = self.client.get_json(url, params=params, timeout=TIMEOUT) or {}
            found.extend(data.get("data") or [])
            following = (data.get("links") or {}).get("next")
            if isinstance(following, dict):
                following = following.get("href")
            if not following:
                break
            url, params = following, None
        self.cache[system] = {"asked": now(), "entries": found}
        return found

    def _entries(self, system: str) -> List[Found]:
        from .optimade import composition_of, structure_of
        found = []
        for entry in self.raw(system):
            amounts = composition_of(entry)
            if amounts:
                identifier = str(entry.get("id", ""))
                found.append(Found(identifier, amounts, self.page.format(id=identifier) if identifier else "",
                                   load=lambda e=entry: structure_of(e)))
        return found


# ----------------------------------------------------------------------------------------------- all of them
def available(client, cache: dict, folder: Optional[Path], providers=None) -> List[Source]:
    """The databases of a check, in the order they are asked: your CIF files, ICSD, MPDS, then those of OPTIMADE
    (`providers`: name → (address, page of an entry); optimade.PROVIDERS by default)."""
    from .optimade import PROVIDERS
    found: List[Source] = []
    if folder is not None:
        found.append(CifFolder(cache, Path(folder) / STRUCTURES_FOLDER))
    found += [Icsd(cache, client), Mpds(cache, client)]
    for name, (base, page) in (PROVIDERS if providers is None else providers).items():
        found.append(Optimade(cache, client, name, base, page))
    return found


class Sources:
    """The databases after Materials Project: for each composition, the first one with a near entry gives its
    verdict (materials_project.Verdict)."""

    def __init__(self, sources: List[Source], save: Optional[Callable[[], None]] = None, cache: Optional[dict] = None):
        self.sources, self.save, self.cache = sources, save or (lambda: None), cache

    @property
    def down(self) -> Dict[str, str]:
        return {s.name: s.down for s in self.sources if s.down}

    def ready(self) -> List[Source]:
        return [s for s in self.sources if s.ready()]

    def identify(self, compositions: Dict[str, Dict[str, float]], families,
                 progress: Optional[Callable[[int, int], None]] = None) -> Dict[str, object]:
        """key → Verdict, for the compositions an entry of these databases is near enough to."""
        from .materials_project import hosts
        out: Dict[str, object] = {}
        ready = self.ready()
        keys = list(compositions) if ready else []
        try:
            for index, key in enumerate(keys):
                amounts = compositions[key]
                seen = set()
                for system, merged in [("-".join(sorted(amounts)), amounts), *hosts(amounts)]:
                    if system in seen:
                        continue
                    seen.add(system)
                    verdict = self.judge(system, merged, families, ready)
                    if verdict is not None:
                        out[key] = verdict
                        if verdict.family:
                            break
                if progress and (index % 10 == 0 or index == len(keys) - 1):
                    progress(index + 1, len(keys))
                if index % 50 == 49:
                    self.save()
        finally:
            for source in ready:
                source.close()
            self.save()
        return out

    def judge(self, system: str, composition: Dict[str, float], families, sources=None):
        from .materials_project import AMBIGUOUS, OTHER_TYPE, Verdict, distance
        for source in self.ready() if sources is None else sources:
            near: List[Tuple[float, Found]] = []
            for found in source.entries(system):
                far = distance(composition, found.composition)
                if far is not None:
                    near.append((far, found))
            if not near:
                continue
            near.sort(key=lambda item: item[0])
            matched: Dict[str, Tuple[str, Found]] = {}
            for _, found in near[:NEAREST]:
                structure = found.structure()
                if structure is None:
                    continue
                for family, like in families.match(structure).items():
                    matched.setdefault(family, (like, found))
            best = near[0][1]
            verdict = Verdict(mp_id=best.id, source=best.source or source.name, url=best.url,
                              structure_type=best.structure_type, parent=_formula(best.composition))
            if len(matched) == 1:
                family, (like, chosen) = next(iter(matched.items()))
                verdict.family, verdict.like = family, like
                verdict.mp_id, verdict.url, verdict.structure_type = chosen.id, chosen.url, chosen.structure_type
                verdict.source = chosen.source or source.name
                verdict.parent = _formula(chosen.composition)
                return verdict
            verdict.why = AMBIGUOUS if matched else OTHER_TYPE
            if not verdict.structure_type and self.cache is not None:  # no name from the database: the AFLOW one
                from .materials_project import named
                verdict.structure_type = named(self.cache, f"{source.name}:{best.id}", best.structure())
            return verdict
        return None


def _formula(amounts: Dict[str, float]) -> str:
    """A composition written as a formula: Li6.4La3Zr1.4Ta0.6O12."""
    def number(value: float) -> str:
        return "" if abs(value - 1) < 1e-6 else f"{value:.3f}".rstrip("0").rstrip(".")
    try:
        from pymatgen.core import Composition
        return Composition(amounts).formula.replace(" ", "") if all(abs(v - round(v)) < 1e-6 for v in amounts.values()) \
            else "".join(f"{e}{number(v)}" for e, v in amounts.items())
    except Exception:
        return "".join(f"{e}{number(v)}" for e, v in amounts.items())
