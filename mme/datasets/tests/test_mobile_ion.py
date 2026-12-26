# mme/datasets/tests/test_mobile_ion.py
"""One dataset per mobile ion: by default each conducting ion of the family has a dataset of its own (its name ending in
_Li, _Na …), with its own values left out only; one ion when asked; a value no conducting ion carries in none; the
settings of earlier versions ("any") made per ion too. Or, when asked (all), one dataset of every ion."""

import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction.tests.test_gui import has_screen, tk
from mme.datasets import cli, export
from mme.datasets.export import Settings
from mme.datasets.tests.test_export import EA, ea, write


def ion(row, species):
    return {**row, "mobile_ion": species}


class PerIonTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        write(self.home / "Classification" / "by_property" / "crystal_structure" / "NASICON" / "all_values" / "activation_energy.csv", EA, [
            ion(ea("p1", "Li1.3Al0.3Ti1.7(PO4)3", "0.30"), "Li+"),
            ion(ea("p2", "LiZr2(PO4)3", "0.40"), "Li+"),
            ion(ea("p3", "Na3Zr2Si2PO12", "0.28"), "Na+"),
            ion(ea("p4", "Na3Zr2Si2PO12", "0.90", component="total"), "Na+"),  # another component: left out
            ion(ea("p5", "LiZr2(PO4)3", "0.10"), "electron")])              # no conducting ion: in no dataset
        self.settings = dict(family="NASICON", target="Ea", component="bulk", origin="experimental")

    def read(self, folder, name):
        with open(folder / name, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def test_each_ion_its_own_dataset(self):
        li, na = export.generate(Settings(**self.settings), self.home)
        self.assertEqual((li.name, na.name), ("NASICON_Ea_bulk_experimental_arrhenius_Li",
                                              "NASICON_Ea_bulk_experimental_arrhenius_Na"))
        self.assertEqual(sorted(r["material"] for r in self.read(li, "dataset.csv")), ["Li1.3Al0.3Ti1.7(PO4)3", "LiZr2(PO4)3"])
        self.assertEqual([r["material"] for r in self.read(na, "dataset.csv")], ["Na3Zr2Si2PO12"])
        self.assertEqual({r["mobile_ion"] for r in self.read(li, "values.csv")}, {"Li+"})
        # Its own values left out only: the Na+ total value is in the Na+ dataset's excluded.csv, not in the Li+ one.
        self.assertEqual([r["why"] for r in self.read(li, "excluded.csv")], [])
        self.assertEqual([r["paper_id"] for r in self.read(na, "excluded.csv")], ["p4"])
        self.assertEqual(json.loads((na / "settings.json").read_text(encoding="utf-8"))["mobile_ion"], "Na+")
        readme = (li / "README.md").read_text(encoding="utf-8")
        self.assertIn("Only the values of Li+: 2 values of other mobile ions are in their own datasets; 1 values carried "
                      "by no conducting ion", readme)

    def test_one_ion_when_asked_and_a_name_given(self):
        folders = export.generate(Settings(**self.settings, mobile_ion="Na+"), self.home)
        self.assertEqual([f.name for f in folders], ["NASICON_Ea_bulk_experimental_arrhenius_Na"])
        folders = export.generate(Settings(**self.settings, name="mine"), self.home)
        self.assertEqual([f.name for f in folders], ["mine_Li", "mine_Na"])
        folders = export.generate(Settings(**self.settings, mobile_ion="any"), self.home)  # earlier versions: per ion
        self.assertEqual(len(folders), 2)

    def add(self, *rows):
        path = self.home / "Classification" / "by_property" / "crystal_structure" / "NASICON" / "all_values" / "activation_energy.csv"
        with open(path, encoding="utf-8-sig", newline="") as f:
            write(path, EA, [*csv.DictReader(f), *rows])

    def test_all_the_ions_in_one_dataset(self):
        # A material with values of two ions, the same number for both, in one paper: two measurements, two rows.
        self.add(ion(ea("p6", "LiNaZr2(PO4)3", "0.35"), "Li+"), ion(ea("p6", "LiNaZr2(PO4)3", "0.35"), "na +"))
        folder, = export.generate(Settings(**self.settings, mobile_ion="all"), self.home)
        self.assertEqual(folder.name, "NASICON_Ea_bulk_experimental_arrhenius_all_ions")
        rows = self.read(folder, "dataset.csv")
        self.assertEqual([(r["material"], r["mobile_ion"], r["target"]) for r in rows], [
            ("Li1.3Al0.3Ti1.7(PO4)3", "Li+", "0.3"), ("LiNaZr2(PO4)3", "Li+", "0.35"), ("LiNaZr2(PO4)3", "Na+", "0.35"),
            ("LiZr2(PO4)3", "Li+", "0.4"), ("Na3Zr2Si2PO12", "Na+", "0.28")])
        # The per-ion datasets put together, each measurement with an id of its own.
        each = [r for one in export.generate(Settings(**self.settings), self.home) for r in self.read(one, "dataset.csv")]
        self.assertEqual(sorted(map(str, each)), sorted(map(str, rows)))
        self.assertEqual(len({r["measurement_id"] for r in self.read(folder, "values.csv")}), 5)
        self.assertEqual([r["paper_id"] for r in self.read(folder, "excluded.csv")], ["p4"])  # not the electron's
        readme = (folder / "README.md").read_text(encoding="utf-8")
        for words in ("| Li+ | 3 | 3 | 3 |", "| Na+ | 2 | 2 | 2 |", "one row per material and mobile ion",
                      "Only the values of every conducting ion: 1 values carried by no conducting ion"):
            self.assertIn(words, readme)
        saved = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["mobile_ion"], "all")
        self.assertEqual(export.written_counts(folder)["ion"], "all ions (Li+, Na+)")

    def test_the_values_a_material_needs_are_counted_per_ion(self):
        self.add(ion(ea("p6", "LiZr2(PO4)3", "0.55"), "Li+"), ion(ea("p7", "LiZr2(PO4)3", "0.25"), "Na+"))
        folder, = export.generate(Settings(**self.settings, mobile_ion="all", min_values=2), self.home)
        self.assertEqual([(r["material"], r["mobile_ion"], r["n_values"]) for r in self.read(folder, "dataset.csv")],
                         [("LiZr2(PO4)3", "Li+", "2")])

    def electronic(self):
        """Electronic conductivities: one repeated in its paper, one whose species the database does not say."""
        columns = [c if c != "activation_energy_eV" else "electronic_conductivity_S_cm" for c in EA]
        write(self.home / "Classification" / "by_property" / "crystal_structure" / "NASICON" / "all_values" / "electronic_conductivity.csv", columns,
              [{**ion(ea(paper, formula, ""), species), "electronic_conductivity_S_cm": value}
               for paper, formula, value, species in (
                   ("p1", "LiZr2(PO4)3", "1e-9", "electron"), ("p1", "LiZr2(PO4)3", "1e-9", "electron"),
                   ("p2", "Na3Zr2Si2PO12", "1e-8", ""))])

    def test_an_electronic_conductivity_has_one_dataset_whatever_the_ion(self):
        self.electronic()
        for choice in ("each", "any", "all"):
            folder, = export.generate(Settings(family="NASICON", target="sigma_e", mobile_ion=choice), self.home)
            self.assertEqual(folder.name, "NASICON_sigma_e")
            self.assertEqual([(r["material"], r["mobile_ion"], r["log10_target"]) for r in self.read(folder, "dataset.csv")],
                             [("LiZr2(PO4)3", "electron", "-9.0000"), ("Na3Zr2Si2PO12", "electron", "-8.0000")])
            self.assertEqual([r["why"] for r in self.read(folder, "excluded.csv")],
                             ["the same measurement, repeated in its paper"])
        self.assertEqual(export.written_counts(folder)["ion"], "electrons")
        self.assertIn("does not apply (carried by electrons)", (folder / "README.md").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "carried by electrons, not by Li"):
            export.generate(Settings(family="NASICON", target="sigma_e", mobile_ion="Li+"), self.home)

    def test_the_command(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(export, "home", return_value=self.home), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = cli._main(["--family", "NASICON", "--target", "Ea", "--component", "bulk", "--origin",
                              "experimental"])
            self.assertEqual(cli._main(["--family", "NASICON", "--target", "Ea", "--ion", "Co"]), 2)
            self.assertEqual(cli._main(["--family", "NASICON", "--target", "Ea", "--component", "bulk", "--ion", "all"]), 0)
        self.assertEqual(code, 0)
        self.assertIn("Li+: 2 materials", out.getvalue())
        self.assertIn("Na+: 1 materials", out.getvalue())
        self.assertIn("all ions (Li+, Na+): 3 materials", out.getvalue())
        self.assertIn("choose each", err.getvalue())

    @unittest.skipUnless(has_screen(), "the window needs a screen")
    def test_the_window(self):
        from mme.datasets.gui import _ALL, MLWindow
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        window = MLWindow(root, home=self.home)
        window.choose_family(0)
        window.choose_target("Ea")
        window.choose_component("bulk")
        window.choose_origin("experimental")
        window.vars["mobile_ion"].set(_ALL)
        window.update_preview()
        self.assertIn("all in one dataset: Li+, Na+", window.preview.get())
        self.assertEqual(window.vars["name"].get(), "NASICON_Ea_bulk_experimental_arrhenius_all_ions")  # it follows
        window.vars["name"].set("mine")
        window.update_preview()
        self.assertEqual(window.generate().name, "mine")  # a name typed is kept
        self.assertEqual(len(window.folders), 1)

    @unittest.skipUnless(has_screen(), "the window needs a screen")
    def test_the_window_on_an_electronic_conductivity(self):
        from mme.datasets.gui import MLWindow
        self.electronic()
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        window = MLWindow(root, home=self.home)
        window.choose_family(0)
        window.choose_target("sigma_e")
        window.choose_component("any")
        window.choose_origin("any")
        window.vars["temperature"].set("any")
        window.update_preview()
        self.assertIn("2 materials · 2 values", window.preview.get())
        self.assertEqual(window.generate().name, "NASICON_sigma_e")


if __name__ == "__main__":
    unittest.main()
