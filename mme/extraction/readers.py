# mme/extraction/readers.py
"""PDFs read at once, each in a process of its own.

Python runs one thread at a time: four PDFs read by four threads took nearly as long as one after the other (1.14 times
faster, measured), and the library that opens the PDFs is not made for threads. Four processes read them 2.4 times
faster on the same computer, with the same values. So a run of several PDFs starts readers: programs of their own that
open a PDF, and give back what is in it. What asks the network or writes the database stays in the program itself.

    readers = Readers()                 none is started yet
    with readers.reader() as reader:    one that is free, or a new one
        reading = reader.open(path, xml)     the paper's description, its first page, its references
        ranked = reader.extract(title)       its materials and values

A reader takes about 550 MB (the language model): no more of them run than the computer has cores, and one for 2 GB of
its memory (`most`). A PDF that makes its reader end — it ended the whole program before — is a PDF that could not be
read, and the next one gets a new reader. Stop ends the readers at once. Where no reader can be started, the PDFs are
read in the program itself, as they were (`Here`).

A reader is `python -m mme.extraction.readers`: tasks come on its input, answers go to its output, and it ends when its
input does — with the program that started it, however that ends."""

from __future__ import annotations

import logging
import os
import pickle
import queue
import struct
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from .runcontrol import StepStopped

FROM = 8             # PDFs: with fewer, starting the readers takes longer than they save
GB_EACH = 2.0        # memory of the computer for each reader
PAPERS_EACH = 200    # then a reader is replaced: the libraries keep some memory of every PDF
LARGE = 1.5e9        # bytes: a reader that needed more is replaced after its PDF
START_WITHIN = 180.0  # seconds: loading the language model on a slow disk
OFF = "MME_ONE_PROCESS"  # set in the environment: the PDFs are read in the program itself


class UnreadableFile(Exception):
    """The file's fault, found in a reader: what the library that opens the PDFs said."""


class ReaderEnded(RuntimeError):
    """The reader ended while it read a PDF."""


class NoReader(RuntimeError):
    """No reader can be started on this computer."""


@dataclass
class Reading:
    """What opening a PDF (or the publisher's XML) gives."""
    raw_meta: Dict[str, str]
    first_page: str
    references: List[str] = field(default_factory=list)
    read_from: str = ""


class Here:
    """Reads in the program itself."""

    def open(self, pdf: Optional[str], xml: str = "") -> Reading:
        from . import fulltext
        from .parser import DocumentParser
        read_from = ""
        if xml:
            (raw_meta, blocks, references), read_from = fulltext.read(pdf, xml)
        else:
            raw_meta, blocks, references = DocumentParser(pdf).parse()
        self._blocks, self._references = blocks, len(references)
        return Reading(raw_meta, " ".join(b["text"] for b in blocks if str(b.get("page")) == "1"), references, read_from)

    def extract(self, title: str) -> Dict[str, Any]:
        from .extractor import ExtractorEngine
        from .ranking import Ranker
        blocks, self._blocks = self._blocks, []
        return Ranker.process(ExtractorEngine.extract_all(blocks, title=title, references=self._references))


# ----------------------------------------------------------------------------------------------------------------------
# The program's side
# ----------------------------------------------------------------------------------------------------------------------
def _send(pipe, what: Any) -> None:
    data = pickle.dumps(what, protocol=pickle.HIGHEST_PROTOCOL)
    pipe.write(struct.pack(">Q", len(data)) + data)
    pipe.flush()


def _receive(pipe) -> Any:
    head = pipe.read(8)
    if len(head) < 8:
        raise EOFError
    size = struct.unpack(">Q", head)[0]
    data = pipe.read(size)
    if len(data) < size:
        raise EOFError
    return pickle.loads(data)


class Reader:
    """One reader. Its answers come by a thread of their own, so that waiting for one can be stopped, on every system."""

    def __init__(self, check: Callable[[], None] = lambda: None):
        self.check, self.papers, self.large, self.closed = check, 0, False, False
        root = str(Path(__file__).resolve().parents[2])
        environment = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [root, os.environ.get("PYTHONPATH", "")])),
                       "PYTHONIOENCODING": "utf-8"}
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            # -P: a file of the current folder never takes the place of a module.
            self.process = subprocess.Popen([sys.executable, "-P", "-m", "mme.extraction.readers"], stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, env=environment, **options)
        except OSError as error:
            raise NoReader(str(error)) from error
        self._answers: "queue.Queue[Any]" = queue.Queue()
        threading.Thread(target=self._listen, daemon=True, name="reader").start()
        try:
            self._answer(START_WITHIN)
        except ReaderEnded as error:
            raise NoReader(str(error)) from error

    def _listen(self) -> None:
        try:
            while True:
                self._answers.put(_receive(self.process.stdout))
        except Exception:  # its end
            self._answers.put(None)

    def _answer(self, within: Optional[float] = None) -> Any:
        """The next answer. `check` is called meanwhile: it raises to stop, and the reader is ended."""
        end = None if within is None else time.monotonic() + within
        while True:
            try:
                answer = self._answers.get(timeout=0.2)
            except queue.Empty:
                try:
                    self.check()
                except BaseException:
                    self.close()
                    raise
                if end is not None and time.monotonic() > end:
                    self.close()
                    raise ReaderEnded(f"it did not answer within {within:.0f} s") from None
                continue
            if answer is None:
                self.check()  # ended because the run was stopped, perhaps
                if self.closed:
                    raise StepStopped()
                self.close()
                raise ReaderEnded(f"the program reading it ended (code {self.process.returncode})")
            kind, value, said, self.large = answer
            for level, message in said:
                logging.log(level, message)
            if kind == "ok":
                return value
            raise _error_of(kind, value)

    def _ask(self, *task: Any) -> Any:
        try:
            _send(self.process.stdin, task)
        except (OSError, ValueError):  # it has ended: said by the answer
            pass
        return self._answer()

    def open(self, pdf: Optional[str], xml: str = "") -> Reading:
        self.papers += 1
        return self._ask("open", pdf and os.path.abspath(pdf), xml and os.path.abspath(xml))

    def extract(self, title: str) -> Dict[str, Any]:
        return self._ask("extract", title)

    @property
    def running(self) -> bool:
        return self.process.poll() is None

    @property
    def worn(self) -> bool:
        return self.large or self.papers >= PAPERS_EACH

    def close(self) -> None:
        self.closed = True
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
        for pipe in (self.process.stdin, self.process.stdout):
            try:
                pipe.close()
            except OSError:
                pass


