# mme/extraction/safefile.py
"""A file that takes the place of another only once it is on the disk, on every system; and the text of a file a person
wrote, whatever program saved it (text_of, rows_of).

Renaming the new file over the old one is not enough when the power goes: the computer may have written the new name
before the content, which leaves an empty file. So the content is sent to the disk first.

Windows does not let a file be replaced while a program has it open: a table looked at in Excel, a file an antivirus
reads for a moment (macOS and Linux do). There, a file held is waited for: a few seconds, or longer for the tables of
a database, which are replaced together or not at all (`until_free`). What holds it is said, so it can be closed."""

from __future__ import annotations

import codecs
import csv
import io
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Dict, Iterable, List, Union

PathLike = Union[str, "os.PathLike[str]"]

WINDOWS = os.name == "nt"


def text_of(path: PathLike) -> str:
    """The text of a file a person wrote — a job file, the keys, a list of DOIs — whatever program saved it: UTF-8, or
    what Notepad and PowerShell write on Windows (UTF-16, a mark at the start, Windows-1252)."""
    with open(path, "rb") as file:
        data = file.read()
    if data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def rows_of(path: PathLike) -> List[Dict[str, str]]:
    """The rows of a list a person may have saved from a spreadsheet: a semicolon (Excel in French, German, …) or a tab
    between the columns, in any encoding of `text_of`."""
    csv.field_size_limit(1 << 30)
    text = text_of(path)
    header = text.split("\n", 1)[0]
    return list(csv.DictReader(io.StringIO(text), delimiter=max((",", ";", "\t"), key=header.count)))


MOMENT = 5.0      # seconds: an antivirus, the search index
UNATTENDED = 600.0  # seconds: a person has to see the message and close the file


def held(path: PathLike) -> bool:
    """Whether another program has the file open in a way that keeps it from being replaced (Windows only)."""
    if not WINDOWS or not os.path.isfile(path):
        return False
    try:
        os.rename(path, path)  # changes nothing; refused when the file could not be replaced
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _in_use(paths: List[PathLike]) -> PermissionError:
    names = ", ".join(str(path) for path in paths)
    return PermissionError(f"{names} cannot be replaced: open in another program (Excel?). Close it and start again.")


def until_free(paths: Iterable[PathLike], wait: float = UNATTENDED) -> None:
    """Returns once none of the files is held by another program. PermissionError after `wait` seconds: nothing was
    changed yet. At once on macOS and Linux."""
    paths, end, told = list(paths), time.monotonic() + wait, False
    while True:
        busy = [path for path in paths if held(path)]
        if not busy:
            return
        if time.monotonic() >= end:
            raise _in_use(busy)
        if not told and wait > MOMENT:
            told = True
            logging.warning("Waiting to save: close " + ", ".join(os.path.basename(str(path)) for path in busy)
                            + f", open in another program (Excel?). Waiting up to {wait / 60:.0f} minutes.")
        time.sleep(0.25)


def replace(part: PathLike, path: PathLike, wait: float = MOMENT) -> None:
    """os.replace; on Windows, tried again for `wait` seconds while the file is held."""
    end = time.monotonic() + wait
    while True:
        try:
            os.replace(part, path)
            return
        except PermissionError as error:
            if not WINDOWS:
                raise
            if time.monotonic() >= end:
                raise (_in_use([path]) if held(path) else error) from None
            if wait > MOMENT and held(path):
                until_free([path], max(0.0, end - time.monotonic()))  # says what is waited for
        time.sleep(0.25)


def try_writing(folder: PathLike) -> None:
    """Raises the error of the computer (no right to write there, a full or read-only disk) before work is done that
    could not be saved. Leaves nothing behind."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f".mme-write-{os.getpid()}")
    try:
        with open(path, "wb") as file:
            file.write(b"\0" * 65536)
    except OSError as error:
        raise type(error)(error.errno, error.strerror, str(folder)) from None  # the folder is what a person looks at
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def put_in_place(part: PathLike, path: PathLike, wait: float = MOMENT) -> None:
    """`part`, whole and on the disk, becomes `path`."""
    with open(part, "rb+") as file:  # rb+: Windows only sends to the disk a file that is open for writing
        try:
            os.fsync(file.fileno())
        except OSError:
            pass  # a network folder that cannot be asked: as safe as the rename alone
    replace(part, path, wait)


def _files(folder: Path) -> List[Path]:
    return [path for path in folder.rglob("*") if path.is_file()]


def put_folder_in_place(staging: PathLike, target: PathLike) -> None:
    """The folder just written, whole, in the place of the previous one. PermissionError when a file of the previous
    one is open in another program (Windows): the previous folder is then as it was."""
    staging, target = Path(staging), Path(target)
    old = target.with_name(f".{target.name}.old")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        until_free(_files(target), MOMENT)
        try:
            os.rename(target, old)
        except PermissionError:
            if not WINDOWS:
                raise
            _file_by_file(staging, target)  # the folder itself is open (a window of the Explorer), its files are not
            return
    os.rename(staging, target)
    shutil.rmtree(old, ignore_errors=True)


def _file_by_file(staging: Path, target: Path) -> None:
    new = {path.relative_to(staging) for path in _files(staging)}
    for name in sorted(new):
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        replace(staging / name, target / name)
    for path in _files(target):
        if path.relative_to(target) not in new:
            path.unlink(missing_ok=True)
    for folder in sorted((p for p in target.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        try:
            folder.rmdir()  # only an empty one
        except OSError:
            pass
    shutil.rmtree(staging, ignore_errors=True)
