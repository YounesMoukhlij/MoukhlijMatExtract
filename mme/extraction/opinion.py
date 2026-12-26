# mme/extraction/opinion.py
"""A second opinion on the extracted values, from an AI model that runs on this computer. Optional, off unless turned on.

The rules read a number well; what they get wrong more often is what the number is, and which material it belongs to.
Here a language model is given the sentence of one value and two questions: is this number the quantity the table says,
and which of the materials named belongs to it? It is not told what the extraction chose, it can only pick an answer of
the list, and "the text does not say" is always one of them. Its answers are compared with the row:

    agrees       the same quantity and the same material
    disagrees    another quantity, or another material
    can't tell   the text does not say

An opinion never changes a value, the ranking or a dataset: a person decides, in the Verify tab.

The models are run by Ollama (https://ollama.com), a free program installed by the user; nothing is installed or
downloaded unless the user asks. Only an Ollama of this very computer is spoken to: no text of a paper leaves it.

    ~/MoukhlijMatExtract/AI opinions/<database folder>.<table>.csv    the answers, with the model and the exact question
    ~/MoukhlijMatExtract/AI opinions/settings.json                    on or off, and the model chosen"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from . import runcontrol
from .about import NO_CONSOLE
from .chemistry import ChemistryEngine
from .safefile import put_in_place, replace
from .verification import CORRECTED, DIFFUSION, ELECTRONIC, ENERGY, IONIC, WRONG, Property, Verifications, row_id

FOLDER = "AI opinions"
AGREES, DISAGREES, UNSURE = "agrees", "disagrees", "can't tell"
OLLAMA_SITE = "https://ollama.com/download"


# ---------------------------------------------------------------------------------------------------------------------
# The models, and what this computer can run
# ---------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Model:
    tag: str          # its name for Ollama
    name: str
    download: str     # the size Ollama's library gives, which depends on the computer (December 2026)
    size_gb: float    # the largest of these

    @property
    def needs_gb(self) -> float:
        """The memory it takes while it answers: the model, and what it reads and writes."""
        return self.size_gb + 1.0


MODELS = (Model("qwen3.5:2b", "Qwen3.5 2B", "2.7–3.1 GB", 3.1),
          Model("qwen3.5:4b", "Qwen3.5 4B", "3.3–4.0 GB", 4.0),
          Model("qwen3.5:9b", "Qwen3.5 9B", "6.6–7.6 GB", 7.6),
          Model("qwen3.5:27b", "Qwen3.5 27B", "17–20 GB", 20.0),
          Model("gemma4:31b", "Gemma 4 31B", "19–20 GB", 20.0))
BY_TAG = {model.tag: model for model in MODELS}

WELL, TIGHT, TOO_LARGE = "runs well", "tight", "too large"
_WELL, _SUGGESTED, _TIGHT = 0.55, 0.66, 0.80  # the share of the memory a model may take


@dataclass(frozen=True)
class Computer:
    memory_gb: float           # 0: not known
    disk_gb: float = 0.0       # free, where Ollama keeps its models
    graphics_gb: float = 0.0   # the memory of an NVIDIA card (a Mac's graphics share the computer's memory)

    def said(self) -> str:
        parts = [f"{self.memory_gb / 1.073741824:.0f} GB of memory" if self.memory_gb else "memory not known"]
        if self.graphics_gb:
            parts.append(f"NVIDIA graphics card with {self.graphics_gb / 1.073741824:.0f} GB")
        if self.disk_gb:
            parts.append(f"{self.disk_gb:.0f} GB free on the disk")
        return " · ".join(parts)

    def _share(self, model: Model) -> float:
        room = max(self.memory_gb, self.graphics_gb)
        return model.needs_gb / room if room else 0.0

    def fit(self, model: Model) -> str:
        share = self._share(model)
        return WELL if share <= _WELL else TIGHT if share <= _TIGHT else TOO_LARGE

    def suggested(self) -> Optional[Model]:
        """The largest model that leaves room for the rest (of two as large, the first)."""
        fitting = [model for model in MODELS if self._share(model) <= _SUGGESTED] if self.memory_gb else []
        return max(fitting, key=lambda model: model.size_gb) if fitting else None

    def room_for(self, model: Model) -> bool:
        """Is there room on the disk for its download (and 2 GB left)? True when it is not known."""
        return not self.disk_gb or self.disk_gb >= model.size_gb + 2


def _memory() -> float:
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (name, ctypes.c_ulonglong) for name in ("total", "free", "total_page", "free_page", "total_virtual",
                                                            "free_virtual", "free_extended")]
            status = Status()
            status.length = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return 0.0
            return status.total / 1e9
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
    except (AttributeError, OSError, ValueError):
        return 0.0


def _graphics() -> float:
    program = shutil.which("nvidia-smi")
    if program is None:
        return 0.0
    try:
        said = subprocess.run([program, "--query-gpu=memory.total", "--format=csv,noheader,nounits"], timeout=10,
                              capture_output=True, text=True, check=True, **NO_CONSOLE).stdout
        return sum(float(line) for line in said.split()) * 1.048576 / 1000  # MiB → GB
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def _models_folder() -> Path:
    """Where Ollama keeps its models: the first that exists of its folder and the folders above."""
    folder = Path(os.environ.get("OLLAMA_MODELS") or
                  ("/usr/share/ollama/.ollama/models" if sys.platform.startswith("linux") else
                   Path.home() / ".ollama" / "models"))
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    return folder


def this_computer() -> Computer:
    try:
        disk = shutil.disk_usage(_models_folder()).free / 1e9
    except OSError:
        disk = 0.0
    return Computer(_memory(), disk, _graphics())


# ---------------------------------------------------------------------------------------------------------------------
# On or off, and with which model
# ---------------------------------------------------------------------------------------------------------------------
def _home(home: Optional[Path]) -> Path:
    if home is None:
        from .about import PROJECT_HOME as home
    return Path(home) / FOLDER


@dataclass
class Settings:
    enabled: bool = False
    model: str = ""

    @classmethod
    def load(cls, home: Optional[Path] = None) -> "Settings":
        try:
            said = json.loads((_home(home) / "settings.json").read_text(encoding="utf-8"))
            return cls(said.get("enabled") is True, said["model"] if said.get("model") in BY_TAG else "")
        except (OSError, ValueError, AttributeError):
            return cls()

    def save(self, home: Optional[Path] = None) -> None:
        folder = _home(home)
        folder.mkdir(parents=True, exist_ok=True)
        temporary = folder / "settings.json.part"
        temporary.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")
        replace(temporary, folder / "settings.json")

    @property
    def name(self) -> str:
        return BY_TAG[self.model].name if self.model in BY_TAG else "no model"


# ---------------------------------------------------------------------------------------------------------------------
# Ollama, on this computer
# ---------------------------------------------------------------------------------------------------------------------
class Unavailable(Exception):
    """Ollama does not answer, or not as it should; the message says it to the user."""


def local_address() -> str:
    """Where Ollama listens on this computer. OLLAMA_HOST may give another port; an address of another computer is not
    followed: the text of the papers stays here."""
    said = os.environ.get("OLLAMA_HOST", "").strip()
    port = 11434
    if said:
        try:
            parts = urlsplit(said if "//" in said else f"//{said}")
            if parts.hostname in ("localhost", "127.0.0.1", "0.0.0.0", "::1", "::"):
                port = parts.port or port
        except ValueError:
            pass
    return f"http://127.0.0.1:{port}"


class Ollama:
    def __init__(self, address: str = ""):
        self.address = address or local_address()

    def _send(self, method: str, path: str, timeout, **options):
        import requests
        try:
            with runcontrol.no_wait(), requests.Session() as session:  # not the internet: nothing to wait for
                session.trust_env = False  # nor a proxy
                answer = session.request(method, self.address + path, timeout=timeout, **options)
        except requests.Timeout:
            raise Unavailable("The model took too long to answer.") from None
        except requests.RequestException:
            raise Unavailable("Ollama is not running on this computer.") from None
        if answer.status_code != 200:
            try:
                why = str(answer.json().get("error", ""))
            except (ValueError, AttributeError):
                why = ""
            raise Unavailable(f"Ollama answered: {why or f'error {answer.status_code}'}")
        return answer

    @staticmethod
    def _json(answer) -> dict:
        try:
            said = answer.json()
        except ValueError:
            said = None
        if not isinstance(said, dict):
            raise Unavailable("The program that answers at Ollama's address is not Ollama.")
        return said

    def version(self) -> str:
        return str(self._json(self._send("GET", "/api/version", 3)).get("version", ""))

    def models(self) -> Dict[str, str]:
        """The models downloaded → the fingerprint of the exact version."""
        listed = self._json(self._send("GET", "/api/tags", 10)).get("models") or []
        return {str(m.get("name", "")): str(m.get("digest", "")) for m in listed}

    def download(self, tag: str, told: Callable[[float], None], stop: threading.Event) -> bool:
        """Downloads a model; `told` hears how far it is (0 to 1). False when stopped: asked again, Ollama goes on from
        there."""
        import requests
        sizes: Dict[str, Tuple[float, float]] = {}
        answer = self._send("POST", "/api/pull", (5, 300), json={"model": tag}, stream=True)
        try:
            for line in answer.iter_lines():
                if stop.is_set():
                    return False
                if not line:
                    continue
                said = json.loads(line)
                if said.get("error"):
                    raise Unavailable(f"Ollama answered: {said['error']}")
                if said.get("status") == "success":
                    return True
                if said.get("digest") and said.get("total"):
                    sizes[said["digest"]] = (float(said.get("completed") or 0), float(said["total"]))
                    told(sum(done for done, _ in sizes.values()) / sum(total for _, total in sizes.values()))
        except (requests.RequestException, ValueError):
            raise Unavailable("The download was interrupted. Start it again: it goes on where it stopped.") from None
        finally:
            answer.close()
        raise Unavailable("The download ended before the model was complete. Start it again.")

    def ask(self, tag: str, question: "Question") -> Tuple[str, str]:
        """The two answers, each one of the question's own; ValueError when the model gave something else."""
        said = self._json(self._send("POST", "/api/chat", (5, 600), json={
            "model": tag, "stream": False, "think": False, "format": question.schema(),
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question.text}],
            "options": {"temperature": 0, "seed": 1, "num_ctx": 4096, "num_predict": 200}}))
        given = json.loads(str((said.get("message") or {}).get("content", "")))
        quantity, material = given["quantity"], given["material"]
        if quantity not in question.quantities or material not in question.materials:
            raise ValueError("not an answer of the list")
        return quantity, material

    def unload(self, tag: str) -> None:
        """Gives the memory of the model back at once (Ollama keeps it five minutes)."""
        try:
            self._send("POST", "/api/generate", 10, json={"model": tag, "keep_alive": 0})
        except Unavailable:
            pass


