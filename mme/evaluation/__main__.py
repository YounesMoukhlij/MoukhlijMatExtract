"""python -m mme.evaluation sheet | score | agree      (or: mme-eval …; make eval-sheet, eval-score, eval-agree)"""

import sys
from pathlib import Path

if not __package__:  # started as "python mme/evaluation": make the package importable
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from mme.evaluation.cli import main

sys.exit(main())