def _error_of(kind: str, message: str) -> Exception:
    from .parser import DamagedPDF
    return {"damaged": DamagedPDF, "unreadable": UnreadableFile}.get(kind, RuntimeError)(message)


def memory_of_the_computer() -> float:
    """In GB; 8 when it cannot be asked."""
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            *((name, ctypes.c_ulonglong) for name in ("total", "free", "page_total", "page_free",
                                                                      "virtual_total", "virtual_free", "extended"))]
            status = Status(length=ctypes.sizeof(Status))
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return status.total / 2 ** 30 or 8.0
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except (OSError, ValueError, AttributeError):
        return 8.0


def most() -> int:
    """How many readers this computer can run at once."""
    return max(1, min(os.cpu_count() or 1, round(memory_of_the_computer() / GB_EACH)))


def wanted(pdfs: int, workers: int) -> bool:
    """Whether a run is worth starting readers for."""
    return pdfs >= FROM and workers > 1 and most() > 1 and not os.environ.get(OFF)


class Readers:
    """The readers of a run: one for each PDF read at once, started when it is needed. `limit`: how many PDFs are read
    at once now; a reader too many is ended when it is given back."""

    def __init__(self, limit: Callable[[], int] = most, check: Callable[[], None] = lambda: None):
        self.limit, self.check = limit, check
        self._free: List[Reader] = []
        self._used: List[Reader] = []
        self._lock = threading.Lock()
        self._none = self._closed = False

    def _take(self) -> Optional[Reader]:
        with self._lock:
            if self._closed:  # the run ended while this PDF waited for its turn
                raise StepStopped()
            while self._free:
                reader = self._free.pop()
                if reader.running:
                    self._used.append(reader)
                    return reader
            if self._none:
                return None
        try:
            reader = Reader(self.check)
        except NoReader as error:
            with self._lock:
                known, self._none = self._none, True
            if not known:
                logging.warning(f"The PDFs are read in the program itself, which takes longer: no reader could be started "
                                f"({error}).")
            return None
        with self._lock:
            self._used.append(reader)
            closed = self._closed
        if closed:
            self._give_back(reader)
            raise StepStopped()
        return reader

    def _give_back(self, reader: Reader) -> None:
        with self._lock:
            if reader in self._used:
                self._used.remove(reader)
            keep = (not self._closed and reader.running and not reader.worn
                    and len(self._free) + len(self._used) < max(1, self.limit()))
            if keep:
                self._free.append(reader)
        if not keep:
            reader.close()

    @contextmanager
    def reader(self) -> Iterator[Any]:
        """A reader for one PDF."""
        reader = self._take()
        if reader is None:
            yield Here()
            return
        try:
            yield reader
        finally:
            self._give_back(reader)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            readers, self._free = self._free + self._used, []
        for reader in readers:
            reader.close()


# ----------------------------------------------------------------------------------------------------------------------
# The reader's side
# ----------------------------------------------------------------------------------------------------------------------
class _Said(logging.Handler):
    """What is logged while a PDF is read, given back with the answer: the program says it in its own log."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.lines: List[Tuple[int, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.append((record.levelno, record.getMessage()))
        except Exception:
            pass

    def taken(self) -> List[Tuple[int, str]]:
        lines, self.lines = self.lines, []
        return lines


def _needed_much() -> bool:
    try:
        import resource
    except ImportError:  # Windows
        return False
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak * (1 if sys.platform == "darwin" else 1024) > LARGE


def _kind_of(error: BaseException) -> str:
    from .filestatus import is_damage
    from .parser import DamagedPDF
    return "damaged" if isinstance(error, DamagedPDF) else "unreadable" if is_damage(error) else "failed"


def serve() -> None:
    import signal
    for name in ("SIGINT", "SIGHUP", "SIGBREAK"):  # a stop from the terminal is the program's to handle
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.SIG_IGN)
    tasks = sys.stdin.buffer
    answers = os.fdopen(os.dup(1), "wb")
    if os.name == "nt":
        import msvcrt
        for descriptor in (0, answers.fileno()):
            msvcrt.setmode(descriptor, os.O_BINARY)
    os.dup2(2, 1)  # what a library prints goes to the terminal, never among the answers
    said = _Said()
    root = logging.getLogger()
    root.handlers[:] = [said]
    root.setLevel(logging.INFO)
    from .extractor import require_language_model
    try:
        require_language_model()  # loads it
    except Exception as error:
        _send(answers, ("failed", str(error), said.taken(), False))
        return
    _send(answers, ("ok", None, said.taken(), False))
    here = Here()
    while True:
        try:
            name, *arguments = _receive(tasks)
        except EOFError:
            return
        try:
            answer = ("ok", getattr(here, name)(*arguments))
        except Exception as error:
            answer = (_kind_of(error), str(error) or type(error).__name__)
        _send(answers, (*answer, said.taken(), _needed_much()))


if __name__ == "__main__":
    from mme.extraction import readers  # by its name: what it sends is known to the program under that name
    readers.serve()