# ---------------------------------------------------------------------------------------------------------------------
# The question
# ---------------------------------------------------------------------------------------------------------------------
SYSTEM = ("You check numbers taken from scientific papers on battery materials. Use only the text you are given. "
          "Do not guess: when the text does not say, answer that it does not say.")
NOT_SAID, OTHER_MATERIAL, OTHER_QUANTITY = "the text does not say", "another material, not in this list", "another quantity"
_QUANTITY = {
    ENERGY.table: ("activation energy of ion transport",
                   "the energy an ion needs to move (migrate, hop, diffuse, conduct) in the material. A band gap, the energy "
                   "of a reaction, of sintering, of crystal growth or of electronic conduction is another quantity."),
    IONIC.table: ("ionic conductivity",
                  "how well the material conducts ions. An electronic conductivity, or a number that is no conductivity, is "
                  "another quantity."),
    ELECTRONIC.table: ("electronic conductivity",
                       "how well the material conducts electrons. An ionic conductivity, or a number that is no conductivity, "
                       "is another quantity."),
    DIFFUSION.table: ("diffusion coefficient", "how fast an ion or atom diffuses in the material."),
}
_NO_TRANSPORT = ("rotation", "charge_transfer", "electron_transfer", "reaction")  # kinds that are no ion transport
_TEXT_MAX, _CHOICES_MAX = 4000, 12


