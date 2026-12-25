# WebScraping/sources/timdex.py
"""TIMDEX, the discovery service of the MIT Libraries: the theses and the open-access articles kept in DSpace@MIT. It is
the interface MIT offers to programs. The pages of DSpace@MIT itself, where the files are, ask whether one is human: the
program does not ask them, and a thesis comes with the link where a person can download it. Free, no key."""

from typing import Any, Dict, Iterator, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import Source, abstract_or_nothing, in_years, mentions_most, plain, year_of

API = "https://timdex.mit.edu/graphql"
_PAGE = 100
_MAX_PAGES = 3
_QUERY = """query($words: String, $from: String, $size: Int) {
  search(searchterm: $words, booleanType: "AND", sourceFilter: ["DSpace@MIT"], from: $from, perPage: $size) {
    hits
    records { title contentType publicationDate summary citation sourceLink
              contributors { kind value } identifiers { kind value } } } }"""


def candidate_from_record(record: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    thesis = any("thesis" in kind.lower() for kind in record.get("contentType") or [])
    # It gives no DOI of an article but in the citation, when there is one. An article without it is one the large
    # indexes list under its DOI: filed here by its title, it would be a second copy of the same paper.
    named = [i.get("value") or "" for i in record.get("identifiers") or [] if (i.get("kind") or "").upper() == "DOI"]
    doi = next(filter(None, map(normalize_doi, named + ([] if thesis else [record.get("citation") or ""]))), "")
    title = plain(record.get("title"))
    key = candidate_key(doi, "", title)
    if not key or not (doi or thesis):
        return None
    abstract = abstract_or_nothing(" ".join(record.get("summary") or []))
    authors = [c["value"] for c in record.get("contributors") or [] if c.get("kind") == "author" and c.get("value")]
    page = record.get("sourceLink") or ""
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="mit" if abstract else "",
        year=year_of(record.get("publicationDate")), publisher="MIT" if thesis else "", authors=authors[:8],
        work_type="thesis" if thesis else "article", landing_url=page, found_by=[found_by])


class TIMDEX(Source):
    name, label = "mit", "MIT"
    own_keywords_only = True

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        seen = 0
        for page in range(_MAX_PAGES):
            answer = self.client.post_json(API, {"query": _QUERY, "variables": {
                "words": query.replace('"', " "), "from": str(page * _PAGE), "size": _PAGE}})
            if answer.get("errors"):
                raise ValueError(f"MIT: {str(answer['errors'][0].get('message'))[:200]}")
            records = ((answer.get("data") or {}).get("search") or {}).get("records") or []
            for record in records:
                candidate = candidate_from_record(record, f"mit: {query}")
                if not candidate or not mentions_most(query, f"{candidate.title} {candidate.abstract}"):
                    continue
                if in_years(candidate.year, years):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(records) < _PAGE:
                return
