# WebScraping/sources/nva.py
"""NVA, the Norwegian national research archive (Nasjonalt vitenarkiv): the publications of every Norwegian university
and institute (NTNU, SINTEF, Oslo, IFE, …), articles and theses, with the files they made public. Free, no key."""

from typing import Any, Dict, Iterator, List, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import (Source, abstract_or_nothing, cc_license, in_years, mentions_most,
                                                     plain, year_of)

API = "https://api.nva.unit.no/search/resources"
RECORD = "https://api.nva.unit.no/publication/"  # `copy_pages` holds it: the download asks it for its files (resolve.py)
PAGE = "https://nva.sikt.no/registration/{id}"
_PAGE = 100
_MAX_PAGES = 3
_KINDS = (("Degree", "thesis"), ("Report", "report"), ("Chapter", "book-chapter"), ("Academic", "article"),
          ("ConferenceAbstract", ""), ("JournalArticle", "article"), ("Article", "article"))


def open_pdfs(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The PDFs of a record anyone may read (the others are hidden, or under an embargo)."""
    return [file for file in (record or {}).get("associatedArtifacts") or [] if file.get("type") == "OpenFile"
            and file.get("identifier") and "pdf" in f"{file.get('mimeType')} {file.get('name')}".lower()]


def candidate_from_hit(hit: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    about = hit.get("entityDescription") or {}
    reference = about.get("reference") or {}
    said = (reference.get("publicationInstance") or {}).get("type") or ""
    kind = next((kind for word, kind in _KINDS if word in said), "")
    doi, title = normalize_doi(reference.get("doi") or ""), plain(about.get("mainTitle"))
    key = candidate_key(doi, "", title)
    if not key or not kind:
        return None
    files = open_pdfs(hit)
    record = hit.get("id") or ""
    abstract = abstract_or_nothing(about.get("abstract"))
    where = reference.get("publicationContext") or {}
    people = [((person.get("identity") or {}).get("name") or "") for person in about.get("contributorsPreview") or []
              if (person.get("role") or {}).get("type") == "Creator"]
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="nva" if abstract else "",
        year=year_of((about.get("publicationDate") or {}).get("year")),
        journal=(where.get("name") or "") if where.get("type") == "Journal" else "",
        authors=[name for name in people if name][:8], work_type=kind, oa_status="green" if files else "",
        license=cc_license(((files[0].get("license") or {}).get("value") or "")) if files else "",
        copy_pages=[record] if files and record.startswith(RECORD) else [],
        landing_url=PAGE.format(id=hit["identifier"]) if hit.get("identifier") else "", found_by=[found_by])


class NVA(Source):
    name, label = "nva", "NVA (Norway)"
    own_keywords_only = True

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        params: Dict[str, Any] = {"query": query, "results": _PAGE}
        if years:  # "before" is not included
            params.update(publicationYearSince=years[0], publicationYearBefore=years[1] + 1)
        seen = 0
        for page in range(_MAX_PAGES):
            data = self.client.get_json(API, params={**params, "from": page * _PAGE})
            hits = data.get("hits") or []
            for hit in hits:
                candidate = candidate_from_hit(hit, f"nva: {query}")
                if not candidate or not mentions_most(query, f"{candidate.title} {candidate.abstract}"):
                    continue
                if in_years(candidate.year, years):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(hits) < _PAGE:
                return
