# mme/web/averageScrap/pdf_folder.py
"""Where the downloaded papers of a job are: the folder "downloaded papers" inside its papers folder. Each PDF is there
with the record of its source (.json) and the publisher's XML (.xml), which are read beside it. The papers folder itself
keeps what a person opens: the CSV files, the ledger and by_hand/.

Before January 2027 the PDFs were in the papers folder itself, among these files: `gather` moves them, and any PDF put
there since. What could not be moved (a PDF open on Windows) is still found where it is (`pdf_at`)."""

from __future__ import annotations

import logging
import os
from typing import Dict, List

from mme.extraction import safefile

NAME = "downloaded papers"
_RECORD_BYTES = 1_000_000  # a record is a few KB: a larger .json (a database) is not opened to see


def pdf_folder(folder: str) -> str:
    """The folder of the PDFs of a job's papers folder."""
    return os.path.join(folder, NAME)


def pdf_at(folder: str, name: str) -> str:
    """Where the PDF `name` of a papers folder is, or would be: in "downloaded papers", unless it is only beside it."""
    path, before = os.path.join(folder, NAME, name), os.path.join(folder, name)
    return before if not os.path.isfile(path) and os.path.isfile(before) else path


def _is_record(path: str) -> bool:
    from mme.extraction.filestatus import sidecar_of
    return os.path.getsize(path) < _RECORD_BYTES and sidecar_of(path) is not None


def gather(folder: str) -> int:
    """Moves the PDFs of a papers folder, their records and their XML into its "downloaded papers" folder (made when
    missing). Nothing is written over: a PDF whose name is taken there stays where it is, and the log says so. Returns
    how many PDFs were moved."""
    target = pdf_folder(folder)
    os.makedirs(target, exist_ok=True)
    found: Dict[str, List[str]] = {}
    with os.scandir(folder) as entries:
        for entry in entries:
            stem, extension = os.path.splitext(entry.name)
            if extension.lower() in (".pdf", ".json", ".xml") and entry.is_file():
                found.setdefault(stem, []).append(entry.name)
    moved = 0
    for stem, names in found.items():
        pdfs = [name for name in names if name.lower().endswith(".pdf")]
        taken = [name for name in pdfs if os.path.exists(os.path.join(target, name))]
        if taken:
            logging.warning(f"{taken[0]} is in {folder} and in its folder “{NAME}” too: the one in “{NAME}” is used, the "
                            "other is left where it is.")
            continue
        try:
            for name in sorted(names, key=lambda n: n in pdfs):  # the PDF last: it never arrives without its record
                path = os.path.join(folder, name)
                if not pdfs and (os.path.exists(os.path.join(target, name))
                                 or (name.lower().endswith(".json") and len(names) == 1 and not _is_record(path))):
                    continue
                safefile.replace(path, os.path.join(target, name))
            moved += len(pdfs)
        except OSError as error:  # open in another program: found where it is, moved the next time
            logging.warning(f"{stem} could not be moved into {target}: {error}")
    if moved:
        logging.info(f"{moved:,} PDF(s) of {folder} moved into its folder “{NAME}”, with their records.")
    return moved


__all__ = ["NAME", "gather", "pdf_at", "pdf_folder"]
