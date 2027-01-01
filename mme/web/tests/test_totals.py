# mme/web/tests/test_totals.py
"""The Summary of a web job: how many papers were downloaded, are damaged, must be downloaded by hand, were missed, wait
or are still to download — then the extraction of what was downloaded. Each paper counted once; offline."""

import os
import shutil
import tempfile
import unittest

from mme.extraction import filestatus
from mme.extraction import totals as local
from mme.extraction.parser import DamagedPDF
from mme.web.averageScrap import by_hand, totals
from mme.web.averageScrap.ledger import APPROVED, CLOSED, DOWNLOADED, EXTRACTED, FAILED, Candidate, Ledger
from mme.web.averageScrap.pdf_folder import pdf_folder


class WebTotalsTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.folder, self.out = os.path.join(self.root, "papers"), os.path.join(self.root, "out")
        pdfs = pdf_folder(self.folder)
        os.makedirs(pdfs)
        self.ledger = Ledger(os.path.join(self.folder, "ledger.sqlite"))
        self.addCleanup(self.ledger.close)
        papers = (("10.1/got", DOWNLOADED, "10.1_got.pdf", ""),
                  ("10.1/done", EXTRACTED, "10.1_done.pdf", ""),
                  ("10.1/bad", DOWNLOADED, "10.1_bad.pdf", ""),
                  ("10.1/shut", FAILED, "", "publisher: HTTP 403"),                  # site refuses programs
                  ("10.1/paid", FAILED, "", "elsevier: HTTP 403 (not entitled)"),     # subscription needed
                  ("10.1/closed", CLOSED, "", "no open copy"),                         # no open copy
                  ("10.1/lost", FAILED, "", "no source had it"),                       # not found: tried again
                  ("10.1/busy", FAILED, "", "waiting: HTTP 429"),                      # waiting
                  ("10.1/next", APPROVED, "", ""))
        for key, status, name, error in papers:
            self.ledger.add(Candidate(key=key, doi=key, title=f"Paper {key[5:]}", status=status, decision="yes",
                                      file=name, error=error))
            if name:
                with open(os.path.join(pdfs, name), "wb") as f:
                    f.write(b"%PDF-1.4")
        status = filestatus.ExtractionStatus(self.out, pdfs)
        status.failed("10.1_bad.pdf", os.path.join(pdfs, "10.1_bad.pdf"), DamagedPDF("cut short"))
        status.save()

    def test_every_paper_is_counted_once_where_it_stands(self):
        downloads, extraction, values = totals.web_sections(self.folder, self.ledger, self.out)
        self.assertEqual((downloads.title, extraction.title, values.title),
                         ("Downloads", "Extraction", "Values in the database"))
        self.assertEqual(values.total, 0)  # nothing extracted into the database yet
        self.assertEqual({item.label: item.count for item in downloads.items},
                         {totals.DOWNLOADED: 2, totals.DAMAGED: 1, totals.BY_HAND: 3, totals.MISSED: 1,
                          totals.WAITING: 1, totals.TO_DOWNLOAD: 1})
        self.assertEqual(downloads.total, 9)
        hand = next(item for item in downloads.items if item.label == totals.BY_HAND)
        for reason in totals.HAND_REASONS:
            self.assertIn(reason.lower(), hand.note)
        self.assertIn("1 extracted since, 1 not yet", downloads.items[0].note)
        # The extraction: the damaged file read, the two others not yet; deleting it is what to do (no copy of one's own).
        self.assertEqual(extraction.count(local.DAMAGED), 1)
        self.assertEqual(extraction.count(local.NOT_READ), 2)
        self.assertIn("3 · Download", next(i for i in extraction.items if i.label == local.DAMAGED).note)

    def test_the_pdfs_waiting_in_the_by_hand_folder_are_said(self):
        with open(os.path.join(by_hand.inbox(self.folder), "saved.pdf"), "wb") as f:
            f.write(b"%PDF-1.4")
        downloads = totals.web_sections(self.folder, self.ledger, self.out)
        hand = next(item for item in downloads[0].items if item.label == totals.BY_HAND)
        self.assertIn("1 PDF(s) already wait in the by_hand folder", hand.note)


if __name__ == "__main__":
    unittest.main()
