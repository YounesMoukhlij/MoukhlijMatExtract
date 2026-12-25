# WebScraping/sources/koreascience.py
"""KoreaScience, where the Korea Institute of Science and Technology Information (KISTI) puts the articles and
conference papers of Korea's scientific societies. Many of their DOIs are registered in Korea, so the large indexes
miss them. Its search page gives the title, abstract, year and DOI. Its robots.txt keeps programs from the PDFs:
they are looked for in the other download sources. Free, no key."""

import re
from typing import List, Optional, Tuple

from WebScraping.averageScrap.http import HttpError
from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import AskedByMaterial, abstract_or_nothing, plain, year_of

API = "https://koreascience.kr/search.page"
_PAGE = 20  # the most it gives
_MAX_PAGES = 10
_RESULT = re.compile(r'<article class="srched-box">(.*?)</article>', re.DOTALL)
_LINK = re.compile(r'href="(https://koreascience\.kr/article/[^"]+)"')
_DOI = re.compile(r'doiLink"[^>]*href="([^"]+)"')
_TITLE = re.compile(r'artileTitle(?:Eng|Kor)">(.*?)</span>', re.DOTALL)
_FORMULA = re.compile(r"</?TEX>|\$|\\(?:circ|mathrm|text|rm)\b|[{}^\\]|_(?=[\d{])")


def _field(result: str, name: str, tag: str = "li") -> str:
    match = re.search(rf'<{tag} class="[^"]*\b{name}">(.*?)</{tag}>', result, re.DOTALL)
    return match.group(1) if match else ""


def _readable(text: str) -> str:
    """Its formulas are written in TeX: "<TEX>${Li}_7{La}_3$</TEX>" -> "Li7La3"."""
    return plain(_FORMULA.sub("", re.sub(r"_\{([^{}]*)\}", r"\1", text)))


def candidate_from_result(result: str) -> Optional[Candidate]:
    title = _readable(next(iter(_TITLE.findall(result)), ""))  # the English one comes first
    link, doi_link = _LINK.search(result), _DOI.search(result)
    doi = normalize_doi(doi_link.group(1)) if doi_link else ""
    key = candidate_key(doi, "", title)
    if not key or not link:
        return None
    abstract = abstract_or_nothing(_readable(_field(result, "abstract", "p")))
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from="koreascience" if abstract else "",
        year=year_of(plain(_field(result, "pubYear"))), journal=plain(_field(result, "journalTitle")),
        authors=[a.strip() for a in plain(_field(result, "authorNames")).split(";") if a.strip()][:8],
        work_type="article", landing_url=link.group(1))


class KoreaScience(AskedByMaterial):
    name, label = "koreascience", "KoreaScience"

    def _ask(self, words: List[str]) -> Tuple[List[Candidate], bool]:
        found: List[Candidate] = []
        for page in range(1, _MAX_PAGES + 1):
            response = self.client.get(API, api=False, params={"keywords": " ".join(words).replace('"', ""),
                                                               "pageSize": _PAGE, "pageNo": page})
            if response.status_code != 200:
                raise HttpError(API, response.status_code)
            results = _RESULT.findall(response.content.decode("utf-8", "replace"))
            found += filter(None, map(candidate_from_result, results))
            if len(results) < _PAGE:
                return found, True
        return found, False
