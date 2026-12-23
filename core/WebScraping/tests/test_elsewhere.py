# WebScraping/tests/test_elsewhere.py
"""What the rest of the main folder knows of a paper (elsewhere.py): a PDF another job downloaded is copied, with the
record of its legal source, not downloaded again; one without a record is not taken; the papers another job or
database extracted are known; another job's ledger is only read. And a paper marked extracted that the database no
longer holds counts as not extracted again (harvest._mark_extracted). Offline."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from WebScraping.averageScrap.elsewhere import EXTRACTED, Elsewhere, database_files, ledger_folders
from WebScraping.averageScrap.fetch import Downloader
from WebScraping.averageScrap.harvest import Harvest
from WebScraping.averageScrap.job import FetchConfig, Job
from WebScraping.averageScrap.ledger import APPROVED, DOWNLOADED, Candidate, Ledger
from WebScraping.averageScrap.ledger import EXTRACTED as EXTRACTED_STATUS
from WebScraping.averageScrap.resolve import FetchOption
from WebScraping.tests.test_web import FakeResponse, FakeSession, StubResolver, candidate, client_for, make_pdf

SOURCE = {"source_service": "unpaywall", "source_url": "https://repo.example.org/p.pdf", "license": "cc-by",
          "doi": "10.1000/test"}


class Home(unittest.TestCase):
    """A main folder with another job (WebScraping/papers_other) that downloaded 10.1000/test, and this job's
    folder (WebScraping/papers_mine)."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        self.pdf = make_pdf()
        self.other = self.home / "WebScraping" / "papers_other"
        self.mine = str(self.home / "WebScraping" / "papers_mine")
        os.makedirs(self.mine)
        self.other_job("10.1000/test", DOWNLOADED, SOURCE)

    def other_job(self, key, status, record=None):
        os.makedirs(self.other, exist_ok=True)
        name = key.replace("/", "_") + ".pdf"
        ledger = Ledger(str(self.other / "ledger.sqlite"))
        ledger.add(Candidate(key=key, doi=key, title="t", status=status, decision="yes", file=name))
        ledger.close()
        (self.other / name).write_bytes(self.pdf)
        if record is not None:
            (self.other / name.replace(".pdf", ".json")).write_text(json.dumps(record), encoding="utf-8")

    def downloader(self, routes=(), options=()):
        self.session = FakeSession(list(routes))
        return Downloader(self.mine, client_for(self.session), StubResolver(list(options)), max_mb=5,
                          elsewhere=Elsewhere(self.mine, home=self.home))


class CopyTests(Home):
    def test_a_pdf_another_job_downloaded_is_copied_with_its_source(self):
        before = os.path.getmtime(self.other / "ledger.sqlite")
        outcome = self.downloader(options=[FetchOption("openalex", "https://repo.example.org/p.pdf")]).fetch(candidate())
        self.assertEqual((outcome.status, outcome.file, outcome.service, outcome.copied_from),
                         (DOWNLOADED, "10.1000_test.pdf", "unpaywall", os.path.join("WebScraping", "papers_other")))
        self.assertEqual(self.session.calls, [])  # nothing was asked of the network
        self.assertEqual(Path(self.mine, "10.1000_test.pdf").read_bytes(), self.pdf)
        record = json.loads(Path(self.mine, "10.1000_test.json").read_text(encoding="utf-8"))
        self.assertEqual((record["source_service"], record["license"]), ("unpaywall", "cc-by"))  # its legal source
        self.assertEqual(record["copied_from"], str(self.other / "10.1000_test.pdf"))
        self.assertTrue((self.other / "10.1000_test.pdf").exists())  # the other job keeps its own
        self.assertEqual(os.path.getmtime(self.other / "ledger.sqlite"), before)  # only read

    def test_a_pdf_with_no_record_of_its_source_is_not_copied(self):
        (self.other / "10.1000_test.json").unlink()
        outcome = self.downloader(
            [("repo.example.org/p.pdf", FakeResponse(200, self.pdf, {"Content-Type": "application/pdf"}))],
            [FetchOption("openalex", "https://repo.example.org/p.pdf")]).fetch(candidate())
        self.assertEqual((outcome.status, outcome.service, outcome.copied_from), (DOWNLOADED, "openalex", ""))

    def test_a_pdf_that_is_not_the_paper_is_not_copied(self):
        self.other_job("10.1000/test", DOWNLOADED, SOURCE)
        (self.other / "10.1000_test.pdf").write_bytes(make_pdf(title="Lithium plating on graphite anodes at low rates"))
        outcome = self.downloader(
            [("repo.example.org/p.pdf", FakeResponse(200, self.pdf, {"Content-Type": "application/pdf"}))],
            [FetchOption("openalex", "https://repo.example.org/p.pdf")]).fetch(candidate())
        self.assertEqual((outcome.status, outcome.copied_from), (DOWNLOADED, ""))


