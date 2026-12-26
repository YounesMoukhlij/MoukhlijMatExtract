# mme/classification/about.py
"""The name of the part, where it reads, and where it writes."""

from pathlib import Path

from mme.extraction.about import PROJECT_HOME

NAME = "Crystal and Structure Classification"
PACKAGE_DIR = Path(__file__).resolve().parent     # where the code lives
# The databases and the class folders live in ~/MoukhlijMatExtract — not where the package is
# installed, nor where it is started from — so it always reads part 1/2's database and writes there.
PROJECT_ROOT = PROJECT_HOME

# The databases the two extraction parts write, the most trusted first (your own PDFs, then the web).
DEFAULT_SOURCES = (PROJECT_ROOT / "LocalExtraction" / "local_output", PROJECT_ROOT / "WebScraping" / "web_output")
DEFAULT_OUT = PROJECT_ROOT / "Classification"

# The two ways a material is classified, and the folder each one is written to.
CRYSTAL_STRUCTURE = "crystal_structure"      # the known crystal families: NASICON, LISICON, garnet, argyrodite, ...
STRUCTURE_FAMILIES = "structure_families"    # oxide, sulfide, halide, oxyhalide, nitride, hydride, ...
# Everything the classification sorts is in one folder: by_property/<axis>/<class>/, with the class's complete tables
# in all_values/ and, beside it, one folder per property (branches.py).
RESULTS = "by_property"
ALL_VALUES = "all_values"
UNCLASSIFIED = "unclassified"   # only while a material is being classified: none is left so
