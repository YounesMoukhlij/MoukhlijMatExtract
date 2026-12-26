# mme/web/averageScrap/about.py
"""What Project 2 says of itself, and where it reads and writes unless told otherwise."""

import logging
import os
from pathlib import Path

DESCRIPTION = (
    "Searches the literature online (OpenAlex, arXiv, Crossref and dozens more), keeps the papers worth reading, fetches a legal "
    "copy of each and extracts materials and their activation energies, conductivities and diffusion "
    "coefficients from it."
)

# Relative to ~/MoukhlijMatExtract, where every command works. (The fetched PDFs go where the job
# file says: WebScraping/papers unless it says otherwise.) The job file is in its configs/.
DEFAULT_JOB = os.path.join("configs", "electrolyte", "sse.yaml")
DEFAULT_OUTPUT = os.path.join("WebScraping", "web_output")
_PAPERS, _OUTPUT = "papers", "web_output"


def output_for(job) -> str:
    """The results folder of a job, beside its PDF folder: WebScraping/web_output for WebScraping/papers, and
    WebScraping/web_output_<name> for WebScraping/papers_<name>. Each job its own database: the papers of one job
    extracted into another job's database would mix two corpora."""
    folder = os.path.normpath(job.fetch.folder)
    if folder == os.path.normpath(os.path.join("WebScraping", _PAPERS)):
        return DEFAULT_OUTPUT
    parent, name = os.path.split(folder)
    suffix = name[len(_PAPERS) + 1:] if name.startswith(_PAPERS + "_") and len(name) > len(_PAPERS) + 1 else name
    return os.path.join(parent, f"{_OUTPUT}_{suffix}")


def output_of(job_path: str) -> str:
    """output_for the job in this file; DEFAULT_OUTPUT when it cannot be read (the step then says why)."""
    from .job import load_job
    try:
        return output_for(load_job(job_path)) if job_path else DEFAULT_OUTPUT
    except (OSError, ValueError, TypeError):
        return DEFAULT_OUTPUT


# The job files ship with the package (the repository's resources/configs/, in three folders: electrolyte/, cathode/
# and anode/) and are copied into ~/MoukhlijMatExtract/configs/ when missing (mme.home.populate, at the start of every
# command): an installed copy searches out of the box. Edit the copies to change a search.
SHIPPED_JOB = "electrolyte/sse.yaml"
FAMILY_JOBS = ("garnet_nasicon", "garnet", "nasicon", "lisicon", "lgps", "argyrodite", "sulfide_glass", "perovskite",
               "antiperovskite", "halide", "complex_hydride", "beta_alumina", "lipon", "nitride", "fluoride",
               "mixed_anion", "oxide_chemistry", "oxide_structure", "polymer", "hybrid", "multivalent")
CATHODE_JOBS = ("cathode_lco", "cathode_nmc_nca", "cathode_lithium_rich", "cathode_spinel", "cathode_olivine",
                "cathode_polyanion", "cathode_disordered_rocksalt", "cathode_sulfur", "cathode_conversion",
                "cathode_sodium_layered", "cathode_prussian_blue", "cathode_multivalent")
ANODE_JOBS = ("anode_graphite", "anode_hard_carbon", "anode_silicon", "anode_alloy", "anode_titanate",
              "anode_niobium_oxide", "anode_conversion", "anode_mxene_2d", "anode_lithium_metal",
              "anode_sodium_potassium_metal", "anode_zinc_magnesium_metal")


def _shipped_jobs() -> tuple:
    from mme.home import CONFIGS, shipped
    return tuple(shipped(CONFIGS))


SHIPPED_JOBS = _shipped_jobs()  # with their folder: "electrolyte/garnet.yaml"
_FOLDER_OF = {name.rsplit("/", 1)[-1]: name for name in SHIPPED_JOBS}


def _shipped_place(path: Path) -> "tuple[Path, str] | None":
    """(the configs/ folder, the shipped name) of a path naming a shipped job in a configs/ folder, whether it names the
    job's folder (configs/electrolyte/garnet.yaml) or not (configs/garnet.yaml); None for any other path."""
    from mme.home import CONFIGS, JOB_FOLDERS
    name = _FOLDER_OF.get(path.name)
    root = path.parent.parent if path.parent.name in JOB_FOLDERS else path.parent
    return (root, name) if name and root.name == CONFIGS else None


def ensure_default_job(path: str = DEFAULT_JOB) -> str:
    """Return the working job file. When it is one of the shipped jobs (sse.yaml, a family's), its configs/ folder gets
    every shipped job that is missing, each in its folder; another missing name is made from sse.yaml. Returns where
    the job is: `path`, or its place in the three folders when `path` names it without; never raises."""
    from mme.home import sort_job_files
    target = Path(path)
    place = _shipped_place(target)
    if place is None:
        if not target.exists():
            _copy_starter(target, SHIPPED_JOB)
        return path
    configs, job = place
    sort_job_files(configs)
    for name in SHIPPED_JOBS:
        _copy_starter(configs / name, name)
    return path if configs / job == target else str(configs / job)


def starter_job(path: str) -> str:
    """A job file named before it exists — a fresh install's configs/electrolyte/halide.yaml, say — made from the one
    the package ships (with the others, ensure_default_job). Named without its folder (configs/halide.yaml, as before
    the three folders), it is found in it. A path that is not a shipped job is left as it is: the step then says the
    file is missing. Returns the path to use."""
    if path and (path == DEFAULT_JOB or (not os.path.exists(path) and _shipped_place(Path(path)))):
        return ensure_default_job(path)
    return path


def _copy_starter(target: Path, shipped: str) -> None:
    """Copies the job file `shipped` with the package to `target`, unless `target` exists; never raises."""
    from mme.home import CONFIGS, copy
    if copy(CONFIGS, shipped, target):
        logging.info(f"Created a starter job file at {target} (copied from the one shipped with MoukhlijMatExtract). "
                     "Edit it to change what the web search looks for.")
