"""The values of one paper against each other: Nernst–Einstein, and the prefactor."""
import contextlib
import csv
import io
import math
import tempfile
import unittest
from pathlib import Path

from mme.extraction import physics
from mme.extraction.verification import DIFFUSION, ENERGY, IONIC, row_id

BASE = {"paper_id": "A.pdf", "page": "3", "sentence": "s", "material_formula": "Li7La3Zr2O12", "temperature": "298.1 K",
        "basis": "temperature: stated", "transport_component": "bulk", "mobile_ion": "Li+", "attribution": "this work",
        "energy_kind": "arrhenius", "diffusion_kind": "self"}


class Formulas(unittest.TestCase):
    def test_nernst_einstein_by_hand(self):
        # σ = n·q²·D/(kB·T): 10²² Li+ per cm³ with D = 10⁻⁸ cm²/s at 300 K conduct 6.2·10⁻⁴ S/cm
        sigma = 1e22 * 1.602176634e-19 ** 2 * 1e-8 / (1.380649e-23 * 300)
        self.assertAlmostEqual(sigma, 6.2e-4, delta=1e-5)
        self.assertAlmostEqual(physics.carriers(sigma, 1e-8, 300) / 1e22, 1.0, places=6)
        self.assertAlmostEqual(physics.carriers(sigma, 1e-8, 300, charge=2) / 1e22, 0.25, places=6)

    def test_the_prefactor_by_hand(self):
        sigma = 1e5 / 300 * math.exp(-0.30 / (8.617333262e-5 * 300))
        self.assertAlmostEqual(physics.log_prefactor(sigma, 0.30, 300), 5.0, places=6)


class CrossCheck(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.folder, True)

    def write(self, prop, *rows):
        rows = [{**BASE, **row, prop.column: row["value"]} for row in rows]
        with open(self.folder / f"{prop.table}.csv", "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list({k: 0 for r in rows for k in r}))
            writer.writeheader()
            writer.writerows(rows)
        return [row_id(row, prop) for row in rows]

    def test_values_that_agree_are_not_flagged(self):
        self.write(IONIC, {"value": "3e-4"})
        self.write(ENERGY, {"value": "0.36"})
        self.write(DIFFUSION, {"value": "5e-9"})
        for prop in (ENERGY, IONIC, DIFFUSION):
            self.assertEqual(physics.cross_check(self.folder, prop), {})

    def test_a_misread_value_is_flagged_and_says_why(self):
        sigma, = self.write(IONIC, {"value": "3e-4"})
        energy, = self.write(ENERGY, {"value": "1.6"})
        diffusion, = self.write(DIFFUSION, {"value": "5e-19"})
        self.assertIn("the prefactor is 10^26", physics.cross_check(self.folder, ENERGY)[energy])
        self.assertIn("Nernst–Einstein gives 10^32.0", physics.cross_check(self.folder, DIFFUSION)[diffusion])
        both = physics.cross_check(self.folder, IONIC)[sigma]
        self.assertTrue("prefactor" in both and "Nernst–Einstein" in both)

    def test_one_partner_that_agrees_is_enough(self):
        self.write(IONIC, {"value": "3e-4"}, {"value": "3e-14"})
        self.write(DIFFUSION, {"value": "5e-9"})
        self.assertEqual(physics.cross_check(self.folder, DIFFUSION), {})

    def test_what_cannot_be_compared_is_not(self):
        self.write(IONIC, {"value": "3e-4"})
        for change in ({"diffusion_kind": "chemical"}, {"diffusion_kind": "prefactor"}, {"temperature": "600.0 K"},
                       {"attribution": "cited"}, {"mobile_ion": "O2-"}, {"material_formula": "Li3PS4"}):
            self.write(DIFFUSION, {"value": "5e-19", **change})
            self.assertEqual(physics.cross_check(self.folder, DIFFUSION), {}, change)
        self.write(ENERGY, {"value": "1.6", "energy_kind": "migration_barrier"})
        self.assertEqual(physics.cross_check(self.folder, ENERGY), {})

    def test_each_value_that_can_be_judged_has_a_verdict(self):
        """σ = 3e-4 S/cm at 298 K: 0.36 eV gives 10^5.0 S·K/cm, 0.55 eV 10^8.2, 1.6 eV 10^26."""
        for energy, status in (("0.36", physics.AGREES), ("0.55", physics.UNUSUAL), ("1.6", physics.DISAGREES)):
            sigma, = self.write(IONIC, {"value": "3e-4"})
            identity, = self.write(ENERGY, {"value": energy})
            found = physics.verdicts(self.folder, ENERGY)
            self.assertEqual(found[identity].status, status)
            self.assertIn("σ = 0.0003 S/cm", found[identity].text)
            self.assertEqual(physics.verdicts(self.folder, IONIC)[sigma].status, status)
            self.assertEqual(identity in physics.cross_check(self.folder, ENERGY), status == physics.DISAGREES)

    def test_a_value_with_nothing_beside_it_has_no_verdict(self):
        self.write(ENERGY, {"value": "0.36"})
        self.assertEqual(physics.verdicts(self.folder, ENERGY), {})

    def test_the_best_partner_speaks(self):
        self.write(IONIC, {"value": "3e-14"}, {"value": "3e-4"})
        energy, = self.write(ENERGY, {"value": "0.36"})
        found = physics.verdicts(self.folder, ENERGY)[energy]
        self.assertEqual(found.status, physics.AGREES)
        self.assertIn("σ = 0.0003 S/cm", found.text)

    def test_two_checks_that_differ_give_the_worse(self):
        sigma, = self.write(IONIC, {"value": "3e-4"})
        self.write(ENERGY, {"value": "0.36"})
        self.write(DIFFUSION, {"value": "5e-19"})
        found = physics.verdicts(self.folder, IONIC)[sigma]
        self.assertEqual(found.status, physics.DISAGREES)
        self.assertNotIn("prefactor", found.text)  # that one agrees

    def test_the_command_says_how_many_values_it_could_judge(self):
        self.write(IONIC, {"value": "3e-4"})
        self.write(ENERGY, {"value": "1.6"}, {"value": "0.4", "material_formula": "Li3PS4"})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(physics.main([str(self.folder)]), 0)
        self.assertIn("2 different values of the papers' own; 1 have", out.getvalue())
        self.assertIn("0 agree, 0 are unusual, 1 disagree", out.getvalue())
        self.assertIn("Li7La3Zr2O12 (A.pdf), 1.6 eV", out.getvalue())


if __name__ == "__main__":
    unittest.main()
