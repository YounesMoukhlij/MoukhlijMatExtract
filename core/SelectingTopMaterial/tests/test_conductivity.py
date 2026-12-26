# SelectingTopMaterial/tests/test_conductivity.py
"""The ranking by ionic conductivity (--rank-by ionic-conductivity), on a small made-up ionic_conductivity.csv in a
temporary folder: the classes of criteria_conductivity.toml (the higher the better, a value on a limit reaching it),
the values at room temperature only, a temperature assumed marked (and left out when asked), the median of
conductivities taken on the log scale, the files under the conductivity's own columns, the report on a log axis, the
command (its own results folder, the options that are for activation energies refused) and the window."""

import contextlib
import csv
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from SelectingTopMaterial import Criteria, CriteriaError, Filters, cli, exporters, html_report, select
from SelectingTopMaterial.about import results_folder
from SelectingTopMaterial.criteria import CONDUCTIVITY_CRITERIA, IONIC_CONDUCTIVITY
from SelectingTopMaterial.selection import representative, select_from, select_from_each
from SelectingTopMaterial.tests.test_selection import COMPOSITIONS, row, value, write_database

COLUMNS = ["paper_id", "material_formula", "ionic_conductivity_S_cm", "reported_as", "extracted_from", "page",
           "plausibility", "composition", "structure", "temperature", "pressure", "data_origin", "transport_component",
           "mobile_ion", "attribution", "n_assumed", "basis", "confidence", "source", "section", "sentence"]


def sigma_row(formula, sigma, paper="A.pdf", temperature="298.1 K", assumed=False, **answers):
    """A row of ionic_conductivity.csv as the extraction writes it."""
    answered = {
        "paper_id": paper, "material_formula": formula, "ionic_conductivity_S_cm": sigma, "reported_as": "σ",
        "extracted_from": "Text", "page": "2", "plausibility": "in range",
        "composition": json.dumps(COMPOSITIONS.get(formula, {})) if formula in COMPOSITIONS else "NONE",
        "structure": "argyrodite", "temperature": "room temperature" if assumed else temperature,
        "pressure": "ambient pressure", "data_origin": "experimental", "transport_component": "total",
        "mobile_ion": "Li+", "attribution": "this work", "n_assumed": "1",
        "basis": "temperature: assumed (an ionic conductivity quoted without a temperature)" if assumed
        else "temperature: stated", "confidence": 0.8, "source": "Text", "section": "Results",
        "sentence": f"{formula} conducts {sigma} S/cm."}
    answered.update(answers)
    return answered


def write_conductivities(folder: Path, rows) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "ionic_conductivity.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return folder


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.criteria = Criteria.load(CONDUCTIVITY_CRITERIA)
        self.database = write_conductivities(self.tmp / "web_output", [
            sigma_row("Li6PS5Cl", 2e-3), sigma_row("Li6PS5Cl", 4e-3, paper="B.pdf", temperature="room temperature"),
            sigma_row("Li7La3Zr2O12", 5e-4, temperature="303.1 K"),
            sigma_row("Li7La3Zr2O12", 0.1, temperature="573.1 K"),     # not at room temperature: no part
            sigma_row("Na3Zr2Si2PO12", 1e-3, assumed=True),             # on the limit, its temperature assumed
            sigma_row("LiFePO4", 1e-9)])
        write_database(self.database, [row("Li6PS5Cl", 0.2)])          # beside it, the activation energies


