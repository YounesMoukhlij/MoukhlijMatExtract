# mme/web/averageScrap/job.py
"""The job file of the web project: what to search for, which papers to keep, where to put them
and which data to extract. Plain YAML. A key the loader does not know is an error rather than
being ignored — a misspelled `min_score` would otherwise quietly keep its default."""

import difflib
import json
import os
from dataclasses import dataclass, field, fields
from typing import Any, Dict, List, NamedTuple, Optional, Set, Tuple

import yaml

from mme.extraction import safefile
from mme.extraction.config import PROPERTY_ALIASES, SchemaConfig

# The keys and the contact address live in ~/MoukhlijMatExtract/.env (ENV_PATH below), readable by their owner only.
# The keys and the contact address: in the main folder, where an upgrade of the package never reaches (inside the
# installed package, `pip install --upgrade` deleted them). OLD_ENV_PATH, where earlier versions kept them, is still
# read, and carried over once the main folder exists.
def _main_folder() -> str:
    from mme.extraction.about import PROJECT_HOME
    return str(PROJECT_HOME)


ENV_PATH = os.path.join(_main_folder(), ".env")
OLD_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
DEFAULT_FOLDER = os.path.join("WebScraping", "papers")
# What the .env file may hold, in the order the settings window shows it: (variable, what it is, secret?).
ENV_SETTINGS = (
    ("MME_EMAIL", "Contact email (sent to OpenAlex, Crossref and Unpaywall, nowhere else)", False),
    ("ELSEVIER_API_KEY", "Elsevier API key (Elsevier's full texts, and Scopus)", True),
    ("ELSEVIER_INSTTOKEN", "Elsevier institutional token (only if Elsevier gave you one)", True),
    ("WILEY_TDM_TOKEN", "Wiley text-and-data-mining token", True),
    ("OPENALEX_API_KEY", "OpenAlex API key (free: search, and about 100 PDFs a day)", True),
    ("SEMANTIC_SCHOLAR_API_KEY", "Semantic Scholar API key (optional: steadier)", True),
    ("CORE_API_KEY", "CORE API key (repository full texts: search and copies)", True),
    ("SPRINGER_NATURE_API_KEY", "Springer Nature Meta API key (search, abstracts of Springer and Nature papers)", True),
    ("SPRINGER_NATURE_OA_KEY", "Springer Nature Open Access API key (PDFs of its open-access papers)", True),
    ("ADS_API_TOKEN", "NASA ADS token (physics literature, arXiv versions of journal papers)", True),
    ("IEEE_API_KEY", "IEEE Xplore API key", True),
    ("WOS_API_KEY", "Web of Science Starter API key", True),
    ("LENS_API_TOKEN", "The Lens Scholarly API token (institutional subscription, or a non-commercial trial)", True),
    ("DIMENSIONS_API_KEY", "Dimensions API key (free for non-commercial research, on application)", True),
    ("BASE_ACCESS", "BASE: write yes once BASE has registered your network's IP address", False),
    ("CINII_APPID", "CiNii Research application ID (optional: it answers without one)", False),
    ("MP_API_KEY", "Materials Project API key (computed data of the ranked materials: mme-rank --materials-project)",
     True),
    ("MPDS_API_KEY", "MPDS API key (the Pauling File, the data of Pearson's Crystal Data: a subscription)", True),
    ("ICSD_LOGIN", "ICSD API login (an ICSD licence with the API agreement of FIZ Karlsruhe)", True),
    ("ICSD_PASSWORD", "ICSD API password", True),
)
# Access that is not simply a free key: The Lens comes with an institutional subscription (or a trial), BASE answers
# registered networks, MPDS and the ICSD need a subscription or a licence. Their button and messages do not say "free".
NOT_FREE = {"LENS_API_TOKEN", "BASE_ACCESS", "MPDS_API_KEY", "ICSD_LOGIN"}
# Where each key is had — free, unless a line says otherwise.
KEY_SIGNUP = {
    "ELSEVIER_API_KEY": "https://dev.elsevier.com/ → I want an API key (create it on your university's network)",
    "WILEY_TDM_TOKEN": "https://onlinelibrary.wiley.com/library-info/resources/text-and-datamining",
    "OPENALEX_API_KEY": "https://openalex.org/settings/api",
    "SEMANTIC_SCHOLAR_API_KEY": "https://www.semanticscholar.org/product/api#api-key-form",
    "CORE_API_KEY": "https://core.ac.uk/services/api → Register now",
    "SPRINGER_NATURE_API_KEY": "https://dev.springernature.com/ → Sign up (the Basic plan)",
    "SPRINGER_NATURE_OA_KEY": "https://dev.springernature.com/ → API Management: the Open Access API key (Basic plan)",
    "ADS_API_TOKEN": "https://scixplorer.org/user/settings/token → log in (an ADS account works there) or "
                     "register, free; the token is on that page",
    "IEEE_API_KEY": "https://developer.ieee.org/ → Register",
    "WOS_API_KEY": "https://developer.clarivate.com/apis/wos-starter → Subscribe (Free Trial: 50 requests a day)",
    "LENS_API_TOKEN": "https://www.lens.org/lens/user/subscriptions → API & Data → request access (through your "
                      "institution's subscription, or a non-commercial trial)",
    "DIMENSIONS_API_KEY": "https://www.dimensions.ai/scientometric-research/ → apply (free for non-commercial research)",
    "MP_API_KEY": "https://next-gen.materialsproject.org/api → log in (free), the key is on that page",
    # Not free: through a subscription or a licence of your institution.
    "MPDS_API_KEY": "https://mpds.io/developer → an MPDS subscription (your institution's, or your own); the key is "
                    "on your account page",
    "ICSD_LOGIN": "https://icsd.products.fiz-karlsruhe.de/en/products/icsd-products → the ICSD API service: an ICSD "
                  "licence and the API agreement your institution concludes with FIZ Karlsruhe",
    "CINII_APPID": "https://support.nii.ac.jp/en/cinii/api/api_outline → API User Registration (free)",
    "BASE_ACCESS": "https://www.base-search.net/about/en/contact.php → ask BASE to register your IP address for "
                   "non-commercial research, then write yes",
}


