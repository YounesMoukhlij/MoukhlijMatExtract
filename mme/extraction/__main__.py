"""python -m mme.extraction   (or, from the project folder: python mme/extraction)"""

import sys
from pathlib import Path

if not __package__:  # started as "python mme/extraction": make the package importable
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from mme.extraction.cli import main

sys.exit(main())
