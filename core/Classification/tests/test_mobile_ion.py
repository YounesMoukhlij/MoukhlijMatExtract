# Classification/tests/test_mobile_ion.py
"""The mobile ions of the classification: each material says the conducting ions its values are of (`mobile_ions`, the
most values first), and the classification by property has a branch per ion — a Li+ garnet and a Na+ one apart."""

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from Classification import branches
from Classification.database import classify, read, write as write_classes
from Classification.tests.test_classification import make_database
from MLDataset.tests.test_export import EA, ea, write


class MaterialTests(unittest.TestCase):
    def test_the_mobile_ions_of_each_material(self):
        tmp = Path(tempfile.mkdtemp())
        folder = make_database(tmp / "web_output", [("A.pdf", "Li7La3Zr2O12", "garnet"), ("B.pdf", "Li6PS5Cl", "NONE")],
                               [("A.pdf", "Li7La3Zr2O12", 0.3), ("A.pdf", "Li7La3Zr2O12", 0.4),
                                ("B.pdf", "Li6PS5Cl", 0.2)])
        energies = pd.read_csv(folder / "activation_energy.csv", dtype=str, keep_default_na=False)
        energies["mobile_ion"] = ["Li+", "Na+", "electron"]
        energies.to_csv(folder / "activation_energy.csv", index=False, encoding="utf-8-sig")
        classified = classify([read(folder)])
        ions = {m.name: m.row([], [])["mobile_ions"] for m in classified.materials.values()}
        self.assertEqual(ions, {"Li7La3Zr2O12": "Li+ | Na+", "Li6PS5Cl": "no transport value of a conducting ion"})
        write_classes(classified, tmp / "Classification")
        every = pd.read_csv(tmp / "Classification" / "all_materials.csv", dtype=str, keep_default_na=False)
        self.assertIn("mobile_ions", every.columns)


class BranchTests(unittest.TestCase):
    def test_a_branch_per_mobile_ion(self):
        home = Path(tempfile.mkdtemp())
        out = home / "Classification"
        write(out / "crystal_structure" / "garnet" / "activation_energy.csv", EA, [
            ea("p1", "Li7La3Zr2O12", "0.30"), {**ea("p2", "Na3Zr2Si2PO12", "0.28"), "mobile_ion": "Na+"},
            {**ea("p3", "Li7La3Zr2O12", "0.10"), "mobile_ion": "electron"}])
        written = branches.write_all(out, home)
        self.assertEqual(sorted((b.ion, b.materials, b.best_material) for b in written),
                         [("Li+", 1, "Li7La3Zr2O12"), ("Na+", 1, "Na3Zr2Si2PO12")])
        self.assertTrue((out / branches.FOLDER / "crystal_structure/garnet/activation_energy/Na/bulk/experimental"
                         / "dataset.csv").is_file())
        tree = branches.read_tree(out)
        self.assertEqual(sorted(r["mobile_ion"] for r in tree), ["Li+", "Na+"])
        readme = (out / branches.FOLDER / "README.md").read_text(encoding="utf-8")
        self.assertIn("    - Na+", readme)


if __name__ == "__main__":
    unittest.main()