class KeyGroup(NamedTuple):
    """The settings one organization issues, as the window shows them: one card each."""
    organization: str
    opens: str                          # what its key gives access to
    fields: Tuple[Tuple[str, str], ...]  # (variable of the .env file, its label)
    signup: str = ""                    # where a key is had: a link, then what to do there


# Every variable of ENV_SETTINGS is in exactly one group (mme/web/tests/test_keys.py checks it).
KEY_GROUPS = (
    KeyGroup("Your contact e-mail", "Sent to OpenAlex, Crossref and Unpaywall only, as the polite way to ask: "
             "Unpaywall needs one; OpenAlex and Crossref answer faster with one.", (("MME_EMAIL", "E-mail"),)),
    KeyGroup("Elsevier", "Full texts of Elsevier journals (ScienceDirect), and the Scopus search. The key alone "
             "downloads the closed papers your university subscribes to only on the university's network (campus, "
             "or a VPN that sends everything through it); elsewhere it also needs the institutional token, which "
             "Elsevier gives through your library. Without either, closed Elsevier papers are not downloaded — the "
             "open copies of every paper still are.",
             (("ELSEVIER_API_KEY", "API key"), ("ELSEVIER_INSTTOKEN", "Institutional token (only if Elsevier gave you one)")),
             KEY_SIGNUP["ELSEVIER_API_KEY"]),
    KeyGroup("Wiley", "Full texts of Wiley journals, for text and data mining: the closed papers your "
             "university subscribes to, only on the university's network (campus or VPN). Open papers anywhere.",
             (("WILEY_TDM_TOKEN", "Text-and-data-mining token"),), KEY_SIGNUP["WILEY_TDM_TOKEN"]),
    KeyGroup("OpenAlex", "The main search index. Without a key it gives the first 100 results of each search, on "
             "a daily budget shared with your network; a free key gives every result and a budget of its own.",
             (("OPENALEX_API_KEY", "API key (optional)"),), KEY_SIGNUP["OPENALEX_API_KEY"]),
    KeyGroup("Semantic Scholar", "Searches and abstracts. It works without a key; one makes it steadier.",
             (("SEMANTIC_SCHOLAR_API_KEY", "API key (optional)"),), KEY_SIGNUP["SEMANTIC_SCHOLAR_API_KEY"]),
    KeyGroup("CORE", "Full texts of the world's repositories: their search, and copies of the papers.",
             (("CORE_API_KEY", "API key"),), KEY_SIGNUP["CORE_API_KEY"]),
    KeyGroup("Springer Nature", "Springer, Nature and BMC papers. The Basic plan gives two keys, both free: the Meta "
             "API key searches and fetches abstracts; the Open Access API key tells which papers are open access, whose "
             "PDFs are then downloaded from Springer.",
             (("SPRINGER_NATURE_API_KEY", "Meta API key (search and abstracts)"),
              ("SPRINGER_NATURE_OA_KEY", "Open Access API key (open-access PDFs)")), KEY_SIGNUP["SPRINGER_NATURE_API_KEY"]),
    KeyGroup("NASA ADS", "Physics literature, and the arXiv version of journal papers.",
             (("ADS_API_TOKEN", "API token"),), KEY_SIGNUP["ADS_API_TOKEN"]),
    KeyGroup("IEEE Xplore", "Search of IEEE journals and conferences.",
             (("IEEE_API_KEY", "API key"),), KEY_SIGNUP["IEEE_API_KEY"]),
    KeyGroup("Web of Science (Clarivate)", "The Web of Science Starter search (free trial: 50 requests a day).", (("WOS_API_KEY", "Starter API key"),), KEY_SIGNUP["WOS_API_KEY"]),
    KeyGroup("The Lens", "Over 250 million scholarly works merged from Crossref, PubMed, OpenAlex and others.",
             (("LENS_API_TOKEN", "Scholarly API token"),), KEY_SIGNUP["LENS_API_TOKEN"]),
    KeyGroup("Dimensions", "About 140 million publications with their abstracts (Digital Science).",
             (("DIMENSIONS_API_KEY", "API key"),), KEY_SIGNUP["DIMENSIONS_API_KEY"]),
    KeyGroup("BASE (Bielefeld)", "Over 400 million documents from 11,000 repositories. BASE answers only the networks "
             "it has registered: once it has registered yours, write yes.", (("BASE_ACCESS", "Registered (yes)"),),
             KEY_SIGNUP["BASE_ACCESS"]),
    KeyGroup("CiNii Research", "Japanese journals and the papers of Japanese researchers. It answers without an ID; NII "
             "asks programs to register for one (free).", (("CINII_APPID", "Application ID"),), KEY_SIGNUP["CINII_APPID"]),
    KeyGroup("Materials Project", "Not a source of papers: measured and computed crystal structures. With a key, the "
             "Materials Project check of 3 · Classification gives a crystal family to the materials the papers leave "
             "without one, and mme-rank --materials-project writes each ranked material beside its entry (stability, "
             "band gap, space group, link).", (("MP_API_KEY", "API key"),), KEY_SIGNUP["MP_API_KEY"]),
    KeyGroup("MPDS (Pearson's Crystal Data)", "Not a source of papers: measured crystal structures for the "
             "classification. With the key of an MPDS subscription, the Materials Project check of 3 · Classification "
             "also asks the Pauling File — the data of Pearson's Crystal Data — for the materials Materials Project "
             "leaves without a crystal family, and names their structure type (their prototype).",
             (("MPDS_API_KEY", "API key"),), KEY_SIGNUP["MPDS_API_KEY"]),
    KeyGroup("ICSD (FIZ Karlsruhe)", "Not a source of papers: measured crystal structures for the classification. "
             "With an ICSD licence and its API agreement, the Materials Project check of 3 · Classification also asks "
             "the ICSD for the materials Materials Project leaves without a crystal family. Without the API, CIF files "
             "exported from ICSD Web (or from SpringerMaterials, Pearson's Crystal Data …) can be put in "
             "Classification/structures/ instead.",
             (("ICSD_LOGIN", "API login"), ("ICSD_PASSWORD", "API password")), KEY_SIGNUP["ICSD_LOGIN"]),
)
# The cards of the crystal-structure databases: the API keys window of 3 · Classification shows these alone.
STRUCTURE_KEY_GROUPS = tuple(g for g in KEY_GROUPS if g.organization in (
    "Materials Project", "MPDS (Pearson's Crystal Data)", "ICSD (FIZ Karlsruhe)"))
