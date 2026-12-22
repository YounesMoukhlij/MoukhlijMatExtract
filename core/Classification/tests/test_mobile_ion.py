# Classification/tests/test_mobile_ion.py
"""The mobile ions of the classification: each material says the conducting ions its values are of (`mobile_ions`, the
most values first); each class folder has one folder per ion (garnet/Li/, garnet/Na/, components inside); and the
classification by property has a branch per ion — a Li+ garnet and a Na+ one apart."""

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
        properties = pd.read_csv(folder / "properties.csv", dtype=str, keep_default_na=False)
        properties["sentence"] = list(energies["sentence"])  # as the extraction writes it: the value's own sentence
        properties.to_csv(folder / "properties.csv", index=False, encoding="utf-8-sig")
        classified = classify([read(folder)])
        ions = {m.name: m.row([], [])["mobile_ions"] for m in classified.materials.values()}
        self.assertEqual(ions, {"Li7La3Zr2O12": "Li+ | Na+", "Li6PS5Cl": "no transport value of a conducting ion"})
        write_classes(classified, tmp / "Classification")
        every = pd.read_csv(tmp / "Classification" / "all_materials.csv", dtype=str, keep_default_na=False)
        self.assertIn("mobile_ions", every.columns)
        # Each class folder has one folder per mobile ion, the database of its values of that ion, components inside.
        garnet = tmp / "Classification" / "crystal_structure" / "garnet"
        self.assertEqual(sorted(p.name for p in garnet.iterdir() if p.is_dir()), ["Li", "Na"])
        na = pd.read_csv(garnet / "Na" / "activation_energy.csv", dtype=str, keep_default_na=False)
        self.assertEqual(list(na["activation_energy_eV"]), ["0.4"])
        (material,) = pd.read_csv(garnet / "Na" / "materials.csv", dtype=str, keep_default_na=False).to_dict("records")
        self.assertEqual((material["material"], material["Ea_min_eV"]), ("Li7La3Zr2O12", "0.4"))  # its Na+ value only
        self.assertEqual(sorted(p.name for p in (garnet / "Na").iterdir() if p.is_dir()),
                         ["bulk", "grain_boundary", "total"])
        properties = pd.read_csv(garnet / "Na" / "properties.csv", dtype=str, keep_default_na=False)
        self.assertEqual(list(properties["normalized_value"]), ["0.4 eV"])  # not the Li+ value
        argyrodite = tmp / "Classification" / "crystal_structure" / "argyrodite"
        self.assertEqual([p.name for p in argyrodite.iterdir() if p.is_dir()], [])  # electrons only: no ion folder
        summary = pd.read_csv(tmp / "Classification" / "crystal_structure" / "summary.csv", dtype=str,
                              keep_default_na=False).set_index("crystal_structure")
        self.assertEqual(summary.loc["garnet", "mobile_ions"], "Li+ 1 | Na+ 1")
        subs = pd.read_csv(tmp / "Classification" / "crystal_structure" / "activation_energy_by_component.csv",
                           dtype=str, keep_default_na=False)
        self.assertEqual(sorted(set(zip(subs["crystal_structure"], subs["mobile_ion"]))),
                         [("argyrodite", "no conducting ion"), ("garnet", "Li+"), ("garnet", "Na+")])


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

    def test_the_electronic_conductivities_are_under_electron(self):
        home = Path(tempfile.mkdtemp())
        out = home / "Classification"
        columns = [c if c != "activation_energy_eV" else "electronic_conductivity_S_cm" for c in EA]
        write(out / "crystal_structure" / "garnet" / "electronic_conductivity.csv", columns, [
            {**ea(paper, formula, ""), "electronic_conductivity_S_cm": value, "mobile_ion": species,
             "temperature": temperature} for paper, formula, value, species, temperature in (
                ("p1", "Li7La3Zr2O12", "1e-9", "electron", "298 K"),
                ("p2", "Li6.4La3Zr1.4Ta0.6O12", "1e-8", "", "room temperature"),  # the species not recorded
                ("p3", "Li7La3Zr2O12", "1e-5", "electron", "573 K"))])  # not at room temperature: left out
        write(out / "crystal_structure" / "garnet" / "activation_energy.csv", EA, [ea("p1", "Li7La3Zr2O12", "0.30")])
        branch, = [b for b in branches.write_all(out, home) if b.target == "sigma_e"]
        self.assertEqual((branch.ion, branch.values, branch.best_material), ("electron", 2, "Li7La3Zr2O12"))  # the lowest
        self.assertEqual(Path(branch.folder).as_posix(), "by_property/crystal_structure/garnet/electronic_conductivity/"
                                                         "electron/bulk/experimental")
        self.assertTrue((out / branch.folder / "values.csv").is_file())
        from Classification.flow_window import numbers
        found = numbers(out)
        self.assertEqual(found["property"]["Electronic conductivity"], 2)
        self.assertEqual(found["ion"], {"Li+": 1, "Na+": 0, "other ions": 0})  # electrons are no “other ion”


if __name__ == "__main__":
    unittest.main()
