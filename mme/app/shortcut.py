# mme/app/shortcut.py
"""MoukhlijMatExtract among the programs of Windows and of a Linux desktop, as macapp.py does on macOS: an entry with
the program's own name and icon, which opens the main window without a terminal.

  - Windows: MoukhlijMatExtract in the Start menu and on the Desktop (.lnk, windows_link.py).
  - Linux:   MoukhlijMatExtract among the applications (~/.local/share/applications/moukhlijmatextract.desktop).

The entry holds no copy of the program: it runs this Python, in its environment, so updating the program updates it.
Make it again after moving the project or its Python: `mme-gui --install-app`."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Optional

from .macapp import NAME

DESKTOP_FILE = "moukhlijmatextract.desktop"
COMMENT = "Extract, rank and classify battery-materials data from scientific papers"
_ICONS = Path.home() / ".moukhlijmatextract" / "app"


def applications() -> Path:
    """Where a Linux desktop looks for the programs of a person."""
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications"


def place(platform: str = sys.platform) -> Path:
    """The entry of the program in the menu."""
    if platform == "win32":
        start = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return start / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{NAME}.lnk"
    return applications() / DESKTOP_FILE


def _quoted(argument: str) -> str:
    """One argument of an Exec line (the rules of freedesktop.org's Desktop Entry Specification)."""
    for sign in ("\\", '"', "`", "$"):
        argument = argument.replace(sign, "\\" + sign)
    return '"' + argument.replace("\\", "\\\\").replace("%", "%%") + '"'


def entry(python: str, icon: str) -> str:
    """The .desktop file. StartupWMClass is the class of the main window (hub.py): the dock of Ubuntu shows the
    program's name and icon for it."""
    return ("[Desktop Entry]\nType=Application\n"
            f"Name={NAME}\nComment={COMMENT}\n"
            f"Exec={_quoted(python)} -m mme.app\nIcon={icon}\nTerminal=false\n"
            f"Categories=Science;Education;\nStartupWMClass={NAME}\n")


def _on_linux(python: str, target: Path, icons: Path) -> Path:
    from mme.extraction.gui.design import ICON
    icons.mkdir(parents=True, exist_ok=True)
    icon = icons / f"{NAME}.png"
    shutil.copyfile(ICON, icon)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(entry(python, str(icon)), encoding="utf-8")
    target.chmod(0o755)
    return target


def _without_console(python: str) -> str:
    """pythonw.exe, beside python.exe: the same Python, without a console window."""
    quiet = Path(python).with_name("pythonw.exe")
    return str(quiet) if quiet.is_file() else python


def _on_windows(python: str, folder: Optional[Path], icons: Path) -> Path:
    from PIL import Image

    from mme.extraction.gui.design import ICON

    from . import windows_link
    icons.mkdir(parents=True, exist_ok=True)
    icon = icons / f"{NAME}.ico"
    with Image.open(ICON) as drawing:
        drawing.save(icon, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    try:
        folders = [folder] if folder is not None else [windows_link.folder("Programs"), windows_link.folder("Desktop")]
        links = [Path(where) / f"{NAME}.lnk" for where in folders]
        for link in links:
            windows_link.write(link, _without_console(python), "-m mme.app", str(Path.home()), str(icon), COMMENT)
    except OSError as error:
        raise RuntimeError(f"Windows did not make the shortcut ({error}). Start the program with mme-gui.") from error
    return links[0]


def build(platform: str = sys.platform, folder: Optional[Path] = None, icons: Optional[Path] = None,
          python: Optional[str] = None) -> Path:
    """Makes the entry (replacing one already there); returns its path. `folder`: elsewhere than the menu (tests)."""
    python, icons = python or sys.executable, icons or _ICONS
    if platform == "win32":
        return _on_windows(python, folder, icons)
    target = place(platform) if folder is None else Path(folder) / place(platform).name
    return _on_linux(python, target, icons)
