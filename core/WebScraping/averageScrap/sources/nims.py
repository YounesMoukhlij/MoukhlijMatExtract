# WebScraping/sources/nims.py
"""The repository of Japan's National Institute for Materials Science (NIMS), the Materials Data Repository: the
articles its researchers deposited, with their file, in the published version or the accepted manuscript. Its public
interface (https://dice.nims.go.jp/services/MDR/manual/html/api.html), open for research and education. Free, no key."""

import re
from typing import Any, Dict, List, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import AskedByMaterial, abstract_or_nothing, plain, spell_license, year_of

SITE = "https://mdr.nims.go.jp"
API = f"{SITE}/api/v1/datasets"
_MAX_PAGES = 10
# It also holds data files, posters, slides and software: only what can be read as a paper is kept.
_KINDS = {"journal_article": "article", "conference_paper": "article", "preprint": "preprint", "report": "report",
          "thesis": "thesis", "doctoral_thesis": "thesis", "book_chapter": "book-chapter"}
_SUPPLEMENT = re.compile(r"supp|(?:^|[_\W])s\.?i\.?(?:[_\W]|$)", re.IGNORECASE)


def candidate_from_record(record: Dict[str, Any]) -> Optional[Candidate]:
    said = record.get("attributes") or {}
    kind = _KINDS.get(said.get("resource_type") or "")
    title = plain(next((t.get("title") for t in said.get("titles") or [] if t.get("title")), ""))
    # The journal's DOI, not the one the repository gave its copy.
    doi = normalize_doi(said.get("first_published_url") or "") or normalize_doi(said.get("doi") or "")
    key = candidate_key(doi, "", title)
    if not key or not kind:
        return None
    abstract = abstract_or_nothing(next((d.get("description") for d in said.get("descriptions") or []
                                         if d.get("description")), ""))
    files = [f for f in said.get("filesets") or [] if f.get("content_type") == "application/pdf" and f.get("id")]
    files = [f for f in files if not _SUPPLEMENT.search(f.get("filename") or "")] or files
    rights = next((r.get("identifier") or "" for r in said.get("rights") or []), "")
    journal = next((s.get("title") for s in said.get("sources") or [] if s.get("title")), "")
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="nims" if abstract else "",
        year=year_of(said.get("date_published")), journal=plain(journal),
        publisher=plain((said.get("publisher") or {}).get("organization")),
        authors=[c["name"] for c in said.get("creators") or [] if c.get("name")][:8], work_type=kind,
        is_preprint=kind == "preprint", oa_status="green" if files else "",
        oa_urls=[f"{SITE}/filesets/{f['id']}/download" for f in files[:1]],
        landing_url=f"{SITE}/datasets/{record.get('id')}",
        license=spell_license(rights) if "creativecommons" in rights else "")


class NIMS(AskedByMaterial):
    name, label = "nims", "NIMS (Japan)"

    def _ask(self, words: List[str]) -> Tuple[List[Candidate], bool]:
        found: List[Candidate] = []
        for page in range(1, _MAX_PAGES + 1):
            answer = self.client.get_json(API, params={"q": " ".join(words), "page[page]": page})
            found += filter(None, map(candidate_from_record, answer.get("data") or []))
            if not ((answer.get("meta") or {}).get("links") or {}).get("next"):
                return found, True
        return found, False
