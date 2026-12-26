# SelectingTopMaterial/tests/test_dopants.py
"""Samples whose composition a paper does not fully state: a doped sample named after its parent, a series without its
x. Each is an entry of its own, marked, and can be left out."""

import contextlib
import io
import json
import unittest

from SelectingTopMaterial import Criteria, Filters, cli, loader, select
from SelectingTopMaterial.selection import select_from
from SelectingTopMaterial.tests.test_selection import COMPOSITIONS, TemporaryFolder, row, value, write_database

LLZO = json.dumps(COMPOSITIONS["Li7La3Zr2O12"])
SERIES = json.dumps({"Li": "1+x", "Al": "x", "Ti": "2-x", "P": 3.0, "O": 12.0})


def doped(name: str, energy: float, composition: str = LLZO, **answers):
    key, elements = loader.material_key(name, composition)
    return value(name, energy, material_key=key, elements=elements, **answers)


class MaterialTests(unittest.TestCase):
    def test_a_doped_sample_is_not_its_parent(self):
        parent, _ = loader.material_key("Li7La3Zr2O12", LLZO)
        gallium, elements = loader.material_key("Ga-doped Li7La3Zr2O12", LLZO)
        self.assertEqual(gallium, parent + " + Ga")
        self.assertIn("Ga", elements)  # "--element Ga" finds it
        same = {loader.material_key(f"{name}-doped Li7La3Zr2O12", LLZO)[0] for name in ("Ta-Al", "Al-Ta")}
        self.assertEqual(len(same), 1)
        two = {loader.material_key(f"{share} F-doped Li7La3Zr2O12", LLZO)[0] for share in ("2%", "4%", "4 mol%")}
        self.assertEqual(len(two), 3)

    def test_what_the_paper_does_not_state(self):
        for name, composition, said in (
                ("Li7La3Zr2O12", LLZO, ""), ("Ga-doped Li7La3Zr2O12", LLZO, "dopant amount not stated"),
                ("2% F-doped Li7La3Zr2O12", LLZO, ""), ("Li1+xAlxTi2-x(PO4)3", SERIES, "composition not stated (a series)"),
                ("2% F-doped Li1+xAlxTi2-x(PO4)3", SERIES, "composition not stated (a series)"),
                ("La0.8Sr0.2CoO3-δ", json.dumps({"La": 0.8, "Sr": 0.2, "Co": 1.0, "O": "3-δ"}), ""),
                ("LiPON", "NONE", "")):
            with self.subTest(name):
                self.assertEqual(doped(name, 0.3, composition).not_stated, said)


class RankingTests(TemporaryFolder):
    def setUp(self):
        super().setUp()
        self.database = write_database(self.tmp / "web_output", [
            row("Li7La3Zr2O12", 0.35, paper="A.pdf"), row("Li7La3Zr2O12", 0.37, paper="B.pdf"),
            row("Ga-doped Li7La3Zr2O12", 0.28, paper="A.pdf", composition=LLZO),
            row("Li1+xAlxTi2-x(PO4)3", 0.31, paper="C.pdf", composition=SERIES)])

    def test_each_is_ranked_on_its_own_and_marked(self):
        ranking = select_from([self.database], Criteria.load())
        found = {m.material: m for m in ranking.materials}
        self.assertEqual([m.material for m in ranking.materials],
                         ["Ga-doped Li7La3Zr2O12", "Li1+xAlxTi2-x(PO4)3", "Li7La3Zr2O12"])
        self.assertAlmostEqual(found["Li7La3Zr2O12"].energy_eV, 0.36)  # its own two values only
        self.assertIn("dopant amount not stated", found["Ga-doped Li7La3Zr2O12"].checks)
        self.assertIn("composition not stated (a series)", found["Li1+xAlxTi2-x(PO4)3"].checks)
        self.assertFalse([c for c in found["Li7La3Zr2O12"].checks if "not stated" in c])

    def test_they_can_be_left_out(self):
        filters = Filters(stated_composition=True)
        ranking = select_from([self.database], Criteria.load(), filters=filters)
        self.assertEqual([m.material for m in ranking.materials], ["Li7La3Zr2O12"])
        self.assertIn("composition stated", filters.describe())
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = cli.main(["--source", str(self.database), "--no-files", "--stated-composition-only", "--all-values"])
        self.assertEqual(code, 0)
        self.assertIn("Li7La3Zr2O12", said.getvalue())
        self.assertNotIn("Ga-doped", said.getvalue())

    def test_the_elements_asked_for_include_the_dopant(self):
        ranking = select([doped("Ga-doped Li7La3Zr2O12", 0.28), value("Li7La3Zr2O12", 0.35)], Criteria.load(),
                         filters=Filters(elements=("Ga",)))
        self.assertEqual([m.material for m in ranking.materials], ["Ga-doped Li7La3Zr2O12"])


if __name__ == "__main__":
    unittest.main()
