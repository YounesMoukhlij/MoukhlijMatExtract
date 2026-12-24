# WebScraping/sources/hal.py
"""HAL, the French national open archive: the articles, theses, conference papers and reports of French research
(and many European partners), most with the full text deposited by the authors. Its public search API, the one the
"hal" copy source asks by DOI. Free, no key."""

from typing import Any, Dict, Iterator, List, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import Source, abstract_or_nothing, in_years, plain, query_terms

API = "https://api.archives-ouvertes.fr/search/"
_PAGE = 100
_FIELDS = ("docid,doiId_s,title_s,abstract_s,producedDateY_i,authFullName_s,journalTitle_s,journalPublisher_s,"
           "docType_s,uri_s,fileMain_s,openAccess_bool")
# HAL's kinds of document (docType_s) in the program's words; images, videos, software, maps and the like are left out.
_KINDS = {"ART": "article", "COMM": "article", "POSTER": "article", "PROCEEDINGS": "article", "THESE": "thesis",
          "HDR": "thesis", "REPORT": "report", "OUV": "book", "COUV": "book-chapter", "PREPRINT": "preprint",
          "UNDEFINED": "preprint", "OTHER": "article", "MEM": "thesis"}


def _first(value: Any) -> str:
    return (value[0] if value else "") if isinstance(value, list) else (value or "")


def candidate_from_doc(doc: Dict[str, Any], found_by: str) -> Optional[Candidate]:
    kind = _KINDS.get(doc.get("docType_s") or "")
    if kind is None:
        return None
    doi = normalize_doi(doc.get("doiId_s") or "")
    title = plain(_first(doc.get("title_s")))
    key = candidate_key(doi, "", title)
    if not key:
        return None
    copy = doc.get("fileMain_s") or ""  # the full text the authors deposited
    page = doc.get("uri_s") or ""
    abstract = abstract_or_nothing(_first(doc.get("abstract_s")))
    authors: List[str] = doc.get("authFullName_s") or []
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="hal" if abstract else "",
        year=int(doc.get("producedDateY_i") or 0), journal=doc.get("journalTitle_s") or "",
        publisher=_first(doc.get("journalPublisher_s")), authors=authors[:8], work_type=kind,
        is_preprint=kind == "preprint", oa_status="green" if copy else "", oa_urls=[copy] if copy else [],
        copy_pages=[page] if copy and page else [], landing_url=page, found_by=[found_by])


class HAL(Source):
    name, label = "hal", "HAL"

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        params: Dict[str, Any] = {"q": " ".join(query_terms(query)) or query, "q.op": "AND", "fl": _FIELDS,
                                  "rows": _PAGE, "wt": "json"}
        if years:
            params["fq"] = f"producedDateY_i:[{years[0]} TO {years[1]}]"
        start, seen = 0, 0
        while seen < limit:
            data = self.client.get_json(API, params={**params, "start": start})
            docs = (data.get("response") or {}).get("docs") or []
            for doc in docs:
                candidate = candidate_from_doc(doc, f"hal: {query}")
                if candidate and in_years(candidate.year, years) and (include_preprints or not candidate.is_preprint):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if len(docs) < _PAGE:
                return
            start += len(docs)
