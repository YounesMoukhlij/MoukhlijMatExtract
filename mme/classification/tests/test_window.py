# mme/classification/tests/test_window.py
"""The activation energies of each class told apart by transport component (bulk, grain boundary,
total) — in the files the classification writes and in its window. On small made-up databases in a
temporary folder; the window tests are skipped without a screen (as they are with MME_NO_WINDOW_TESTS=1).

    python -m pytest mme/classification
"""

from __future__ import annotations

import csv
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mme.classification.database import classify, energies_of, read, write
from mme.classification.gui import NO_VALUE, SIDE_BY_SIDE, kept

try:
    import tkinter as tk
except ImportError:  # a Python built without Tk
    tk = None

COMPOSITIONS = {"Li7La3Zr2O12": {"La": 3.0, "Li": 7.0, "O": 12.0, "Zr": 2.0},
                "Li6PS5Cl": {"Cl": 1.0, "Li": 6.0, "P": 1.0, "S": 5.0}}
ENERGY_COLUMNS = ["paper_id", "material_formula", "activation_energy_eV", "data_origin", "transport_component",
                  "attribution", "basis", "material_id", "sentence"]
# (paper, formula, Ea, origin, component, stated?, attribution)
ENERGIES = [
    ("A.pdf", "Li7La3Zr2O12", 0.30, "experimental", "bulk", True, "this work"),
    ("A.pdf", "Li7La3Zr2O12", 0.52, "experimental", "grain_boundary", True, "this work"),
    ("A.pdf", "Li7La3Zr2O12", 0.42, "experimental", "total", False, "this work"),
    ("B.pdf", "Li7La3Zr2O12", 0.24, "simulation", "bulk", False, "cited"),
    ("B.pdf", "Li6PS5Cl", 0.21, "simulation", "bulk", False, "this work"),
]


