# WebScraping/sources/urfu.py
"""The electronic archive of the Ural Federal University (Yekaterinburg, Russia), home of one of the old schools of
solid-state ionics: articles, conference papers and theses, in Russian and English, with their file. Its search gives a
title; the DOI, the abstract and the file are read on the record's page, once. Free, no key."""

import re
import threading
import xml.etree.ElementTree as ET
from html import unescape
from typing import Dict, Iterator, List, Optional, Tuple

from WebScraping.averageScrap.http import HttpError, PoliteClient
from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import (Source, abstract_or_nothing, in_years, mentions_most, plain,
                                                     query_terms, year_of)

_PAGE = 100
_ATOM = "{http://www.w3.org/2005/Atom}"
_META = re.compile(r'<meta name="([^"]+)" content="([^"]*)"')
_THESIS = re.compile(r"thesis|dissertation|диссертац|автореферат", re.IGNORECASE)


def candidate_from_page(page: str, address: str, name: str, found_by: str) -> Optional[Candidate]:
    said: Dict[str, List[str]] = {}
    for field, value in _META.findall(page):
        said.setdefault(field, []).append(unescape(value))

    def first(*names: str) -> str:
        return next((said[name][0] for name in names if said.get(name)), "")
    title = plain(first("citation_title", "DC.title"))
    doi = next(filter(None, map(normalize_doi, said.get("citation_doi", []) + said.get("DC.identifier", []))), "")
    key = candidate_key(doi, "", title)
    if not key:
        return None
    thesis = bool(_THESIS.search(" ".join(said.get("DC.type", []))))
    abstract = abstract_or_nothing(next((t for t in said.get("DCTERMS.abstract", []) if t.isascii()), "")
                                   or first("DCTERMS.abstract", "citation_abstract"))
    files = [file.replace("http://", "https://") for file in said.get("citation_pdf_url", [])]
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from=name if abstract else "",
        year=year_of(first("citation_date", "DCTERMS.issued")), journal="" if thesis else plain(first("citation_journal_title")),
        publisher=plain(first("citation_publisher")), authors=said.get("citation_author", [])[:8],
        work_type="thesis" if thesis else "article", oa_status="green" if files else "", oa_urls=files[:1],
        landing_url=address, found_by=[found_by])


class RecordPages(Source):
    """An archive whose search (`api`) gives titles, and whose pages say the rest in their "citation_" fields."""
    api = ""
    own_keywords_only = True

    def __init__(self, client: PoliteClient, contact: str = ""):
        super().__init__(client, contact)
        self._pages: Dict[str, str] = {}  # the head of each record read: many keywords find the same few hundred
        self._lock = threading.Lock()

    def _address(self, link: str) -> str:
        """Where the page of a record found is read."""
        return link

    def _worth_reading(self, query: str, title: str) -> bool:
        return mentions_most(query, title)  # its search also reads the text of the files

    def _page(self, address: str) -> str:
        with self._lock:
            known = self._pages.get(address)
        if known is None:
            response = self.client.get(address, api=False)
            if response.status_code != 200:
                raise HttpError(address, response.status_code)
            known = "\n".join(match.group(0) for match in _META.finditer(response.text))
            with self._lock:
                self._pages[address] = known
        return known

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        response = self.client.get(self.api, params={"query": " AND ".join(query_terms(query)) or query, "format": "atom",
                                                     "rpp": _PAGE})
        if response.status_code != 200:
            raise HttpError(self.api, response.status_code)
        try:
            entries = list(ET.fromstring(response.content).iter(f"{_ATOM}entry"))
        except ET.ParseError as error:
            raise ValueError(f"{self.label}: its answer cannot be read ({error})") from error
        seen = 0
        for entry in entries:
            link, title = entry.find(f"{_ATOM}link"), entry.findtext(f"{_ATOM}title") or ""
            if link is None or not self._worth_reading(query, title):
                continue
            address = self._address(link.get("href") or "")
            candidate = candidate_from_page(self._page(address), address, self.name, f"{self.name}: {query}")
            if (candidate and in_years(candidate.year, years)
                    and mentions_most(query, f"{title} {candidate.title} {candidate.abstract}")):
                yield candidate
                seen += 1
                if seen >= limit:
                    return


class URFU(RecordPages):
    name, label = "urfu", "Ural Federal (Russia)"
    api = "https://elar.urfu.ru/open-search/"