# Where candidates are searched for (WebScraping/sources/ says what each one is). Those that need a
# key are skipped, with a line saying so, until the key is in ~/MoukhlijMatExtract/.env.
SOURCES = ("openalex", "arxiv", "crossref", "semanticscholar", "europepmc", "openaire", "doaj", "jstage", "core",
           "springernature", "scopus", "ads", "ieee", "wos",
           "zenodo", "datacite", "plos", "ntrs", "figshare", "osf", "lareferencia", "thesesfr", "lens", "base", "dimensions",
           "osti", "hal", "cinii",
           "umd", "vtech", "cambridge", "toronto", "calgary", "aalto", "ntu", "unsw",
           "swepub", "nva", "mpgpure", "trdizin", "istex",
           "dnb", "giessen", "ulm", "stuttgart", "hannover", "tuberlin", "huberlin", "fraunhofer",
           "mit", "minnesota", "washington", "wisconsin", "colorado", "delaware", "edinburgh", "waterloo", "alberta",
           "mcmaster", "ottawa", "queens", "cnr", "urfu", "iiserpune", "kyoto", "brno",
           "nims", "kci", "koreascience",
           "jim", "materreports", "polyu", "ntutaiwan", "nycu", "iitg", "thapar")
# The search sources the program had before a job file recorded them (search.sources_known): a job written then that
# used them all gets every source added since, a job that left some out gets none (load_job).
FIRST_SOURCES = SOURCES[:SOURCES.index("cinii") + 1]
# Who is asked, in this order, for the abstract of a paper its search record came without (screening
# reads the title and the abstract). Springer Nature only knows its own papers, IEEE its own, and
# Scopus gives abstracts only on the network of the institution its key belongs to.
ABSTRACT_SOURCES = ("openaire", "crossref", "europepmc", "semanticscholar", "springernature", "scopus", "core",
                    "ads", "ieee", "plos")
# Where a legal copy is looked for, in this order (mme/web/averageScrap/resolve.py says what each one is). "elsevier"
# and "wiley" only apply to those publishers' papers and only with ELSEVIER_API_KEY / WILEY_TDM_TOKEN;
# "unpaywall" wants a contact email; "core" and "ads" their keys; every other source needs nothing but a
# network connection.
RESOLVERS = ("elsevier", "wiley", "springeroa", "aps", "openalex", "unpaywall", "publisher", "arxiv", "pmc", "osti", "hal",
             "zenodo", "datacite", "semanticscholar", "ads", "openaire", "core", "crossref", "openalexpdf", "preprint",
             "wayback")
