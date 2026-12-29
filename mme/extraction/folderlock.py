# mme/extraction/folderlock.py
"""One program at a time writes a results folder.

Two extractions into the same folder — two windows, or a window and a command — each read the database, added their own
papers and put their file in its place: the second to finish took out what the first had added, and papers were lost
without a word. So a run holds the folder until it ends (`hold`), and another one waits for it and says so.

The lock is the operating system's, on the file .database.lock of the folder: it goes with the program that holds it,
however that ends, so a crash never leaves a folder locked. A folder that cannot be locked (a network disk without
locks, a read-only one) is used without, as before."""

from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Callable, Iterator, Optional

NAME = ".database.lock"
_AT = 4096  # the byte locked: past what the file says, which Windows would not let others read under a lock
_LOOK_EVERY = 0.3  # seconds between two tries while another program holds the folder

_held = threading.local()  # the folders this thread holds: folder -> how many times (a save within a run)


class FolderBusy(OSError):
    """Another extraction is writing into the folder. (An OSError: the folder cannot be written now.)"""


def _try(f) -> bool:
    """Takes the lock of an open file, or False when another program has it."""
    if os.name == "nt":
        import msvcrt
        f.seek(_AT)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
    import fcntl
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _let_go(f) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(_AT)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    f.close()  # closing it ends a flock


def holder(folder: str) -> str:
    """Who holds the folder, as it said: "process 1234, since 14:32"; "" when it did not."""
    try:
        # Without a buffer, which would read on to the locked byte: Windows then gives nothing at all.
        with open(os.path.join(folder, NAME), "rb", buffering=0) as f:
            return f.read(200).decode("utf-8", "replace").strip()
    except OSError:
        return ""


@contextmanager
def hold(folder: str, wait: bool = True, check: Optional[Callable[[], None]] = None) -> Iterator[None]:
    """Holds the folder while the block runs. Another program (or another step of this one) that has it is waited for —
    `check` is called meanwhile, and raises to give up (Stop) — or, without `wait`, FolderBusy is raised at once: an
    action of a window must not freeze it. A thread that holds the folder already may hold it once more: a save within
    a run."""
    key = os.path.realpath(folder)
    mine = _held.__dict__.setdefault("folders", {})
    f = None
    if not mine.get(key):
        f = _open(key)
        try:
            said = False
            while f is not None and not _taken(f):
                who = holder(key)
                busy = f"Another extraction is writing into {folder}{f' ({who})' if who else ''}"
                if not wait:
                    raise FolderBusy(f"{busy}. Try again once it is done.")
                if not said:
                    logging.info(f"{busy}: this one waits until it is done, so that no paper is lost.")
                    said = True
                if check is not None:
                    check()
                time.sleep(_LOOK_EVERY)
        except BaseException:
            f.close()
            raise
    mine[key] = mine.get(key, 0) + 1
    try:
        yield
    finally:
        mine[key] -= 1
        if f is not None:
            _let_go(f)


def busy(folder: str) -> bool:
    """Whether another program, or another step of this one, is writing into the folder now."""
    if not os.path.exists(os.path.join(folder, NAME)):
        return False
    try:
        with hold(folder, wait=False):
            return False
    except FolderBusy:
        return True


def _open(folder: str):
    try:
        os.makedirs(folder, exist_ok=True)
        return open(os.path.join(folder, NAME), "a+", encoding="utf-8")
    except OSError as error:
        logging.debug(f"{folder} cannot be locked: {error}")
        return None


def _taken(f) -> bool:
    try:
        if not _try(f):
            return False
        f.seek(0)
        f.truncate()
        f.write(f"process {os.getpid()}, since {datetime.now():%H:%M}")
        f.flush()
    except OSError as error:  # a disk without locks
        logging.debug(f"{f.name} cannot be locked: {error}")
    return True
