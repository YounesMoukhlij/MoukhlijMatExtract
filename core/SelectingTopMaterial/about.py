# SelectingTopMaterial/about.py
"""The name and version of the program, and where it lives in the project."""

from pathlib import Path

from LocalExtraction.about import PROJECT_HOME, version

NAME = "SelectingTopMaterial"
VERSION = version() or "dev"  # the version of MoukhlijMatExtract it is part of

PACKAGE_DIR = Path(__file__).resolve().parent     # where the code and its data (criteria.toml) live
# The databases and the results live in ~/MoukhlijMatExtract — not where the package is installed,
# nor where it is started from — so it always reads part 1/2's database and writes its results there.
PROJECT_ROOT = PROJECT_HOME
DEFAULT_RESULTS = PROJECT_ROOT / NAME / "results"
# A ranking by ionic conductivity is written beside it, so that each ranking keeps its own files.
CONDUCTIVITY_RESULTS = PROJECT_ROOT / NAME / "results_ionic_conductivity"


def results_folder(quantity: str = "activation_energy") -> Path:
    """Where a ranking by this quantity is written by default."""
    return CONDUCTIVITY_RESULTS if quantity == "ionic_conductivity" else DEFAULT_RESULTS
