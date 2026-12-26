# mme/web/averageScrap/sources/common.py
"""What the sources share: the base every source builds on (its key, if it needs one), abstracts
and titles cleaned of the markup the services send, the job's years, licences in one spelling."""

import html
import math
import os
import re
import threading
from dataclasses import replace
from typing import Dict, Iterator, List, Optional, Tuple

from mme.web.averageScrap.http import PoliteClient
from mme.web.averageScrap.ledger import Candidate

# What a search record lists beside the copies of a paper: its DOI link, indexes, and sites that are
# either no repository (ResearchGate, Academia) or turn scripts away (the PubMed Central web pages).
NOT_A_COPY = {"doi.org", "dx.doi.org", "pubmed.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov",
              "europepmc.org", "doaj.org", "www.researchgate.net", "www.academia.edu"}
# Shorter than this, an "abstract" is a placeholder ("No abstract available"), not something to screen.
MIN_ABSTRACT = 80

# Markup inside a word or a formula ("Li<sub>6</sub>PS<sub>5</sub>Cl") goes without a trace; any
# other tag (a paragraph, a section title) leaves a space. A tag starts with a letter: "x < 0.5" is text.
_INLINE = re.compile(r'</?(?:[a-z]+:)?(?:sub|sup|inf|i|b|em|strong|italic|bold|span|sc|u|a)\b[^<>]*>', re.IGNORECASE)
_TAG = re.compile(r'</?[A-Za-z][\w:.-]*(?:\s[^<>]*)?/?>')
_HEADING = re.compile(r'^(?:abstract|summary|graphical abstract)\s*[:.]?\s+', re.IGNORECASE)
_CC = re.compile(r'creativecommons\.org/(?:licenses/([a-z-]+)|publicdomain/(zero))', re.IGNORECASE)


def plain(text: object) -> str:
    """Text as a reader sees it: entities decoded, markup removed, one space between words, without
    the "Abstract" heading some services put in front. "" for nothing."""
    if not text:
        return ""
    text = html.unescape(str(text))
    text = _TAG.sub(" ", _INLINE.sub("", text))
    return _HEADING.sub("", " ".join(text.split())).strip()


def abstract_or_nothing(text: object) -> str:
    """An abstract worth screening, or "" for a placeholder."""
    text = plain(text)
    return text if len(text) >= MIN_ABSTRACT else ""


def cc_license(url: str) -> str:
    """A Creative Commons licence link as the other sources spell it:
    ".../licenses/by-nc/4.0/" -> "cc-by-nc", ".../publicdomain/zero/1.0/" -> "cc0"; "" for anything else."""
    match = _CC.search(url or "")
    if not match:
        return ""
    return "cc0" if match.group(2) else f"cc-{match.group(1).lower()}"


def spell_license(text: str) -> str:
    """A Creative Commons licence as the other sources spell it: "CCBYNCND", "CC BY", "cc by-nc-nd",
    "cc-by-4.0" (Zenodo) and a creativecommons.org link are "cc-by-nc-nd", "cc-by", ...; "cc0-1.0" is
    "cc0". Anything else is kept as the service wrote it."""
    text = (text or "").strip()
    linked = cc_license(text)
    if linked:
        return linked
    code = re.sub(r'[\s-]+', '', re.sub(r'[\s-]*\d+(?:\.\d+)*$', '', text.lower()))  # without its version
    if code == "cc0":
        return "cc0"
    return "-".join(re.findall(r'cc|by|nc|nd|sa', code)) if re.fullmatch(r'cc(?:by|nc|nd|sa)+', code) else text


def in_years(year: int, years: Optional[Tuple[int, int]]) -> bool:
    """Whether a paper's year is within the job's; a year the service did not give is kept."""
    return not years or not year or years[0] <= year <= years[1]


def year_of(text: object) -> int:
    """The year in "2024", "2024-05-01" or 2024; 0 when there is none."""
    match = re.search(r'(?<!\d)(1[89]\d\d|20\d\d)(?!\d)', str(text or ""))
    return int(match.group(1)) if match else 0


# The words of a keyword that say what is measured, not of what: any field of chemistry has an activation energy.
_MEASURED = frozenset("activation energy energies ionic ion ions electronic conductivity conductivities diffusion "
                      "diffusivity coefficient migration barrier transport kinetics".split())
_FIELD = ("electrolyte", "batter", "cathode", "anode", "electrode", "lithium", "sodium", "ion conduct", "superionic")
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def in_field(text: str) -> bool:
    """Whether a title or an abstract is about batteries or ionic conductors, for the services that search the full text
    of every science: the words of a keyword may all be in the references of a paper on something else."""
    text = plain(text).lower()
    return any(word in text for word in _FIELD)


def mentions_most(keyword: str, text: str) -> bool:
    """True when two thirds of the keyword's words (3+ letters) are in the text: for the services that match any one
    word of a search ("migration" alone brings papers on people moving abroad). The words of the measurement are not
    enough: "Li3LuCl6 activation energy" also wants the material, or at least a word of the field, in the text. A
    formula is found with its subscripts or spaces."""
    words = set(re.findall(r"\w{3,}", keyword.lower()))
    text = plain(text).translate(_SUBSCRIPTS).lower()
    joined = "".join(text.split())
    found = {word for word in words if word in text or (any(c.isdigit() for c in word) and word in joined)}
    subject = words - _MEASURED
    if subject and not found & subject and not any(word in text for word in _FIELD):
        return False
    return len(found) >= math.ceil(len(words) * 2 / 3)


