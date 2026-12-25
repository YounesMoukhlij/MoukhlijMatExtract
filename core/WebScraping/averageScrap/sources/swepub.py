# WebScraping/sources/swepub.py
"""SwePub, the National Library of Sweden's index of the research of every Swedish university (Uppsala, KTH, Chalmers,
Lund, Linköping, …): articles and theses, with their abstracts and DOIs. Its public search service. Free, no key."""

import xml.etree.ElementTree as ET
from typing import Iterator, List, Optional, Tuple

from WebScraping.averageScrap.http import HttpError
from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import Source, abstract_or_nothing, in_years, mentions_most, plain, year_of

API = "https://libris.kb.se/xsearch"
_PAGE = 200
_MAX_PAGES = 2
_MODS = "{http://www.loc.gov/mods/v3}"


def _texts(record: ET.Element, path: str) -> List[str]:
    found = record.findall("/".join(f"{_MODS}{step}" for step in path.split("/")))
    return [" ".join("".join(element.itertext()).split()) for element in found]


def candidate_from_record(record: ET.Element, found_by: str) -> Optional[Candidate]:
    title = plain(next(iter(_texts(record, "titleInfo/title")), ""))
    links = [link for link in _texts(record, "identifier") + _texts(record, "location/url") if link]
    doi = next((normalize_doi(link) for link in links if normalize_doi(link)), "")
    key = candidate_key(doi, "", title)
    if not key:
        return None
    abstract = abstract_or_nothing(next(iter(_texts(record, "abstract")), ""))
    # (a part with a type is a date: "Danyliv, Olesia", then "1989")
    authors = [" ".join((part.text or "").split()) for part in record.findall(f"{_MODS}name/{_MODS}namePart")
               if part.text and not part.get("type")]
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="swepub" if abstract else "",
        year=year_of(next(iter(_texts(record, "originInfo/dateIssued")), "")),
        journal=next(iter(_texts(record, "relatedItem/titleInfo/title")), ""),
        publisher=next(iter(_texts(record, "relatedItem/originInfo/publisher")), "").strip(" :"),
        authors=authors[:8], work_type="article",  # its records do not say which are theses
        landing_url=next((link for link in links if link.startswith("http")), ""), found_by=[found_by])


class SwePub(Source):
    name, label = "swepub", "SwePub (Sweden)"
    own_keywords_only = True

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        seen = 0
        for page in range(_MAX_PAGES):
            response = self.client.get(API, params={"query": query, "database": "swepub", "format": "mods", "n": _PAGE,
                                                    "start": page * _PAGE + 1})
            if response.status_code != 200:
                raise HttpError(API, response.status_code, response.text[:200].replace("\n", " "))
            try:
                records = list(ET.fromstring(response.content).iter(f"{_MODS}mods"))
            except ET.ParseError as error:
                raise ValueError(f"SwePub: its answer cannot be read ({error})") from error
            for record in records:
                candidate = candidate_from_record(record, f"swepub: {query}")
                if not candidate or not mentions_most(query, f"{candidate.title} {candidate.abstract}"):
                    continue
                if in_years(candidate.year, years):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(records) < _PAGE:
                return