def _write(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def make_database(folder: Path) -> Path:
    folder.mkdir(parents=True)
    pairs = sorted({(paper, formula) for paper, formula, *_ in ENERGIES})
    ids = {pair: f"MAT_{n}" for n, pair in enumerate(pairs, 1)}
    _write(folder / "materials.csv", ["paper_id", "material_id", "raw_formula", "normalized_formula", "elements", "structure"],
           [{"paper_id": p, "material_id": ids[(p, f)], "raw_formula": f, "normalized_formula": f,
             "elements": json.dumps(COMPOSITIONS[f]), "structure": "NONE"} for p, f in pairs])
    _write(folder / "activation_energy.csv", ENERGY_COLUMNS, [
        {"paper_id": p, "material_formula": f, "activation_energy_eV": e, "data_origin": origin, "transport_component": c,
         "attribution": who, "material_id": ids[(p, f)], "sentence": f"{f}: {e} eV.",
         "basis": f"origin: stated; component: {'stated (the paper says so)' if stated else 'assumed (measured on a pellet)'}"}
        for p, f, e, origin, c, stated, who in ENERGIES])
    _write(folder / "ionic_conductivity.csv", ["paper_id", "material_formula", "ionic_conductivity_S_cm",
                                                "transport_component", "material_id"], [
        {"paper_id": "A.pdf", "material_formula": "Li7La3Zr2O12", "ionic_conductivity_S_cm": sigma, "transport_component": c,
         "material_id": ids[("A.pdf", "Li7La3Zr2O12")]} for sigma, c in (("0.0001", "total"), ("1e-06", "grain boundary"))])
    _write(folder / "papers.csv", ["paper_id", "title"], [{"paper_id": p, "title": p} for p in ("A.pdf", "B.pdf")])
    return folder


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


class ComponentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.database = make_database(self.tmp / "web_output")
        self.classified = classify([read(self.database)])

    def test_each_activation_energy_says_its_component_and_how_that_is_known(self):
        energies = energies_of(self.classified)
        self.assertEqual(sorted(zip(energies.material, energies.component, energies.component_basis, energies.Ea_eV)),
                         [("Li6PS5Cl", "bulk", "assumed", 0.21), ("Li7La3Zr2O12", "bulk", "assumed", 0.24),
                          ("Li7La3Zr2O12", "bulk", "stated", 0.30), ("Li7La3Zr2O12", "grain_boundary", "stated", 0.52),
                          ("Li7La3Zr2O12", "total", "assumed", 0.42)])
        self.assertEqual(set(energies.crystal_structure), {"garnet", "argyrodite"})

    def test_the_classes_are_written_with_bulk_grain_boundary_and_total_apart(self):
        out = self.tmp / "classes"
        write(self.classified, out)
        garnet = {row["crystal_structure"]: row for row in read_csv(out / "by_property" / "crystal_structure" / "summary.csv")}["garnet"]
        self.assertEqual((garnet["n_Ea_bulk"], garnet["Ea_bulk_min_eV"], garnet["Ea_bulk_min_material"], garnet["Ea_bulk_median_eV"]),
                         ("2", "0.24", "Li7La3Zr2O12", "0.27"))
        self.assertEqual((garnet["n_Ea_grain_boundary"], garnet["Ea_grain_boundary_min_eV"]), ("1", "0.52"))
        self.assertEqual((garnet["n_Ea_total"], garnet["Ea_total_min_eV"]), ("1", "0.42"))
        argyrodite = {row["crystal_structure"]: row for row in read_csv(out / "by_property" / "crystal_structure" / "summary.csv")}["argyrodite"]
        self.assertEqual(argyrodite["Ea_total_min_eV"], "no total value reported")  # an answer, never an empty cell
        by_component = read_csv(out / "by_property" / "structure_families" / "activation_energy_by_component.csv")
        self.assertEqual([(r["structure_family"], r["component"], r["n_values"], r["n_component_stated"]) for r in by_component],
                         [("oxide", "bulk", "2", "1"), ("oxide", "grain_boundary", "1", "1"), ("oxide", "total", "1", "0"),
                          ("sulfide", "bulk", "1", "0"), ("sulfide", "grain_boundary", "0", "0"), ("sulfide", "total", "0", "0")])
        materials = read_csv(out / "by_property" / "crystal_structure" / "garnet" / "all_values" / "materials.csv")
        self.assertEqual((materials[0]["Ea_bulk_min_eV"], materials[0]["Ea_grain_boundary_min_eV"], materials[0]["n_Ea_total"]),
                         ("0.24", "0.52", "1"))
        for row in read_csv(out / "all_materials.csv"):
            self.assertFalse({"", "NONE"} & set(row.values()), row)

    def test_each_class_says_its_activation_energies_per_ion_and_component(self):
        out = self.tmp / "classes"
        write(self.classified, out)
        subs = read_csv(out / "by_property" / "crystal_structure" / "activation_energy_by_component.csv")
        self.assertEqual([(r["crystal_structure"], r["mobile_ion"], r["component"], r["n_values"]) for r in subs],
                         [("argyrodite", "Li+", "bulk", "1"), ("argyrodite", "Li+", "grain_boundary", "0"),
                          ("argyrodite", "Li+", "total", "0"), ("garnet", "Li+", "bulk", "2"),
                          ("garnet", "Li+", "grain_boundary", "1"), ("garnet", "Li+", "total", "1")])
        empty = next(r for r in subs if (r["crystal_structure"], r["component"]) == ("argyrodite", "total"))
        self.assertEqual(empty["min_eV"], "no total activation energy reported")

    def test_the_filters_choose_which_activation_energies_count(self):
        energies = energies_of(self.classified)
        self.assertEqual(len(kept(energies)), 5)
        self.assertEqual(sorted(kept(energies, origin="experiment").Ea_eV), [0.30, 0.42, 0.52])
        self.assertEqual(sorted(kept(energies, origin="simul").Ea_eV), [0.21, 0.24])
        self.assertEqual(sorted(kept(energies, this_work=True).Ea_eV), [0.21, 0.30, 0.42, 0.52])
        self.assertEqual(sorted(kept(energies, stated=True).component), ["bulk", "grain_boundary"])

    def test_the_classification_says_how_far_it_is(self):
        from mme.classification.gui import run
        said = []
        result = run([self.database], Path(tempfile.mkdtemp()) / "classes", progress=lambda f, text, *rest: said.append((f, text)))
        self.assertFalse(result.error)
        fractions = [f for f, _ in said]
        self.assertEqual(fractions, sorted(fractions))                     # it only goes forward
        self.assertEqual(fractions[-1], 1.0)                               # to the end
        texts = " ".join(text for _, text in said)
        for step in ("Step 1 of 4 · reading the databases", "Step 2 of 4 · classifying", "Step 3 of 4 · writing",
                     "Step 4 of 4 · classification by property — family"):
            self.assertIn(step, texts)

    def test_a_database_without_components_still_classifies(self):
        rows = read_csv(self.database / "activation_energy.csv")
        _write(self.database / "activation_energy.csv", ["paper_id", "material_formula", "activation_energy_eV", "material_id"], rows)
        energies = energies_of(classify([read(self.database)]))
        self.assertEqual(set(energies.component), {"not given by the database"})
        self.assertEqual(set(energies.component_basis), {"not given by the database"})


from mme.extraction.tests.test_gui import has_screen as _has_screen  # noqa: E402  (one check, made safely)


@unittest.skipUnless(_has_screen(), "the window needs a screen")
class WindowTests(unittest.TestCase):
    def setUp(self):
        from mme.classification.gui import App
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.database = make_database(self.tmp / "web_output")
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)  # built, but not in the way
        self.addCleanup(self.root.destroy)
        self.out = self.tmp / "classes"
        self.app = App(self.root, [self.database], self.out)
        self.app.classify()  # the window waits for it: test_nothing_is_classified_until_the_button_is_pressed
        deadline = time.time() + 30
        while self.app.result.classified is None and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)

    def test_the_settings_are_those_of_the_last_time(self):
        from mme.classification import gui

        def opened(**options):
            top = tk.Toplevel(self.root)
            top.attributes("-alpha", 0.0)
            with mock.patch.object(gui, "DEFAULT_SOURCES", (self.database,)), \
                    mock.patch("mme.ranking.loader.job_databases", return_value=[]):
                return gui.App(top, **options)
        app = opened()
        app.write_files.set(False)
        app.out.var.set(str(self.tmp / "mine"))
        app.origin.set(list(gui.ORIGINS)[1])
        app.this_work.set(True)
        app.stated.set(True)
        app.view.set(list(gui.VIEWS)[1])
        app.sources[self.database].set(False)
        again = opened()
        self.assertEqual((again.write_files.get(), again.out.get(), again.origin.get(), again.this_work.get(),
                          again.stated.get(), again.view.get(), again.sources[self.database].get()),
                         (False, str(self.tmp / "mine"), list(gui.ORIGINS)[1], True, True, list(gui.VIEWS)[1], False))
        named = opened(sources=[self.database], out_dir=self.out, write_files=True)
        self.assertEqual((named.write_files.get(), named.sources[self.database].get()), (True, True))

    def test_nothing_is_classified_until_the_button_is_pressed(self):
        from mme.classification import gui
        top = tk.Toplevel(self.root)
        top.attributes("-alpha", 0.0)
        out = self.tmp / "not yet"
        with mock.patch.object(gui, "run", return_value=gui.Result(error="stopped here")) as run:
            app = gui.App(top, [self.database], out)
            self.settle(0.3)
            run.assert_not_called()
            self.assertFalse(app.busy() or out.exists())
            self.assertIn("press Classify everything", app.status.cget("text"))
            app.classify_button.invoke()
            self.settle(0.5)
            run.assert_called_once()

    def test_evaluate_opens_the_evaluation_of_the_database_ticked(self):
        from mme.evaluation import gui as evaluation
        with mock.patch.object(evaluation, "EvaluationDialog") as dialog, \
                mock.patch.object(evaluation, "open_once", side_effect=lambda key, name, parent, make: make()):
            self.app.evaluate_button.invoke()
        self.assertEqual(dialog.call_args.args[1:], (str(self.database), "web", "web articles"))

    def settle(self, seconds: float = 0.3) -> None:
        """Lets the window finish what it was doing (a refresh, a redraw) before the test acts."""
        deadline = time.time() + seconds
        while time.time() < deadline:
            self.root.update()
            time.sleep(0.01)

    def select(self, table, row: str, axis: str) -> None:
        """Selects a row as a click does, and lists its materials. A click makes Tk send <<TreeviewSelect>>; a
        selection made in code is not sent the same way by every Tk build (python.org's for macOS and Windows),
        so the window's handler is called as the event would call it."""
        table.tree.selection_set(row)
        self.settle(0.1)
        self.assertEqual(list(table.tree.selection()), [row])
        self.app._fill_materials(axis)

    def cells(self, table, row):
        return dict(zip(table.columns, table.tree.item(row, "values")))

    def test_the_activity_tab_says_what_the_classification_did(self):
        self.app.activity._flush()
        lines = [line.split("\t")[2:] for line in self.app.activity.shown().split("\n") if line]
        self.assertEqual(self.app.book.tab(self.app.activity, "text").strip(), "Activity")
        self.assertEqual((lines[0][0], lines[-1][0]), ("STEP", "DONE"))
        self.assertIn(("DONE", "garnet   1 material"), [tuple(line) for line in lines])
        self.assertIn(f"Classification done: {len(self.app.result.classified.materials)} materials", lines[-1][1])

    def test_the_buttons_of_the_result_open_the_tab_they_name(self):
        self.app.show_outcome()
        for (name, press), tab in zip(self.app.card.outcome.actions[:2], ("Crystal structures", "Structure families")):
            press()
            self.assertEqual(self.app.book.tab(self.app.book.select(), "text").strip(), tab, name)

    def test_a_classification_that_ends_opens_its_result(self):
        result = self.root._mme_result
        self.assertTrue(result.winfo_exists())
        self.assertEqual(result.results["Classification"].outcome.title, "Classification done")

    def test_with_many_databases_at_its_smallest_every_button_shows_whole(self):
        """A database per job file: their boxes wrap onto more lines, the buttons keep a line of their own."""
        self.root._mme_result.destroy()  # the result of the classification made at the start: read, then closed
        for name in ("garnet", "nasicon", "lisicon", "argyrodite", "halide", "perovskite"):
            self.app._add_source(self.tmp / f"web_output_{name}", ticked=False)
        width, height = self.root.minsize()
        self.root.geometry(f"{width}x{height}")
        self.settle(0.3)
        stack = [self.root]
        while stack:
            widget = stack.pop()
            stack.extend(widget.winfo_children())
            if widget.winfo_class() == "TButton" and str(widget.cget("text")) in (
                    "Add a database…", "▶  Classify everything", "Evaluate…", "Open the results folder", "Browse the CSV files…", "Delete outputs…"):
                self.assertTrue(widget.winfo_ismapped(), widget.cget("text"))
                self.assertLessEqual(widget.winfo_reqwidth(), widget.winfo_width() + 2, widget.cget("text"))
        from mme.extraction.tests.test_layout import seen
        self.assertTrue(seen(self.app.classify_button))  # drawn in view, not merely laid out behind another widget
        self.assertEqual(str(self.app.classify_button.cget("style")), "Main.TButton")
        self.assertTrue(seen(self.app.book))

    def test_the_materials_project_button_opens_a_window_that_shows_the_checks_done_before_and_starts_one(self):
        from mme.classification import materials_project as mp
        from mme.classification.tests.test_materials_project import REFERENCES, FakeLookup
        self.app.open_materials_project()
        window = self.app.mp_window()
        self.assertIsNotNone(window)
        self.assertIn("No check yet", window.when.cget("text"))
        self.assertEqual(str(window.start_button.cget("state")), "normal")
        self.assertEqual(str(window.open_button.cget("state")), "disabled")
        self.assertIs(self.app.open_materials_project(), window)  # one window, brought to the front
        with mock.patch.object(mp, "REFERENCES", REFERENCES), \
                mock.patch.object(mp, "Lookup", lambda *args: FakeLookup()), \
                mock.patch("mme.classification.optimade.PROVIDERS", {}), \
                mock.patch("mme.web.averageScrap.job.load_env"), \
                mock.patch.dict("os.environ", {"MP_API_KEY": "k"}), \
                mock.patch("tkinter.messagebox.askyesno") as asked:
            window.start()
            self.assertTrue(window.running)
            self.assertEqual(str(window.start_button.cget("state")), "disabled")
            deadline = time.time() + 30
            while window.running and time.time() < deadline:
                self.settle(0.05)
        self.assertFalse(window.running)
        asked.assert_not_called()  # the window shows what was found, and so does the result
        self.assertEqual(self.root._mme_result.results["Materials Project"].outcome.stats[0].value, "2")
        self.assertEqual(list(self.app.tracker.results), ["Classification"])  # “Progress details”: the classification's only
        self.assertIn("Last check", window.when.cget("text"))
        self.assertEqual(len(window.table), 2)
        self.assertIn("Done", window.step.cget("text"))
        self.assertEqual(str(window.open_button.cget("state")), "normal")
        # Saved: classified again, the check is still there and in all_materials.csv.
        self.app.classify()
        deadline = time.time() + 30
        while self.app.busy() and time.time() < deadline:
            self.settle(0.05)
        self.assertTrue((self.out / mp.FILE).is_file())
        self.assertTrue(all(row["mp_check"] == mp.NO_ENTRY for row in read_csv(self.out / "all_materials.csv")))
        self.assertEqual(len(window.table), 2)
        self.assertIn("Every material of the classification was asked", window.since.cget("text"))

    def test_a_classification_asked_for_after_the_main_folder_was_deleted_asks_first(self):
        from unittest import mock
        from mme.extraction.gui import home_guard
        asked = []
        before = self.app.result.classified
        with mock.patch.object(home_guard, "home_lost", return_value=True), \
                mock.patch("tkinter.messagebox.askyesno", side_effect=lambda *a, **k: asked.append(a) or False):
            self.app.classify()
        self.assertEqual(len(asked), 1)
        self.assertFalse(self.app._busy)            # said no: nothing started
        self.assertIs(self.app.result.classified, before)

    def test_it_classifies_on_opening_and_writes_the_class_folders(self):
        self.assertTrue((self.out / "by_property" / "crystal_structure" / "garnet" / "all_values" / "materials.csv").is_file())
        classes = self.app.classes["crystal_structure"]
        self.assertEqual(set(classes.tree.get_children()), {"garnet", "argyrodite"})
        garnet = self.cells(classes, "garnet")
        self.assertEqual((garnet["bulk_n"], garnet["bulk_min"], garnet["grain_boundary_min"], garnet["total_min"]),
                         ("2", "0.24", "0.52", "0.42"))
        self.assertEqual(self.cells(classes, "argyrodite")["total_min"], NO_VALUE)
        families = self.app.classes["structure_families"]
        self.assertEqual(set(families.tree.get_children()), {"oxide", "sulfide"})

    def test_classes_written_from_the_window_are_recorded_like_those_of_the_command(self):
        """mme-classify skips the databases it already classified into a folder; the window writes the same folder,
        so it records what it wrote — else the command would keep the window's classes of other databases."""
        import json
        from mme.classification.cli import classify_stamp
        from mme.classification.database import read
        from mme.extraction.done import STAMP, already_done
        stamp = json.loads((self.out / STAMP).read_text())["classify"]
        self.assertEqual(stamp["fingerprint"], classify_stamp([read(self.database)]))
        self.assertTrue(already_done(self.out, "classify", classify_stamp([read(self.database)])))
        run = json.loads((self.out / "run_manifest.json").read_text())["runs"][-1]
        self.assertEqual(run["part"], "classification")

    def test_a_class_lists_its_materials_and_the_filters_recount(self):
        self.app.view.set(SIDE_BY_SIDE)
        self.settle()
        classes, materials = self.app.classes["crystal_structure"], self.app.materials["crystal_structure"]
        self.select(classes, "garnet", "crystal_structure")
        self.assertEqual([self.cells(materials, row)["material"] for row in materials.tree.get_children()], ["Li7La3Zr2O12"])
        self.app.stated.set(True)
        self.app.refresh()
        garnet = self.cells(classes, "garnet")
        self.assertEqual((garnet["bulk_n"], garnet["bulk_min"], garnet["total_n"]), ("1", "0.3", "0"))
        self.app.stated.set(False)
        self.app.origin.set("computed only")
        self.root.update()
        self.assertEqual(self.cells(classes, "garnet")["n_Ea"], "1")
        self.assertIn("2 of the 5 activation energies count", self.app.status.cget("text"))

    def test_each_class_has_its_sub_classes_under_it(self):
        tree, materials = self.app.trees["crystal_structure"], self.app.materials["crystal_structure"]
        self.assertEqual(list(tree.tree.get_children()), ["argyrodite", "garnet"])  # as many materials: by name
        subs = tree.tree.get_children("garnet")
        self.assertEqual([tree.tree.item(sub, "text") for sub in subs], ["bulk", "grain-boundary", "total"])
        self.assertTrue(tree.tree.item("garnet", "open"))
        boundary = self.cells(tree, subs[1])
        self.assertEqual((boundary["n_values"], boundary["min"], boundary["stated"]), ("1", "0.52", "1 of 1"))
        overall = self.cells(tree, "garnet")
        self.assertEqual((overall["n_values"], overall["min"], overall["min_material"]), ("4", "0.24", "Li7La3Zr2O12"))
        empty = self.cells(tree, tree.tree.get_children("argyrodite")[2])  # argyrodite → total: none
        self.assertEqual((empty["n_values"], empty["min"]), ("0", NO_VALUE))
        self.select(tree, "argyrodite\x1fbulk", "crystal_structure")
        self.assertEqual([self.cells(materials, row)["material"] for row in materials.tree.get_children()], ["Li6PS5Cl"])
        self.assertIn("argyrodite — bulk", self.app.captions["crystal_structure"].cget("text"))
        self.select(tree, "garnet\x1ftotal", "crystal_structure")
        self.assertEqual([self.cells(materials, row)["material"] for row in materials.tree.get_children()], ["Li7La3Zr2O12"])
        tree.tree.item("garnet", open=False)
        self.app.refresh()  # a class closed by hand stays closed
        self.assertFalse(tree.tree.item("garnet", "open"))
        self.app.view.set(SIDE_BY_SIDE)
        self.root.update()
        self.assertFalse(tree.winfo_ismapped())

    def test_a_material_opens_with_every_activation_energy_of_it(self):
        materials = self.app.materials["crystal_structure"]
        key = next(row for row in materials.tree.get_children() if self.cells(materials, row)["material"] == "Li7La3Zr2O12")
        window = self.app.details(key)
        self.addCleanup(window.destroy)
        from mme.extraction.gui.widgets import Table
        table = next(child for child in window.winfo_children()[0].winfo_children() if isinstance(child, Table))
        rows = [dict(zip(table.columns, table.tree.item(row, "values"))) for row in table.tree.get_children()]
        self.assertEqual([(r["component"], r["Ea"], r["known"]) for r in rows],
                         [("bulk", "0.24", "assumed"), ("bulk", "0.3", "stated"), ("grain-boundary", "0.52", "stated"),
                          ("total", "0.42", "assumed")])


@unittest.skipUnless(_has_screen(), "the window needs a screen")
class FreshProjectTests(unittest.TestCase):
    def test_a_project_with_no_database_yet_opens_without_asking_anything(self):
        from mme.classification.gui import App
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        with mock.patch("mme.classification.gui.messagebox.showinfo") as asked:
            app = App(root, None, tmp / "classes")  # the databases of the project home, which has none yet
        asked.assert_not_called()
        self.assertIn("No database yet", app.status.cget("text"))


if __name__ == "__main__":
    unittest.main()
