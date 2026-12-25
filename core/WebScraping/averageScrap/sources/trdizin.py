# WebScraping/sources/trdizin.py
"""TR Dizin, the national index of Türkiye (TÜBİTAK ULAKBİM): the articles of its peer-reviewed journals, with their
abstracts in English and Turkish, most of them free to read at the journal. Free, no key."""

import re
from typing import Any, Dict, Iterator, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import Source, abstract_or_nothing, in_years, mentions_most, plain, year_of

API = "https://search.trdizin.gov.tr/api/defaultSearch/publication/"
PAGE = "https://search.trdizin.gov.tr/tr/yayin/detay/{id}"
_PAGE = 100
_MAX_PAGES = 3


def candidate_from_record(record: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    if record.get("docType") != "PAPER":  # the projects TÜBİTAK funded are listed too
        return None
    texts = [t for t in record.get("abstracts") or [] if t.get("title")]
    text = next((t for t in texts if t.get("language") == "ENG"), texts[0] if texts else {})
    title = plain(text.get("title") or record.get("orderTitle"))
    doi = normalize_doi(record.get("doi") or "")
    key = candidate_key(doi, "", title)
    if not key:
        return None
    abstract = abstract_or_nothing(text.get("abstract"))
    people = sorted(record.get("authors") or [], key=lambda a: a.get("order") or 0)
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="trdizin" if abstract else "",
        year=year_of(record.get("publicationYear")), journal=(record.get("journal") or {}).get("name") or "",
        authors=[a.get("inPublicationName") or a.get("name") or "" for a in people][:8],
        work_type="review" if record.get("publicationType") == "REVIEW" else "article",
        oa_status="gold" if record.get("accessType") == "OPEN" else "",
        landing_url=PAGE.format(id=record["id"]) if record.get("id") else "", found_by=[found_by])


class TRDizin(Source):
    name, label = "trdizin", "TR Dizin (Türkiye)"
    own_keywords_only = True

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        seen = 0
        for page in range(1, _MAX_PAGES + 1):
            data = self.client.get_json(API, params={"q": query, "order": "relevance-DESC", "page": page, "limit": _PAGE})
            hits = (data.get("hits") or {}).get("hits") or []
            for hit in hits:
                record = hit.get("_source") or {}
                candidate = candidate_from_record(record, f"trdizin: {query}")
                # Every field of research is there, and it also answers a few of the words, or words spelled nearly alike
                # ("nasion" for NASICON): a paper is kept only if it holds the whole keyword.
                said = plain(" ".join(f"{t.get('title')} {t.get('abstract')}" for t in record.get("abstracts") or [])).lower()
                if candidate and in_years(candidate.year, years) and mentions_most(query, said) \
                        and all(re.search(rf"\b{word}", said) for word in re.findall(r"\w{3,}", query.lower())):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(hits) < _PAGE:
                return
