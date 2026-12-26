# LocalExtraction/tests/test_verification.py
"""A person's checks of the extracted values (verification.py), and the Arrhenius cross-check (arrhenius.py)."""

import csv
import math
import shutil
import tempfile
import unittest
from pathlib import Path

from LocalExtraction import arrhenius
from LocalExtraction.verification import (CORRECT, CORRECTED, ENERGY, IONIC, WRONG, Verifications, apply, is_clean, pair, pairs,
                                          row_id, store_path, temperature_text, value_id)

ROW = {"paper_id": "A.pdf", "page": "3", "sentence": "LLZO shows  an Ea of 0.30 eV.", "activation_energy_eV": "0.30",
       "material_formula": "Li7La3Zr2O12", "energy_kind": "arrhenius", "transport_component": "total",
       "data_origin": "experimental", "attribution": "this work", "composition": '{"Li": 7}'}

SIGMA = {"paper_id": "A.pdf", "page": "3", "sentence": "LLZO reaches 1e-5 S/cm.", "ionic_conductivity_S_cm": "1e-05",
         "material_formula": "Li7La3Zr2O12", "transport_component": "total", "data_origin": "experimental",
         "attribution": "this work", "temperature": "room temperature", "mobile_ion": "Li+", "needs_check": "no"}


def write(path: Path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)

    def test_a_value_is_known_again_whatever_the_spacing_of_its_sentence(self):
        self.assertEqual(row_id(ROW), value_id("A.pdf", "3", "LLZO shows an Ea of 0.30 eV.", 0.3, "Li7La3Zr2O12"))
        self.assertNotEqual(row_id(ROW), value_id("A.pdf", "4", "LLZO shows an Ea of 0.30 eV.", 0.3))

    def test_two_materials_of_one_table_with_the_same_number_are_two_values(self):
        """A table gives its caption as the sentence of every row: two of its materials with the same energy must not
        share a check (marking one wrong would leave the other out too)."""
        table = dict(ROW, sentence="Table 3 Summary of electrochemical properties of sulfide electrolytes.",
                     activation_energy_eV="0.37")
        other = dict(table, material_formula="Li4P2S7")
        self.assertNotEqual(row_id(table), row_id(other))
        store = Verifications(self.home / "checks.csv")
        store.set(other, WRONG)
        self.assertIsNone(store.get(row_id(table)))
        checks_of = {row_id(r) for r in (table, other)}
        self.assertEqual(len(checks_of), 2)

    def test_checks_are_kept_outside_the_database_and_read_back(self):
        path = store_path(self.home / "WebScraping" / "web_output_garnet", self.home)
        self.assertEqual(path, self.home / "Verification" / "web_output_garnet.csv")
        store = Verifications(path)
        key = store.set(ROW, CORRECTED, {"material_formula": "Li6.4Ga0.2La3Zr2O12", "energy_kind": "arrhenius"},
                        note="the doped sample")
        again = Verifications(path).get(key)
        self.assertEqual(again.verdict, CORRECTED)
        self.assertEqual(again.corrections, {"material_formula": "Li6.4Ga0.2La3Zr2O12"})  # unchanged fields dropped
        self.assertEqual(again.note, "the doped sample")
        fixed = apply(ROW, again)
        self.assertEqual((fixed["material_formula"], fixed["composition"]), ("Li6.4Ga0.2La3Zr2O12", ""))

    def test_a_correction_that_changes_nothing_is_correct_and_wrong_is_left_out(self):
        store = Verifications(self.home / "v.csv")
        key = store.set(ROW, CORRECTED, {"activation_energy_eV": "0.30"})
        self.assertEqual(store.get(key).verdict, CORRECT)
        store.set(ROW, WRONG)
        self.assertIsNone(apply(ROW, store.get(key)))
        self.assertEqual(store.counts(), {CORRECT: 0, WRONG: 1, CORRECTED: 0})
        digest = store.digest()
        store.clear(key)
        self.assertEqual((len(store), store.digest()), (0, ""))
        self.assertTrue(digest)
        with self.assertRaises(ValueError):
            store.set(ROW, CORRECTED, {"activation_energy_eV": "about 0.3"})

    def test_conductivities_are_checked_in_a_file_of_their_own(self):
        database = self.home / "web_output"
        sigma = dict(SIGMA, basis="structure: paper | temperature: assumed (no temperature) | ion: stated")
        other = dict(sigma, ionic_conductivity_S_cm="2e-05")
        self.assertNotEqual(row_id(sigma, IONIC), row_id(other, IONIC))  # not both 0.0000
        store = Verifications.of(database, self.home, IONIC)
        self.assertEqual(store.path.name, "web_output.ionic_conductivity.csv")
        key = store.set(sigma, CORRECTED, {"temperature": "450 C", "mobile_ion": "Na+"})
        verdict = Verifications.of(database, self.home, IONIC).get(key)
        self.assertEqual(verdict.corrections, {"temperature": "723.1 K", "mobile_ion": "Na+"})
        self.assertEqual(apply(sigma, verdict)["basis"],
                         "structure: paper | temperature: stated (checked by hand) | ion: stated")
        self.assertEqual(len(Verifications.of(database, self.home)), 0)  # the activation energies' own are untouched
        for wrong in ({"temperature": "450"}, {"temperature": "-300 °C"}, {"ionic_conductivity_S_cm": "0"},
                      {"ionic_conductivity_S_cm": "nan"}):
            with self.assertRaises(ValueError, msg=str(wrong)):
                store.set(sigma, CORRECTED, wrong)

    def test_a_typed_temperature_is_written_as_the_database_writes_it(self):
        for typed, kept in (("25 °C", "298.1 K"), ("450 C", "723.1 K"), ("298 K", "298 K"), ("RT", "room temperature"),
                            ("25-200 °C", "298.1-473.1 K"), ("-20 °C", "253.1 K")):
            self.assertEqual(temperature_text(typed), kept, typed)

    def test_a_check_made_before_these_columns_is_still_read(self):
        path = self.home / "old.csv"
        write(path, [{"value_id": row_id(ROW), "verdict": "corrected", "corrected_activation_energy_eV": "0.42",
                      "paper_id": "A.pdf", "page": "3", "material_formula": "Li7La3Zr2O12"}])
        store = Verifications(path)
        self.assertEqual(store.get(row_id(ROW)).corrections, {"activation_energy_eV": "0.42"})
        self.assertEqual(store.follow([dict(ROW, temperature="298 K")]), 0)  # nothing was said of its temperature

    def test_a_check_follows_its_value_read_under_another_material(self):
        """A better extraction names the doped sample where the parent was read: what the person said still holds."""
        store = Verifications(self.home / "v.csv")
        store.set(ROW, CORRECT, note="seen", alike=1)
        now = dict(ROW, material_formula="Ta-doped Li7La3Zr2O12", transport_component="bulk")
        self.assertEqual(store.follow([now]), 1)
        again = Verifications(store.path)
        self.assertEqual((len(again), again.get(row_id(ROW))), (1, None))
        verdict = again.get(row_id(now))
        self.assertEqual((verdict.verdict, verdict.note), (CORRECTED, "seen"))
        self.assertEqual(verdict.corrections, {"material_formula": "Li7La3Zr2O12", "transport_component": "total"})
        self.assertEqual(again.follow([now]), 0)      # once is enough
        self.assertEqual(again.follow([ROW]), 1)      # read as the person said: correct, nothing left to correct
        self.assertEqual((again.get(row_id(ROW)).verdict, again.get(row_id(ROW)).corrections), (CORRECT, {}))

    def test_a_correction_the_extraction_now_makes_itself_is_simply_correct(self):
        store = Verifications(self.home / "v.csv")
        key = store.set(dict(ROW, temperature="room temperature"), CORRECTED, {"temperature": "450 °C"}, alike=1)
        self.assertEqual(store.follow([dict(ROW, temperature="723.1 K")]), 1)
        self.assertEqual(store.get(key).verdict, CORRECT)

    def test_a_check_is_never_moved_to_a_value_it_may_not_be_of(self):
        other = dict(ROW, material_formula="Li3PS4")
        for said, alike, rows in ((WRONG, 1, [other]),                                           # wrong as LLZO only
                                  (CORRECT, 2, [other]),                                         # two values stood there
                                  (CORRECT, 1, [other, dict(ROW, material_formula="Li4P2S7")]),  # two stand there now
                                  (CORRECT, 1, [])):                                             # its paper not read
            store = Verifications(self.home / f"{said}{alike}{len(rows)}.csv")
            store.set(ROW, said, alike=alike)
            self.assertEqual(store.follow(rows), 0)
            self.assertIsNone(store.get(row_id(other)))
            self.assertEqual(store.get(row_id(ROW)).verdict, said)  # kept in the file
            self.assertEqual(store.earlier(other), [f"{said}, as Li7La3Zr2O12"])  # and told
        table = Verifications(self.home / "table.csv")
        table.set(dict(ROW, extracted_from="Table"), CORRECT, alike=1)  # the rows of a table share their caption
        self.assertEqual(table.follow([other]), 0)

    def test_the_clean_set_and_the_materials_with_both_values(self):
        energy, sigma = dict(ROW, needs_check="no"), dict(SIGMA)
        self.assertTrue(is_clean(energy, ENERGY) and is_clean(sigma, IONIC))
        for change in ({"needs_check": "yes: out of range"}, {"attribution": "cited"}, {"data_origin": "simulation"}):
            self.assertFalse(is_clean({**energy, **change}, ENERGY), change)
            self.assertFalse(is_clean({**sigma, **change}, IONIC), change)
        self.assertFalse(is_clean(dict(energy, energy_kind="migration_barrier"), ENERGY))
        self.assertFalse(is_clean(dict(sigma, temperature="723.1 K"), IONIC))
        self.assertEqual(pairs([energy, dict(energy, paper_id="B.pdf")], [sigma]), {pair(energy)})
        self.assertEqual(pairs([energy], [dict(sigma, transport_component="bulk")]), set())


