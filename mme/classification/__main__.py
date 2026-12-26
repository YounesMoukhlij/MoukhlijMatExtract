"""python -m mme.classification        (from the project root; the window: python -m mme.classification gui)

Part 3 of MoukhlijMatExtract — Crystal and Structure Classification."""

import sys
from pathlib import Path

if not __package__:  # started as "python mme/classification": make the package importable
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from mme.classification.cli import main

sys.exit(main())
