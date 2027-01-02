# mme/home/__init__.py
"""What a user's ~/MoukhlijMatExtract holds besides the results, made there by the program:

    configs/   the job files of the web search, in three folders: electrolyte/ (sse, garnet, halide, …), cathode/
               (cathode, cathode_olivine, …) and anode/ (anode, anode_silicon, …). Made when missing, never written
               over: they are the user's to edit ("Search settings…" in the Web scraping window). A job file the user
               adds may be in any of the three, or in configs/ itself.
    docs/      the manual, the command reference, the data dictionary, the limitations and the evaluation protocol.
               Brought up to date when the installed version differs: they are read, not edited.

Where they come from: the repository's configs/ and docs/ folders. Building the package copies them into it
(setup.py), so an installed copy has them inside mme/home/; a source checkout reads them from the repository. The
first start of any command or window copies them into the home folder (mme.extraction.about.enter_project_home);
the main window says when they are missing and makes them again with one button (mme.app.hub)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List

from mme.extraction import safefile

CONFIGS, DOCS = "configs", "docs"
SUFFIX = {CONFIGS: ".yaml", DOCS: ".md"}
JOB_FOLDERS = ("electrolyte", "cathode", "anode")  # the folders of configs/
_HERE = Path(__file__).resolve().parent
# Not logging.debug(…): called before a command has set the log up, that one sets it up itself, for warnings only, and
# the first command of a new user said nothing of what it did.
_log = logging.getLogger(__name__)
_SOURCE = _HERE.parents[1]  # the repository, when the code runs from a checkout
_IN_SOURCE = {"configs": _SOURCE / "resources" / "configs", "docs": _SOURCE / "docs"}  # where each kind is there


def folder(kind: str) -> Path:
    """Where the shipped files of `kind` are: inside the installed package, or the repository's own folder."""
    inside = _HERE / kind
    return inside if inside.is_dir() else _IN_SOURCE[kind]


def shipped(kind: str) -> List[str]:
    """The names of the files of `kind` (CONFIGS or DOCS) given to a user's folder, sorted. A job file is named with its
    folder: "electrolyte/garnet.yaml"."""
    where = folder(kind)
    if not where.is_dir():
        return []
    if kind == CONFIGS:
        return sorted(f"{name}/{p.name}" for name in JOB_FOLDERS for p in (where / name).glob("*" + SUFFIX[kind]))
    return sorted(p.name for p in where.iterdir() if p.is_file() and p.suffix == SUFFIX[kind])


def copy(kind: str, name: str, target: Path, replace: bool = False) -> bool:
    """Copies the shipped file `kind/name` to `target`: when it is missing, or — `replace` — when it differs.
    Returns whether it was written. Never raises (a read-only home must not stop a command)."""
    try:
        source = folder(kind) / name
        if not source.is_file():
            return False
        data = source.read_bytes()
        if target.exists() and (not replace or target.read_bytes() == data):
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".part")
        temporary.write_bytes(data)
        safefile.replace(temporary, target)
        return True
    except OSError as error:
        _log.debug(f"Could not write {target}: {error}")
        return False


def job_files(configs: "str | Path") -> List[str]:
    """Every job file of a configs/ folder: those in it, then those of its folders (electrolyte/, cathode/, anode/, or
    one the user made)."""
    configs = Path(configs)
    return [str(p) for pattern in ("*.yaml", "*/*.yaml") for p in sorted(configs.glob(pattern)) if p.is_file()]


def sort_job_files(configs: Path) -> List[Path]:
    """Moves the shipped job files an earlier version put in configs/ itself into their folder (configs/garnet.yaml →
    configs/electrolyte/garnet.yaml), as they are: the user may have edited them. One that is in its folder already is
    never written over, and a job file the user named is left where it is. Returns the files moved; never raises."""
    moved = []
    for name in shipped(CONFIGS):
        old, new = configs / Path(name).name, configs / name
        try:
            if old.is_file() and not new.exists():
                new.parent.mkdir(parents=True, exist_ok=True)
                old.rename(new)
                moved.append(new)
        except OSError as error:
            _log.debug(f"Could not move {old} to {new}: {error}")
    if moved:
        _log.info(f"Moved {len(moved)} job file(s) of {configs} into its folders electrolyte/, cathode/ and anode/ "
                  "(your changes are kept).")
    return moved


def populate(home: Path) -> List[Path]:
    """Makes `home`/configs (the job files that are missing) and `home`/docs (every document, brought up to date).
    Returns the files written."""
    home = Path(home)
    sort_job_files(home / CONFIGS)  # first: a job file the user edited must not be taken for a missing one
    written = [home / CONFIGS / name for name in shipped(CONFIGS) if copy(CONFIGS, name, home / CONFIGS / name)]
    written += [home / DOCS / name for name in shipped(DOCS) if copy(DOCS, name, home / DOCS / name, replace=True)]
    if written:
        _log.debug(f"Wrote {len(written)} file(s) of configs/ and docs/ into {home}")
    return written


def status(home: Path) -> Dict[str, object]:
    """What `home` lacks: {"home": exists?, "configs": [missing job files], "docs": [missing documents]}."""
    home = Path(home)
    return {"home": home.is_dir(),
            CONFIGS: [n for n in shipped(CONFIGS) if not (home / CONFIGS / n).is_file()],
            DOCS: [n for n in shipped(DOCS) if not (home / DOCS / n).is_file()]}


def source_path(kind: str, name: str) -> Path:
    """The repository's own file (for the tools that rewrite them: make commands, make dictionary)."""
    return _SOURCE / kind / name


__all__ = ["CONFIGS", "DOCS", "JOB_FOLDERS", "copy", "folder", "job_files", "populate", "shipped",
           "sort_job_files", "source_path", "status"]
