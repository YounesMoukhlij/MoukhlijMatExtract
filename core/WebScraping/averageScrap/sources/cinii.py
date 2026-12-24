# WebScraping/sources/cinii.py
"""CiNii Research (National Institute of Informatics, Japan): the articles of Japanese journals and societies, and the
international papers of Japanese researchers, beside J-STAGE's own. Its OpenSearch answers without an application
ID; NII asks programs to register for one (free), which is sent when CINII_APPID is in the .env file."""

from typing import Any, Dict, Iterator, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import Source, abstract_or_nothing, in_years, plain, year_of

API = "https://cir.nii.ac.jp/opensearch/articles"
_PAGE = 100
_KINDS = {"article": "article", "journal article": "article", "departmental bulletin paper": "article",
          "conference paper": "article", "thesis or dissertation": "thesis", "doctoral thesis": "thesis",
          "research report": "report", "technical report": "report", "preprint": "preprint", "book": "book"}


def _values(value: Any) -> list:
    return value if isinstance(value, list) else [value] if value else []


def candidate_from_item(item: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    doi = next((normalize_doi(str(i.get("@value") or "")) for i in _values(item.get("dc:identifier"))
                if isinstance(i, dict) and i.get("@type") == "cir:DOI"), "")
    title = plain(item.get("title"))
    key = candidate_key(doi, "", title)
    if not key:
        return None
    kind = _KINDS.get(str(item.get("dc:type") or "").lower(), "article")
    abstract = abstract_or_nothing(item.get("description"))
    authors = [plain(a.get("@value") if isinstance(a, dict) else a) for a in _values(item.get("dc:creator"))]
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="cinii" if abstract else "",
        year=year_of(item.get("prism:publicationDate")), journal=plain(item.get("prism:publicationName")),
        publisher=plain(item.get("dc:publisher")), authors=[a for a in authors if a][:8], work_type=kind,
        is_preprint=kind == "preprint", landing_url=(item.get("link") or {}).get("@id") or item.get("@id") or "",
        found_by=[found_by])


class CiNii(Source):
    name, label = "cinii", "CiNii Research"
    key_name, key_required = "CINII_APPID", False

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        params: Dict[str, Any] = {"q": query, "format": "json", "count": _PAGE, "sortorder": 0}
        if years:
            params.update({"from": years[0], "until": years[1]})
        if self.key:
            params["appid"] = self.key
        start, seen = 1, 0
        while seen < limit:
            data = self.client.get_json(API, params={**params, "start": start})
            items = data.get("items") or []
            for item in items:
                candidate = candidate_from_item(item, f"cinii: {query}")
                if candidate and in_years(candidate.year, years) and (include_preprints or not candidate.is_preprint):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(items) < _PAGE:
                return
            start += len(items)
