# MLDataset/tests/test_mobile_ion.py
"""One dataset per mobile ion: by default each conducting ion of the family has a dataset of its own (its name ending in
_Li, _Na …), with its own values left out only; one ion when asked; a value no conducting ion carries in none; the
settings of earlier versions ("any") made per ion too."""

import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from MLDataset import cli, export
from MLDataset.export import Settings
from MLDataset.tests.test_export import EA, ea, write


def ion(row, species):
    return {**row, "mobile_ion": species}


class PerIonTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        write(self.home / "Classification" / "crystal_structure" / "NASICON" / "activation_energy.csv", EA, [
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

    def test_the_command(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(export, "home", return_value=self.home), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = cli._main(["--family", "NASICON", "--target", "Ea", "--component", "bulk", "--origin",
                              "experimental"])
            self.assertEqual(cli._main(["--family", "NASICON", "--target", "Ea", "--ion", "Co"]), 2)
        self.assertEqual(code, 0)
        self.assertIn("Li+: 2 materials", out.getvalue())
        self.assertIn("Na+: 1 materials", out.getvalue())
        self.assertIn("choose each", err.getvalue())


if __name__ == "__main__":
    unittest.main()
