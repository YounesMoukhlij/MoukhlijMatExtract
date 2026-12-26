# mme/ranking/__main__.py
"""python -m mme.ranking   (or, from the project folder: python mme/ranking)"""

import sys
from pathlib import Path

if not __package__:  # started as "python mme/ranking": make the package importable
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from mme.ranking.cli import main

sys.exit(main())
