"""python -m mme.app   (from the project root; or: make gui)"""

import sys
from pathlib import Path

if not __package__:  # started as "python mme/app": make the package importable
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from mme.app.hub import main

main()