class ArrheniusTests(unittest.TestCase):
    def sigma(self, t, ea=0.30, prefactor=1e5):
        return prefactor / t * math.exp(-ea / (arrhenius.K_B * t))

    def test_the_conductivities_give_back_the_energy_they_were_made_with(self):
        points = [(t, self.sigma(t)) for t in (298.15, 323.15, 348.15, 373.15)]
        sigma_t, sigma = arrhenius.fit(points)
        self.assertAlmostEqual(sigma_t, 0.30, places=6)
        self.assertLess(sigma, 0.30)  # the other convention: lower by about kT
        self.assertEqual(arrhenius.judge(0.30, points).status, arrhenius.CONSISTENT)
        bad = arrhenius.judge(0.10, points)
        self.assertEqual(bad.status, arrhenius.INCONSISTENT)
        self.assertIn("give 0.27 eV from ln(σ) (4 temperatures, 298–373 K, R² 1.000); reported 0.1 eV", bad.text)  # the nearer fit
        self.assertIsNone(arrhenius.fit([(298.15, 1e-4), (303.15, 2e-4)]))  # 5 K apart: no fit

    def test_a_database_is_checked_value_by_value(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        write(folder / "activation_energy.csv", [
            dict(ROW), dict(ROW, sentence="Another value.", activation_energy_eV="0.10"),
            dict(ROW, paper_id="B.pdf", material_formula="Li3PS4")])
        write(folder / "ionic_conductivity.csv", [
            {"paper_id": "A.pdf", "material_formula": "Li7La3Zr2O12", "ionic_conductivity_S_cm": f"{self.sigma(t):.6e}",
             "temperature": label, "transport_component": "total"}
            for t, label in ((298.15, "room temperature"), (333.15, "333.1 K"), (373.15, "373.1 K"))] + [
            {"paper_id": "B.pdf", "material_formula": "Li3PS4", "ionic_conductivity_S_cm": "1e-4",
             "temperature": "room temperature", "transport_component": "total"}])
        checks = arrhenius.cross_check(folder)
        self.assertEqual(checks[row_id(ROW)].status, arrhenius.CONSISTENT)
        self.assertTrue(checks[row_id(ROW)].room_assumed)
        self.assertEqual(checks[row_id(dict(ROW, sentence="Another value.", activation_energy_eV="0.10"))].status,
                         arrhenius.INCONSISTENT)
        self.assertEqual(checks[row_id(dict(ROW, paper_id="B.pdf", material_formula="Li3PS4"))].status,
                         arrhenius.NOT_CHECKABLE)  # room temperature alone is no series


if __name__ == "__main__":
    unittest.main()
