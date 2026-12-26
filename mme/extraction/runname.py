# mme/extraction/runname.py
"""Started from a terminal (make gui, mme-gui, python -m mme.app …), a window of the program runs under the name MME, not
“python3.13”: in the Dock, the app switcher, the Activity Monitor, `ps`, and the title of the terminal's tab.

A system names a program after the file it was started from, and the Dock reads that name once, at the start. So the
program starts itself again, at once, in the same process, through a link to the same Python named MME:

    <the environment>/app/MME  ->  python3.13          (beside its bin/, where Python finds the environment again)
    ~/.moukhlijmatextract/app/MME  ->  python3.13      (a Python without an environment)

Nothing else changes: same Python, same packages, same options, same terminal. The link is tried first: if it cannot be
made, or does not find the same packages, the program goes on under the name it had. On Windows, where a program cannot
replace itself, and in MoukhlijMatExtract.app, which has its own name, nothing is done.

A limit: the Pythons of Homebrew and python.org start themselves through an app of their own, Python.app. With one of
them the Dock may keep “Python” (the app switcher and the menu bar are still named by gui/appname.py)."""

from __future__ import annotations

import atexit
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional, Sequence

NAME = "MME"
_DONE = "MME_NAMED"  # set for the program started again: it never does so twice
_PARTS = {"app", "extraction", "web", "ranking", "classification", "datasets", "evaluation"}  # of the package mme


def started(arguments: Sequence[str]) -> str:
    """What a Python command line runs: the package of -m, or the name of the script; "mme" for a folder of the package
    (python mme/ranking); "" for -c, or nothing."""
    rest = iter(arguments[1:])
    for word in rest:
        if word == "-m":
            return next(rest, "").split(".")[0]
        if word == "-c":
            return ""
        if word in ("-X", "-W"):
            next(rest, None)
        elif not word.startswith("-"):
            path = Path(word)
            return "mme" if path.name in _PARTS and path.parent.name == "mme" else path.stem
    return ""


def ours(arguments: Sequence[str]) -> bool:
    """Whether the command line is one of the program's own (never a test run, or a script that imports it)."""
    name = started(arguments)
    return name == "mme" or name.startswith("mme-")


def in_app(executable: str = "") -> bool:
    """Whether the program was opened from MoukhlijMatExtract.app."""
    return ".app/Contents/MacOS/" in (executable or sys.executable or "")


def link(folder: Optional[Path] = None) -> Path:
    """The link named MME to this Python, made or brought up to date."""
    if folder is None:
        environment = sys.prefix != sys.base_prefix
        folder = (Path(sys.prefix) if environment else Path.home() / ".moukhlijmatextract") / "app"
    path, python = folder / NAME, os.path.realpath(sys.executable)
    if not (path.is_symlink() and os.readlink(path) == python):
        folder.mkdir(parents=True, exist_ok=True)
        fresh = folder / f".{NAME}.{os.getpid()}"
        fresh.symlink_to(python)
        fresh.replace(path)
    return path


def works(path: Path) -> bool:
    """Whether Python started through the link is this one, with the same packages (a few hundredths of a second)."""
    said = subprocess.run([str(path), "-c", "import sys; print(sys.prefix, sys.version)"], capture_output=True, text=True,
                          timeout=10, check=False).stdout
    return said.strip() == f"{sys.prefix} {sys.version}".strip()


def run_as_mme(arguments: Optional[Sequence[str]] = None, platform: str = sys.platform, execute=os.execve) -> None:
    """Starts the program again under its name. Does not return when it did; returns when there is nothing to do, or
    when it cannot be done: a name is never worth stopping the program for."""
    arguments = list(sys.orig_argv if arguments is None else arguments)
    if platform == "win32" or os.environ.get(_DONE) or in_app() or not ours(arguments) \
            or Path(sys.executable).name == NAME:
        return
    try:
        path = link()
        if not works(path):
            return
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.flush()
        execute(str(path), [str(path), *arguments[1:]], {**os.environ, _DONE: "1"})
    except (OSError, ValueError, subprocess.SubprocessError):
        logging.getLogger(__name__).debug("The program keeps the name of its Python", exc_info=True)


def title_terminal(stream=None) -> bool:
    """“MME” as the title of the terminal's tab while the program runs; given back at the end. Only in a terminal."""
    stream = sys.stdout if stream is None else stream
    try:
        if not stream.isatty() or os.environ.get("TERM", "dumb") == "dumb":
            return False
        stream.write(f"\033]0;{NAME}\007")
        stream.flush()
    except (OSError, ValueError, AttributeError):
        return False

    def give_back() -> None:
        try:
            stream.write("\033]0;\007")
            stream.flush()
        except (OSError, ValueError):
            pass
    atexit.register(give_back)
    return True
