# WebScraping/tests/test_more_sources.py
"""The fetch sources `preprint` (the preprint Crossref links to a journal article, on a server that hands it to
programs) and `wayback` (the Internet Archive's copy of the open-access PDF of a paper under a Creative Commons licence),
a PDF kept gzip-compressed, and a job file written before these sources: one that used every source gets them, one
that left some out does not, and one saved with a new source unticked keeps it off. Offline."""

import gzip
import os
import shutil
import tempfile
import unittest
from unittest import mock

from WebScraping.averageScrap.fetch import Downloader, gunzipped
from WebScraping.averageScrap.job import FIRST_RESOLVERS, FIRST_SOURCES, RESOLVERS, dump_job, load_job
from WebScraping.averageScrap.ledger import DOWNLOADED
from WebScraping.averageScrap.resolve import Resolver
from WebScraping.tests.test_web import FakeResponse, FakeSession, candidate, client_for, make_pdf

DOI = "10.1000/test"


def preprint(doi, of=DOI, page=None, licence="http://creativecommons.org/licenses/by/4.0/"):
    return {"DOI": doi, "relation": {"is-preprint-of": [{"id-type": "doi", "id": of, "asserted-by": "subject"}]},
            "resource": {"primary": {"URL": page or f"https://preprints.example.org/{doi}"}},
            "license": [{"URL": licence}]}


def crossref(*items):
    return FakeResponse(200, json_data={"status": "ok", "message": {"items": list(items)}})


class PreprintTests(unittest.TestCase):
    def options(self, answer, **values):
        self.session = FakeSession([("api.crossref.org/works", answer)])
        return list(Resolver(client_for(self.session), ["preprint"]).options(candidate(**values)))

    def test_the_preprint_of_the_article_newest_version_first(self):
        options = self.options(crossref(
            preprint("10.21203/rs.3.rs-1/v1", page="https://www.researchsquare.com/article/rs-1/v1"),
            preprint("10.21203/rs.3.rs-1/v2", page="https://www.researchsquare.com/article/rs-1/v2"),
            preprint("10.31219/osf.io/abcde", of="10.1000/another-article")))  # the preprint of another article
        self.assertEqual([(o.service, o.url, o.landing, o.license) for o in options],
                         [("preprint", "https://www.researchsquare.com/article/rs-1/v2", True, "cc-by"),
                          ("preprint", "https://www.researchsquare.com/article/rs-1/v1", True, "cc-by")])
        url, params, _ = self.session.calls[0]
        self.assertEqual(params["filter"], f"relation.type:is-preprint-of,relation.object:{DOI}")

    def test_servers_that_refuse_programs_are_not_offered(self):
        options = self.options(crossref(preprint("10.26434/chemrxiv-2025-x"), preprint("10.2139/ssrn.1"),
                                        preprint("10.20944/preprints201912.0307.v1")))
        self.assertEqual(options, [])

    def test_a_paper_without_a_doi_asks_nothing(self):
        self.assertEqual(self.options(crossref(), doi="", key="arxiv:2401.00001"), [])
        self.assertEqual(self.session.calls, [])


class PubMedCentralLinkTests(unittest.TestCase):
    LISTING = "<Key>PMC9069353.1/PMC9069353.1.pdf</Key><Key>PMC9069353.2/PMC9069353.2.pdf</Key>"
    CLOUD = "https://pmc-oa-opendata.s3.amazonaws.com/PMC9069353.2/PMC9069353.2.pdf"

    def urls(self, link, listing):
        session = FakeSession([("pmc-oa-opendata", FakeResponse(200, listing.encode()))])
        return [(o.service, o.url) for o in Resolver(client_for(session), ["openalex"]).options(
            candidate(oa_urls=[link], landing_url=""))]

    def test_a_link_to_its_web_page_is_taken_from_the_cloud_copy_first(self):
        for link in ("https://pmc.ncbi.nlm.nih.gov/articles/PMC9069353/pdf/", "https://europepmc.org/articles/pmc9069353?pdf=render",
                     "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9069353", "https://www.ncbi.nlm.nih.gov/pmc/articles/9069353"):
            self.assertEqual(self.urls(link, self.LISTING), [("pmc", self.CLOUD), ("openalex", link)], link)

    def test_an_article_not_in_the_cloud_copy_keeps_its_link_only(self):
        link = "https://pmc.ncbi.nlm.nih.gov/articles/PMC9069353/pdf/"
        self.assertEqual(self.urls(link, "<ListBucketResult/>"), [("openalex", link)])


