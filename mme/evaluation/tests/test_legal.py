# mme/evaluation/tests/test_legal.py
"""Where each paper's copy came from: only a copy a legal source gave (or the user's own PDF) counts as legal, a
shadow library never does, and a legal copy downloaded again replaces a shadow one. Which licences let a paper's
own words be shared."""

import shutil
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from mme.evaluation import legal


def _database(folder: Path) -> Path:
    folder.mkdir(parents=True)
    pd.DataFrame([{"paper_id": "open.pdf", "title": "Open", "license": "cc-by", "doi": "10.1/open", "source_service": "pmc"},
                  {"paper_id": "closed.pdf", "title": "Closed", "license": "no open license (closed access)",
                   "doi": "10.1/closed", "source_service": "elsevier"},
                  {"paper_id": "nd.pdf", "title": "ND", "license": "cc-by-nc-nd", "doi": "10.1/nd",
                   "source_service": "unpaywall"}]).to_csv(folder / "papers.csv", index=False)
    return folder


class LegalTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.db = _database(self.base / "web_output")
        self.log = self.base / "scrape_log.csv"
        pd.DataFrame([{"doi": "10.1/nd", "title": "ND", "result": "saved", "source": "Sci-Hub", "file": "nd.pdf",
                       "tried_at": "2026"}]).to_csv(self.log, index=False)

    def test_licenses(self):
        for text in ("cc-by", "CC-BY-4.0", "cc0", "public-domain"):
            self.assertTrue(legal.shareable(text), text)
        for text in ("cc-by-nc", "cc-by-nc-nd", "cc-by-sa", "other-oa", "no open license (closed access)", ""):
            self.assertFalse(legal.shareable(text), text)
        self.assertEqual(legal.licenses_of([self.db])["open.pdf"], ("cc-by", "Open"))

    def test_only_legally_obtained_copies_count(self):
        papers = pd.read_csv(self.db / "papers.csv", dtype=str)
        papers.loc[papers.paper_id.isin(["closed.pdf", "nd.pdf"]), "source_service"] = "a file of this computer"
        papers.to_csv(self.db / "papers.csv", index=False)
        origins = legal.origins_of([self.db], self.log)
        self.assertEqual(origins["open.pdf"], (True, "downloaded from pmc"))
        self.assertEqual(origins["closed.pdf"], (False, "no record of where the copy came from"))
        self.assertEqual(origins["nd.pdf"], (False, "a copy from a shadow library (Sci-Hub)"))
        # the user's own PDFs (part 1) count, unless a log says they came from a shadow library
        own = self.base / "local_output"
        shutil.copytree(self.db, own)
        origins = legal.origins_of([own], self.log)
        self.assertEqual(origins["closed.pdf"], (True, "the user's own copy"))
        self.assertFalse(origins["nd.pdf"][0])

    def test_a_legal_copy_downloaded_again_replaces_the_shadow_one(self):
        # The earlier tool's log says Sci-Hub, but the copy extracted now was downloaded from Unpaywall.
        self.assertEqual(legal.origins_of([self.db], self.log)["nd.pdf"], (True, "downloaded from unpaywall"))
        # a service that is itself a shadow library is never taken for a legal one
        papers = pd.read_csv(self.db / "papers.csv", dtype=str)
        papers.loc[papers.paper_id == "open.pdf", "source_service"] = "libgen"
        papers.to_csv(self.db / "papers.csv", index=False)
        self.assertFalse(legal.origins_of([self.db], self.log)["open.pdf"][0])


if __name__ == "__main__":
    unittest.main()