# The fetch sources the program had before a job file recorded them (fetch.sources_known): a job written then that
# used them all gets every source added since, a job that left some out gets none (load_job).
FIRST_RESOLVERS = RESOLVERS[:RESOLVERS.index("crossref") + 1]
# How the window names them.
LABELS = {
    "openalex": "OpenAlex", "arxiv": "arXiv", "crossref": "Crossref", "semanticscholar": "Semantic Scholar",
    "europepmc": "Europe PMC", "openaire": "OpenAIRE", "doaj": "DOAJ", "jstage": "J-STAGE", "core": "CORE",
    "springernature": "Springer Nature", "scopus": "Scopus", "ads": "NASA ADS", "ieee": "IEEE Xplore",
    "wos": "Web of Science", "elsevier": "Elsevier", "wiley": "Wiley", "aps": "APS", "unpaywall": "Unpaywall",
    "pmc": "PubMed Central", "osti": "OSTI", "hal": "HAL", "cinii": "CiNii Research",
    "zenodo": "Zenodo", "datacite": "DataCite", "plos": "PLOS", "ntrs": "NASA NTRS", "figshare": "Figshare",
    "osf": "OSF Preprints", "lareferencia": "LA Referencia", "thesesfr": "theses.fr", "lens": "The Lens", "base": "BASE",
    "umd": "University of Maryland", "vtech": "Virginia Tech", "cambridge": "Cambridge (UK)",
    "toronto": "University of Toronto", "calgary": "University of Calgary", "aalto": "Aalto (Finland)",
    "ntu": "NTU Singapore", "unsw": "UNSW Sydney",
    "swepub": "SwePub (Sweden)", "nva": "NVA (Norway)", "mpgpure": "Max Planck (Germany)", "trdizin": "TR Dizin (Türkiye)",
    "istex": "ISTEX (France)", "dnb": "German National Library", "giessen": "Giessen (Germany)", "ulm": "Ulm (Germany)",
    "stuttgart": "Stuttgart (Germany)", "hannover": "Hannover (Germany)", "tuberlin": "TU Berlin (Germany)",
    "huberlin": "HU Berlin (Germany)", "fraunhofer": "Fraunhofer (Germany)",
    "mit": "MIT", "minnesota": "University of Minnesota", "washington": "University of Washington",
    "wisconsin": "University of Wisconsin", "colorado": "Colorado State University", "delaware": "University of Delaware",
    "edinburgh": "Edinburgh (UK)", "waterloo": "University of Waterloo", "alberta": "University of Alberta",
    "mcmaster": "McMaster (Canada)", "ottawa": "University of Ottawa", "queens": "Queen's (Canada)", "cnr": "CNR (Italy)",
    "urfu": "Ural Federal (Russia)", "iiserpune": "IISER Pune (India)", "kyoto": "Kyoto University", "brno": "Brno (Czechia)",
    "nims": "NIMS (Japan)", "kci": "KCI (Korea)", "koreascience": "KoreaScience",
    "jim": "J. Inorganic Materials (China)", "materreports": "Materials Reports (China)", "polyu": "PolyU (Hong Kong)",
    "ntutaiwan": "National Taiwan University", "nycu": "NYCU (Taiwan)", "iitg": "IIT Guwahati (India)",
    "thapar": "Thapar (India)",
    "dimensions": "Dimensions", "publisher": "Publisher's page (open-access journals)",
    "springeroa": "Springer Nature (open access)",
    "openalexpdf": "OpenAlex's own PDFs (about 100 a day)",
    "preprint": "Preprint servers (Research Square, OSF, Authorea, …)", "wayback": "Wayback Machine (open copies gone)",
}
# The setting of the .env file a source or a copy source cannot work without (all the others need none).
NEEDS = {
    "scopus": "ELSEVIER_API_KEY", "core": "CORE_API_KEY", "springernature": "SPRINGER_NATURE_API_KEY",
    "ads": "ADS_API_TOKEN", "ieee": "IEEE_API_KEY", "wos": "WOS_API_KEY", "elsevier": "ELSEVIER_API_KEY",
    "wiley": "WILEY_TDM_TOKEN", "springeroa": "SPRINGER_NATURE_OA_KEY", "unpaywall": "MME_EMAIL",
    "lens": "LENS_API_TOKEN", "dimensions": "DIMENSIONS_API_KEY", "base": "BASE_ACCESS",
    "openalexpdf": "OPENALEX_API_KEY",
}
# The numbers of a job a person may set, and their bounds (the window and the loader both hold them).
LIMITS = {
    "max_per_query": (1, 1000),   # results asked of each source for each query
    "snowball_citing": (1, 1000),  # papers citing a kept paper asked of OpenAlex
    "fulltext_max": (1, 1_000_000),  # works taken from each full-text search
    "min_score": (0, 20),         # the screening score a paper needs
    "workers": (1, 8),            # downloads at once: more is impolite to the servers
    "max_pdf_mb": (1, 500),       # the largest PDF accepted
    "years": (1900, 2100),
}
# The folder of the downloaded PDFs is not a setting a person changes: both web methods, the ledger
# and "Delete outputs" all look for the papers there.


