"""python -m mme.web            search the open sources, download, extract — from the terminal
   python -m mme.web gui        the same, in a window

`gui` opens the Web scraping window; everything else is the command line (mme.web.averageScrap.cli)."""

import sys
from pathlib import Path

if not __package__:  # started as "python mme/web": make the package importable
    sys.path[0] = str(Path(__file__).resolve().parents[2])

argv = sys.argv[1:]
if argv and argv[0] == "gui":  # the window, with its options (--job, --output, --workers, --verbose)
    from mme.extraction.about import require_tk
    require_tk("mme-web gui")
    from mme.web.webgui import main as gui_main
    gui_main(argv[1:])
    sys.exit(0)

from mme.web.averageScrap.cli import main

sys.exit(main(argv))
