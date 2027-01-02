# mme/datasets/tests/test_export.py
"""ML datasets: the values a family, a property, a component, an origin and the filters keep; the checks by hand
applied; one row per material; the folder in Ready for ML; the command and the step-by-step window."""

import csv
import json
import math
import tempfile
import unittest
from pathlib import Path

from mme.extraction.tests.test_gui import has_screen, tk
from mme.extraction.verification import COLUMNS as VERIFY_COLUMNS, row_id
from mme.datasets import cli, export
from mme.datasets.export import Settings

EA = ["paper_id", "title", "material_formula", "activation_energy_eV", "plausibility", "needs_check", "energy_kind",
      "temperature", "data_origin", "transport_component", "mobile_ion", "attribution", "confidence", "page", "sentence",
      "database", "material_key", "crystal_structure", "structure_family", "extracted_from"]
SIGMA = [c if c != "activation_energy_eV" else "ionic_conductivity_S_cm" for c in EA if c != "energy_kind"] + ["basis"]
PELLET = "temperature: stated | component: assumed (a measured value: bulk and grain boundaries together unless one is named)"


def ea(paper, formula, value, component="bulk", origin="experimental", kind="arrhenius", plausibility="in range",
       attribution="this work", needs="no"):
    return {"paper_id": paper, "title": f"Paper {paper}", "material_formula": formula, "activation_energy_eV": value,
            "plausibility": plausibility, "needs_check": needs, "energy_kind": kind, "temperature": "300-500 K",
            "data_origin": origin, "transport_component": component, "mobile_ion": "Li+", "attribution": attribution,
            "confidence": "0.9", "page": "3", "sentence": f"{formula} shows {value} eV.", "database": "web_output",
            "material_key": formula, "crystal_structure": "garnet", "structure_family": "oxide", "extracted_from": "Text"}


