# WebScraping/sources/mpgpure.py
"""MPG.PuRe, the archive of the Max Planck Society (Germany): the publications of its institutes — those of the
Institute for Solid State Research in Stuttgart on ionic conductors among them — many with their file. Its public
interface. Free, no key."""

from typing import Any, Dict, Iterator, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import (Source, abstract_or_nothing, in_years, mentions_most, plain,
                                                     query_terms, year_of)

SITE = "https://pure.mpg.de"
API = f"{SITE}/rest/items/search"
_PAGE = 100
_MAX_PAGES = 3
_KINDS = {"ARTICLE": "article", "REVIEW_ARTICLE": "review", "CONFERENCE_PAPER": "article", "THESIS": "thesis",
          "PREPRINT": "preprint", "PAPER": "preprint", "REPORT": "report", "BOOK": "book", "BOOK_ITEM": "book-chapter"}
_DATES = ("datePublishedInPrint", "datePublishedOnline", "dateAccepted", "dateSubmitted", "dateCreated")


def candidate_from_record(record: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    data = record.get("data") or {}
    about = data.get("metadata") or {}
    kind = _KINDS.get(about.get("genre") or "")
    doi = next((normalize_doi(i.get("id") or "") for i in about.get("identifiers") or [] if i.get("type") == "DOI"), "")
    title = plain(about.get("title"))
    key = candidate_key(doi, "", title)
    if not key or not kind:
        return None
    copies = [f"{SITE}{file['content']}" for file in data.get("files") or []
              if file.get("visibility") == "PUBLIC" and file.get("mimeType") == "application/pdf"
              and (file.get("content") or "").startswith("/")
              and "supplement" not in str((file.get("metadata") or {}).get("contentCategory")).lower()]
    abstract = abstract_or_nothing(next((a.get("value") for a in about.get("abstracts") or [] if a.get("value")), ""))
    source = next(iter(about.get("sources") or []), {})
    people = [c.get("person") or {} for c in about.get("creators") or [] if c.get("role") == "AUTHOR"]
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="mpgpure" if abstract else "",
        year=next((year_of(about[d]) for d in _DATES if about.get(d)), 0),
        journal=(source.get("title") or "") if source.get("genre") == "JOURNAL" else "",
        publisher=(source.get("publishingInfo") or {}).get("publisher") or "",
        authors=[f"{p.get('givenName') or ''} {p['familyName']}".strip() for p in people if p.get("familyName")][:8],
        work_type=kind, is_preprint=kind == "preprint", oa_status="green" if copies else "", oa_urls=copies[:3],
        landing_url=f"{SITE}/pubman/item/{data['objectId']}" if data.get("objectId") else "", found_by=[found_by])


class MPGPuRe(Source):
    name, label = "mpgpure", "Max Planck (Germany)"
    own_keywords_only = True

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        asked = {"query_string": {"query": " AND ".join(query_terms(query)) or query}}
        seen = 0
        for page in range(_MAX_PAGES):
            data = self.client.post_json(API, {"query": asked, "size": _PAGE, "from": page * _PAGE})
            records = data.get("records") or []
            for record in records:
                candidate = candidate_from_record(record, f"mpgpure: {query}")
                if not candidate or not mentions_most(query, f"{candidate.title} {candidate.abstract}"):
                    continue
                if in_years(candidate.year, years) and (include_preprints or not candidate.is_preprint):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(records) < _PAGE:
                return