@dataclass(frozen=True)
class Choice:
    formula: str
    elements: FrozenSet[str] = frozenset()
    open: bool = False  # a series, whose x may be any


@dataclass
class Question:
    text: str
    quantities: Tuple[str, ...]
    materials: Dict[str, Optional[Choice]] = field(default_factory=dict)  # as the model may name them

    def schema(self) -> dict:
        """What the model may answer, and nothing else."""
        return {"type": "object", "required": ["quantity", "material"],
                "properties": {"quantity": {"type": "string", "enum": list(self.quantities)},
                               "material": {"type": "string", "enum": list(self.materials)}}}


Named = Tuple[str, str, FrozenSet[str]]  # a material of the paper: as printed, its formula, its elements


def _elements(composition: str) -> FrozenSet[str]:
    try:
        return frozenset(json.loads(composition or "{}"))
    except (TypeError, ValueError):
        return frozenset()


def _is_open(mention: dict) -> bool:
    return bool(mention.get("series")) or bool(re.search(r"\d[+−-][xyz]|[A-Z][a-z]?[xyz](?![a-z])", mention["formula"]))


def _choices(row: Dict[str, str], texts: Sequence[str], named: Iterable[Named]) -> Dict[str, Optional[Choice]]:
    """The materials the texts name, and the one of the extraction, by name: their order must not tell which it is."""
    found: Dict[str, Tuple[str, Choice]] = {}  # formula → as printed, the material

    def add(printed: str, choice: Choice) -> None:
        if choice.formula and choice.formula not in found and len(found) < _CHOICES_MAX:
            found[choice.formula] = (" ".join(printed.split()), choice)
    own = row.get("material_formula", "").strip()
    named = list(named)
    for text in texts:
        for mention in ChemistryEngine.find_materials(text):
            add(mention["raw"], Choice(mention["formula"], frozenset(mention["elements"]), _is_open(mention)))
        for printed, formula, elements in named:  # the paper's own names ("NZSP-2")
            if printed and re.search(rf"(?<![\w-]){re.escape(printed)}(?![\w-])", text):
                add(printed, Choice(formula, elements))
    if own and own not in found:
        if len(found) >= _CHOICES_MAX:
            found.popitem()
        add(next((p for p, f, _ in named if f == own), own), Choice(own, _elements(row.get("composition", ""))))
    names = {printed if printed == formula else f"{printed} = {formula}": choice
             for formula, (printed, choice) in found.items()}
    return {**{name: names[name] for name in sorted(names, key=str.lower)}, OTHER_MATERIAL: None, NOT_SAID: None}


