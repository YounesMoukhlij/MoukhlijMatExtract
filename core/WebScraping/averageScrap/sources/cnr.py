# WebScraping/sources/cnr.py
"""The publications of the National Research Council of Italy (CNR), whose institutes study batteries and ionic
conductors: half a million records with their abstracts and DOIs. Its public interface. Free, no key. The files are on
another site of the CNR, which turns programs away: they are looked for in the other download sources."""

import re
from typing import Any, Dict, Iterator, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import Source, abstract_or_nothing, in_years, mentions_most, plain, year_of

API = "https://publications.cnr.it/api/v2/pubblicazioni"
_PAGE = 200
_MAX_PAGES = 3
# "01.01 Articolo in rivista", "04.01 Contributo in Atti di convegno": articles, reviews, chapters, proceedings, theses.
_KINDS = ((re.compile(r"tesi", re.I), "thesis"), (re.compile(r"volume|capitolo", re.I), "book-chapter"),
          (re.compile(r"articolo|rassegna|review|atti", re.I), "article"))


def candidate_from_record(record: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    kind = next((kind for words, kind in _KINDS if words.search(record.get("collection") or "")), "")
    title, doi = plain(record.get("dc.title")), normalize_doi(str(record.get("dc.identifier.doi") or ""))
    key = candidate_key(doi, "", title)
    if not key or not kind:
        return None
    abstract = abstract_or_nothing(record.get("descriptionAbstractAll"))
    journal = record.get("journal")
    year = record.get("dateIssued.year")
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="cnr" if abstract else "",
        year=year_of(year), journal=plain(journal.get("title")) if isinstance(journal, dict) else "",
        authors=[a.strip() for a in str(record.get("authors") or "").split(";") if a.strip()][:8], work_type=kind,
        landing_url=record.get("link") or "", found_by=[found_by])


class CNR(Source):
    name, label = "cnr", "CNR (Italy)"
    own_keywords_only = True

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        seen = 0
        for page in range(1, _MAX_PAGES + 1):  # its first page is 1
            records = self.client.get_json(API, params={"search": query, "pageSize": _PAGE, "page": page})
            for record in records:
                candidate = candidate_from_record(record, f"cnr: {query}")
                if not candidate or not mentions_most(query, f"{candidate.title} {candidate.abstract}"):
                    continue
                if in_years(candidate.year, years):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(records) < _PAGE:
                return