class WaybackTests(unittest.TestCase):
    PDF_LINK = "https://journal.example.org/article/1/pdf"

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.pdf = make_pdf()

    def session_with(self, captures):
        rows = [["timestamp", "original"]] + captures
        return FakeSession([("web.archive.org/cdx", FakeResponse(200, json_data=rows)),
                            ("web.archive.org/web/", FakeResponse(200, gzip.compress(self.pdf)))])

    def test_the_archived_copy_of_an_open_access_pdf_unpacked(self):
        session = self.session_with([["20200101000000", self.PDF_LINK], ["20261202204115", self.PDF_LINK]])
        client = client_for(session)
        paper = candidate(license="cc-by", oa_urls=[self.PDF_LINK])
        outcome = Downloader(self.folder, client, Resolver(client, ["wayback"]), max_mb=5).fetch(paper)
        self.assertEqual((outcome.status, outcome.service), (DOWNLOADED, "wayback"))
        self.assertEqual(outcome.url, f"https://web.archive.org/web/20261202204115id_/{self.PDF_LINK}")  # the newest
        with open(os.path.join(self.folder, outcome.file), "rb") as f:
            self.assertEqual(f.read(), self.pdf)  # unpacked
        _, params, _ = session.calls[0]
        self.assertIn("statuscode:200", params["filter"])

    def test_only_for_a_paper_under_a_creative_commons_licence(self):
        session = self.session_with([["20261202204115", self.PDF_LINK]])
        for licence in ("", "publisher-specific-oa", "elsevier-specific: oa user license"):
            options = list(Resolver(client_for(session), ["wayback"]).options(
                candidate(license=licence, oa_urls=[self.PDF_LINK])))
            self.assertEqual(options, [], licence)
        self.assertEqual(session.calls, [])

    def test_a_compressed_file_too_large_or_damaged(self):
        self.assertEqual(gunzipped(gzip.compress(b"%PDF-" + b"0" * 5000), 1000)[0], None)
        self.assertEqual(gunzipped(b"\x1f\x8b not gzip at all", 1000), (None, "a compressed file that cannot be unpacked"))
        self.assertEqual(gunzipped(gzip.compress(b"%PDF-1.7"), 1000), (b"%PDF-1.7", ""))


class JobFileTests(unittest.TestCase):
    def write(self, fetch):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "job.yaml")
        with open(path, "w", encoding="utf-8") as f:
            f.write("search:\n  queries: [solid electrolyte]\nfetch:\n" + fetch)
        return path

    def test_a_job_that_used_every_source_gets_the_new_ones(self):
        job = load_job(self.write(f"  sources: [{', '.join(FIRST_RESOLVERS)}]\n"))
        self.assertEqual(job.fetch.sources, list(RESOLVERS))

    def test_a_job_that_left_some_out_gets_none(self):
        job = load_job(self.write("  sources: [openalex, unpaywall, arxiv]\n"))
        self.assertEqual(job.fetch.sources, ["openalex", "unpaywall", "arxiv"])

    def test_a_new_source_unticked_and_saved_stays_off(self):
        job = load_job(self.write(f"  sources: [{', '.join(FIRST_RESOLVERS)}]\n"))
        job.fetch.sources.remove("wayback")
        again = load_job(self.write(dump_job(job).split("fetch:\n", 1)[1].split("\nextract:", 1)[0] + "\n"))
        self.assertNotIn("wayback", again.fetch.sources)
        self.assertIn("preprint", again.fetch.sources)

    def searched(self, sources, known=""):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "job.yaml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"search:\n  queries: [solid electrolyte]\n  sources: [{', '.join(sources)}]\n{known}")
        return load_job(path)

    def test_the_search_sources_added_since_go_to_the_jobs_that_used_them_all(self):
        with mock.patch("WebScraping.averageScrap.job.SOURCES", (*FIRST_SOURCES, "new")):
            job = self.searched(FIRST_SOURCES)
            self.assertEqual(job.search.sources, [*FIRST_SOURCES, "new"])
            self.assertEqual(self.searched(["openalex", "arxiv"]).search.sources, ["openalex", "arxiv"])
            job.search.sources.remove("new")  # unticked in the window, then saved
            folder = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, folder, True)
            with open(os.path.join(folder, "job.yaml"), "w", encoding="utf-8") as f:
                f.write(dump_job(job))
            self.assertEqual(load_job(f.name).search.sources, list(FIRST_SOURCES))


if __name__ == "__main__":
    unittest.main()
