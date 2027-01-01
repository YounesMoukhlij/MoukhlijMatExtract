# mme/web/tests/test_fulltext_xml.py
"""The publisher's XML from Europe PMC: saved beside the PDF, asked once, and only what holds the article."""

import json
import os
import tempfile
import unittest

from mme.extraction.tests.test_fulltext import article
from mme.web.averageScrap import fulltext_xml
from mme.web.averageScrap.http import PoliteClient
from mme.web.averageScrap.job import Job, dump_job, load_job
from mme.web.tests.test_web import FakeResponse, FakeSession


def found(*papers):
    return FakeResponse(json_data={"resultList": {"result": [
        {"doi": doi, "pmcid": pmcid, "isOpenAccess": is_open, "license": "cc by", "title": "T."} for doi, pmcid, is_open in papers]}})


class Fetching(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name
        self.pdfs = os.path.join(self.dir, "downloaded papers")
        os.makedirs(self.pdfs)

    def fetch(self, routes, papers, **options):
        self.session = FakeSession(routes)
        return fulltext_xml.fetch(PoliteClient(session=self.session, sleep=lambda s: None), self.dir, papers, **options)

    def there(self, name):
        return os.path.exists(os.path.join(self.pdfs, name))

    def test_saved_beside_the_pdf_and_asked_once(self):
        open(os.path.join(self.pdfs, "a.pdf"), "wb").close()
        routes = [("PMC1/fullTextXML", FakeResponse(body=article())), ("/search", found(("10.1/A", "PMC1", "Y"), ("10.1/b", "PMC2", "N")))]
        papers = {"a.pdf": "10.1/a", "b.pdf": "10.1/b"}
        self.assertEqual(self.fetch(routes, papers), 1)
        self.assertTrue(self.there("a.xml"))
        self.assertFalse(self.there("a.json"))  # the PDF's own record is not made up
        self.assertFalse(self.there("b.xml"))
        self.assertEqual(self.fetch(routes, papers), 0)
        self.assertEqual(self.session.calls, [])

    def test_a_deleted_xml_is_fetched_again(self):
        routes = [("fullTextXML", FakeResponse(body=article())), ("/search", found(("10.1/a", "PMC1", "Y")))]
        self.fetch(routes, {"a.pdf": "10.1/a"})
        with open(os.path.join(self.pdfs, "a.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["doi"], "10.1/a")  # no PDF: where the XML came from is recorded
        os.remove(os.path.join(self.pdfs, "a.xml"))
        self.assertEqual(self.fetch(routes, {"a.pdf": "10.1/a"}), 1)

    def test_a_file_without_the_article_is_not_saved(self):
        for body in ("", "<article><body/></article>"):
            routes = [("fullTextXML", FakeResponse(body=body)), ("/search", found(("10.1/a", "PMC1", "Y")))]
            self.assertEqual(self.fetch(routes, {"a.pdf": "10.1/a"}), 0)
            self.assertFalse(self.there("a.xml"))

    def test_no_answer_is_not_an_answer(self):
        said = []
        self.fetch([("/search", FakeResponse(404))], {"a.pdf": "10.1/a"}, say=said.append)
        self.assertIn("did not answer for 1 paper", said[-1])
        self.assertEqual(fulltext_xml.read_status(self.dir), {})

    def test_turned_off_during_the_download(self):
        self.fetch([], {"a.pdf": "10.1/a"}, wanted=lambda: False)
        self.assertEqual(self.session.calls, [])

    def test_stopped(self):
        from mme.extraction import runcontrol
        control = runcontrol.RunControl()
        routes = [("fullTextXML", FakeResponse(body=article())),
                  ("/search", lambda *a: control.set() or found(("10.1/a", "PMC1", "Y")))]
        self.assertEqual(self.fetch(routes, {"a.pdf": "10.1/a"}, stop_event=control), 0)
        self.assertFalse(self.there("a.xml"))

    def test_the_papers_the_download_asks_about(self):
        from pathlib import Path
        from unittest import mock
        from mme.web.averageScrap.harvest import Harvest
        from mme.web.averageScrap.ledger import Ledger
        folder, out = Path(self.dir, "papers"), Path(self.dir, "out")
        pdfs = folder / "downloaded papers"
        pdfs.mkdir(parents=True), out.mkdir()
        (pdfs / "here.pdf").touch(), (pdfs / "checked.pdf").touch()
        (out / "papers.csv").write_text("paper_id,filename,doi\nhere.pdf,here.pdf,10.1/here\ngone.pdf,gone.pdf,10.1/gone\n"
                                        "checked.pdf,checked.pdf,10.1/checked\n", encoding="utf-8")
        harvest = Harvest.__new__(Harvest)
        harvest.job, harvest.ledger = Job(), Ledger(str(folder / "ledger.db"))
        self.addCleanup(harvest.ledger.close)
        harvest.folder, harvest.output_dir, harvest.client, harvest.on_notice = str(folder), str(out), None, None
        with mock.patch.object(fulltext_xml, "fetch", return_value=0) as asked, \
                mock.patch("mme.extraction.fulltext.checked_by_hand", return_value={"checked.pdf"}):
            harvest.fetch_xml()
            self.assertEqual(asked.call_args.args[2], {"here.pdf": "10.1/here"})
            harvest.job.fetch.xml_database = True
            harvest.fetch_xml()
            self.assertEqual(set(asked.call_args.args[2]), {"here.pdf", "gone.pdf"})
            harvest.job.fetch.xml = False
            asked.reset_mock()
            harvest.fetch_xml()
            asked.assert_not_called()

    def test_the_settings_are_kept_in_the_job_file(self):
        job = Job()
        self.assertEqual((job.fetch.xml, job.fetch.xml_database), (True, False))
        job.fetch.xml, job.fetch.xml_database = False, True
        path = os.path.join(self.dir, "job.yaml")
        job.search.queries = ["garnet"]
        with open(path, "w", encoding="utf-8") as f:
            f.write(dump_job(job))
        again = load_job(path)
        self.assertEqual((again.fetch.xml, again.fetch.xml_database), (False, True))
        with open(path, "w", encoding="utf-8") as f:
            f.write(dump_job(job).replace("xml: false", "xml: maybe"))
        with self.assertRaises(ValueError):
            load_job(path)


if __name__ == "__main__":
    unittest.main()