class CriteriaTests(unittest.TestCase):
    def test_the_classes_the_higher_the_better(self):
        criteria = Criteria.load(CONDUCTIVITY_CRITERIA)
        self.assertEqual(criteria.q, IONIC_CONDUCTIVITY)
        self.assertEqual([c.rule for c in criteria.classes],
                         ["σ ≥ 1.0e-3 S/cm", "1.0e-4 ≤ σ < 1.0e-3 S/cm", "1.0e-5 ≤ σ < 1.0e-4 S/cm", "σ < 1.0e-5 S/cm"])
        for sigma, name in ((1e-2, "Superionic"), (1e-3, "Superionic"), (0.001 * (1 - 1e-12), "Superionic"),
                            (9.9e-4, "Performant"), (1e-4, "Performant"), (5e-5, "Acceptable"), (1e-6, "Rejected")):
            self.assertEqual(criteria.classify(sigma).name, name, sigma)

    def test_borderline_in_decades(self):
        criteria = Criteria.load(CONDUCTIVITY_CRITERIA)
        self.assertEqual(criteria.nearest_limit(1.2e-3), 1e-3)  # 0.08 decade from it
        self.assertIsNone(criteria.nearest_limit(2e-3))          # 0.3 decade

    def test_a_wrong_conductivity_file_is_refused(self):
        for text, why in (('quantity = "ionic_conductivity"\n[[class]]\nname = "A"\nbelow = 1e-3\n', "above"),
                          ('quantity = "ionic_conductivity"\n[[class]]\nname = "A"\nabove = 1e-4\n'
                           '[[class]]\nname = "B"\nabove = 1e-3\n', "falling"),
                          ('quantity = "resistance"\n[[class]]\nname = "A"\nbelow = 1\n', "unknown quantity")):
            with self.subTest(why), self.assertRaisesRegex(CriteriaError, why):
                import tomllib
                Criteria.from_mapping(tomllib.loads(text))


