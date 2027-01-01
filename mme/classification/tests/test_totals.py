# mme/classification/tests/test_totals.py
"""The Summary of 3 · Classification: the share of each family as a ring — a slice per family, the largest first, the
smaller ones summed up, the materials of no known crystal family grey and apart; the window draws the rings."""

from __future__ import annotations

import csv
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from mme.classification.classify import NO_FAMILY
from mme.classification.totals import CRYSTAL, OTHERS, OTHERS_GREY, SLICE_HUES, STRUCTURE, classification_sections, family_section
from mme.extraction.tests.test_gui import has_screen


def material(name, crystal, family, papers, ea=""):
    return {"material": name, "crystal_structure": crystal, "structure_family": family, "papers": papers,
            "Ea_min_eV": ea or "no activation energy reported"}


class CountTests(unittest.TestCase):
    def test_a_slice_per_family_largest_first_and_the_rest_apart(self):
        materials = ([material(f"G{i}", "garnet", "oxide", f"p{i}", "0.4") for i in range(5)]
                     + [material("N1", "NASICON", "oxide", "p1 | p9", "0.31"), material("N2", "NASICON", "oxide", "p2")]
                     + [material("H", NO_FAMILY, "halide", "p3", "0.25")])
        section = family_section(materials, "crystal_structure", CRYSTAL, "")
        self.assertTrue(section.donut)
        self.assertEqual([(i.label, i.count) for i in section.items],
                         [("garnet", 5), ("NASICON", 2), (NO_FAMILY.capitalize(), 1)])
        self.assertEqual(section.total, 8)
        self.assertEqual([i.colour for i in section.items], [SLICE_HUES[0], SLICE_HUES[1], "grey"])
        nasicon = section.items[1]
        self.assertIn("From 3 paper(s)", nasicon.note)  # p1, p2, p9: each paper once
        self.assertIn("lowest activation energy 0.31 eV (N1)", nasicon.note)

    def test_more_families_than_hues_are_summed_up(self):
        materials = [material(f"M{i}", f"family{i:02d}", "oxide", f"p{i}") for i in range(len(SLICE_HUES) + 3)]
        section = family_section(materials, "crystal_structure", CRYSTAL, "")
        self.assertEqual(len(section.items), len(SLICE_HUES) + 1)
        others = section.items[-1]
        self.assertEqual((others.label, others.count, others.colour), (OTHERS, 3, OTHERS_GREY))
        self.assertIn("3 smaller families", others.note)
        self.assertEqual(section.total, len(materials))  # every material in one slice

    def test_no_classification_yet(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        crystal, structure = classification_sections(folder)
        self.assertEqual((crystal.title, structure.title, crystal.total, structure.total), (CRYSTAL, STRUCTURE, 0, 0))


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from mme.classification.tests.test_window import make_database
        from mme.classification.gui import App
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)
        self.out = self.tmp / "classes"
        self.app = App(self.root, [make_database(self.tmp / "web_output")], self.out)
        self.app.classify()
        deadline = time.time() + 30
        while self.app.result.classified is None and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)

    def test_the_summary_draws_a_ring_per_axis(self):
        from mme.extraction.gui import totals as window_of
        name, count = self.app._summary()
        crystal, structure = count()
        with open(self.out / "all_materials.csv", encoding="utf-8-sig", newline="") as f:
            materials = list(csv.DictReader(f))
        self.assertEqual((crystal.total, structure.total), (len(materials), len(materials)))
        window = window_of.open_totals(self.root, "3 · Classification", self.app._summary)
        window.attributes("-alpha", 0.0)
        deadline = time.time() + 10
        while (window._busy or not window.sections) and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)
        rings = [child for card in window.area.inner.winfo_children() for child in card.winfo_children()[-1:]
                 for child in child.winfo_children() if child.winfo_class() == "Canvas"]
        self.assertEqual([ring.section.title for ring in rings], [CRYSTAL, STRUCTURE])
        slices = len(rings[1].find_withtag("slice"))
        shown = sum(1 for item in structure.items if item.count)
        self.assertEqual(slices, shown if shown > 1 else 0)  # one slice per family (a lone family: a whole ring)
        window.destroy()

    def test_the_button_sits_beside_the_statistics(self):
        from mme.extraction.gui.totals import BUTTON_TEXT
        texts, stack = [], [self.root]
        while stack:
            widget = stack.pop()
            stack.extend(widget.winfo_children())
            if widget.winfo_class() == "TButton":
                texts.append(str(widget.cget("text")))
        self.assertIn(BUTTON_TEXT, texts)


if __name__ == "__main__":
    unittest.main()
