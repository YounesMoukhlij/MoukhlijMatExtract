"""The PDFs behind a result: copied, downloaded again, or listed as not found."""

import csv
import hashlib
import tempfile
import unittest
from pathlib import Path

from mme.extraction.runcontrol import StepStopped
from mme.web.averageScrap import source_pdfs as sp
from mme.web.averageScrap.fetch import Outcome
from mme.web.averageScrap.ledger import CLOSED, DOWNLOADED, Candidate, Ledger


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class SourcePdfs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.db, self.papers, self.out = self.base / "db", self.base / "papers", self.base / "db" / "source_pdfs"
        self.papers.mkdir()
        (self.papers / "a.pdf").write_bytes(b"%PDF a")
        sha = hashlib.sha256(b"%PDF a").hexdigest()
        _write(self.db / "papers.csv", [
            {"paper_id": f"{n}.pdf", "filename": f"{n}.pdf", "title": f"Paper {n}", "doi": f"10.1/{n}", "publication_year": "2020",
             "openalex_id": "NONE", "file_sha256": sha, "source_service": "arxiv", "source_url": ""} for n in "abcd"])
        self.list = self.base / "values.csv"
        _write(self.list, [{"rank": r, "material": m, "paper_id": p} for r, m, p in
                           (("1", "LLZO", "a.pdf"), ("2", "LATP", "b.pdf"), ("2", "LAGP", "b.pdf"), ("3", "LGPS", "c.pdf"),
                            ("", "x", "d.pdf"))])
        self.asked = []

    def fetch(self, candidate: Candidate) -> Outcome:
        self.asked.append(candidate)
        if candidate.doi != "10.1/b":
            return Outcome(candidate.key, CLOSED, error="no open copy")
        (self.out / "10.1_b.pdf").write_bytes(b"%PDF b, another version")
        return Outcome(candidate.key, DOWNLOADED, file="10.1_b.pdf", service="unpaywall")

    def collect(self, top=None):
        return sp.collect(sp.wanted(self.list, top), self.db, self.papers, self.out, self.fetch)

    def test_the_papers_of_the_best_materials(self):
        self.assertEqual(list(sp.wanted(self.list, 2)), ["a.pdf", "b.pdf"])
        self.assertEqual(sp.wanted(self.list, 2)["b.pdf"], {"rank": "2", "materials": "LATP; LAGP"})
        self.assertEqual(len(sp.wanted(self.list)), 4)

    def test_copied_downloaded_again_or_not_found(self):
        report = self.collect(3)
        self.assertEqual([(r["paper_id"], r["result"], r["same_file"]) for r in report],
                         [("a.pdf", sp.COPIED, "yes"), ("b.pdf", sp.AGAIN, "no"), ("c.pdf", sp.MISSING, "")])
        self.assertEqual(report[2]["address"], "https://doi.org/10.1/c")
        self.assertEqual((self.out / "a.pdf").read_bytes(), b"%PDF a")
        self.assertTrue((self.papers / "a.pdf").exists())
        text = sp.said(report, self.out)
        self.assertIn("1 copied, 1 downloaded again, 1 not found", text)
        self.assertIn("another version", text)

    def test_a_second_run_only_asks_what_is_missing_and_keeps_the_earlier_lines(self):
        self.collect(3)
        self.asked.clear()
        again = self.collect(2)
        self.assertEqual([r["result"] for r in again], [sp.KEPT, sp.KEPT])
        self.assertEqual(self.asked, [])
        with open(self.out / sp.REPORT, encoding="utf-8-sig", newline="") as f:
            self.assertEqual([r["paper_id"] for r in csv.DictReader(f)], ["a.pdf", "b.pdf", "c.pdf"])

    def test_the_open_copies_the_job_knows_are_used_and_its_list_is_not_changed(self):
        ledger = Ledger(str(self.papers / "ledger.sqlite"))
        self.addCleanup(ledger.close)  # before the folder goes: Windows does not delete a file that is open
        ledger.add(Candidate(key="10.1/b", doi="10.1/B", title="Paper b", oa_urls=["https://repo.org/b.pdf"]))
        before = ledger.get("10.1/b")
        self.collect(2)
        self.assertEqual(self.asked[0].oa_urls, ["https://repo.org/b.pdf"])
        self.assertEqual(ledger.get("10.1/b"), before)

    def test_several_at_a_time_give_the_same_report(self):
        alone = self.collect()
        (self.out / sp.REPORT).unlink()
        for pdf in self.out.glob("*.pdf"):
            pdf.unlink()
        told = []
        together = sp.collect(sp.wanted(self.list), self.db, self.papers, self.out, self.fetch, 4, lambda *n: told.append(n))
        self.assertEqual(together, alone)
        self.assertEqual(sorted(told), [(n, 4) for n in range(1, 5)])

    def test_stopped_what_is_done_is_kept(self):
        def stopped(candidate):
            if candidate.doi == "10.1/c":
                raise StepStopped()
            return self.fetch(candidate)
        with self.assertRaises(StepStopped):
            sp.collect(sp.wanted(self.list), self.db, self.papers, self.out, stopped)
        with open(self.out / sp.REPORT, encoding="utf-8-sig", newline="") as f:
            self.assertEqual([r["paper_id"] for r in csv.DictReader(f)][:2], ["a.pdf", "b.pdf"])

    def test_the_job_of_a_database(self):
        configs = self.base / "configs" / "electrolyte"
        configs.mkdir(parents=True)
        shipped = Path(__file__).resolve().parents[3] / "resources" / "configs" / "electrolyte" / "garnet_nasicon.yaml"
        (configs / "garnet_nasicon.yaml").write_text(shipped.read_text(encoding="utf-8"), encoding="utf-8")
        job = sp.job_of(self.base / "WebScraping" / "web_output_garnet_nasicon", self.base)
        self.assertTrue(job.fetch.folder.endswith("papers_garnet_nasicon"))
        self.assertIsNone(sp.job_of(self.base / "elsewhere", self.base))

    def test_a_list_that_cannot_be_used_is_said(self):
        _write(self.list, [{"material": "LLZO"}])
        with self.assertRaisesRegex(sp.NoList, "no paper_id column"):
            sp.wanted(self.list)
        _write(self.list, [{"paper_id": "a.pdf"}])
        with self.assertRaisesRegex(sp.NoList, "no rank column"):
            sp.wanted(self.list, 5)
        with self.assertRaisesRegex(sp.NoList, "cannot be read"):
            sp.wanted(self.base / "none.csv")


if __name__ == "__main__":
    unittest.main()
