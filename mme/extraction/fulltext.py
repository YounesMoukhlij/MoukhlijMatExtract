# mme/extraction/fulltext.py
"""The publisher's XML of a paper, beside its PDF: "10.1021_x.xml" next to "10.1021_x.pdf" (WebScraping saves it there,
averageScrap/fulltext_xml.py). The extraction reads the text from the XML (jats.py), and the page each passage is on
from the PDF; without the PDF, the XML alone is read, and the page is not known.

Which XML a paper was read from is written in papers.csv, at the end of extracted_with ("· text from the publisher's
XML 1a2b3c4d"): a paper read from its PDF is read again once its XML is there, and only once."""

from __future__ import annotations

import hashlib
import logging
import os
import re
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Optional, Tuple

READ, UNUSABLE = "text from the publisher's XML", "text from the PDF, the publisher's XML not usable:"
_WORD = re.compile(r"[a-z]{3,}|\d+")


@lru_cache(maxsize=65536)
def _looked_at(path: str, size: int, changed: int) -> Tuple[bool, str]:
    with open(path, "rb") as f:
        data = f.read()
    return b"<article" in data[:4096], hashlib.sha256(data).hexdigest()[:8]


def article_xml(path: str) -> str:
    """The mark (a short checksum) of an article's XML; "" when there is no such file, or it is another kind of XML."""
    try:
        stat = os.stat(path)
        article, mark = _looked_at(path, stat.st_size, stat.st_mtime_ns)
    except OSError:
        return ""
    return mark if article else ""


def beside(pdf: str) -> str:
    """The path of the XML that goes with a PDF (there or not)."""
    return os.path.splitext(pdf)[0] + ".xml"


def was_read(mark: str, extracted_with: Iterable[str]) -> bool:
    return any(mark in str(said) for said in extracted_with)


def checked_by_hand(output_dir: str) -> set:
    """The papers with values a person checked: they are not read again from another file, for a value's check goes by
    its page and sentence, and would be lost."""
    from pathlib import Path
    from .verification import PROPERTIES, Verifications
    return {paper for prop in PROPERTIES for paper in Verifications.of(Path(output_dir), prop=prop).papers()}


def usable(pdf: str, rows: Iterable[Dict[str, str]], checked: set) -> str:
    """The XML to read this PDF's text from; "" when there is none, or when the paper (its `rows` in the database, or in
    the one being rebuilt) has values checked by hand that were read from the PDF."""
    xml = beside(pdf)
    mark = article_xml(xml)
    lost = any(r.get("paper_id") in checked and not was_read(mark, [r.get("extracted_with", "")]) for r in rows) if mark else True
    return "" if lost else xml


def to_read(folder: str, known: List[Dict[str, str]], checked: set, archived: Iterable[Dict[str, str]] = ()) -> Dict[str, str]:
    """The XMLs of a folder no paper of the database was read from yet: {the PDF's file name: the XML's path}."""
    try:
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".xml"))
    except OSError:
        return {}
    if not files:
        return {}
    by_name: Dict[str, List[Dict[str, str]]] = {}
    for row in known:
        by_name.setdefault(str(row.get("filename", "")), []).append(row)
    before: Dict[str, List[Dict[str, str]]] = {}
    for row in archived:
        before.setdefault(str(row.get("filename", "")), []).append(row)
    there = {f.lower(): f for f in os.listdir(folder) if f.lower().endswith(".pdf")}
    found = {}
    for file in files:
        name = os.path.splitext(file)[0] + ".pdf"
        name = there.get(name.lower(), name)
        rows = by_name.get(name, [])
        path = usable(os.path.join(folder, name), rows + before.get(name, []), checked)
        if path and not was_read(article_xml(path), (r.get("extracted_with", "") for r in rows)):
            found[name] = path
    return found


def _shingles(words: List[str]) -> set:
    return {tuple(words[i:i + 4]) for i in range(max(len(words) - 3, 0))}


def place(blocks: List[Dict[str, Any]], pdf: str) -> None:
    """The page of the PDF each block of the XML is printed on: the one that shares the most of its runs of four words.
    A block no page has enough of stays with the one before it."""
    from mme.extraction.pdflib import pymupdf as fitz
    pages: List[set] = []
    try:
        with fitz.open(pdf) as document:
            for page in document:
                pages.append(_shingles(_WORD.findall(page.get_text().replace("-\n", "").lower())))
    except Exception as error:  # a damaged PDF: the text is read all the same, without its pages
        logging.debug(f"The pages of {pdf} could not be read: {error}")
        return
    if not any(pages):
        return
    last: Any = 1
    for block in blocks:
        words = block.get("text", "") if block["type"] != "Table" else block.get("caption", "") + " " + block["text"]
        runs = _shingles(_WORD.findall(str(words).lower()))
        shared = [len(runs & page) for page in pages]
        if runs and max(shared) >= max(1, 0.15 * len(runs)):
            last = shared.index(max(shared)) + 1
        block["page"] = last


def read(pdf: Optional[str], xml: str) -> Tuple[Tuple[Dict[str, str], List[Dict[str, Any]], List[str]], str]:
    """(what the parser gives, what to add to extracted_with). An XML that holds no full text leaves the PDF to be read."""
    from .jats import ArticleParser, NotAnArticle
    from .parser import DocumentParser
    mark = article_xml(xml)
    try:
        meta, blocks, references = ArticleParser(xml).parse()
    except NotAnArticle as error:
        if pdf is None:
            raise
        logging.info(f"{os.path.basename(xml)}: {error} — the PDF is read.")
        return DocumentParser(pdf).parse(), f"{UNUSABLE} {mark}"
    if pdf is not None:
        place(blocks, pdf)
    return (meta, blocks, references), f"{READ} {mark}"
