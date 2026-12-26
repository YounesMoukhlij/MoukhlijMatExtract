# mme/web/averageScrap/sources/__init__.py
"""Where candidates come from. Each source turns a query (or a DOI) into `Candidate` records and
nothing more — deciding what is worth fetching is screening's job, getting the file is fetch's.

`make` builds a source from its name in the job file (`search.sources`, `search.abstract_sources`)."""

from typing import Dict, List, Optional, Type

from mme.web.averageScrap.http import PoliteClient
from mme.web.averageScrap.sources.ads import ADS
from mme.web.averageScrap.sources.arxiv import ArXiv
from mme.web.averageScrap.sources.base import BASE
from mme.web.averageScrap.sources.chinesejournals import InorganicMaterials, MaterialsReports
from mme.web.averageScrap.sources.cinii import CiNii
from mme.web.averageScrap.sources.cnr import CNR
from mme.web.averageScrap.sources.core import Core
from mme.web.averageScrap.sources.crossref import Crossref
from mme.web.averageScrap.sources.datacite import DataCite
from mme.web.averageScrap.sources.dimensions import Dimensions
from mme.web.averageScrap.sources.dnb import DNB
from mme.web.averageScrap.sources.doaj import DOAJ
from mme.web.averageScrap.sources.europepmc import EuropePMC
from mme.web.averageScrap.sources.figshare import Figshare
from mme.web.averageScrap.sources.hal import HAL
from mme.web.averageScrap.sources.ieee import IEEE
from mme.web.averageScrap.sources.istex import ISTEX
from mme.web.averageScrap.sources.jstage import JStage
from mme.web.averageScrap.sources.kci import KCI
from mme.web.averageScrap.sources.koreascience import KoreaScience
from mme.web.averageScrap.sources.lareferencia import LAReferencia
from mme.web.averageScrap.sources.lens import Lens
from mme.web.averageScrap.sources.mpgpure import MPGPuRe
from mme.web.averageScrap.sources.nims import NIMS
from mme.web.averageScrap.sources.ntrs import NTRS
from mme.web.averageScrap.sources.nva import NVA
from mme.web.averageScrap.sources.openaire import OpenAIRE
from mme.web.averageScrap.sources.openalex import OpenAlex
from mme.web.averageScrap.sources.osf import OSFPreprints
from mme.web.averageScrap.sources.osti import OSTI
from mme.web.averageScrap.sources.plos import PLOS
from mme.web.averageScrap.sources.polyu import PolyU
from mme.web.averageScrap.sources.repositories import UNIVERSITIES, IITGuwahati
from mme.web.averageScrap.sources.scopus import Scopus
from mme.web.averageScrap.sources.semanticscholar import SemanticScholar
from mme.web.averageScrap.sources.springernature import SpringerNature
from mme.web.averageScrap.sources.swepub import SwePub
from mme.web.averageScrap.sources.thesesfr import ThesesFr
from mme.web.averageScrap.sources.timdex import TIMDEX
from mme.web.averageScrap.sources.trdizin import TRDizin
from mme.web.averageScrap.sources.urfu import URFU
from mme.web.averageScrap.sources.wos import WebOfScience
from mme.web.averageScrap.sources.zenodo import Zenodo

CLASSES: Dict[str, Type] = {cls.name: cls for cls in (
    OpenAlex, ArXiv, Crossref, SemanticScholar, EuropePMC, OpenAIRE, Core, DOAJ, JStage, SpringerNature, Scopus,
    ADS, IEEE, WebOfScience,
    # Repositories, preprint servers, national and regional platforms, and the large indexes with a free key
    Zenodo, DataCite, PLOS, NTRS, Figshare, OSFPreprints, LAReferencia, ThesesFr, Lens, BASE, Dimensions,
    # National archives: the US Department of Energy's, France's, Japan's
    OSTI, HAL, CiNii,
    # The open repositories of universities: America, Canada, the United Kingdom, Finland, Singapore, Australia, Germany,
    # India, Japan, Czechia, Taiwan
    *UNIVERSITIES,
    # More national services: Sweden's, Norway's, the Max Planck Society's (Germany), Türkiye's
    SwePub, NVA, MPGPuRe, TRDizin,
    # France's archive of the publishers' journals, searched in the full text
    ISTEX,
    # Germany's national library: its theses and open-access articles, with its own copy of each
    DNB,
    # MIT through its libraries' own service, Italy's research council, the Ural Federal University
    TIMDEX, CNR, URFU,
    # Japan's institute for materials, Korea's citation index and the journals of its scientific societies
    NIMS, KCI, KoreaScience,
    # Two open journals of China, the Hong Kong Polytechnic University, the theses of IIT Guwahati
    InorganicMaterials, MaterialsReports, PolyU, IITGuwahati)}


def make(name: str, client: PoliteClient, contact: str = "", arxiv_categories: Optional[List[str]] = None):
    """The source of that name, ready to search."""
    if name == "openalex":
        return OpenAlex(client, contact)
    if name == "arxiv":
        return ArXiv(client, arxiv_categories, contact)
    return CLASSES[name](client, contact)
