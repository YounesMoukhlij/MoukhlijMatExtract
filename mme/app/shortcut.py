# mme/app/shortcut.py
"""MoukhlijMatExtract among the programs of Windows and of a Linux desktop, as macapp.py does on macOS: an entry with
the program's own name and icon, which opens the main window without a terminal.

  - Windows: MoukhlijMatExtract in the Start menu and on the Desktop (.lnk, made with the system's own PowerShell).
  - Linux:   MoukhlijMatExtract among the applications (~/.local/share/applications/moukhlijmatextract.desktop).

The entry holds no copy of the program: it runs this Python, in its environment, so updating the program updates it.
Make it again after moving the project or its Python: `mme-gui --install-app`."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional

from mme.extraction.about import NO_CONSOLE

from .macapp import NAME

DESKTOP_FILE = "moukhlijmatextract.desktop"
COMMENT = "Extract, rank and classify battery-materials data from scientific papers"
_ICONS = Path.home() / ".moukhlijmatextract" / "app"

# The paths go through the environment, not into the script: no quote or accent in them can break it.
_POWERSHELL = """$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in $env:MME_LNK_FOLDERS.Split('|')) {
  if ($folder -eq 'Desktop' -or $folder -eq 'Programs') { $folder = [Environment]::GetFolderPath($folder) }
  if (-not $folder) { continue }
  $link = $shell.CreateShortcut((Join-Path $folder $env:MME_LNK_NAME))
  $link.TargetPath = $env:MME_LNK_PYTHON
  $link.Arguments = '-m mme.app'
  $link.WorkingDirectory = $env:MME_LNK_HOME
  $link.IconLocation = $env:MME_LNK_ICON
  $link.Description = $env:MME_LNK_COMMENT
  $link.Save()
}"""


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


def _on_windows(python: str, target: Path, icons: Path, folders: List[str], run: Callable) -> Path:
    from PIL import Image

    from mme.extraction.gui.design import ICON
    icons.mkdir(parents=True, exist_ok=True)
    icon = icons / f"{NAME}.ico"
    with Image.open(ICON) as drawing:
        drawing.save(icon, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    told = {"MME_LNK_FOLDERS": "|".join(folders), "MME_LNK_NAME": target.name, "MME_LNK_PYTHON": _without_console(python),
            "MME_LNK_HOME": str(Path.home()), "MME_LNK_ICON": str(icon), "MME_LNK_COMMENT": COMMENT}
    done = run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _POWERSHELL],
               env={**os.environ, **told}, capture_output=True, text=True, errors="replace", timeout=60, **NO_CONSOLE)
    if done.returncode != 0:
        why = " ".join((done.stderr or "").split())[:300]
        raise RuntimeError(f"Windows did not make the shortcut ({why or 'no reason given'}). Start the program with mme-gui.")
    return target


def build(platform: str = sys.platform, folder: Optional[Path] = None, icons: Optional[Path] = None,
          python: Optional[str] = None, run: Callable = subprocess.run) -> Path:
    """Makes the entry (replacing one already there); returns its path. `folder`: elsewhere than the menu (tests)."""
    python, icons = python or sys.executable, icons or _ICONS
    target = place(platform) if folder is None else Path(folder) / place(platform).name
    if platform == "win32":
        return _on_windows(python, target, icons, ["Programs", "Desktop"] if folder is None else [str(folder)], run)
    return _on_linux(python, target, icons)
