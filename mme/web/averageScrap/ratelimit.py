# mme/web/averageScrap/ratelimit.py
"""A pace shared by every part of the program and every copy of it running. Some services count all the requests of a
user (or of a key), whatever asked them: Semantic Scholar allows 1 request per second, cumulative across all its
endpoints. A search, the download's lookups, the batch of DOIs, the abstracts, Fetch DOIs, and two windows or a
window and a command running at once all ask the same api.semanticscholar.org: spaced each on its own, together they
would ask more than once a second.

So, for the hosts of SHARED, each request first takes the next free moment from a file of the main folder
(~/MoukhlijMatExtract/.rate_limits/<host>), under a lock that one process holds at a time, and pushes the moment after
it one interval further. Every request to the host, wherever it is asked from, is then at least one interval after
the one before it. A retry takes a moment like any request.

When the file cannot be locked or written (a read-only main folder), each process keeps its own spacing alone, as
before, and the program goes on."""

import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Optional

# Seconds between two requests to the host, counted over every process of the program. Semantic Scholar: 1 request a
# second across all endpoints; 1.1 leaves room for a request that leaves a little early or arrives a little late.
# Wiley: 60 requests in 10 minutes for a token, one every 10 s; 10.5 leaves the same room.
SHARED: Dict[str, float] = {"api.semanticscholar.org": 1.1, "api.wiley.com": 10.5}
# A host that counts its requests over a window: once it answers "too many requests", nothing is sent to it before the
# window has passed (seconds).
WINDOW: Dict[str, float] = {"api.wiley.com": 600.0}
FOLDER = ".rate_limits"
# A moment recorded further ahead than this many intervals is stale (the clock went back, a file left by a run that
# asked to slow down long ago): it is not waited for.
_STALE_INTERVALS = 120

_local = threading.Lock()  # the threads of one process, before the file lock that keeps the other processes apart


def _home() -> Path:
    from mme.extraction.about import PROJECT_HOME
    return PROJECT_HOME


def _lock(f) -> None:
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)


def _unlock(f) -> None:
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _path(host: str, home: Optional[Path]) -> Path:
    return Path(home if home is not None else _home()) / FOLDER / host


def _read(f) -> float:
    f.seek(0)
    try:
        return float(f.read().strip() or 0.0)
    except ValueError:  # a damaged file: as if empty
        return 0.0


def shared_interval(host: str) -> float:
    """The seconds the program keeps between two requests to `host` across all its processes; 0 for a host it does not
    pace that way."""
    return SHARED.get(host, 0.0)


def _change(host: str, home: Optional[Path], change: Callable[[float], float]) -> bool:
    """Replaces the recorded free moment by `change` of it, under the lock; False when the file cannot be used."""
    path = _path(host, home)
    with _local:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a+", encoding="utf-8") as f:
                _lock(f)
                try:
                    free = change(_read(f))
                    f.seek(0)
                    f.truncate()
                    f.write(f"{free:.6f}")
                    f.flush()
                finally:
                    _unlock(f)
        except OSError as error:
            logging.debug(f"The shared pace of {host} could not be kept in {path}: {error}")
            return False
    return True


def rest(host: str, seconds: float, home: Optional[Path] = None, now: Callable[[], float] = time.time) -> None:
    """No request to `host` from any process of the program for so many seconds."""
    _change(host, home, lambda free: max(free, now() + seconds))


def reserve(host: str, interval: float, home: Optional[Path] = None, now: Callable[[], float] = time.time) -> float:
    """Takes the next free moment for a request to `host` and returns the seconds to wait for it (0: now). The
    moment after it is pushed `interval` further, for every process of the program. On a file that cannot be used,
    0: the process's own spacing still holds."""
    wait = 0.0

    def take(free: float) -> float:
        nonlocal wait
        current = now()
        if free - current > interval * _STALE_INTERVALS:
            free = current
        slot = max(current, free)
        wait = slot - current
        return slot + interval
    return max(0.0, wait) if _change(host, home, take) else 0.0


def pending(host: str, home: Optional[Path] = None, now: Callable[[], float] = time.time) -> float:
    """The seconds before a request to `host` may be sent by any process (0: now), without taking the moment."""
    try:
        with open(_path(host, home), encoding="utf-8") as f:
            free = _read(f)
    except OSError:
        return 0.0
    wait = free - now()
    return wait if 0.0 < wait <= shared_interval(host) * _STALE_INTERVALS else 0.0


def wait_turn(host: str, sleep: Callable[[float], None], interval: Optional[float] = None,
              home: Optional[Path] = None) -> float:
    """Waits (with `sleep`: Pause holds it, Stop ends it) for the next free moment of a host of SHARED, and returns the
    seconds waited. Nothing for another host."""
    interval = shared_interval(host) if interval is None else interval
    if not interval:
        return 0.0
    wait = reserve(host, interval, home)
    if wait > 0:
        sleep(wait)
    return wait