class KnownTests(Home):
    def test_the_other_jobs_and_databases_but_not_its_own(self):
        Ledger(str(Path(self.mine, "ledger.sqlite"))).close()
        self.assertEqual(ledger_folders(self.mine, self.home), [str(self.other)])
        own = self.home / "WebScraping" / "web_output_mine"
        local = self.home / "LocalExtraction" / "local_output"
        for folder, doi in ((own, "10.1000/own"), (local, "https://doi.org/10.1000/LOCAL")):
            os.makedirs(folder)
            (folder / "papers.csv").write_text(f"paper_id,filename,doi\nx.pdf,x.pdf,{doi}\n", encoding="utf-8")
        self.assertEqual(database_files(str(own), self.home), [str(local / "papers.csv")])
        known = Elsewhere(self.mine, str(own), home=self.home)
        self.assertEqual(known.extracted_by("10.1000/local"), [os.path.join("LocalExtraction", "local_output")])
        self.assertEqual(known.of("10.1000/own"), [])  # its own database is not "elsewhere"
        self.assertEqual(known.of("10.1000/test")[0].status, DOWNLOADED)

    def test_a_job_file_whose_folder_is_elsewhere_is_read_too(self):
        far = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, far, True)
        ledger = Ledger(str(far / "ledger.sqlite"))
        ledger.add(Candidate(key="10.1000/far", doi="10.1000/far", title="t", status=EXTRACTED, decision="yes"))
        ledger.close()
        os.makedirs(self.home / "configs")
        (self.home / "configs" / "far.yaml").write_text(f"fetch:\n  folder: {far}\n", encoding="utf-8")
        self.assertEqual(Elsewhere(self.mine, home=self.home).extracted_by("10.1000/far"), [str(far)])


class HarvestTests(Home):
    def setUp(self):
        super().setUp()
        patch = mock.patch("WebScraping.averageScrap.elsewhere._home", return_value=self.home)
        patch.start()
        self.addCleanup(patch.stop)
        self.session = FakeSession([("repo.example.org", FakeResponse(200, self.pdf, {"Content-Type": "application/pdf"}))])
        job = Job(name="mine", fetch=FetchConfig(folder=self.mine, sources=["openalex"], workers=1))
        self.harvest = Harvest(job, str(self.home / "WebScraping" / "web_output_mine"), client=client_for(self.session))
        self.addCleanup(self.harvest.ledger.close)

    def test_the_download_copies_what_another_job_has_and_says_so(self):
        self.harvest.job.fetch.xml = False  # asked of Europe PMC whatever the PDF's source
        self.harvest.ledger.add(candidate(status=APPROVED, decision="yes",
                                          oa_urls=["https://repo.example.org/p.pdf"]))
        with mock.patch.object(self.harvest.client, "pause"), self.assertLogs(level="INFO") as said:
            results = self.harvest.fetch()
        self.assertEqual(results[DOWNLOADED], 1)
        self.assertEqual(self.session.calls, [])
        log = "\n".join(said.output)
        self.assertIn("1 of the papers to fetch are in the folder of another job", log)
        self.assertIn("copied from", log)
        self.assertEqual(self.harvest.ledger.get("10.1000/test").source_used, "unpaywall")

    def test_a_paper_extracted_but_gone_from_the_database_is_not_extracted_any_more(self):
        for key in ("10.1000/kept", "10.1000/lost"):
            name = key.replace("/", "_") + ".pdf"
            self.harvest.ledger.add(Candidate(key=key, doi=key, title="t", status=EXTRACTED_STATUS, decision="yes",
                                              file=name))
        Path(self.mine, "10.1000_kept.pdf").write_bytes(self.pdf)  # its PDF is there; that of the other is deleted
        with self.assertLogs(level="INFO") as said:
            self.harvest._mark_extracted()  # the database (web_output_mine) was deleted
            self.harvest.deleted_pdfs()
        self.assertEqual(self.harvest.ledger.get("10.1000/kept").status, DOWNLOADED)  # extracted again
        self.assertEqual(self.harvest.ledger.get("10.1000/lost").status, APPROVED)  # downloaded again
        self.assertIn("2 paper(s) marked extracted are not in the database", "\n".join(said.output))


if __name__ == "__main__":
    unittest.main()
