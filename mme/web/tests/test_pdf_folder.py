# mme/web/tests/test_pdf_folder.py
"""The downloaded PDFs are in the folder "downloaded papers" of the papers folder; those of an earlier version move there."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction import filestatus
from mme.web.averageScrap import pdf_folder
from mme.web.averageScrap.harvest import Harvest
from mme.web.averageScrap.job import Job
from mme.web.averageScrap.ledger import DOWNLOADED, YES, Candidate, Ledger

RECORD = json.dumps({"sha256": "x", "source_service": "osti"})


class PdfFolderTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.folder = self.root / "papers_x"
        (self.folder / "by_hand").mkdir(parents=True)
        self.pdfs = self.folder / "downloaded papers"

    def put(self, name, text="%PDF-1.4", folder=None):
        path = (folder or self.folder) / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def names(self, folder):
        return sorted(p.name for p in folder.iterdir())

    def test_only_the_pdfs_and_what_goes_with_them_move(self):
        for name in ("10.1_a.pdf", "10.1_b.PDF"):
            self.put(name)
        for name in ("10.1_a.json", "10.1_deleted.json"):
            self.put(name, RECORD)
        self.put("10.1_a.xml", "<article/>")
        self.put("mine.json", '{"notes": 1}')
        for name in ("candidates.csv", "download_log.csv", "ledger.sqlite", "by_hand/saved.pdf"):
            self.put(name)
        self.assertEqual(pdf_folder.gather(str(self.folder)), 2)
        self.assertEqual(self.names(self.pdfs), ["10.1_a.json", "10.1_a.pdf", "10.1_a.xml", "10.1_b.PDF", "10.1_deleted.json"])
        self.assertEqual(self.names(self.folder), ["by_hand", "candidates.csv", "download_log.csv", "downloaded papers",
                                                   "ledger.sqlite", "mine.json"])
        self.assertTrue((self.folder / "by_hand" / "saved.pdf").exists())
        self.assertEqual(pdf_folder.gather(str(self.folder)), 0)

    def test_nothing_is_written_over(self):
        self.put("a.pdf", "%PDF new")
        self.put("a.json", RECORD)
        self.put("a.pdf", "%PDF old", self.pdfs)
        with self.assertLogs(level="WARNING"):
            self.assertEqual(pdf_folder.gather(str(self.folder)), 0)
        self.assertEqual((self.pdfs / "a.pdf").read_text(), "%PDF old")
        self.assertEqual(self.names(self.folder), ["a.json", "a.pdf", "by_hand", "downloaded papers"])

    def test_a_pdf_that_cannot_be_moved_is_found_where_it_is(self):
        path = self.put("a.pdf")
        with mock.patch.object(pdf_folder.safefile, "replace", side_effect=PermissionError("open")), self.assertLogs(level="WARNING"):
            self.assertEqual(pdf_folder.gather(str(self.folder)), 0)
        self.assertEqual(pdf_folder.pdf_at(str(self.folder), "a.pdf"), str(path))
        self.assertEqual(pdf_folder.pdf_at(str(self.folder), "b.pdf"), str(self.pdfs / "b.pdf"))

    def test_a_job_of_an_earlier_version_keeps_its_papers(self):
        """Opened again: its PDFs move, are not downloaded again, and the extraction's record says where they are."""
        output = self.root / "web_output_x"
        output.mkdir()
        old = self.put("10.1_a.pdf")
        self.put("10.1_a.json", RECORD)
        status = filestatus.ExtractionStatus(str(output), str(self.folder))
        status.copy("10.1_a.pdf", str(old), "the same file as another")
        status.save()
        job = Job(name="x")
        job.fetch.folder = str(self.folder)
        ledger = Ledger(str(self.folder / "ledger.sqlite"))
        self.addCleanup(ledger.close)
        ledger.add(Candidate(key="10.1/a", doi="10.1/a", status=DOWNLOADED, decision=YES, file="10.1_a.pdf"))
        harvest = Harvest(job, str(output), client=mock.Mock(), ledger=ledger)
        self.assertEqual(harvest.pdfs, str(self.pdfs))
        self.assertTrue((self.pdfs / "10.1_a.pdf").exists())
        self.assertEqual(filestatus.read(str(output))[0]["path"], os.path.abspath(self.pdfs / "10.1_a.pdf"))
        self.assertEqual(harvest.deleted_pdfs(), 0)
        self.assertEqual(ledger.get("10.1/a").status, DOWNLOADED)


if __name__ == "__main__":
    unittest.main()