# A keyword's words that a search syntax would read as its own (a formula's brackets, a field's colon): such a word
# is sent as a "phrase", e.g. LiZr2(PO4)3 -> "LiZr2(PO4)3" — unquoted, Scopus and NASA ADS refuse the whole query.
_SYNTAX = re.compile(r'[()\[\]{}:^~*?\\/!+&|<>=]')
_QUERY_TERM = re.compile(r'"([^"]+)"|(\S+)')


def query_terms(query: str) -> List[str]:
    """The words and "phrases" of a keyword, each safe to put in a boolean query: a phrase or a word holding
    characters of the syntax comes back in double quotes."""
    return [f'"{phrase}"' if phrase else f'"{word}"' if _SYNTAX.search(word) else word
            for phrase, word in _QUERY_TERM.findall(query)]


class Source:
    """A place to search. `search` turns a query into candidates; `abstract` (for a source that can
    also be asked about one paper) gives the abstract of a paper the search found without one.
    A source that needs a key and has none is not used: `available()` says so."""

    name = ""
    key_name = ""          # the ~/MoukhlijMatExtract/.env variable holding its key ("" = it needs none)
    key_required = True    # False: the key only lifts the limits
    label = ""             # its name in messages
    # A small collection: Fetch DOIs asks it the job's own keywords, not the thousands more made of topic and property
    # words — days of requests to one university for the same few hundred papers.
    own_keywords_only = False

    def __init__(self, client: PoliteClient, contact: str = ""):
        self.client, self.contact = client, contact
        self.key = os.environ.get(self.key_name, "").strip() if self.key_name else ""

    def available(self) -> bool:
        return bool(self.key) or not (self.key_name and self.key_required)

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        raise NotImplementedError

    def applies(self, candidate: Candidate) -> bool:
        """Whether `abstract` can be asked about this paper (most services know a paper by its DOI)."""
        return bool(candidate.doi)

    def abstract(self, candidate: Candidate) -> str:
        """The paper's abstract, or "" when the service has none; an error status raises."""
        return ""


class AskedByMaterial(Source):
    """A small collection whose search wants every word of a keyword, or the very phrase: "LLZO thin film pulsed laser
    deposition conductivity" finds nothing there. It is asked for the keyword's first word, the material in nearly every
    one ("LLZO"), and its papers are matched with the whole keyword here. The answer is remembered: the hundreds of
    keywords on one material cost one question. More words are sent only when the first has more papers than are read.

    A subclass gives `_ask(words)`: the papers found, each with its page as `landing_url`, and whether that is all."""

    own_keywords_only = True

    def __init__(self, client: PoliteClient, contact: str = ""):
        super().__init__(client, contact)
        self._records: Dict[str, Candidate] = {}
        self._told: Dict[str, Tuple[List[str], bool]] = {}
        self._lock = threading.Lock()

    def _ask(self, words: List[str]) -> Tuple[List[Candidate], bool]:
        raise NotImplementedError

    def _whole(self, record: Candidate, query: str) -> Optional[Candidate]:
        """The full record of a paper found, for a service whose search gives only part of it; None to leave it out."""
        return record

    def _known(self, words: List[str]) -> Tuple[List[str], bool]:
        asked = " ".join(words)
        with self._lock:
            told = self._told.get(asked)
        if told is None:
            found, complete = self._ask(words)
            with self._lock:
                for record in found:
                    self._records.setdefault(record.landing_url, record)
                told = self._told[asked] = (list(dict.fromkeys(r.landing_url for r in found)), complete)
        return told

    def search(self, query: str, years: Optional[Tuple[int, int]] = None, limit: int = 200,
               include_preprints: bool = True) -> Iterator[Candidate]:
        words = query_terms(query)
        subject = [w for w in words if w.lower() not in _MEASURED] or words
        material, given = subject[0].strip('"').lower() if subject else "", set()
        for asked in dict.fromkeys((tuple(subject[:1]), tuple(subject[:2]), tuple(words))):
            pages, complete = self._known(list(asked))
            for page in pages:
                if page in given or not in_years(self._records[page].year, years):
                    continue
                given.add(page)
                record = self._whole(self._records[page], query)
                if (record is None or not in_years(record.year, years)
                        or (record.is_preprint and not include_preprints)):
                    continue
                text = f"{record.title} {record.abstract}"
                # "NASICON machine learning" is not a paper on magnets by machine learning.
                if not mentions_most(query, text) or not (material in text.lower() or in_field(text)):
                    continue
                # A copy: what the run writes on a paper must not come back with the next keyword.
                yield replace(record, authors=list(record.authors), oa_urls=list(record.oa_urls),
                              copy_pages=list(record.copy_pages),
                              flags=[], abstract_asked=[], found_by=[f"{self.name}: {query}"])
                limit -= 1
                if limit <= 0:
                    return
            if complete:
                return
