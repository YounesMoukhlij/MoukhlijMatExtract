# mme/extraction/extras.py
"""What the extraction needs and pip cannot bring: the English language model (it is not on PyPI), and the English data of
Tesseract, which reads the scanned pages. The program downloads each of them itself, the first time it is needed, into
its own folder (~/.moukhlijmatextract/extras), and keeps it: one command installs the program, and that is all.

Each file is checked against its fingerprint (SHA-256) before it is used: one cut short, or changed on its way, is not.
On a computer without internet, the files downloaded on another one and put in that folder are used.

The language model installed with `python -m spacy download en_core_web_sm`, and the program Tesseract when the computer
has it, are taken first (extractor.py, ocr.py)."""

from __future__ import annotations

import hashlib
import io
import logging
import shutil
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Callable, NamedTuple, Optional

from . import runcontrol, safefile

FOLDER = Path.home() / ".moukhlijmatextract" / "extras"
_TRIES = 3
_lock = threading.Lock()  # two steps that need a file at once: the second finds it there


class Extra(NamedTuple):
    what: str  # as a sentence names it
    megabytes: int
    sha256: str
    url: str

    @property
    def file(self) -> str:
        return self.url.rsplit("/", 1)[-1]


MODEL = "en_core_web_sm-3.8.0"  # the one every paper is read with: another one gives other values (extractor.py)
LANGUAGE_MODEL = Extra("the English language model", 13,
                       "1932429db727d4bff3deed6b34cfc05df17794f4a52eeb26cf8928f7c1a0fb85",
                       f"https://github.com/explosion/spacy-models/releases/download/{MODEL}/{MODEL}-py3-none-any.whl")
# The file Homebrew and Ubuntu install with Tesseract.
OCR_DATA = Extra("what reads scanned pages", 4, "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
                 "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata")


class NotFetched(RuntimeError):
    """Neither on this computer nor downloaded: the message says why, and what to do."""


def language_model() -> Optional[Path]:
    """The folder of the language model the program downloaded; None when it is not there."""
    folder = FOLDER / MODEL
    return folder if (folder / "config.cfg").is_file() else None


def fetch_language_model(again: bool = False) -> Path:
    """The same, downloaded first when it is not there. `again`: the one that is there is damaged."""
    def unpack(folder: Path) -> None:
        inside = f"{MODEL.partition('-')[0]}/{MODEL}/"
        with zipfile.ZipFile(io.BytesIO(data)) as wheel:
            for name in wheel.namelist():
                if name.startswith(inside) and not name.endswith("/"):
                    path = folder / name[len(inside):]
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(wheel.read(name))

    with _lock:
        there = None if again else language_model()
        if there is None:
            data = _received(LANGUAGE_MODEL)
            there = FOLDER / MODEL
            _make(there, unpack, LANGUAGE_MODEL, lambda: not again and language_model() is not None)
        return there


def ocr_data() -> Optional[Path]:
    """The folder of the English data of Tesseract the program downloaded; None when it is not there."""
    folder = FOLDER / "tessdata"
    return folder if (folder / OCR_DATA.file).is_file() else None


def fetch_ocr_data() -> Path:
    with _lock:
        there = ocr_data()
        if there is None:
            data = _received(OCR_DATA)
            there = FOLDER / "tessdata"
            _make(there, lambda folder: (folder / OCR_DATA.file).write_bytes(data), OCR_DATA, lambda: ocr_data() is not None)
        return there


def _right(data: bytes, extra: Extra) -> bool:
    return hashlib.sha256(data).hexdigest() == extra.sha256


def _sentence(extra: Extra, rest: str) -> str:
    return f"{extra.what[0].upper()}{extra.what[1:]} {rest}"


def _received(extra: Extra) -> bytes:
    """The file: the one a person put in the folder, or downloaded now. Stop ends it, Pause holds it."""
    by_hand = FOLDER / extra.file
    if by_hand.is_file():
        try:
            data = by_hand.read_bytes()
        except OSError as error:
            raise NotFetched(f"{by_hand} cannot be read: {error}") from None
        if _right(data, extra):
            return data
        logging.warning(f"{by_hand} is not the whole file, or another one: it is not used.")
    import requests
    logging.info(f"Downloading {extra.what}, once ({extra.megabytes} MB)…")
    why, said = "", time.monotonic()
    for attempt in range(_TRIES):
        runcontrol.sleep(2 * attempt)
        data = bytearray()
        try:
            with runcontrol.no_wait(), requests.get(extra.url, stream=True, timeout=(15, 60)) as answer:
                answer.raise_for_status()
                for part in answer.iter_content(1 << 16):
                    runcontrol.check()
                    data += part
                    if time.monotonic() - said > 15:  # a slow connection: it is under way
                        said = time.monotonic()
                        logging.info(f"… {len(data) / 1e6:.0f} of {extra.megabytes} MB")
        except requests.ConnectionError:
            why = "no answer from github.com"
            if not data:  # no connection at all: asking again at once changes nothing
                break
        except requests.RequestException as error:
            status = getattr(error.response, "status_code", None)
            why = f"github.com answered {status}" if status else "github.com took too long to answer"
        else:
            if _right(bytes(data), extra):
                return bytes(data)
            why = "the file received was not the right one"
    raise NotFetched(_sentence(extra, f"could not be downloaded ({why}). Connect to the internet and start again. On a "
                                      f"computer that stays offline, download {extra.url} on another one and put the file in {FOLDER}"))


def _make(target: Path, fill: Callable[[Path], object], extra: Extra, whole: Callable[[], bool]) -> None:
    """`fill` writes in a new folder, which becomes `target` at once: a computer switched off meanwhile leaves no half of
    it. Another reader of this program may be doing the same: the one that is there and `whole` stays."""
    try:
        FOLDER.mkdir(parents=True, exist_ok=True)
        fresh = Path(tempfile.mkdtemp(prefix=".new-", dir=FOLDER))
        try:
            fill(fresh)
            if not whole():
                shutil.rmtree(target, ignore_errors=True)
                try:
                    safefile.replace(fresh, target)
                except OSError:
                    if not target.is_dir():  # else: the other reader was first
                        raise
        finally:
            shutil.rmtree(fresh, ignore_errors=True)
    except OSError as error:
        raise NotFetched(_sentence(extra, f"could not be written in {FOLDER}: {error}")) from None
    logging.info(_sentence(extra, "is on this computer now."))
