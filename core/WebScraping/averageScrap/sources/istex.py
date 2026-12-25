# WebScraping/sources/istex.py
"""ISTEX, the national archive of scientific journals France bought for its researchers (CNRS, ABES, Couperin): some
thirty million articles of Elsevier, Springer, Wiley, ACS, RSC, IOP and others. Its search reads the full text, so it
finds the papers whose abstract does not name what they measured. The search and the records are open (Etalab licence),
no key; the files are for the members of French universities and research bodies, who log in: they are not offered here,
and a paper is downloaded from the other sources."""

from typing import Any, Dict, Iterator, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import Source, abstract_or_nothing, in_field, in_years, plain, year_of

API = "https://api.istex.fr/document/"
_PAGE = 200
_MAX_START = 5000
_FIELDS = "title,doi,publicationDate,corpusName,genre,abstract,author.name,host.title,arkIstex"
_KINDS = {"research-article": "article", "article": "article", "brief-communication": "article", "conference": "article",
          "review-article": "review", "chapter": "book-chapter", "case-report": "article", "other": "article"}


def _query(keyword: str) -> str:
    """Every word or "phrase" of the keyword, somewhere in the paper. Each is quoted: a formula's brackets are then no
    syntax."""
    parts, quoted = keyword.split('"'), []
    for index, part in enumerate(parts):
        quoted += [part.strip()] if index % 2 and part.strip() else part.replace("\\", " ").split()
    return " AND ".join(f'"{word}"' for word in quoted)


def candidate_from_hit(hit: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    kind = _KINDS.get(next(iter(hit.get("genre") or []), "article"))
    doi = next((normalize_doi(d) for d in hit.get("doi") or [] if normalize_doi(d)), "")
    title = plain(hit.get("title"))
    key = candidate_key(doi, "", title)
    if not key or not kind:
        return None
    abstract = abstract_or_nothing(hit.get("abstract"))
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="istex" if abstract else "",
        year=year_of(hit.get("publicationDate")), journal=(hit.get("host") or {}).get("title") or "",
        authors=[a["name"] for a in hit.get("author") or [] if a.get("name")][:8], work_type=kind,
        landing_url=f"https://doi.org/{doi}" if doi else hit.get("arkIstex") or "", found_by=[found_by])


class ISTEX(Source):
    name, label = "istex", "ISTEX (France)"

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        text = _query(query)
        if years:
            text = f"({text}) AND publicationDate:[{years[0]} TO {years[1]}]"
        seen = 0
        for start in range(0, _MAX_START, _PAGE):
            data = self.client.get_json(API, params={"q": text, "size": _PAGE, "from": start, "output": _FIELDS})
            hits = data.get("hits") or []
            for hit in hits:
                candidate = candidate_from_hit(hit, f"istex: {query}")
                # The words may be anywhere in the text, a reference included: the title or the abstract says the field.
                if not candidate or not in_field(f"{candidate.title} {candidate.abstract}"):
                    continue
                if in_years(candidate.year, years):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(hits) < _PAGE or start + _PAGE >= int(data.get("total") or 0):
                return
