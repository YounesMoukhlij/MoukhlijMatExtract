# mme/web/averageScrap/sources/polyu.py
"""The research archive of the Hong Kong Polytechnic University: its researchers' articles, most as the accepted
manuscript, with the journal's DOI and the file. Its search gives a title; the rest is read on the record's page, once.
Free, no key."""

from mme.web.averageScrap.sources.common import in_field, mentions_most
from mme.web.averageScrap.sources.urfu import RecordPages


class PolyU(RecordPages):
    name, label = "polyu", "PolyU (Hong Kong)"
    api = "https://ira.lib.polyu.edu.hk/open-search/"

    def _address(self, link: str) -> str:
        return link.replace("http://hdl.handle.net/", "https://ira.lib.polyu.edu.hk/handle/")

    def _worth_reading(self, query: str, title: str) -> bool:
        return in_field(title) or mentions_most(query, title)