@dataclass
class SearchConfig:
    queries: List[str] = field(default_factory=list)
    ids_file: str = ""  # optional text file: one DOI, DOI link or arXiv id per line
    # The DOI list Fetch DOIs collects (dois.csv, or a .txt of one DOI per line): every DOI in it is taken
    # in by the search and checked like the papers the keywords found (OpenAlex record, abstract, score).
    doi_list: str = ""
    # true: the search first runs Fetch DOIs (the job's keywords asked of OpenAlex, Crossref, Semantic
    # Scholar and arXiv), whose new DOIs go to doi_list — the search relies on the DOIs it collects.
    collect_dois: bool = False
    years: Optional[Tuple[int, int]] = None
    sources: List[str] = field(default_factory=lambda: list(SOURCES))
    # The search sources the program had when the file was written, as fetch.sources_known: a source added since is
    # turned on for a job that used every one of them; once saved, an unticked new source stays off.
    sources_known: List[str] = field(default_factory=lambda: list(SOURCES))
    max_per_query: int = 200  # candidates asked of each source for each query
    include_preprints: bool = True
    arxiv_categories: List[str] = field(
        default_factory=lambda: ["cond-mat.mtrl-sci", "physics.chem-ph", "physics.comp-ph"])
    abstract_sources: List[str] = field(default_factory=lambda: list(ABSTRACT_SOURCES))  # [] = ask nobody
    # true: after the keyword searches, citation snowballing on OpenAlex — the papers kept so far (decision
    # "yes") give the papers they cite and the papers citing them, which are then screened like the others.
    snowball: bool = False
    snowball_citing: int = 100  # papers citing a kept paper asked for, the most cited first
    # Full-text searches on OpenAlex: each one finds every work whose full text holds all its quoted phrases
    # ('"activation energy" "ionic conductivity"'), up to fulltext_max — the papers that report the data, even when
    # their abstract does not say so. The screening counts the phrases as the property words found.
    fulltext_queries: List[str] = field(default_factory=list)
    fulltext_max: int = 100_000  # works taken from each full-text search
    fulltext_open_only: bool = False  # only the works OpenAlex knows an open copy of


@dataclass
class ScreenConfig:
    topic_words: List[str] = field(default_factory=list)     # the field: at least one must appear
    property_words: List[str] = field(default_factory=list)  # the data: at least one must appear
    exclude_words: List[str] = field(default_factory=list)   # each one found costs points
    # The selection criterion. true: a paper is proposed only when its relevance score
    # S = 2·n_title + n_abstract − 3·n_excluded reaches min_score, with a topic word and a property word found.
    # false: the score is still worked out and shown, but it decides nothing: every paper found is proposed
    # (retracted papers and, unless propose_closed, papers no free copy is known for are still left out), and no
    # missing abstract is looked up. Set in the window's "Webscraping settings…".
    relevance_score: bool = True
    min_score: float = 2.0
    review: bool = True  # stop after screening so the list can be checked before anything is fetched
    # Also propose a paper no open copy is known for yet: the fetch stage then asks the repositories
    # for one, and lists the paper as closed (to get by hand) when none has it.
    propose_closed: bool = False
    # The articles filter. true: the abstract a paper's record came without is asked of search.abstract_sources
    # (slow: hours to days for tens of thousands of papers), and every paper is scored on its title and abstract.
    # false: nobody is asked, and a paper without an abstract is proposed without a score (retracted papers and,
    # unless propose_closed, papers no free copy is known for are still left out): the extraction sorts them out.
    articles_filter: bool = True
    # Download the papers the screening rejected. true: a paper the relevance score left out is approved for download
    # all the same, at the end of every search and when a download starts — those rejected before included. A paper
    # retracted, a duplicate of another, one no free copy is known for (unless propose_closed) and a no set by hand
    # stay out. Set in the window's "Webscraping settings…".
    approve_rejected: bool = False


@dataclass
class FetchConfig:
    folder: str = DEFAULT_FOLDER
    sources: List[str] = field(default_factory=lambda: list(RESOLVERS))
    # The fetch sources the program had when the file was written. A source added since is turned on for a job that
    # used every one of them, and left off for one that left some out; once saved, an unticked new source stays off.
    sources_known: List[str] = field(default_factory=lambda: list(RESOLVERS))
    workers: int = 3
    max_pdf_mb: int = 60
    # The publisher's XML of the open-access papers (fulltext_xml.py), saved beside the PDFs: the extraction reads the
    # text from it. `xml_database`: also for the papers of the database whose PDF was deleted.
    xml: bool = True
    xml_database: bool = False


@dataclass
class ExtractConfig:
    properties: List[str] = field(default_factory=list)  # the wished data; empty = every property
    # What the papers are about: "electrolyte", "cathode" or "anode" (mme/extraction/scope.py). The values of a
    # material of another kind are flagged, and the ranking leaves them out.
    domain: str = "electrolyte"


@dataclass
class Job:
    name: str = "web"
    contact_email: str = ""
    search: SearchConfig = field(default_factory=SearchConfig)
    screen: ScreenConfig = field(default_factory=ScreenConfig)
    fetch: FetchConfig = field(default_factory=FetchConfig)
    extract: ExtractConfig = field(default_factory=ExtractConfig)

    def email(self) -> str:
        """The address sent to OpenAlex, Crossref and Unpaywall as the polite-pool identifier: the job's,
        else the MME_EMAIL environment variable. Never anything else."""
        return self.contact_email or os.environ.get("MME_EMAIL", "")


# Names the settings had before the project was called MoukhlijMatExtract: a .env that still uses them works.
_FORMER_NAMES = {"AUTOMATEXTRACT_EMAIL": "MME_EMAIL"}