def question(row: Dict[str, str], prop: Property, named: Iterable[Named] = ()) -> Question:
    """What the model is asked of a value (a row of the property's table; `named`: the materials of its paper)."""
    sentence, title = " ".join(row.get("sentence", "").split())[:_TEXT_MAX], " ".join(row.get("title", "").split())
    printed, number = row.get("raw_value", "").strip(), f"{row.get(prop.column, '')} {prop.unit}"
    source = row.get("source", "") if row.get("extracted_from") == "Table" else ""
    materials = _choices(row, [t for t in (source, sentence, title) if t], named)
    name, meaning = _QUANTITY[prop.table]
    kind = {"Table": "Caption of the table", "Figure": "Caption of the figure"}.get(row.get("extracted_from", ""), "Text")
    lines = [f"Title of the paper: {title}"] if title else []
    lines += [f"{kind}: “{sentence}”"]
    lines += [f"The number stands in: {source}"] if source else []
    lines += [f"The number: {printed or number}" + (f" (that is {number})" if printed and printed != number else ""), "",
              f"quantity: is this number, in this text, the {name}? It means {meaning}",
              "material: which material does this number belong to?",
              *(f"  - {m}" for m in materials), "", "Answer in JSON with the fields quantity and material."]
    return Question("\n".join(lines), (name, OTHER_QUANTITY, NOT_SAID), materials)


