# WebScraping/sources/dnb.py
"""The German National Library (DNB): it keeps a copy of every thesis and of many open-access articles published online
in Germany, those of the universities whose own sites turn programs away included. Only what it lets anyone read is
asked for, and the PDF is its own copy. Its public search service (SRU). Free, no key."""

import re
import xml.etree.ElementTree as ET
from typing import Iterator, List, Optional, Tuple

from WebScraping.averageScrap.http import HttpError
from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import (Source, abstract_or_nothing, cc_license, in_years, mentions_most,
                                                     plain, year_of)

API = "https://services.dnb.de/sru/dnb"
COPY = "https://d-nb.info/{number}/34"  # the library's own copy of the file
_PAGE = 100  # the most it gives at once
_MAX_PAGES = 3
_MARC = "{http://www.loc.gov/MARC21/slim}"
_WORD = re.compile(r"[^\W_]+")


def _values(record: ET.Element, tag: str, code: str) -> List[str]:
    found = record.findall(f"{_MARC}datafield[@tag='{tag}']/{_MARC}subfield[@code='{code}']")
    return [" ".join((element.text or "").split()) for element in found if element.text]


def candidate_from_record(record: ET.Element, found_by: str) -> Optional[Candidate]:
    control = {field.get("tag"): field.text or "" for field in record.findall(f"{_MARC}controlfield")}
    number, title = control.get("001", ""), plain(" ".join(_values(record, "245", "a") + _values(record, "245", "b")))
    thesis = bool(record.findall(f"{_MARC}datafield[@tag='502']"))
    # "In: Journal of Power Sources 2026, …; https://doi.org/10.1016/…": the article a repository's copy is of. Its DOI
    # comes before the one the repository gave the copy.
    within = _values(record, "773", "t")
    published = [] if thesis else [normalize_doi(text) for text in within]
    doi = next((d for d in [*published, *map(normalize_doi, _values(record, "024", "a"))] if d), "")
    key = candidate_key(doi, "", title)
    if not key or not number:
        return None
    abstract = abstract_or_nothing(next(iter(_values(record, "520", "a")), ""))
    # An article's year is with its journal ("year:2006"); the other two may be when the file was put online.
    issue = next((text for text in _values(record, "773", "g") if text.startswith("year:")), "")
    year = year_of(issue) or year_of(" ".join(_values(record, "264", "c"))) or year_of(control.get("008", "")[7:11])
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="dnb" if abstract else "", year=year,
        journal="" if thesis else next((text for text in within if not text.startswith("In:")), ""),
        publisher=next(iter(_values(record, "264", "b")), ""),
        authors=(_values(record, "100", "a") + _values(record, "700", "a"))[:8],
        work_type="thesis" if thesis else "article", oa_status="green",
        license=next(filter(None, map(cc_license, _values(record, "540", "u"))), ""),
        oa_urls=[COPY.format(number=number)], landing_url=f"https://d-nb.info/{number}", found_by=[found_by])


class DNB(Source):
    name, label = "dnb", "German National Library"
    own_keywords_only = True

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        words = _WORD.findall(query)
        if not words:
            return
        asked = " and ".join([*(f'WOE="{word}"' for word in words), "location=onlinefree"])
        if years:
            asked += f" and JHR>={years[0]} and JHR<={years[1]}"
        seen = 0
        for page in range(_MAX_PAGES):
            response = self.client.get(API, params={
                "version": "1.1", "operation": "searchRetrieve", "query": asked, "recordSchema": "MARC21-xml",
                "maximumRecords": _PAGE, "startRecord": page * _PAGE + 1})
            if response.status_code != 200:
                raise HttpError(API, response.status_code, response.text[:200].replace("\n", " "))
            try:
                answer = ET.fromstring(response.content)
            except ET.ParseError as error:
                raise ValueError(f"DNB: its answer cannot be read ({error})") from error
            problem = next((e.text for e in answer.iter() if e.tag.endswith("}message") and e.text), "")
            if problem:
                raise ValueError(f"DNB: {problem}")
            records = list(answer.iter(f"{_MARC}record"))
            for record in records:
                candidate = candidate_from_record(record, f"dnb: {query}")
                if not candidate or not mentions_most(query, f"{candidate.title} {candidate.abstract}"):
                    continue
                if in_years(candidate.year, years):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(records) < _PAGE:
                return
