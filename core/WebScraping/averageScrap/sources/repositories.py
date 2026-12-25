# WebScraping/sources/repositories.py
"""The open repositories of universities that let programs search them: the articles their researchers deposited (as a
rule the accepted manuscript, free to read) and their theses, many of which no index of journals lists. Each runs
DSpace 7 or later and is asked through that software's own public interface. Free, no key.

One source per university: each has its own pace, its own refusals, and its own box in the window. They are small
collections, so Fetch DOIs asks them the job's own keywords only (`own_keywords_only`)."""

import re
from typing import Any, Dict, Iterator, List, Optional, Tuple

from WebScraping.averageScrap.ids import candidate_key, normalize_doi
from WebScraping.averageScrap.ledger import Candidate
from WebScraping.averageScrap.sources.common import (AskedByMaterial, Source, abstract_or_nothing, cc_license, in_years,
                                                     mentions_most, plain, query_terms, year_of)

_PAGE = 100
_MAX_PAGES = 3  # the best answers come first: further down, the words are only somewhere in the text of a thesis
# Where a record keeps the DOI of the published article; the DOI the repository gave its own copy comes after it.
_PUBLISHED_DOI = ("rioxxterms.versionofrecord", "dc.relation.isversionof", "unsw.identifier.doiPublisher")
_DOI = ("dc.identifier.doi", "unsw.identifier.doi", "dc.identifier", "dc.identifier.uri")
_JOURNAL = ("dc.relation.journal", "unsw.relation.ispartofjournal", "local.source.journaltitle",
            "dcterms.bibliographicCitation.journaltitle", "dc.bibliographicCitation.journalTitle", "dc.relation.ispartof", "dc.source")
_THESIS = re.compile(r"thesis|dissertation|habilitation|final year project|pro gradu|väitös|kandidaatin|diplomity", re.IGNORECASE)
_NOT_A_PAPER = re.compile(r"dataset|patent|presentation|poster|periodical|annual report|abstract|image|video|software|"
                          r"lecture|^collection$", re.IGNORECASE)
_ARTICLE = re.compile(r"article|preprint|chapter|conference|report", re.IGNORECASE)
_DEGREE = ("thesis.degree.name", "thesis.degree.level", "dc.description.degree")
_CHAPTER = re.compile(r"chapter|book ?part|book article|teil eines buches", re.IGNORECASE)
# The address of a record in the interface: `copy_pages` holds it, and the download asks it for its files (resolve.py).
RECORD = re.compile(r"^https://([^/]+)/server/api/core/items/[0-9a-f-]{36}$")


def _first(metadata: Dict[str, Any], *names: str) -> str:
    for name in names:
        for entry in metadata.get(name) or []:
            if entry.get("value"):
                return str(entry["value"])
    return ""


def _doi(metadata: Dict[str, Any], thesis: bool = False, published: Tuple[str, ...] = ()) -> str:
    # What a thesis is a "version of" is an article it is made of, with a DOI that is not the thesis's.
    for name in ((*_DOI, "rioxxterms.versionofrecord") if thesis else (*published, *_PUBLISHED_DOI, *_DOI)):
        for entry in metadata.get(name) or []:
            doi = normalize_doi(str(entry.get("value") or ""))
            if doi:
                return doi
    return ""


def candidate_from_item(item: Dict[str, Any], host: str, name: str, found_by: str,
                        published_doi: Tuple[str, ...] = ()) -> Optional[Candidate]:
    metadata = item.get("metadata") or {}
    kinds = _first(metadata, "dc.type")
    # Some say it is a thesis only by naming the degree it earned (Colorado State, McMaster: "Text", or no type).
    thesis = bool(_THESIS.search(kinds) or (not _ARTICLE.search(kinds) and _first(metadata, *_DEGREE)))
    if not item.get("uuid") or (_NOT_A_PAPER.search(kinds) and not thesis):
        return None
    doi = _doi(metadata, thesis, published_doi)
    title = plain(_first(metadata, "dc.title") or item.get("name"))
    key = candidate_key(doi, "", title)
    if not key:
        return None
    kind = ("thesis" if thesis else "book-chapter" if _CHAPTER.search(kinds)
            else "preprint" if "preprint" in kinds.lower() else "article")
    abstract = abstract_or_nothing(_first(metadata, "dc.description.abstract"))
    page = next((str(entry["value"]) for entry in metadata.get("dc.identifier.uri") or []
                 if str(entry.get("value") or "").startswith("http")), "")
    return Candidate(
        key=key, doi=doi, title=title, abstract=abstract, abstract_from=name if abstract else "",
        year=year_of(_first(metadata, "dc.date.issued")), journal="" if thesis else plain(_first(metadata, *_JOURNAL)),
        publisher=plain(_first(metadata, "dc.publisher")),
        authors=[str(a["value"]) for a in metadata.get("dc.contributor.author") or [] if a.get("value")][:8],
        work_type=kind, is_preprint=kind == "preprint", oa_status="green",
        license=cc_license(_first(metadata, "dc.rights.uri")),
        copy_pages=[f"https://{host}/server/api/core/items/{item['uuid']}"], landing_url=page, found_by=[found_by])


