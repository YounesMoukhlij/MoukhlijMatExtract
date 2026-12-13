# LocalExtraction/livesettings.py
"""Settings that a step under way follows: a setting changed while a step runs holds from its next checkpoint.

A step reads its settings where it uses them, never a copy taken at its start. Three pieces make that hold:

  update_in_place(target, new)   copies the new settings into the objects the step already holds (dataclasses,
                                 lists, dicts — the same objects, so every part of the step that keeps one sees
                                 the change). Returns the names of the settings that changed.
  FileWatch(path, load, apply)   a settings file the step follows: saved again (by a settings window, by hand, by
                                 another program), it is read and given to `apply`. A step calls it at its
                                 checkpoints (runcontrol: RunControl.watch); a file that cannot be read is left
                                 for the next save, and the step goes on with the settings it has.
  Throttle(limit)                how many pieces of work run at once, read at each start: lowered during a step,
                                 the pieces under way end and fewer start; raised, more start.

What a step finished before the change stays as it was; what it does after follows the new settings. A piece of
work already under way (one PDF being read, one file being downloaded) ends as it began."""

from __future__ import annotations

import dataclasses
import logging
import os
import threading
from typing import Any, Callable, Iterable, List, Optional

_log = logging.getLogger("MoukhlijMatExtract")


def update_in_place(target: Any, new: Any, keep: Iterable[str] = (), prefix: str = "") -> List[str]:
    """Copies the fields of the dataclass `new` into `target` (same type), in place: a nested dataclass is updated
    field by field, a list or a dict keeps its identity and gets the new content. `keep`: dotted names left as they
    are ("fetch.folder"). Returns the dotted names that changed."""
    changed: List[str] = []
    kept = set(keep)
    for field in dataclasses.fields(target):
        name = f"{prefix}{field.name}"
        if name in kept:
            continue
        old, value = getattr(target, field.name), getattr(new, field.name)
        if dataclasses.is_dataclass(old) and not isinstance(old, type) and type(old) is type(value):
            changed += update_in_place(old, value, kept, name + ".")
        elif old == value:
            continue
        elif isinstance(old, list) and isinstance(value, list):
            old[:] = value
            changed.append(name)
        elif isinstance(old, dict) and isinstance(value, dict):
            old.clear()
            old.update(value)
            changed.append(name)
        else:
            setattr(target, field.name, value)
            changed.append(name)
    return changed


def _stamp(path: str) -> Optional[tuple]:
    try:
        info = os.stat(path)
    except OSError:
        return None
    return info.st_mtime_ns, info.st_size


class FileWatch:
    """A settings file a step follows. Calling it (at a checkpoint) reads the file again when it changed since the
    last call, and hands what `load(path)` gave to `apply`."""

    def __init__(self, path: str, load: Callable[[str], Any], apply: Callable[[Any], None], what: str = "settings"):
        self.path, self.load, self.apply, self.what = os.path.abspath(path), load, apply, what
        self._seen = _stamp(self.path)
        self._lock = threading.Lock()

    def __call__(self) -> bool:
        """True when a change was applied."""
        stamp = _stamp(self.path)
        if stamp is None or stamp == self._seen or not self._lock.acquire(blocking=False):
            return False
        try:
            if stamp == self._seen:
                return False
            try:
                new = self.load(self.path)
            except Exception as error:  # half written, or a mistake in it: the step keeps what it has
                _log.warning(f"The {self.what} were changed but cannot be read ({error}); the step goes on with the "
                             "settings it has until the file is saved again.")
                return False
            self._seen = stamp
            self.apply(new)
            return True
        finally:
            self._lock.release()


class Throttle:
    """At most `limit()` pieces of work at once, read each time one starts. `wait` is what a waiting piece does
    meanwhile (runcontrol.check: a Pause holds it, a Stop ends it)."""

    def __init__(self, limit: Callable[[], int], wait: Optional[Callable[[], None]] = None):
        self.limit, self._wait = limit, wait
        self._active = 0
        self._cond = threading.Condition()

    def _allowed(self) -> int:
        try:
            return max(1, int(self.limit()))
        except Exception:
            return 1

    def __enter__(self) -> "Throttle":
        with self._cond:
            while self._active >= self._allowed():
                self._cond.wait(0.25)
                if self._wait is not None:
                    self._cond.release()
                    try:
                        self._wait()
                    finally:
                        self._cond.acquire()
            self._active += 1
        return self

    def __exit__(self, *exc: object) -> None:
        with self._cond:
            self._active -= 1
            self._cond.notify_all()

    @property
    def active(self) -> int:
        return self._active


def wrap(throttle: Optional[Throttle], function: Callable[..., Any]) -> Callable[..., Any]:
    """`function` run inside the throttle (as it is when there is none)."""
    if throttle is None:
        return function

    def run(*arguments: Any, **keywords: Any) -> Any:
        with throttle:
            return function(*arguments, **keywords)
    return run


def said(changed: List[str]) -> str:
    """The changed settings as a line of the log."""
    return ", ".join(changed[:8]) + (f" and {len(changed) - 8} more" if len(changed) > 8 else "")
