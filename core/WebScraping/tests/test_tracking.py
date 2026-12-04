# WebScraping/tests/test_tracking.py
"""The Tracking source of a web job: every download of the log on the timeline, where each paper stands now (from the
ledger), the download runs, and the extractions with the titles the sources gave."""

import os
import shutil
import tempfile
import unittest

from LocalExtraction import filestatus
from LocalExtraction.parser import DamagedPDF
from LocalExtraction.tracking import DOWNLOAD, DOWNLOADS, EXTRACTION, TIMELINE
from WebScraping.averageScrap import download_log
from WebScraping.averageScrap.ledger import APPROVED, DOWNLOADED, EXTRACTED, FAILED, Candidate, Ledger
from WebScraping.averageScrap.tracking import web_source


class WebTrackingTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.folder, self.out = os.path.join(self.root, "papers"), os.path.join(self.root, "out")
        os.makedirs(self.folder)
        self.ledger = Ledger(os.path.join(self.folder, "ledger.sqlite"))
        self.addCleanup(self.ledger.close)
        papers = (("10.1/got", DOWNLOADED, "10.1_got.pdf"), ("10.1/done", EXTRACTED, "10.1_done.pdf"),
                  ("10.1/shut", FAILED, ""), ("10.1/next", APPROVED, ""))
        for key, status, name in papers:
            self.ledger.add(Candidate(key=key, doi=key, title=f"Paper {key[5:]}", status=status, decision="yes",
                                      file=name, error="publisher: HTTP 403" if status == FAILED else ""))
            if name:
                with open(os.path.join(self.folder, name), "wb") as f:
                    f.write(b"%PDF-1.4")
        for when, key in (("2026-12-03 10:00:05", "10.1/got"), ("2026-12-03 10:00:09", "10.1/shut")):
            row = download_log.entry(self.ledger.get(key), "2026-12-03 10:00:00")
            row["time"] = when
            download_log.add(self.folder, row)
        status = filestatus.ExtractionStatus(self.out, self.folder)
        status.failed("10.1_got.pdf", os.path.join(self.folder, "10.1_got.pdf"), DamagedPDF("cut short"))
        status.save()

    def test_downloads_extractions_and_runs_of_a_job(self):
        source = web_source("t", self.folder, self.ledger, self.out)
        snapshot = source.read()
        self.assertEqual([(e.stage, e.result) for e in snapshot.events][-2:],
                         [(DOWNLOAD, "not downloaded"), (DOWNLOAD, "downloaded")])  # newest first
        extraction = next(e for e in snapshot.events if e.stage == EXTRACTION)
        self.assertEqual((extraction.result, extraction.article), ("damaged", "Paper got"))  # the source's title
        self.assertEqual({row["key"]: row["status"] for row in snapshot.downloads},
                         {"10.1/got": "damaged", "10.1/done": "extracted", "10.1/shut": "not downloaded",
                          "10.1/next": "to download"})
        got = next(row for row in snapshot.downloads if row["key"] == "10.1/got")
        self.assertEqual(got["path"], os.path.join(self.folder, "10.1_got.pdf"))
        (run,) = [r for r in snapshot.runs if r["part"] == "Download"]
        self.assertEqual((run["started"], run["duration"]), ("2026-12-03 10:00:00", "9 s"))
        self.assertIn("2 paper(s) tried · 1 downloaded · 1 not downloaded", run["summary"])
        self.assertIn(os.path.join(self.folder, "ledger.sqlite"), source.watched)
        self.assertEqual(source.files[TIMELINE], download_log.path_of(self.folder))

    def test_the_cards_of_the_downloads_tab(self):
        from LocalExtraction.gui.tracking import groups, lines
        tabs = lines(web_source("t", self.folder, self.ledger, self.out).read())
        count = {g.label: sum(1 for line in tabs[DOWNLOADS] if g.keep(line)) for g in groups(DOWNLOADS, True)}
        self.assertEqual((count["All"], count["Damaged"], count["Extracted"], count["Not downloaded"],
                          count["To download"]), (4, 1, 1, 1, 1))


if __name__ == "__main__":
    unittest.main()