def _env_file() -> str:
    """The keys file to read: the main folder's; the one of an earlier version while the main folder has none (copied
    there, readable by its owner only, once the main folder exists; the old file is left as it was)."""
    if os.path.exists(ENV_PATH) or not os.path.exists(OLD_ENV_PATH):
        return ENV_PATH
    if os.path.isdir(os.path.dirname(ENV_PATH)):
        try:
            text = safefile.text_of(OLD_ENV_PATH)
            with open(os.open(ENV_PATH, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
                f.write(text)
            return ENV_PATH
        except OSError:  # another run made it meanwhile, or the folder is read-only: the old file still serves
            return ENV_PATH if os.path.exists(ENV_PATH) else OLD_ENV_PATH
    return OLD_ENV_PATH


def load_env(path: Optional[str] = None) -> int:
    """Puts the KEY=VALUE lines of a .env file into the environment; what is already set wins and an
    empty value is ignored. It is where the secrets live (the keys of ENV_SETTINGS) and the contact
    address (MME_EMAIL): ~/MoukhlijMatExtract/.env, readable by its owner only (the file of an earlier version is
    carried over: _env_file). Returns how many variables it set."""
    path = path or _env_file()
    if not os.path.exists(path):
        return 0
    count = 0
    for name, value in read_env(path).items():
        name = _FORMER_NAMES.get(name, name)
        if value and name not in os.environ:
            os.environ[name] = value
            count += 1
    return count


def read_env(path: Optional[str] = None) -> Dict[str, str]:
    """The KEY=VALUE lines of a .env file as they stand, whatever the environment holds."""
    path = path or _env_file()
    values: Dict[str, str] = {}
    if os.path.exists(path):
        for line in safefile.text_of(path).splitlines():
            name, found, value = line.strip().partition("=")
            name, value = name.strip(), value.strip().strip("\"'")
            if found and name and not name.startswith("#") and "\0" not in name + value:  # a damaged line names nothing
                values[name] = value
    return values


class KeysWatch:
    """The API keys and the contact address (ENV_SETTINGS), looked at again while a step runs. Calling it takes in what
    was saved in the .env file since the last call — by the API keys window, or by hand — and returns the names of the
    variables that changed. A key set in the shell still wins over the file, as in load_env."""

    def __init__(self, path: Optional[str] = None):
        self._path = path or ENV_PATH
        self._stamp, self._stored, self._seen = self._stamp_now(), read_env(self._path), self._values()

    def _stamp_now(self) -> Optional[Tuple[int, int]]:
        try:
            info = os.stat(self._path)
        except OSError:
            return None
        return info.st_mtime_ns, info.st_size

    @staticmethod
    def _values() -> Dict[str, str]:
        return {name: os.environ.get(name, "").strip() for name, _, _ in ENV_SETTINGS}

    def __call__(self) -> Set[str]:
        stamp = self._stamp_now()
        if stamp is not None and stamp != self._stamp:
            before, self._stored, self._stamp = self._stored, read_env(self._path), stamp
            for name, _, _ in ENV_SETTINGS:
                old, new = before.get(name, ""), self._stored.get(name, "")
                if new == old or os.environ.get(name, "").strip() != old:
                    continue
                if new:
                    os.environ[name] = new
                else:
                    os.environ.pop(name, None)
        seen, self._seen = self._seen, self._values()
        return {name for name, value in self._seen.items() if value != seen[name]}


def save_env(values: Dict[str, str], path: Optional[str] = None) -> None:
    """Writes settings into a .env file and into the environment of this run: a line that names the
    variable is replaced, a new variable is added at the end, every other line (and comment) is
    kept; an empty value unsets the variable. The file is created readable by its owner only."""
    for name, value in values.items():
        if "\n" in value or "\r" in value or "=" in name or not name.strip():
            raise ValueError(f"{name}: a setting is one line of text")
    if path is None:  # the main folder's file, carried over from an earlier version first if there is one
        path = ENV_PATH
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _env_file()
    lines = ["# Keys and contact address of MoukhlijMatExtract. Readable by you alone: keep it to yourself."]
    if os.path.exists(path):
        lines = safefile.text_of(path).splitlines()
    left = {name: value.strip() for name, value in values.items()}
    for index, line in enumerate(lines):
        name = line.partition("=")[0].strip()
        if "=" in line and name in left:
            lines[index] = f"{name}={left.pop(name)}"
    lines += [f"{name}={value}" for name, value in left.items()]
    part = path + ".part"
    with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    safefile.replace(part, path)
    for name, value in values.items():
        if value.strip():
            os.environ[name] = value.strip()
        else:
            os.environ.pop(name, None)


HEADER = "# Job file of MoukhlijMatExtract's web project (see the README for every setting)."
# The lists of words a person groups under "# headings" (kept when the job is saved again).
WORD_LISTS = ("search.queries", "search.fulltext_queries", "screen.topic_words", "screen.property_words",
              "screen.exclude_words")


def _scalar(key: str, value: Any, indent: str) -> List[str]:
    """`key: value` as YAML lines, a list on one line (wrapped) as the shipped job writes it."""
    text = yaml.safe_dump({key: value}, sort_keys=False, allow_unicode=True, default_flow_style=True, width=110)
    text = text.strip()
    if text.startswith("{") and text.endswith("}"):
        text = text[1:-1]
    lines = text.splitlines()
    return [indent + lines[0]] + [indent + "  " + line.strip() for line in lines[1:]]


def dump_job(job: Job, headings: Optional[Dict[str, List[str]]] = None,
             notes: Optional[Dict[str, List[str]]] = None) -> str:
    """The job as the text of a job file: what `load_job` reads back as the same job.

    The comments a person wrote are kept when given: `notes` are the comment lines above a setting
    ("screen.exclude_words" → its lines), `headings` the "# …" lines among the words of a list
    (`read_comments` reads both from a file). A heading is kept only between words it was among."""
    headings, notes = headings or {}, notes or {}
    out = [HEADER, ""]

    def note(name: str, indent: str) -> None:
        out.extend(indent + line for line in notes.get(name, []))

    for key in ("name", "contact_email"):
        note(key, "")
        out.extend(_scalar(key, getattr(job, key), ""))
    for section in ("search", "screen", "fetch", "extract"):
        out.append("")
        note(section, "")
        out.append(f"{section}:")
        for f in fields(getattr(job, section)):
            name, value = f"{section}.{f.name}", getattr(getattr(job, section), f.name)
            if name == "search.years":
                if not value:
                    continue
                value = list(value)
            note(name, "  ")
            if name in WORD_LISTS and value:
                out.append(f"  {f.name}:")
                for entry in _with_headings(value, headings.get(name, [])):
                    out.append(f"    {entry}" if entry.startswith("#") else
                               "    - " + json.dumps(entry, ensure_ascii=False))
            else:
                out.extend(_scalar(f.name, value, "  "))
    return "\n".join(out) + "\n"


def _with_headings(words: List[str], layout: List[str]) -> List[str]:
    """The words, with the headings of `layout` (an earlier list: words and "# …" lines) put back
    before the first word that followed them there. Headings whose words are all gone are dropped."""
    if not layout:
        return list(words)
    before: Dict[str, List[str]] = {}
    waiting: List[str] = []
    for entry in layout:
        if entry.startswith("#"):
            waiting.append(entry)
        else:
            if waiting and entry not in before:
                before[entry] = waiting
            waiting = []
    out: List[str] = []
    for word in words:
        out.extend(before.pop(word, []))
        out.append(word)
    return out


def read_comments(path: str) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    """The comments of a job file: (headings, notes) as `dump_job` takes them back. Only comments on
    lines of their own are read (one after a value is not kept)."""
    headings: Dict[str, List[str]] = {}
    notes: Dict[str, List[str]] = {}
    try:
        lines = safefile.text_of(path).splitlines()
    except OSError:
        return headings, notes
    section, current, pending = "", "", []
    for line in lines:
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if not stripped:
            continue
        if stripped.startswith("#"):
            if stripped == HEADER:
                continue
            if current in WORD_LISTS and indent >= 4:
                headings[current].append(stripped)
            else:
                pending.append(stripped)
            continue
        if stripped.startswith("- ") and current in WORD_LISTS:
            try:
                word = yaml.safe_load(stripped[2:])
            except yaml.YAMLError:
                continue
            if isinstance(word, str) and word.strip():
                headings[current].append(word.strip())
            continue
        key = stripped.partition(":")[0].strip()
        if indent == 0:
            section = key if key in ("search", "screen", "fetch", "extract") else ""
            current = key
        elif section and indent == 2:
            current = f"{section}.{key}"
        else:
            continue
        if pending:
            notes[current] = pending
            pending = []
        if current in WORD_LISTS:
            headings[current] = []
    # A list of words a heading stands in only counts if its words are the words of the job.
    return {name: layout for name, layout in headings.items() if any(e.startswith("#") for e in layout)}, notes


def _build(cls, data: Any, where: str):
    if data is None:
        return cls()
    if not isinstance(data, dict):
        raise ValueError(f"{where}: expected a mapping of settings, got {type(data).__name__}")
    known = {f.name for f in fields(cls)}
    unknown = sorted(set(data) - known)
    if unknown:
        hints = [f"{key!r} (did you mean {difflib.get_close_matches(key, known, 1)[0]!r}?)"
                 if difflib.get_close_matches(key, known, 1) else repr(key) for key in unknown]
        raise ValueError(f"{where}: unknown setting {', '.join(hints)}; known: {', '.join(sorted(known))}")
    return cls(**data)


def _words(value: Any, where: str) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{where}: expected a list of text items")
    return [v.strip() for v in value if v.strip()]


def yaml_of(path: safefile.PathLike) -> Any:
    """What a YAML file holds. ValueError, with the line to look at, when it cannot be read (a bracket or a quote left
    open, a tab, a word out of line)."""
    try:
        return yaml.safe_load(safefile.text_of(path)) or {}
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        where = f"line {mark.line + 1}, column {mark.column + 1}: " if mark is not None else ""
        what = getattr(error, "problem", None) or str(error).splitlines()[0]
        raise ValueError(f"this job file cannot be read. {where}{what}. Look at that line and the one above it (a bracket "
                         "or a quote left open, a tab, a word out of line), or make the file again from the window") from None


def why_unread(path: str, error: Exception) -> str:
    """Why a job file could not be used, with its name once."""
    if isinstance(error, FileNotFoundError):
        return f"There is no job file {path}."
    said = str(error)
    return said if said.startswith(str(path)) else f"{path}: {said}"


def load_job(path: str) -> Job:
    raw = yaml_of(path)
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: a job file is a mapping of settings")

    sections = {name: raw.pop(name, None) for name in ("search", "screen", "fetch", "extract")}
    job = _build(Job, {k: v for k, v in raw.items()}, path)
    job.search = _build(SearchConfig, sections["search"], f"{path}: search")
    job.screen = _build(ScreenConfig, sections["screen"], f"{path}: screen")
    job.fetch = _build(FetchConfig, sections["fetch"], f"{path}: fetch")
    if isinstance(sections["extract"], dict):  # a setting of earlier versions: every value is kept now ("no formula")
        sections["extract"].pop("require_material", None)
    job.extract = _build(ExtractConfig, sections["extract"], f"{path}: extract")

    s = job.search
    s.queries = _words(s.queries, "search.queries")
    s.sources = _words(s.sources, "search.sources")
    s.arxiv_categories = _words(s.arxiv_categories, "search.arxiv_categories")
    s.abstract_sources = _words(s.abstract_sources, "search.abstract_sources")
    s.fulltext_queries = _words(s.fulltext_queries, "search.fulltext_queries")
    bad = [name for name in s.sources if name not in SOURCES]
    if bad:
        raise ValueError(f"search.sources: unknown {bad}; known: {list(SOURCES)}")
    known = _words(s.sources_known, "search.sources_known") if "sources_known" in (sections["search"] or {}) \
        else list(FIRST_SOURCES)
    if s.sources and all(name in s.sources for name in known if name in SOURCES):
        s.sources += [name for name in SOURCES if name not in known and name not in s.sources]
    s.sources_known = list(SOURCES)
    bad = [name for name in s.abstract_sources if name not in ABSTRACT_SOURCES]
    if bad:
        raise ValueError(f"search.abstract_sources: unknown {bad}; known: {list(ABSTRACT_SOURCES)}")
    if s.years is not None:
        if not (isinstance(s.years, (list, tuple)) and len(s.years) == 2 and all(isinstance(y, int) for y in s.years)
                and s.years[0] <= s.years[1]):
            raise ValueError("search.years: expected [first_year, last_year], e.g. [2015, 2026]")
        if not all(LIMITS["years"][0] <= y <= LIMITS["years"][1] for y in s.years):
            raise ValueError(f"search.years: years from {LIMITS['years'][0]} to {LIMITS['years'][1]}")
        s.years = (s.years[0], s.years[1])
    if not s.queries and not s.ids_file and not s.doi_list and not s.fulltext_queries:
        raise ValueError("search: give at least one query, a full-text query, an ids_file or a doi_list")

    c = job.screen
    c.topic_words, c.property_words, c.exclude_words = (
        _words(c.topic_words, "screen.topic_words"), _words(c.property_words, "screen.property_words"),
        _words(c.exclude_words, "screen.exclude_words"))
    if not isinstance(c.relevance_score, bool):
        raise ValueError("screen.relevance_score: must be true or false")
    if not isinstance(c.approve_rejected, bool):
        raise ValueError("screen.approve_rejected: must be true or false")

    f = job.fetch
    for name in ("xml", "xml_database"):
        if not isinstance(getattr(f, name), bool):
            raise ValueError(f"fetch.{name}: must be true or false")
    f.sources = _words(f.sources, "fetch.sources")
    bad = [name for name in f.sources if name not in RESOLVERS]
    if bad:
        raise ValueError(f"fetch.sources: unknown {bad}; known: {list(RESOLVERS)}")
    known = _words(f.sources_known, "fetch.sources_known") if "sources_known" in (sections["fetch"] or {}) \
        else list(FIRST_RESOLVERS)
    added = [name for name in RESOLVERS if name not in known and name not in f.sources]
    if added and all(name in f.sources for name in known if name in RESOLVERS):
        in_order = f.sources == [name for name in RESOLVERS if name in f.sources]
        f.sources += added  # a source added since the file was written, for a job that used them all
        if in_order:  # each new one at its own rank (a published article before its preprint)
            f.sources = [name for name in RESOLVERS if name in f.sources]
    f.sources_known = list(RESOLVERS)
    for where, value, limit in (("search.max_per_query", s.max_per_query, "max_per_query"),
                                ("search.snowball_citing", s.snowball_citing, "snowball_citing"),
                                ("search.fulltext_max", s.fulltext_max, "fulltext_max"),
                                ("screen.min_score", c.min_score, "min_score"),
                                ("fetch.workers", f.workers, "workers"), ("fetch.max_pdf_mb", f.max_pdf_mb, "max_pdf_mb")):
        low, high = LIMITS[limit]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{where}: must be a number from {low} to {high}")

    e = job.extract
    # A job file written for an earlier version may still ask for a property under its old name.
    e.properties = list(dict.fromkeys(PROPERTY_ALIASES.get(p, p) for p in _words(e.properties, "extract.properties")))
    known = {prop for props in SchemaConfig.SCHEMA.values() for prop in props}
    bad = [p for p in e.properties if p not in known]
    if bad:
        hints = [f"{p!r} (did you mean {difflib.get_close_matches(p, known, 1)[0]!r}?)"
                 if difflib.get_close_matches(p, known, 1) else repr(p) for p in bad]
        raise ValueError(f"extract.properties: unknown {', '.join(hints)}")
    if e.domain not in ("electrolyte", "cathode", "anode"):
        raise ValueError(f"extract.domain: {e.domain!r} is none of electrolyte, cathode, anode")
    return job
