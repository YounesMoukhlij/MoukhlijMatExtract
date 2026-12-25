# WebScraping/sources/kci.py
"""The Korea Citation Index (KCI), the national index of Korea's scholarly journals, through the open search of its
archive. The search gives a title, often in Korean; the English title, the DOI and the abstract are read on the record's
page, once. It holds no file: they are looked for in the other download sources. Free, no key."""

import re
import xml.etree.ElementTree as ET
from html import unescape
from typing import Dict, List, Optional, Tuple

from WebScraping.averageScrap.http import HttpError, PoliteClient
from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import (AskedByMaterial, abstract_or_nothing, in_field, mentions_most,
                                                     plain, year_of)

SITE = "https://dspace.kci.go.kr"
API = f"{SITE}/open-search/discover"
_PAGE = 100
_MAX_PAGES = 2
_ATOM = "{http://www.w3.org/2005/Atom}"
_META = re.compile(r'<meta name="(citation_[a-z_]+)" content="([^"]*)"')
_KOREAN = re.compile("[가-힣]")
# Electrolyte, battery, lithium, sodium, conduct-, cathode, anode, ion: a record in Korean without any is not read.
_KOREAN_FIELD = re.compile("전해질|전지|배터리|리튬|나트륨|전도|양극|음극|이온")
_ABSTRACT = re.compile(r'<p id="(engAbst|korAbst|folaAbst)"[^>]*>(.*?)</p>', re.DOTALL)


def candidate_from_page(page: str, address: str) -> Optional[Candidate]:
    said: Dict[str, List[str]] = {}
    for name, value in _META.findall(page):
        if value.strip():
            said.setdefault(name, []).append(unescape(value))

    def first(name: str) -> str:
        return plain(next(iter(said.get(name, [])), ""))
    title, doi = first("citation_title"), normalize_doi(first("citation_doi"))
    key = candidate_key(doi, "", title)
    if not key:
        return None
    abstracts = {name: abstract_or_nothing(text) for name, text in _ABSTRACT.findall(page)}
    # The English one, wherever it was filed: many are in the field meant for Korean.
    abstract = max(abstracts.values(), key=lambda text: (sum(c.isascii() for c in text) > 0.8 * len(text), len(text)),
                   default="")
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="kci" if abstract else "",
        year=year_of(first("citation_publication_date")), journal=first("citation_journal_title"),
        publisher=first("citation_publisher"), authors=[plain(a) for a in said.get("citation_author", [])][:8],
        work_type="article", landing_url=address)


class KCI(AskedByMaterial):
    name, label = "kci", "KCI (Korea)"

    def __init__(self, client: PoliteClient, contact: str = ""):
        super().__init__(client, contact)
        self._read: Dict[str, Optional[Candidate]] = {}  # the records whose page was read

    def _whole(self, record: Candidate, query: str) -> Optional[Candidate]:
        address, told = record.landing_url, f"{record.title} {record.abstract}"
        if address not in self._read:
            korean = _KOREAN.search(told)
            if not (_KOREAN_FIELD.search(told) or in_field(told)) if korean else not mentions_most(query, told):
                return None  # on something else: its page is not worth a request
            response = self.client.get(address, api=False)
            if response.status_code != 200:
                raise HttpError(address, response.status_code)
            self._read[address] = candidate_from_page(response.content.decode("utf-8", "replace"), address)
        return self._read[address]

    def _ask(self, words: List[str]) -> Tuple[List[Candidate], bool]:
        found: List[Candidate] = []
        for page in range(_MAX_PAGES):
            response = self.client.get(API, params={"query": " AND ".join(words), "rpp": _PAGE,
                                                    "start": page * _PAGE + 1})
            if response.status_code != 200:
                raise HttpError(API, response.status_code)
            try:
                entries = list(ET.fromstring(response.content).iter(f"{_ATOM}entry"))
            except ET.ParseError as error:
                raise ValueError(f"KCI: its answer cannot be read ({error})") from error
            for entry in entries:
                link = entry.find(f"{_ATOM}link")
                if link is not None and link.get("href"):
                    address = link.get("href", "").replace("http://", "https://")
                    found.append(Candidate(key=address, title=plain(entry.findtext(f"{_ATOM}title")),
                                           abstract=plain(entry.findtext(f"{_ATOM}summary")),
                                           year=year_of(entry.findtext(f"{_ATOM}published")), landing_url=address))
            if len(entries) < _PAGE:
                return found, True
        return found, False
