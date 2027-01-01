# mme/web/averageScrap/totals.py
"""The summary of a web job (“📋 Summary…”, mme/extraction/totals.py): its downloads, then the extraction of what
was downloaded, then the values of the database (LocalExtraction/totals.values_section). The downloads are counted from where each paper approved for download stands now
(download_log.status_rows, as the Downloads tab of the Tracking window shows them):

  Downloaded             its PDF was got (extracted since, or not yet)
  Damaged files          got, but the file cannot be read: deleted, the next “3 · Download” gets it again
  To download by hand    the download cannot get it — the site refuses programs, a subscription is needed, or there
                         is no open copy: to_download_by_hand.csv has its link, the by_hand folder takes its PDF
  Missed                 not found at the sources, or the site did not answer: the next download tries again
  Waiting                a site was busy: tried again at the end of the download, or by the next one
  Still to download      not tried yet, or its PDF deleted before it was read: the next download gets it"""

from __future__ import annotations

from typing import Dict, Iterable, List

from mme.extraction import filestatus
from mme.extraction.totals import BAD, GOOD, INFO, WAIT, WARN, Item, Section, extraction_section, values_section

from . import by_hand, download_log
from .fetch import HAND_LIST
from .ledger import Ledger
from .pdf_folder import pdf_folder

DOWNLOADED, DAMAGED, BY_HAND, MISSED, WAITING, TO_DOWNLOAD = ("Downloaded", "Damaged files", "To download by hand",
                                                              "Missed", "Waiting", "Still to download")
# Why a paper was not downloaded, when no later download will get it by itself: a person has to.
HAND_REASONS = (by_hand.BLOCKED, by_hand.SUBSCRIPTION, by_hand.NO_COPY)
_GOT = (download_log.GOT, "extracted", download_log.EXTRACTED_GONE)


def download_section(rows: Iterable[Dict[str, str]], folder: str) -> Section:
    """The downloads of a job, from the rows of download_log.status_rows."""
    count: Dict[str, int] = {}
    reasons: Dict[str, int] = {}
    extracted = 0
    for row in rows:
        status = row.get("status", "")
        if status in _GOT:
            label = DOWNLOADED
            extracted += status != download_log.GOT
        elif status == download_log.DAMAGED:
            label = DAMAGED
        elif status == download_log.MISSED and row.get("why") in HAND_REASONS:
            label = BY_HAND
            reasons[row["why"]] = reasons.get(row["why"], 0) + 1
        elif status == download_log.MISSED:
            label = MISSED
        elif status == download_log.WAITING:
            label = WAITING
        else:  # to download, PDF deleted
            label = TO_DOWNLOAD
        count[label] = count.get(label, 0) + 1
    why = " · ".join(f"{reason.lower()} {reasons[reason]:,}" for reason in HAND_REASONS if reasons.get(reason))
    inbox = by_hand.waiting(folder)
    hand = (f"The download cannot get them ({why}). {HAND_LIST} has their links: save each PDF into the by_hand "
            "folder of the papers folder, and the next “3 · Download” takes it in." if why else
            "None: every paper the download missed is tried again by the next one.")
    if inbox:
        hand += f" {inbox:,} PDF(s) already wait in the by_hand folder."
    got = count.get(DOWNLOADED, 0)
    return Section("Downloads", "papers approved for download", [
        Item(DOWNLOADED, got, GOOD, f"Their PDF was got: {extracted:,} extracted since, {got - extracted:,} not yet."
             if got else "Their PDF was got."),
        Item(DAMAGED, count.get(DAMAGED, 0), BAD,
             "Got, but the file cannot be read: the next “3 · Download” deletes it and gets it again (a PDF of your "
             "own: delete it from “downloaded papers”)."),
        Item(BY_HAND, count.get(BY_HAND, 0), WARN, hand),
        Item(MISSED, count.get(MISSED, 0), BAD,
             "Not found at the sources, or the site did not answer: the next “3 · Download” tries again (or get "
             "them by hand)."),
        Item(WAITING, count.get(WAITING, 0), WAIT, download_log.WAIT_TODO),
        Item(TO_DOWNLOAD, count.get(TO_DOWNLOAD, 0), INFO,
             "Not tried yet, or their PDF deleted before it was read: the next “3 · Download” gets them."),
    ], f"The papers of {folder}.")


def web_sections(folder: str, ledger: Ledger, output_dir: str) -> List[Section]:
    """The summary of a web job: its downloads, the extraction of its papers folder into `output_dir`, then the values
    of that database."""
    downloads = download_section(download_log.status_rows(folder, ledger, output_dir), folder)
    extraction = extraction_section(filestatus.read(output_dir), pdf_folder(folder),
                                    "The file cannot be read: delete it from “downloaded papers”, the next "
                                    "“3 · Download” gets it again.")
    return [downloads, extraction, values_section(output_dir)]
