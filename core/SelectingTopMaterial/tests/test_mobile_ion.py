# SelectingTopMaterial/tests/test_mobile_ion.py
"""Each mobile ion ranked apart: a Li+ conductor is never compared with a Na+ one, as a bulk value is never compared
with a total one. The ions in one spelling (LocalExtraction.species.conducting_ion), a value no conducting ion carries
(electrons, Co) in no ranking, one folder per ion and component (results/Li/total/), the folders of an ion no longer
ranked taken away, --ion for one ion only, and the ion in the files and the report."""

import contextlib
import csv
import io
import unittest

from LocalExtraction.species import ION_ORDER, conducting_ion, ion_folder
from SelectingTopMaterial import Criteria, Filters, cli
from SelectingTopMaterial.selection import ions_in, select_each
from SelectingTopMaterial.tests.test_selection import COLUMNS, TemporaryFolder, row, value, write_database

LI, NA = "Li+", "Na+"


class SpellingTests(unittest.TestCase):
    def test_one_spelling_of_each_conducting_ion(self):
        for written, ion in (("Li+", LI), ("li +", LI), ("Li", LI), ("Na+", NA), ("Mg2+", "Mg2+"), ("O2−", "O2-"),
                             ("H+", "H+"), ("electron", ""), ("Co", ""), ("", ""), ("NONE", "")):
            self.assertEqual(conducting_ion(written), ion, written)
        self.assertEqual(ION_ORDER[:2], (LI, NA))
        self.assertEqual([ion_folder(i) for i in (LI, "Mg2+", "O2-")], ["Li", "Mg2", "O2-"])


class RankingTests(TemporaryFolder):
    def setUp(self):
        super().setUp()
        self.criteria = Criteria.load()
        self.values = [value("Li6PS5Cl", 0.20, mobile_ion=LI), value("Li7La3Zr2O12", 0.30, mobile_ion=LI),
                       value("Na3Zr2Si2PO12", 0.25, mobile_ion=NA),
                       value("Li7La3Zr2O12", 0.05, mobile_ion="electron"),   # the transport of electrons: no ranking
                       value("Li6PS5Cl", 0.40, mobile_ion=NA)]               # its Na+ value is of the Na+ ranking

    def test_each_ion_its_own_ranks(self):
        rankings = select_each(self.values, self.criteria)
        self.assertEqual(list(rankings), ["Li/bulk", "Li/grain_boundary", "Li/total",
                                          "Na/bulk", "Na/grain_boundary", "Na/total"])
        ranked = {key: [(m.rank, m.material, m.energy_eV) for m in s.materials] for key, s in rankings.items()}
        self.assertEqual(ranked["Li/total"], [(1, "Li6PS5Cl", 0.20), (2, "Li7La3Zr2O12", 0.30)])  # not 0.05 (electrons)
        self.assertEqual(ranked["Na/total"], [(1, "Na3Zr2Si2PO12", 0.25), (2, "Li6PS5Cl", 0.40)])
        self.assertEqual(rankings["Na/total"].mobile_ion, NA)
        self.assertIn("Na+ transport", rankings["Na/total"].filters.describe())

    def test_one_ion_when_asked(self):
        rankings = select_each(self.values, self.criteria, filters=Filters(mobile_ion=NA, component="total"))
        self.assertEqual(list(rankings), ["Na/total"])
        self.assertEqual(ions_in(self.values, Filters(elements=("Na",))), [NA])  # the ions of the values kept
        self.assertEqual(ions_in([], Filters()), [LI])  # nothing at all: one (empty) ranking says so


class UnknownIonTests(TemporaryFolder):
    def test_a_value_whose_ion_nothing_names_is_in_no_ranking(self):
        """Neither one the extraction leaves without an ion, nor one an earlier version called Li+ for want of a name."""
        from SelectingTopMaterial.loader import load
        guess = "ion: assumed (no conducting ion is named or in the formula; Li+ is the usual one of solid electrolytes)"
        database = write_database(self.tmp / "db", [
            row("Li6PS5Cl", 0.22, mobile_ion=LI), row("La2Zr2O7", 0.06, mobile_ion=LI, basis=guess, material_id="MAT_2"),
            row("SrTiO3", 0.07, mobile_ion="NONE", material_id="MAT_3")], columns=[*COLUMNS, "mobile_ion", "basis"])
        values, _ = load([database])
        self.assertEqual({v.material: v.mobile_ion for v in values}, {"Li6PS5Cl": LI, "La2Zr2O7": "", "SrTiO3": ""})
        ranked = select_each(values, Criteria.load(), bootstrap=0)
        self.assertEqual([m.material for s in ranked.values() for m in s.materials], ["Li6PS5Cl"])


class CommandTests(TemporaryFolder):
    def setUp(self):
        super().setUp()
        self.database = write_database(self.tmp / "local_output", [
            row("Li6PS5Cl", 0.22, mobile_ion=LI), row("Li7La3Zr2O12", 0.31, mobile_ion=LI),
            row("Na3Zr2Si2PO12", 0.29, mobile_ion=NA, material_id="MAT_2")], columns=[*COLUMNS, "mobile_ion"])
        self.out = self.tmp / "results"

    def run_cli(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli._main([*words, "--all-values"])  # one value per material: not what the strict rules ask
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def test_one_folder_per_ion_and_component(self):
        code, said, _ = self.run_cli("--source", str(self.database), "--out", str(self.out), "--bootstrap", "0",
                                     "--no-color")
        self.assertEqual(code, 0)
        self.assertEqual(sorted(p.name for p in self.out.iterdir() if p.is_dir()), ["Li", "Na"])
        with (self.out / "Na" / "total" / "all_materials.csv").open(encoding="utf-8-sig") as handle:
            self.assertEqual([r["material"] for r in csv.DictReader(handle)], ["Na3Zr2Si2PO12"])
        with (self.out / "summary.csv").open(encoding="utf-8-sig") as handle:
            summary = {(r["mobile_ion"], r["component"]): r for r in csv.DictReader(handle)}
        self.assertEqual((summary[(LI, "total")]["materials"], summary[(NA, "total")]["materials"]), ("2", "1"))
        self.assertEqual(summary[(NA, "total")]["folder"], "Na/total/")
        self.assertIn("Li+ · total transport", said)
        self.assertIn("Top Na+ conductors by total activation energy",
                      (self.out / "Na" / "total" / "report.html").read_text(encoding="utf-8"))

    def test_one_ion_with_the_option_and_the_other_ions_folders_taken_away(self):
        self.assertEqual(self.run_cli("--source", str(self.database), "--out", str(self.out), "--bootstrap", "0")[0], 0)
        code, said, _ = self.run_cli("--source", str(self.database), "--out", str(self.out), "--bootstrap", "0",
                                     "--ion", "li")
        self.assertEqual(code, 0)
        self.assertEqual(sorted(p.name for p in self.out.iterdir() if p.is_dir()), ["Li"])  # Na/ no longer ranked
        self.assertNotIn("Na+", said)
        code, _, err = self.run_cli("--source", str(self.database), "--no-files", "--ion", "electron")
        self.assertEqual(code, 2)
        self.assertIn("not a conducting ion", err)


if __name__ == "__main__":
    unittest.main()
