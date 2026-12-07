# Classification/tests/test_link.py
"""The classification linked to the parts after it: 4 · Ranking and 5 · ML datasets take the families it gave each
material (material_links.csv), and say when there is no classification yet or when a database changed after it."""

from __future__ import annotations

import csv
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from Classification.database import classify, read, write
from Classification.link import LINKS, MISSING, OK, STALE, Link, stamp
from Classification.tests.test_classification import NO_FAMILY, make_database


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # the web database names no structure: the classification gives the garnet its family from the local paper
        self.local = make_database(self.tmp / "LocalExtraction" / "local_output",
                                   [("A.pdf", "Li7La3Zr2O12", "cubic | garnet")], [("A.pdf", "Li7La3Zr2O12", 0.32)])
        self.web = make_database(self.tmp / "WebScraping" / "web_output",
                                 [("10.1_b.pdf", "Li7La3Zr2O12", "NONE"), ("10.1_b.pdf", "LiAlCl4", "NONE")],
                                 [("10.1_b.pdf", "Li7La3Zr2O12", 0.45), ("10.1_b.pdf", "LiAlCl4", 0.28)])
        self.out = self.tmp / "Classification"
        write(classify([read(self.local), read(self.web)]), self.out)
        self.link = Link(self.out)

    def test_each_material_of_each_database_has_its_classes(self):
        with open(self.out / LINKS, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 3)  # every (database, paper, material id) read
        garnet = self.link.of("web_output", "10.1_b.pdf", "MAT_1")
        self.assertEqual((garnet.crystal_structure, garnet.structure_family), ("garnet", "oxide"))
        self.assertEqual(self.link.of("local_output", "A.pdf", "MAT_1"), garnet)  # one material, one class
        self.assertEqual(self.link.of("web_output", "10.1_b.pdf", "MAT_2").crystal_structure, NO_FAMILY)
        self.assertIsNone(self.link.of("web_output", "10.1_b.pdf", "MAT_9"))
        self.assertEqual(len(self.link), 2)
        self.assertEqual(stamp(self.out), self.link.written)

    def test_it_says_whether_the_classes_are_up_to_date(self):
        level, text = self.link.status([self.local, self.web])
        self.assertEqual(level, OK)
        self.assertIn("2 materials", text)
        later = time.time() + 60  # the web database extracted again after the classification
        os.utime(self.web / "activation_energy.csv", (later, later))
        level, text = Link(self.out).status([self.local, self.web])
        self.assertEqual(level, STALE)
        self.assertIn("web_output", text)
        self.assertNotIn("local_output", text)
        other = make_database(self.tmp / "WebScraping" / "web_output_garnet", [("C.pdf", "Li6PS5Cl", "NONE")],
                              [("C.pdf", "Li6PS5Cl", 0.2)])  # never classified
        self.assertEqual(Link(self.out).stale([other]), ["web_output_garnet"])
        self.assertEqual(Link(self.tmp / "nowhere").status([self.web])[0], MISSING)
        self.assertIsNone(stamp(self.tmp / "nowhere"))

    def test_the_ranking_takes_the_families_of_the_classification(self):
        from SelectingTopMaterial.criteria import Criteria
        from SelectingTopMaterial.models import Filters
        from SelectingTopMaterial.selection import select_from

        def families(filters=None, classes=None):
            selection = select_from([self.web], Criteria.load(), root=self.tmp, filters=filters, classes=classes)
            return {m.material: {v.crystal_family for v in m.values} for m in selection.materials}

        self.assertEqual(set(map(frozenset, families().values())), {frozenset({""})})  # the database alone
        found = families(classes=self.link)
        self.assertEqual(found, {"Li7La3Zr2O12": {"garnet"}, "LiAlCl4": {NO_FAMILY}})
        self.assertEqual(set(families(Filters(crystal_family="garnet"), self.link)), {"Li7La3Zr2O12"})
        self.assertIn("garnet materials", Filters(crystal_family="garnet").describe())

    def test_a_dataset_of_a_database_takes_the_families_of_the_classification(self):
        from MLDataset import export
        family = export.Family("database:WebScraping/web_output", "WebScraping/web_output", "database", self.web)
        rows = {row["material_formula"]: row for row in export.read_rows(family, "Ea")}
        self.assertEqual((rows["Li7La3Zr2O12"]["crystal_structure"], rows["Li7La3Zr2O12"]["structure_family"]),
                         ("garnet", "oxide"))
        self.assertEqual(rows["LiAlCl4"]["crystal_structure"], NO_FAMILY)
        self.assertEqual(export.classification_status(family)[0], OK)
        (self.out / LINKS).unlink()
        self.assertEqual(export.read_rows(family, "Ea")[0].get("crystal_structure", ""), "")
        self.assertEqual(export.classification_status(family)[0], MISSING)


if __name__ == "__main__":
    unittest.main()
