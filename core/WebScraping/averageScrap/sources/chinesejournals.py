# WebScraping/sources/chinesejournals.py
"""Two Chinese journals of materials science that publish their articles in the open, read from the search of their own
sites, with the English title, the abstract, the DOI and the PDF: the Journal of Inorganic Materials (the Shanghai
Institute of Ceramics, Chinese Academy of Sciences) and Materials Reports. Their DOIs are registered in China, so the
large indexes miss many of them. The articles are in Chinese or English, the abstracts in English. Free, no key."""

import re
from typing import List, Optional, Tuple

from WebScraping.averageScrap.http import HttpError
from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import AskedByMaterial, abstract_or_nothing, plain, year_of

_MAX_PAGES = 6
_RESULT = re.compile(r'<div id="?art(\d+)"? class="?noselectrow"?>', re.IGNORECASE)
_TITLE = re.compile(r'<a href="([^"]+)" class="txt_biaoti">(.*?)</a>', re.DOTALL)
_AUTHORS = re.compile(r'class="abs_zuozhe">(.*?)</span>', re.DOTALL)
_ISSUE = re.compile(r'class="abs_njq">(.*?)</span>', re.DOTALL)
_ABSTRACT = re.compile(r'<div id="?Abstract\d+"?[^>]*>(.*?)</div>', re.DOTALL)
_SYNTAX = re.compile(r'[()\[\]]')


def candidate_from_result(number: str, result: str, host: str, name: str, journal: str) -> Optional[Candidate]:
    head = _TITLE.search(result)
    if not head:
        return None
    issue = plain(next(iter(_ISSUE.findall(result)), ""))  # "Journal 2026, 41 (9): 1193-1200. DOI: 10.15541/jim1"
    title, doi = plain(head.group(2)), normalize_doi(head.group(1)) or normalize_doi(issue)
    key = candidate_key(doi, "", title)
    if not key:
        return None
    # An old article, or one accepted and not printed yet, has no issue: its DOI says the year (jim20260339,
    # SP.J.1077.2010.00186).
    year = year_of(issue.split("DOI")[0]) or year_of(re.sub(r"jim(\d{4})", r"\1 ", doi)) or year_of(issue)
    abstract = abstract_or_nothing(next(iter(_ABSTRACT.findall(result)), ""))
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from=name if abstract else "",
        year=year, journal=journal, work_type="article", oa_status="bronze",
        authors=[a.strip() for a in plain(next(iter(_AUTHORS.findall(result)), "")).split(",") if a.strip()][:8],
        oa_urls=[f"https://{host}/EN/article/downloadArticleFile.do?attachType=PDF&id={number}"],
        landing_url=head.group(1))


class ChineseJournal(AskedByMaterial):
    """One journal; `host` is its site, `page_size` the results of an answer, `pages` whether it gives the next ones."""
    host = journal = ""
    page_size, pages = 30, True

    def _ask(self, words: List[str]) -> Tuple[List[Candidate], bool]:
        asked = " ".join(words).replace('"', "")
        if _SYNTAX.search(asked):  # its search reads the brackets of a formula as its own
            return [], False
        found: List[Candidate] = []
        address = f"https://{self.host}/EN/article/advancedSearchResult.do"
        for page in range(1, (_MAX_PAGES if self.pages else 1) + 1):
            query = f"((({asked}[Title]) OR {asked}[Abstract]))"
            response = self.client.get(address, api=False, params={
                "searchSQL": f"({query} AND {page}[Pager])" if page > 1 else query})
            if response.status_code != 200:
                raise HttpError(address, response.status_code)
            parts = _RESULT.split(response.content.decode("utf-8", "replace"))[1:]  # number, result, number, …
            found += filter(None, (candidate_from_result(number, result, self.host, self.name, self.journal)
                                   for number, result in zip(parts[::2], parts[1::2])))
            if len(parts) // 2 < self.page_size:
                return found, True
        return found, False


class InorganicMaterials(ChineseJournal):
    name, label = "jim", "J. Inorganic Materials (China)"
    host, journal = "www.jim.org.cn", "Journal of Inorganic Materials"


class MaterialsReports(ChineseJournal):
    name, label = "materreports", "Materials Reports (China)"
    host, journal = "www.mater-rep.com", "Materials Reports"
    page_size, pages = 20, False  # it answers its first page to every page
