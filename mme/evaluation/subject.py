# mme/evaluation/subject.py
"""Which papers of a database the accuracy is measured on: the scientific articles about batteries.

A search can bring in papers of any field (a job that downloads the papers its screening rejected, a deposit of a data
repository). They give nearly no value: drawn with the others, they leave an annotator with nothing to check. The papers
to annotate are therefore drawn among those that are

  a scientific article    an article, a preprint, a review or a conference paper, as the services that listed it say; not
                          a report, a book, a thesis, an editorial, a correction, or a deposit in a general repository;
  about batteries         the title names a battery, a battery electrode or an electrolyte or conductor of battery ions, or
                          the abstract does twice at least (once can be a passing mention); fuel cells, solar cells,
                          gas sensors and the ion channels of living cells are not batteries.

The rule reads the title, the abstract and the kind of document, never the values extracted: a paper about batteries in
which the program found nothing is drawn like any other, so the recall stays honest."""

from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path
from typing import Dict, Iterable, Set

ARTICLES = {"article", "journal-article", "preprint", "posted-content", "review", "conference-paper", "proceedings-article"}
_NOT_AN_ARTICLE = re.compile(r"^\W*(?:(?:author |publisher )?correction\b|corrigendum|erratum|retraction|editorial\b|"
                             r"supporting information|supplementary)", re.IGNORECASE)
_DEPOSIT = re.compile(r"^10\.(?:5281/zenodo|6084/m9\.figshare|17632/|7910/dvn)", re.IGNORECASE)

_ION = r"(?:lithium|sodium|potassium|magnesium|zinc|calcium|alumini?um|li|na|k|mg|zn|ca|al)"
_CHARGE = r"(?:\s?(?:\d?\s?\+|⁺|²⁺|³⁺))?"
BATTERY = re.compile(
    r"\bbatter(?:y|ies)\b"
    r"|\b(?:all[- ])?solid[- ]state\s+(?:" + _ION + r"|batter\w+|electrolytes?)\b"
    r"|\b" + _ION + _CHARGE + r"[- ]?(?:super)?(?:ion(?:ic)?s?)?[- ](?:conduct(?:ors?|ing|ion|ivity)|batter\w+|cathodes?|anodes?|"
    r"electrolytes?|metal anodes?|storage)\b"
    r"|\b(?:cathode|anode|electrode)s?\b[^.]{0,60}\b" + _ION + r"[- ]ion\b"
    r"|\b" + _ION + r"[- ]ion\b[^.]{0,60}\b(?:cathode|anode|electrode|electrolyte|cell)s?\b"
    r"|\bLLZT?O\b|\bLi\s?7\s?La\s?3\s?Zr\s?2\s?O\s?12\b|\bNASICON\b|\bNa\s?3\s?Zr\s?2\s?Si\s?2\s?PO\s?12\b|\bLATP\b|\bLAGP\b"
    r"|\b(?:lithium|sodium)[- ](?:metal|diffusion|mobility|migration|dendrites?)\b|\bLLTO\b"
    r"|\bLISICON\b|\bargyrodites?\b|\bLGPS\b|\bLi\s?10\s?GeP\s?2\s?S\s?12\b|\bLi\s?6\s?PS\s?5\s?(?:Cl|Br|I)\b|\bLiPON\b",
    re.IGNORECASE)
# A solid that conducts ions, of a battery when the ion is one of a battery (an oxide-ion conductor is not).
_CONDUCTOR = re.compile(r"\b(?:solid|polymer|ceramic|glass|inorganic|composite)(?:[- ]state)?[- ]electrolytes?\b|\bsuperionic\b|\bionic conduct|"
                        r"\bion(?:ic)? (?:transport|diffusion|migration)\b", re.IGNORECASE)
_BATTERY_METAL = re.compile(r"\b(?:lithium|sodium|potassium|magnesium|zinc)\b|\b(?:Li|Na)\b|\b(?:Li|Na|K|Mg|Zn)(?:\s?\+|[- ]ion|\s?\d)", re.IGNORECASE)
# Not batteries, though their electrodes and electrolytes have the same names.
_ELSE = re.compile(r"\bfuel cells?\b|\bSOFCs?\b|\bsolar cells?\b|\bgas sensors?\b|\belectroly[sz](?:er|is)\b|"
                   r"\bdesalination\b|\bsupercapacitors?\b|\b(?:exchangers?|antiporters?|proteins?|ion channels?)\b", re.IGNORECASE)


def about_batteries(title: str, abstract: str = "") -> bool:
    title, abstract = title or "", abstract or ""
    if BATTERY.search(title):
        return not _ELSE.search(title) or bool(re.search(r"\bbatter", title, re.IGNORECASE))
    if _ELSE.search(title):
        return False
    if _CONDUCTOR.search(title) and (_BATTERY_METAL.search(title) or BATTERY.search(abstract)):
        return True
    return len(BATTERY.findall(abstract)) >= 2


def an_article(title: str, doi: str = "", kind: str = "") -> bool:
    """`kind`: what the services call the document; "" (not known) is left to the title and the DOI."""
    kind = (kind or "").strip().lower()
    return (not kind or kind in ARTICLES) and not _NOT_AN_ARTICLE.match(title or "") and not _DEPOSIT.match(doi or "")


def _known(ledger: Path, files: Set[str], dois: Set[str]) -> Dict[str, tuple]:
    """(title, abstract, kind) of the papers wanted, by file name and by DOI, from the job's list, which is only read."""
    found: Dict[str, tuple] = {}
    if not ledger.is_file():
        return found
    try:
        db = sqlite3.connect(f"{ledger.resolve().as_uri()}?mode=ro", uri=True, timeout=30)
        try:
            for file, doi, title, abstract, kind in db.execute("SELECT file, doi, title, abstract, work_type FROM candidates"):
                doi = (doi or "").lower()
                if (file and file in files) or (doi and doi in dois):
                    said = (title or "", abstract or "", kind or "")
                    if file:
                        found["file:" + file] = said
                    if doi:
                        found.setdefault("doi:" + doi, said)
        finally:
            db.close()
    except sqlite3.Error as error:
        logging.getLogger(__name__).warning("%s could not be read: %s", ledger, error)
    return found


def battery_articles(papers: Iterable[Dict[str, str]], ledger: Path) -> Set[str]:
    """The paper_id of the scientific articles about batteries among `papers` (rows of papers.csv)."""
    papers = list(papers)
    known = _known(ledger, {p.get("filename", "") for p in papers} - {""}, {p.get("doi", "").lower() for p in papers} - {"", "none"})
    chosen = set()
    for paper in papers:
        doi = paper.get("doi", "").lower()
        title, abstract, kind = known.get("file:" + paper.get("filename", "")) or known.get("doi:" + doi) or ("", "", "")
        title = title or paper.get("title", "")
        if an_article(title, doi, kind) and about_batteries(title, abstract):
            chosen.add(paper["paper_id"])
    return chosen