class RankingTests(Folder):
    def test_the_highest_first_at_room_temperature(self):
        ranking = select_from([self.database], self.criteria)
        names = [(m.material, m.energy_class.name) for m in ranking.materials]
        self.assertEqual(names, [("Li6PS5Cl", "Superionic"), ("Na3Zr2Si2PO12", "Superionic"),
                                 ("Li7La3Zr2O12", "Performant"), ("LiFePO4", "Rejected")])
        llzo = ranking.materials[2]
        self.assertEqual((llzo.energy_eV, len(llzo.values)), (5e-4, 1))  # its 573 K value takes no part
        self.assertEqual(ranking.databases[0].other_temperature, 1)
        self.assertAlmostEqual(ranking.materials[0].energy_eV, (2e-3 * 4e-3) ** 0.5, delta=1e-8)  # on the log scale
        nasicon = ranking.materials[1]
        self.assertIn("room temperature assumed (1 of 1 value)", nasicon.checks)
        self.assertIn("borderline (1.0e-3 S/cm limit)", nasicon.checks)

    def test_only_the_temperatures_the_papers_state_when_asked(self):
        ranking = select_from([self.database], self.criteria)
        stated = select(ranking.materials[0].values + ranking.materials[1].values, self.criteria,
                        filters=Filters(stated_temperature=True))
        self.assertEqual([m.material for m in stated.materials], ["Li6PS5Cl"])

    def test_the_conductivities_checked_by_hand(self):
        """A wrong one takes no part, a corrected one as corrected, and “verified only” keeps the checked ones alone."""
        from LocalExtraction.verification import CORRECT, CORRECTED, IONIC, WRONG, Verifications
        with (self.database / "ionic_conductivity.csv").open(encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
        store, first = Verifications.of(self.database, self.tmp / "home", IONIC), rows[0]["material_formula"]
        store.set(rows[0], CORRECTED, {"ionic_conductivity_S_cm": "9e-3"})
        store.set(rows[1], WRONG)
        store.set(rows[2], CORRECT)
        everything = select_from_each([self.database], self.criteria, verifications=self.tmp / "home", bootstrap=0)["Li/total"]
        self.assertEqual({m.material: m.energy_eV for m in everything.materials}[first], 9e-3)
        self.assertEqual(everything.databases[0].marked_wrong, 1)
        only = select_from_each([self.database], self.criteria, verifications=self.tmp / "home", bootstrap=0,
                                filters=Filters(verified_only=True))["Li/total"]
        self.assertTrue(only.materials)
        self.assertTrue(all(v.verification for m in only.materials for v in m.values))
        self.assertLess(only.values_used, everything.values_used)

    def test_the_policies_best_and_worst(self):
        values = [value("Li6PS5Cl", 1e-3), value("Li6PS5Cl", 1e-5)]
        self.assertEqual(representative(values, "optimistic", IONIC_CONDUCTIVITY), 1e-3)
        self.assertEqual(representative(values, "conservative", IONIC_CONDUCTIVITY), 1e-5)
        self.assertAlmostEqual(representative(values, "consensus", IONIC_CONDUCTIVITY), 1e-4)

    def test_the_activation_energies_beside_it_are_still_ranked_by_default(self):
        ranking = select_from([self.database], Criteria.load())
        self.assertEqual([(m.material, m.energy_eV) for m in ranking.materials], [("Li6PS5Cl", 0.2)])


class FilesTests(Folder):
    def test_the_tables_and_the_report_name_the_conductivity(self):
        selections = select_from_each([self.database], self.criteria, bootstrap=20)
        out = self.tmp / "out"
        written = cli.write_rankings(selections, out, cli.FORMATS, None)
        with (out / "Li" / "total" / "all_materials.csv").open(encoding="utf-8-sig") as handle:
            materials = list(csv.DictReader(handle))
        self.assertEqual(list(materials[0])[3:6], ["ionic_conductivity_S_cm", "sigma_min_S_cm", "sigma_max_S_cm"])
        self.assertNotIn("activation_energy_eV", materials[0])
        with (out / "Li" / "total" / "values.csv").open(encoding="utf-8-sig") as handle:
            values = list(csv.DictReader(handle))
        self.assertIn("temperature_assumed", values[0])
        with (out / "summary.csv").open(encoding="utf-8-sig") as handle:
            self.assertIn("best_sigma_S_cm", next(csv.DictReader(handle)))
        page = (out / "Li" / "total" / "report.html").read_text(encoding="utf-8")
        self.assertIn("Top Li+ conductors by total ionic conductivity at room temperature", page)
        self.assertIn('"log":true', page)
        data = exporters.payload(selections["Li/total"])
        self.assertEqual(data["criteria"]["classes"][0]["below"], None)  # Superionic: no upper end
        self.assertIn("report.html", [p.name for p in written["Li/total"]])


class CommandTests(Folder):
    def run_cli(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli._main([*words, "--all-values"])  # a handful of values: none passes the strict rules
        return code, out.getvalue(), err.getvalue()

    def test_rank_by_conductivity_into_its_own_folder(self):
        code, said, _ = self.run_cli("--rank-by", "ionic-conductivity", "--source", str(self.database),
                                     "--out", str(self.tmp / "sigma"), "--no-color", "--bootstrap", "0")
        self.assertEqual(code, 0)
        self.assertIn("materials ranked by ionic conductivity at room temperature", said)
        self.assertIn("σ (S/cm)", said)
        self.assertTrue((self.tmp / "sigma" / "Li" / "total" / "all_materials.csv").exists())
        self.assertEqual(results_folder("ionic_conductivity").name, "results_ionic_conductivity")

    def test_what_is_for_activation_energies_is_refused(self):
        code, _, err = self.run_cli("--rank-by", "ionic-conductivity", "--source", str(self.database),
                                    "--no-files", "--kind", "arrhenius")
        self.assertEqual(code, 2)
        self.assertIn("activation energies", err)
        code, _, err = self.run_cli("--source", str(self.database), "--no-files", "--stated-temperature-only")
        self.assertEqual(code, 2)
        code, _, err = self.run_cli("--rank-by", "ionic-conductivity", "--criteria",
                                    str(Path(cli.__file__).with_name("criteria.toml")), "--no-files")
        self.assertEqual(code, 2)
        self.assertIn("ranks by activation energy", err)


from SelectingTopMaterial.tests.test_gui import _has_screen  # noqa: E402


@unittest.skipUnless(_has_screen(), "the window needs a screen")
class WindowTests(Folder):
    def test_the_window_ranks_by_either(self):
        import tkinter as tk
        from SelectingTopMaterial import gui
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        with mock.patch("tkinter.messagebox.showerror"), mock.patch("tkinter.messagebox.showinfo"):
            app = gui.App(root, sources=[self.database], out_dir=self.tmp / "results", strict=False)
            self.assertTrue(app.wait_ranked())
            self.assertEqual(app.selections["Li/total"].materials[0].energy_eV, 0.2)  # by activation energy first
            app.rank_by_var.set("ionic_conductivity")
            app._rank_by_changed()
            self.assertTrue(app.wait_ranked())
        self.assertEqual(str(app.kind_box.cget("state")), "disabled")
        self.assertEqual(app.table.heading("ea", "text"), "σ (S/cm)")
        first = app.table.item(app.table.get_children()[0], "values")
        self.assertEqual((first[1], first[2]), ("Li6PS5Cl", "Superionic"))
        self.assertEqual(app.policy_label.get(), "σ of a material")


if __name__ == "__main__":
    unittest.main()