def pdfs_of(bundles: Any) -> List[str]:
    """The addresses of the PDFs of a record, from its bundles: the deposited files alone, not the licence, the
    extracted text or the thumbnail kept beside them."""
    files = []
    for bundle in ((bundles or {}).get("_embedded") or {}).get("bundles") or []:
        if bundle.get("name") != "ORIGINAL":
            continue
        listed = ((bundle.get("_embedded") or {}).get("bitstreams") or {}).get("_embedded") or {}
        for file in listed.get("bitstreams") or []:
            link = ((file.get("_links") or {}).get("content") or {}).get("href") or ""
            if link and (file.get("name") or "").lower().endswith(".pdf"):
                files.append(link)
    return files


class Repository(Source):
    """One university's repository; `host` is where its interface answers."""
    host = ""
    published_doi: Tuple[str, ...] = ()  # the field of its own where it keeps the DOI of the published article
    gives_files = True  # False: it keeps its files from programs, or holds few: only the record is taken
    knows_files = True  # False: its search cannot be asked for the records that have a file
    own_keywords_only = True

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        params: Dict[str, Any] = {"query": " AND ".join(query_terms(query)) or query, "dsoType": "item", "size": _PAGE}
        if self.knows_files:
            params["f.has_content_in_original_bundle"] = "true,equals"  # with a file, not a bare record
        if years:
            params["f.dateIssued"] = f"[{years[0]} TO {years[1]}],equals"
        seen = 0
        for page in range(_MAX_PAGES):
            data = self.client.get_json(f"https://{self.host}/server/api/discover/search/objects",
                                        params={**params, "page": page})
            found = (data.get("_embedded") or {}).get("searchResult") or {}
            for entry in (found.get("_embedded") or {}).get("objects") or []:
                item = (entry.get("_embedded") or {}).get("indexableObject") or {}
                candidate = candidate_from_item(item, self.host, self.name, f"{self.name}: {query}", self.published_doi)
                # The search also reads the text of the files: a word in one page of a thesis is no paper on it.
                if not candidate or not mentions_most(query, f"{candidate.title} {candidate.abstract}"):
                    continue
                if not self.gives_files:
                    candidate.copy_pages, candidate.oa_status = [], ""
                if in_years(candidate.year, years) and (include_preprints or not candidate.is_preprint):
                    yield candidate
                    seen += 1
                    if seen >= limit:
                        return
            if page + 1 >= int((found.get("page") or {}).get("totalPages") or 0):
                return


class Maryland(Repository):
    name, label, host = "umd", "University of Maryland", "api.drum.lib.umd.edu"


class VirginiaTech(Repository):
    name, label, host = "vtech", "Virginia Tech", "vtechworks.lib.vt.edu"


class Cambridge(Repository):
    name, label, host = "cambridge", "Cambridge (UK)", "api.repository.cam.ac.uk"


class Toronto(Repository):
    name, label, host = "toronto", "University of Toronto", "utoronto.scholaris.ca"


class Calgary(Repository):
    name, label, host = "calgary", "University of Calgary", "ucalgary.scholaris.ca"


class Aalto(Repository):
    name, label, host = "aalto", "Aalto (Finland)", "aaltodoc.aalto.fi"


class NTUSingapore(Repository):
    name, label, host = "ntu", "NTU Singapore", "dr.ntu.edu.sg"


class UNSW(Repository):
    name, label, host = "unsw", "UNSW Sydney", "unsworks.unsw.edu.au"


class Giessen(Repository):
    name, label, host = "giessen", "Giessen (Germany)", "jlupub.ub.uni-giessen.de"
    published_doi = ("local.source.uri",)


class Ulm(Repository):
    name, label, host = "ulm", "Ulm (Germany)", "oparu.uni-ulm.de"
    published_doi = ("dc.identifier.doiExternal", "dc.relation1.doi")


class Stuttgart(Repository):
    name, label, host = "stuttgart", "Stuttgart (Germany)", "elib.uni-stuttgart.de"
    published_doi = ("dc.relation.uri",)