def judge(row: Dict[str, str], prop: Property, asked: Question, quantity: str, material: str) -> str:
    """The answers, against what the extraction says of the value."""
    transport = not (prop is ENERGY and row.get("energy_kind") in _NO_TRANSPORT)
    if quantity == OTHER_QUANTITY and transport:
        return DISAGREES
    same_quantity = quantity != NOT_SAID and (quantity != OTHER_QUANTITY) == transport
    if material == OTHER_MATERIAL:
        return DISAGREES
    choice = asked.materials.get(material)
    if choice is None:
        return UNSURE
    if choice.formula != row.get("material_formula", "").strip():
        # The series the material is of ("Li1+xAlxTi2-x(PO4)3" for its x = 0.3): neither one nor the other
        return UNSURE if choice.open and choice.elements == _elements(row.get("composition", "")) else DISAGREES
    return AGREES if same_quantity else UNSURE if quantity == NOT_SAID else DISAGREES


# ---------------------------------------------------------------------------------------------------------------------
# The opinions kept
# ---------------------------------------------------------------------------------------------------------------------
COLUMNS = ("value_id", "opinion", "says_quantity", "says_material", "model", "model_version", "asked_at",
           "paper_id", "page", "material_formula", "value", "question")


class Opinions:
    """The opinions on one property of a database, read from and written to its file. A value asked again (with another
    model) keeps the last opinion."""

    def __init__(self, path: Path, prop: Property = ENERGY):
        self.path, self.prop = Path(path), prop
        self._rows: Dict[str, Dict[str, str]] = {}
        self._whole = False  # has this run rewritten the file yet?
        if self.path.is_file():
            with open(self.path, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))  # a value answered twice: the last answer is the one kept
                if not self.path.read_bytes().endswith(b"\n"):
                    rows = rows[:-1]  # the last line was cut by a crash: that value is asked again
                for row in rows:
                    if row.get("value_id") and row.get("opinion") in (AGREES, DISAGREES, UNSURE):
                        self._rows[row["value_id"]] = {c: row.get(c, "") or "" for c in COLUMNS}

    @classmethod
    def of(cls, database: Path, home: Optional[Path] = None, prop: Property = ENERGY) -> "Opinions":
        return cls(_home(home) / f"{Path(database).resolve().name}.{prop.table}.csv", prop)

    def __len__(self) -> int:
        return len(self._rows)

    def get(self, value: str) -> str:
        row = self._rows.get(value)
        return row["opinion"] if row else ""

    def record(self, value: str) -> Optional[Dict[str, str]]:
        return self._rows.get(value)

    def by(self, value: str, tag: str) -> bool:
        """Has this model answered on this value?"""
        row = self._rows.get(value)
        return row is not None and row["model"] == tag

    def set(self, row: Dict[str, str], asked: Question, quantity: str, material: str, tag: str, version: str = "") -> str:
        opinion = judge(row, self.prop, asked, quantity, material)
        key = row_id(row, self.prop)
        self._rows[key] = {
            "value_id": key, "opinion": opinion, "says_quantity": quantity, "says_material": material, "model": tag,
            "model_version": version, "asked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "paper_id": row.get("paper_id", ""), "page": row.get("page", ""),
            "material_formula": row.get("material_formula", ""), "value": row.get(self.prop.column, ""),
            "question": asked.text}
        self._add(self._rows[key])
        return opinion

    def _add(self, row: Dict[str, str]) -> None:
        """The answer at the end of the file: writing every answer again for each new one took longer and longer. The
        first answer of a run writes the file whole, which leaves out the answers replaced and a line cut by a crash."""
        if not self._whole or not self.path.is_file():
            self._save()
            self._whole = True
            return
        with open(self.path, "a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, fieldnames=COLUMNS).writerow(row)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".part")
        with open(temporary, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(self._rows.values())
        put_in_place(temporary, self.path)


@dataclass(frozen=True)
class Score:
    """The opinions of a model beside a person's checks of the same values."""
    right_agrees: int = 0
    right_disagrees: int = 0
    wrong_agrees: int = 0
    wrong_disagrees: int = 0
    unsure: int = 0

    @property
    def values(self) -> int:
        return self.right_agrees + self.right_disagrees + self.wrong_agrees + self.wrong_disagrees + self.unsure

    def said(self) -> str:
        if not self.values:
            return "Not tested yet: no value has both your check and an opinion of this model."
        right, wrong = self.right_agrees + self.right_disagrees, self.wrong_agrees + self.wrong_disagrees
        return (f"On {self.values} value{'s' if self.values != 1 else ''} you checked: it agreed with {self.right_agrees} of "
                f"{right} right ones, disagreed with {self.wrong_disagrees} of {wrong} wrong ones, could not tell for "
                f"{self.unsure}." + (" Too few to judge it: check about 50." if self.values < 50 else ""))


def score(checks: Verifications, opinions: Opinions, values: Iterable[str], tag: str) -> Score:
    """How often the model was right, on the values a person checked. A value corrected in its material or its kind was
    wrong; one corrected in something the model is not asked (its temperature, …) was right."""
    count = dict.fromkeys(asdict(Score()), 0)
    for key in values:
        verdict = checks.get(key)
        if verdict is None or not opinions.by(key, tag):
            continue
        wrong = verdict.verdict == WRONG or (verdict.verdict == CORRECTED and
                                             bool({"material_formula", "energy_kind"} & set(verdict.corrections)))
        opinion = opinions.get(key)
        count["unsure" if opinion == UNSURE else f"{'wrong' if wrong else 'right'}_{opinion}"] += 1
    return Score(**count)


# ---------------------------------------------------------------------------------------------------------------------
# Asking about many values
# ---------------------------------------------------------------------------------------------------------------------
def materials_of(folder: Path, papers: Iterable[str]) -> Dict[str, List[Named]]:
    """The materials of these papers, as the database names them."""
    from . import database
    wanted, out = set(papers), {}
    table = database.table(str(folder), "materials")
    if "paper_id" not in table:
        return {}
    table = table[table["paper_id"].isin(wanted)].fillna("").astype(str)
    for row in table.to_dict("records"):
        out.setdefault(row["paper_id"], []).append(
            (row.get("raw_formula", ""), row.get("normalized_formula", ""), _elements(row.get("elements", ""))))
    return out


def ask_all(rows: Sequence[Dict[str, str]], opinions: Opinions, folder: Path, stop: threading.Event,
            told: Callable[[str], None], home: Optional[Path] = None, client: Optional[Ollama] = None) -> str:
    """Asks the model about each value, one after the other; every answer is saved at once and `told` (its value id).
    Returns why it ended before the last value ("" when it did not). The settings are read again for each value: another
    model, or the option turned off, holds from the next one. A step of the program that starts has the memory first."""
    client, prop = client or Ollama(), opinions.prop
    used, version, failed = "", "", 0
    try:
        with runcontrol.bound(stop), runcontrol.stay_awake("the AI model is asked for its opinions"):
            named = materials_of(folder, {row.get("paper_id", "") for row in rows})
            for row in rows:
                if stop.is_set():
                    return "stopped"
                settings = Settings.load(home)
                if not settings.enabled or not settings.model:
                    return "turned off"
                if runcontrol.busy_steps():
                    return "a step of the program is running: ask again once it has ended"
                if settings.model != used:
                    if used:
                        client.unload(used)
                    used, installed = settings.model, client.models()
                    if used not in installed:
                        return f"{settings.name} is not downloaded: open “AI opinion…”"
                    version = installed[used]
                asked = question(row, prop, named.get(row.get("paper_id", ""), ()))
                try:
                    quantity, material = client.ask(used, asked)
                except (ValueError, KeyError, TypeError):  # an answer cut short or out of the list: no opinion
                    failed += 1
                    if failed >= 5:
                        return "the model does not answer as it is asked to: choose another one"
                    continue
                failed = 0
                opinions.set(row, asked, quantity, material, used, version)
                told(row_id(row, prop))
        return ""
    except runcontrol.StepStopped:
        return "stopped"
    except Unavailable as error:
        return str(error)
    finally:
        if used:
            client.unload(used)
