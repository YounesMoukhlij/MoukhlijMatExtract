"""The papers the accuracy is measured on: the scientific articles about batteries (subject.py)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from mme.evaluation import sheet, steps, subject
from mme.evaluation.tests.test_evaluation import _write_database
from mme.web.averageScrap.ledger import Candidate, Ledger


class RuleTests(unittest.TestCase):
    def test_titles_about_batteries(self):
        for title in ("Garnet-type LLZO electrolytes: interfaces", "Fast Li-Ion Conductors with High Conductivities",
                      "Elastic Properties of the Solid Electrolyte Li 7 La 3 Zr 2 O 12", "Ionic Conductivity of Lithium Phosphides",
                      "Kinetically Stabilized Cation Arrangement in Li3YCl6 Superionic Conductor", "Dendrite-free Zn anodes for Zn-ion batteries",
                      "Cation migration in layered oxide cathodes for sodium-ion batteries", "Electrical properties of LLTO thick films",
                      "Preventing Li Metal Penetration through Solid Electrolytes"):
            self.assertTrue(subject.about_batteries(title), title)

    def test_titles_of_other_fields(self):
        for title in ("ABOUT UZBEKISTAN CHILDREN'S GAME FOLKLORE", "A survey on deepfake detection through deep learning",
                      "Cathode flow velocity oscillations in impedance spectroscopy of PEM fuel cells",
                      "Enhanced CO Response of NASICON-based Gas Sensors", "Hydrogen Diffusion in Clinopyroxene",
                      "Oxide ion conductivity of a ceria solid electrolyte", 
                      "The Archaeal Na+/Ca2+ Exchanger as a Model of Ion Transport", "Sodium intake and renal function"):
            self.assertFalse(subject.about_batteries(title), title)

    def test_the_abstract_counts_when_it_says_so_twice(self):
        title = "Origin of the non-Arrhenius behaviour of an antiperovskite"
        self.assertFalse(subject.about_batteries(title, "Such solids could be of use in batteries, sensors and glass."))
        self.assertTrue(subject.about_batteries(title, "Sodium batteries need better solids. In sodium-ion conductors, …"))

    def test_only_scientific_articles(self):
        self.assertTrue(subject.an_article("A title", "10.1016/j.a", "article"))
        self.assertTrue(subject.an_article("A title", "", ""))  # not known: the title and the DOI decide
        for title, doi, kind in (("A title", "", "report"), ("A title", "", "dissertation"), ("A title", "10.5281/zenodo.1", "article"),
                                 ("Corrigendum to “A title”", "", "article"), ("Correction: A title", "", "article")):
            self.assertFalse(subject.an_article(title, doi, kind), (title, doi, kind))


class DrawTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.db, self.papers = self.home / "web_output", self.home / "papers"
        _write_database(self.db)
        self.papers.mkdir()
        ledger = Ledger(str(self.papers / "ledger.sqlite"))
        for n, title, kind in ((1, "Lithium batteries", "article"), (2, "Children's games", "article"),
                               (3, "Sodium-ion conductors", "report"), (4, "Solid-state batteries", "review")):
            ledger.add(Candidate(key=f"10.1/p{n}", doi=f"10.1/p{n}", title=title, work_type=kind))
        ledger.close()  # Windows deletes no file that is open
        self.job = mock.Mock()
        self.job.fetch.folder = "papers"

    def _drawn(self, job, **options):
        book = self.home / "a.xlsx"
        with mock.patch.object(steps, "PROJECT_HOME", self.home), mock.patch.object(steps, "_job_of", return_value=job):
            counts = steps.make_sheet([self.db], book, papers=10, existing=steps.DELETE, download=False, **options)
        return pd.read_excel(book, sheet_name="Papers", dtype=str)["paper_id"].tolist(), counts

    def test_only_battery_articles_are_drawn_with_or_without_values(self):
        drawn, counts = self._drawn(self.job)
        self.assertEqual(drawn, ["p1.pdf", "p4.pdf"])  # p4 has no value extracted: drawn all the same
        self.assertEqual(counts["off_subject"], 2)
        about = dict(pd.read_excel(self.home / "a.xlsx", sheet_name="About", header=None, dtype=str).values)
        self.assertIn("2 other papers", about["subject"])

    def test_any_subject_and_ones_own_pdfs_are_not_sorted(self):
        self.assertEqual(len(self._drawn(self.job, any_subject=True)[0]), 4)
        self.assertEqual(len(self._drawn(None)[0]), 4)

    def test_no_battery_article_says_so(self):
        with self.assertRaisesRegex(sheet.NoPaperToDraw, "about batteries"):
            sheet.make([self.db], self.home / "none.xlsx", count=2, seed=1, version="test", subject_of=lambda *_: set())


if __name__ == "__main__":
    unittest.main()