class Hannover(Repository):
    name, label, host = "hannover", "Hannover (Germany)", "repo.uni-hannover.de"
    published_doi = ("dc.relation.doi",)


class TUBerlin(Repository):
    name, label, host = "tuberlin", "TU Berlin (Germany)", "api-depositonce.tu-berlin.de"
    published_doi = ("dcterms.bibliographicCitation.doi",)
    knows_files = False


class HUBerlin(Repository):
    name, label, host = "huberlin", "HU Berlin (Germany)", "edoc.hu-berlin.de"
    published_doi = ("dcterms.bibliographicCitation.doi",)


class Fraunhofer(Repository):
    name, label, host = "fraunhofer", "Fraunhofer (Germany)", "publica-rest.fraunhofer.de"


class Minnesota(Repository):
    name, label, host = "minnesota", "University of Minnesota", "conservancy.umn.edu"


class Washington(Repository):
    name, label, host = "washington", "University of Washington", "digital.lib.washington.edu"


class Wisconsin(Repository):
    name, label, host = "wisconsin", "University of Wisconsin", "minds.wisconsin.edu"


class ColoradoState(Repository):
    name, label, host = "colorado", "Colorado State University", "api.mountainscholar.org"


class Delaware(Repository):
    name, label, host = "delaware", "University of Delaware", "udspace.udel.edu"


class Edinburgh(Repository):
    name, label, host = "edinburgh", "Edinburgh (UK)", "era.ed.ac.uk"


class McMaster(Repository):
    name, label, host = "mcmaster", "McMaster (Canada)", "macsphere.mcmaster.ca"


class Ottawa(Repository):
    name, label, host = "ottawa", "University of Ottawa", "ruor.uottawa.ca"


class Queens(Repository):
    name, label, host = "queens", "Queen's (Canada)", "queensu.scholaris.ca"
    published_doi = ("dc.relation.hasversion",)


class Waterloo(Repository):
    name, label, host = "waterloo", "University of Waterloo", "dspacemainprd01.lib.uwaterloo.ca"


class Alberta(Repository):
    name, label, host = "alberta", "University of Alberta", "ualberta.scholaris.ca"
    knows_files = False


class IISERPune(Repository):
    name, label, host = "iiserpune", "IISER Pune (India)", "dr.iiserpune.ac.in"


class IITGuwahati(AskedByMaterial):
    """Mostly theses. An answer takes it ten to twenty seconds or more: it is asked once per material."""
    name, label, host = "iitg", "IIT Guwahati (India)", "gyan.iitg.ac.in"

    def _ask(self, words: List[str]) -> Tuple[List[Candidate], bool]:
        data = self.client.get_json(f"https://{self.host}/server/api/discover/search/objects", timeout=120.0, params={
            "query": " AND ".join(words), "dsoType": "item", "size": _PAGE})
        answer = (data.get("_embedded") or {}).get("searchResult") or {}
        items = [(entry.get("_embedded") or {}).get("indexableObject") or {}
                 for entry in (answer.get("_embedded") or {}).get("objects") or []]
        found = [c for c in (candidate_from_item(item, self.host, self.name, "") for item in items) if c]
        for candidate in found:
            candidate.landing_url = candidate.landing_url or candidate.copy_pages[0]
        return found, int((answer.get("page") or {}).get("totalPages") or 0) <= 1


class Thapar(Repository):
    name, label, host = "thapar", "Thapar (India)", "tudr.thapar.edu"
    gives_files = False  # its robots.txt


class NationalTaiwan(Repository):
    name, label, host = "ntutaiwan", "National Taiwan University", "scholars.lib.ntu.edu.tw"
    knows_files = gives_files = False  # the records of its researchers' papers, nearly all without the file


class YangMingChiaoTung(Repository):
    name, label, host = "nycu", "NYCU (Taiwan)", "ir.lib.nycu.edu.tw"


class Kyoto(Repository):
    name, label, host = "kyoto", "Kyoto University", "repository.kulib.kyoto-u.ac.jp"
    published_doi = ("dc.relation.doi",)


class Brno(Repository):
    name, label, host = "brno", "Brno (Czechia)", "dspace.vut.cz"


UNIVERSITIES = (Maryland, VirginiaTech, Cambridge, Toronto, Calgary, Aalto, NTUSingapore, UNSW,
                Giessen, Ulm, Stuttgart, Hannover, TUBerlin, HUBerlin, Fraunhofer,
                Minnesota, Washington, Wisconsin, ColoradoState, Delaware, Edinburgh, McMaster, Ottawa, Queens, Waterloo, Alberta,
                IISERPune, Kyoto, Brno, Thapar, NationalTaiwan, YangMingChiaoTung)