def write(path: Path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        garnet = self.home / "Classification" / "by_property" / "crystal_structure" / "garnet" / "all_values"
        self.rows = [ea("p1", "Li7La3Zr2O12", "0.30"), ea("p2", "Li7La3Zr2O12", "0.34"),
                     ea("p3", "Li6.4La3Zr1.4Ta0.6O12", "0.40"),
                     ea("p4", "Li7La3Zr2O12", "0.50", component="total"),
                     ea("p5", "Li7La3Zr2O12", "0.20", origin="simulation"),
                     ea("p6", "Li7La3Zr2O12", "0.25", kind="migration_barrier"),
                     ea("p7", "LiCoO2", "0.6", plausibility="check: it is an electrode material"),
                     ea("p8", "Li7La3Zr2O12", "0.33", attribution="cited"),
                     ea("p9", "Li6.5La3Zr1.5Nb0.5O12", "0.90")]
        write(garnet / "activation_energy.csv", EA, self.rows)
        # q1: no component named (taken as total); q2: “total” in its sentence; q3: in a table's heading.
        sigma = [dict(ea("q1", "Li7La3Zr2O12", "0", component="total"), ionic_conductivity_S_cm="5e-4",
                      temperature="room temperature", basis=PELLET),
                 dict(ea("q2", "Li7La3Zr2O12", "0", component="total"), ionic_conductivity_S_cm="1e-3",
                      temperature="298.1 K", basis='component: stated ("total ionic conductivity") | ion: stated'),
                 dict(ea("q3", "Li7La3Zr2O12", "0", component="total"), ionic_conductivity_S_cm="2e-2",
                      temperature="573.1 K", basis='component: table ("σ_total")')]
        write(garnet / "ionic_conductivity.csv", SIGMA, sigma)
        # Li6.5…Nb0.5 at 0.90 eV marked wrong by hand; Li6.4…Ta0.6 corrected to 0.42.
        checks = self.home / "Verification" / "web_output.csv"
        write(checks, VERIFY_COLUMNS, [
            {"value_id": row_id(self.rows[8]), "verdict": "wrong"},
            {"value_id": row_id(self.rows[2]), "verdict": "corrected", "corrected_activation_energy_eV": "0.42"},
            {"value_id": row_id(self.rows[0]), "verdict": "correct"}])

    def settings(self, **values):
        return Settings(**{"family": "garnet", "target": "Ea", "component": "bulk", "origin": "experimental", **values})

    def test_the_families_are_the_classes_and_the_databases(self):
        found = export.families(self.home)
        self.assertEqual([f.key for f in found], ["crystal_structure/garnet"])
        self.assertEqual(export.counts(found[0]), {"Ea": 9, "sigma": 3, "sigma_e": 0, "D": 0})
        self.assertEqual(export.find_family("GARNET", self.home).key, "crystal_structure/garnet")
        with self.assertRaises(ValueError):
            export.find_family("perovskite", self.home)

    def test_the_class_folders_of_earlier_versions_are_read_until_the_next_classification(self):
        old = self.home / "Classification" / "crystal_structure"
        write(old / "NASICON" / "activation_energy.csv", EA, [ea("p1", "Li1.3Al0.3Ti1.7(PO4)3", "0.30")])
        self.assertEqual([f.key for f in export.families(self.home)], ["crystal_structure/garnet"])  # the new ones win
        (self.home / "Classification" / "by_property").rename(self.home / "elsewhere")
        self.assertEqual([f.key for f in export.families(self.home)], ["crystal_structure/NASICON"])

    def test_each_filter_keeps_only_comparable_values_and_says_why_the_others_went(self):
        chosen = export.select(self.settings(), self.home)
        kept = sorted((r["paper_id"], r["activation_energy_eV"]) for r in chosen.kept)
        self.assertEqual(kept, [("p1", "0.30"), ("p2", "0.34"), ("p3", "0.42")])  # p3 as corrected by hand
        reasons = chosen.reasons()
        for why in ("component is total", "origin is simulation", "kind of energy is migration_barrier",
                    "flagged by the extraction (plausibility)", "result of cited", "marked wrong by hand"):
            self.assertEqual(reasons.get(why), 1, why)
        self.assertEqual((chosen.materials(), chosen.papers()), (2, 3))
        only = export.select(self.settings(verified_only=True), self.home)
        self.assertEqual(sorted(r["paper_id"] for r in only.kept), ["p1", "p3"])

    def test_the_checks_by_hand_of_the_conductivities(self):
        """“Checked by hand only” kept every conductivity, checked or not."""
        from mme.extraction.verification import CORRECTED, IONIC, WRONG, Verifications, store_path
        with open(self.home / "Classification/by_property/crystal_structure/garnet/all_values/ionic_conductivity.csv",
                  encoding="utf-8-sig") as f:
            sigma = list(csv.DictReader(f))
        store = Verifications(store_path(Path("web_output"), self.home, IONIC), IONIC)
        store.set(sigma[0], CORRECTED, {"ionic_conductivity_S_cm": "7e-4"})
        store.set(sigma[1], WRONG)
        chosen = export.select(self.settings(target="sigma", component="any"), self.home)
        self.assertEqual(sorted(r["ionic_conductivity_S_cm"] for r in chosen.kept), ["2e-2", "7e-4"])
        self.assertEqual(chosen.reasons().get("marked wrong by hand"), 1)
        only = export.select(self.settings(target="sigma", component="any", verified_only=True), self.home)
        self.assertEqual([r["paper_id"] for r in only.kept], ["q1"])

    def test_the_dataset_folder_has_one_row_per_material_and_everything_to_check_it(self):
        folder, = export.generate(self.settings(), self.home)
        self.assertEqual(folder, self.home / "Ready for ML" / "garnet_Ea_bulk_experimental_arrhenius_Li")
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         ["README.md", "dataset.csv", "excluded.csv", "settings.json", "values.csv"])
        with open(folder / "dataset.csv", encoding="utf-8-sig") as f:
            rows = {r["material"]: r for r in csv.DictReader(f)}
        llzo = rows["Li7La3Zr2O12"]
        self.assertEqual((llzo["target"], llzo["n_values"], llzo["n_papers"], llzo["verified_values"]), ("0.32", "2", "2", "1"))
        self.assertEqual(llzo["group"], "garnet")
        with open(folder / "values.csv", encoding="utf-8-sig") as f:
            self.assertIn("shows 0.30 eV", next(csv.DictReader(f))["sentence"])
        with open(folder / "excluded.csv", encoding="utf-8-sig") as f:
            self.assertEqual(len(list(csv.DictReader(f))), 6)
        readme = (folder / "README.md").read_text(encoding="utf-8")
        for words in ("2 materials", "Split by group", "component is total"):
            self.assertIn(words, readme)
        again = Settings(**{k: v for k, v in json.loads((folder / "settings.json").read_text()).items()
                            if k in Settings.__dataclass_fields__})
        self.assertEqual(export.select(again, self.home).kept, export.select(self.settings(), self.home).kept)

    def test_conductivities_are_learned_in_log10_and_room_temperature_is_understood(self):
        chosen = export.select(Settings(family="garnet", target="sigma", temperature="room"), self.home)
        self.assertEqual(sorted(r["paper_id"] for r in chosen.kept), ["q1", "q2"])  # not the 573 K value
        self.assertEqual(export.temperature_K("600-1200 K")[:2], (600.0, 1200.0))
        self.assertEqual(export.temperature_K("25 °C")[2], True)
        folder, = export.generate(Settings(family="garnet", target="sigma", temperature="room"), self.home)
        with open(folder / "dataset.csv", encoding="utf-8-sig") as f:
            row = next(csv.DictReader(f))
        self.assertAlmostEqual(float(row["log10_target"]), math.log10(7.5e-4), places=3)

    def test_total_is_split_into_stated_in_the_paper_and_assumed(self):
        def kept(component):
            chosen = export.select(Settings(family="garnet", target="sigma", component=component), self.home)
            return sorted(r["paper_id"] for r in chosen.kept), chosen.reasons()
        self.assertEqual(kept("total")[0], ["q1", "q2", "q3"])
        stated, reasons = kept("total_stated")
        self.assertEqual(stated, ["q2", "q3"])  # its sentence, a table's heading
        self.assertEqual(reasons, {"component is total (assumed)": 1})
        self.assertEqual(kept("total_assumed")[0], ["q1"])
        self.assertEqual(export.component_basis({"basis": "component: caption of Figure 3 (…)"}), "stated")
        self.assertEqual(export.component_basis({"basis": "component: not stated"}), "assumed")
        self.assertEqual(export.component_basis({}), "")  # a database without the column: not known
        self.assertTrue(export.component_matches({"transport_component": "total"}, "total"))
        self.assertFalse(export.component_matches({"transport_component": "total"}, "total_stated"))

        folder, = export.generate(Settings(family="garnet", target="sigma", component="total", per_material=False),
                                 self.home)
        with open(folder / "values.csv", encoding="utf-8-sig") as f:
            said = {r["paper_id"]: r["component_basis"] for r in csv.DictReader(f)}
        self.assertEqual(said, {"q1": "assumed", "q2": "stated", "q3": "stated"})
        readme = (folder / "README.md").read_text(encoding="utf-8")
        self.assertIn("The component is assumed for 1 of the 3 values", readme)
        self.assertIn("total (stated or assumed)", readme)
        folder, = export.generate(Settings(family="garnet", target="sigma", component="total_stated"), self.home)
        self.assertEqual(folder.name, "garnet_sigma_total_stated_Li")
        self.assertNotIn("is assumed for", (folder / "README.md").read_text(encoding="utf-8"))

    def test_a_dataset_name_never_leaves_ready_for_ml(self):
        folder, = export.generate(self.settings(name="../../outside/x"), self.home)
        self.assertEqual(folder.parent, self.home / "Ready for ML")
        self.assertEqual(export.safe_name(".."), "")

    def test_two_spellings_of_one_material_are_one_material(self):
        a = {"material_formula": "Li1.3Al0.3Ti1.7(PO4)3", "composition": '{"Li": 1.3, "Al": 0.3, "Ti": 1.7, "P": 3.0, "O": 12.0}'}
        b = {"material_formula": "Li1.3Ti1.7Al0.3(PO4)3", "composition": '{"Ti": 1.7, "Li": 1.3, "Al": 0.3, "O": 12.0, "P": 3.0}'}
        self.assertEqual(export.material_of(a), export.material_of(b))
        self.assertEqual(export.material_of({"material_key": "K", "material_formula": "x"}), "K")

    def test_settings_that_keep_nothing_are_refused(self):
        with self.assertRaises(ValueError):
            export.generate(self.settings(value_min=5.0), self.home)

    def test_the_command(self):
        from unittest import mock
        with mock.patch.object(export, "home", return_value=self.home):
            self.assertEqual(cli._main(["--family", "garnet", "--target", "Ea", "--component", "bulk",
                                        "--origin", "experimental"]), 0)
            self.assertTrue((self.home / "Ready for ML" / "garnet_Ea_bulk_experimental_arrhenius_Li" / "dataset.csv").is_file())
            self.assertEqual(cli._main(["--family", "garnet", "--target", "sigma", "--component", "total_assumed"]), 0)
            self.assertTrue((self.home / "Ready for ML" / "garnet_sigma_total_assumed_Li" / "dataset.csv").is_file())
            self.assertEqual(cli._main(["--list"]), 0)
            self.assertEqual(cli._main(["--target", "Ea"]), 2)  # no family


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(ExportTests):
    def test_the_steps_are_those_of_the_last_time(self):
        from mme.datasets.gui import MLWindow
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)

        def opened():
            top = tk.Toplevel(root)
            top.attributes("-alpha", 0.0)
            return MLWindow(top, home=self.home)
        window = opened()
        window.choose_family(0)
        window.choose_target("Ea")
        window.choose_component("bulk")
        self.assertEqual(len(opened().steps), 4)  # as far as it went
        window.choose_origin("experimental")
        window.vars["value_max"].set("0.9")
        window.vars["keep_duplicates"].set(True)
        window.vars["min_values"].set("1")
        window.vars["name"].set("mine")
        again = opened()
        self.assertEqual(len(again.steps), 6)
        self.assertEqual(again.settings(), window.settings())
        self.assertEqual((again.vars["name"].get(), again.vars["value_max"].get()), ("mine", "0.9"))
        again.choose_target("sigma")
        again.choose_component("total_assumed")
        again.choose_origin("experimental")
        self.assertEqual(again.vars["value_max"].get(), "")  # the range of an energy is not one of a conductivity
        self.assertTrue(again.vars["keep_duplicates"].get())
        self.assertNotEqual(again.vars["name"].get(), "mine")  # nor is its name that of the other dataset

    def test_the_window_asks_step_by_step_then_generates(self):
        from mme.datasets.gui import MLWindow
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        window = MLWindow(root, home=self.home)
        self.assertEqual(len(window.steps), 1)  # only ① the family at first
        window.choose_family(0)
        self.assertEqual(len(window.steps), 2)
        window.choose_target("Ea")
        window.choose_component("bulk")
        self.assertEqual(len(window.steps), 4)
        window.choose_origin("experimental")
        self.assertEqual(len(window.steps), 6)  # ⑤ the filters and ⑥ the button
        root.update()
        self.assertIn("2 materials · 3 values from 3 papers", window.preview.get())
        self.assertEqual(window.generate_button.cget("text"), "Generate the dataset for ML")
        folder = window.generate()
        self.assertTrue((folder / "dataset.csv").is_file())
        self.assertIn("Dataset written", window.result.get())
        self.assertEqual([window.book.tab(tab, "text") for tab in window.book.tabs()], ["Dataset", "Activity"])
        window.activity._flush()
        said = [line.split("\t")[2:] for line in window.activity.shown().split("\n")]
        self.assertEqual([word for word, _ in said], ["STEP", "DONE", "DONE"])  # the same log as the other windows
        self.assertIn("2 materials, 3 values", said[1][1])
        result = root._mme_result.results["ML datasets"].outcome
        self.assertEqual([(s.value, s.label) for s in result.stats[:3]], [("2", "materials"), ("3", "values"), ("3", "papers")])
        root._mme_result.destroy()
        window.choose_target("sigma")  # an earlier answer changed: the later steps go
        self.assertEqual(len(window.steps), 3)
        choices = [w.cget("text") for w in window.steps[2].winfo_children()]
        self.assertIn("Total (stated or assumed)  (3 values)", choices)
        self.assertIn("stated in the paper  (2 values)", choices)
        self.assertTrue(any(text.startswith("assumed") and text.endswith("(1 values)") for text in choices))
        window.choose_component("total_assumed")
        texts = [w.cget("text") for w in window.steps[3].winfo_children()]
        self.assertIn("Experimental (measured)  (1 values)", texts)


if __name__ == "__main__":
    unittest.main()
