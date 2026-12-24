# WebScraping/sources/osti.py
"""OSTI.GOV, the US Department of Energy's index of the research it funds: journal articles (many as the accepted
manuscript DOE makes public), reports of its national laboratories, theses, conference papers. Much battery and
solid-electrolyte work is there. Free, no key."""

import re
from typing import Any, Dict, Iterator, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import Source, abstract_or_nothing, in_years, plain, year_of

API = "https://www.osti.gov/api/v1/records"
_PAGE = 100
_KINDS = {"journal article": "article", "technical report": "report", "thesis/dissertation": "thesis",
          "conference": "article", "book": "book", "dataset": "dataset", "patent": "patent"}
_ORCID = re.compile(r"\s*\(ORCID:[^)]*\)")


def candidate_from_record(record: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    doi = normalize_doi(record.get("doi") or "")
    title = plain(record.get("title"))
    key = candidate_key(doi, "", title)
    if not key:
        return None
    links = {link.get("rel"): link.get("href") for link in record.get("links") or [] if link.get("href")}
    copy = links.get("fulltext", "")  # the public copy OSTI keeps (DOE's public access), when it has one
    kind = _KINDS.get((record.get("product_type") or "").lower(), "article")
    abstract = abstract_or_nothing(record.get("description"))
    authors = [_ORCID.sub("", a).strip() for a in record.get("authors") or [] if isinstance(a, str)]
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="osti" if abstract else "",
        year=year_of(record.get("publication_date")), journal=record.get("journal_name") or "",
        publisher=record.get("publisher") or "", authors=[a for a in authors if a][:8], work_type=kind,
        oa_status="green" if copy else "", oa_urls=[copy] if copy else [], landing_url=links.get("citation", ""),
        found_by=[found_by])


class OSTI(Source):
    name, label = "osti", "OSTI.GOV"

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        params: Dict[str, Any] = {"q": query, "rows": _PAGE}
        if years:
            params.update(publication_date_start=f"01/01/{years[0]}", publication_date_end=f"12/31/{years[1]}")
        page, seen = 1, 0
        while seen < limit:
            records = self.client.get_json(API, params={**params, "page": page}, headers={"Accept": "application/json"})
            records = records if isinstance(records, list) else []
            for record in records:
                candidate = candidate_from_record(record, f"osti: {query}")
                if candidate and in_years(candidate.year, years):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(records) < _PAGE:
                return
            page += 1
