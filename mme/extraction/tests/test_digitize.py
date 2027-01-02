# mme/extraction/tests/test_digitize.py
"""The plot digitizer: the numbers from the clicks, the values kept, the plots waiting, the ranking that reads them,
and the window from the first click to the value saved. Offline, in a folder made here."""

import csv
import math
import shutil
import sys
import tempfile
import tkinter as tk
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from mme.extraction import digitize
from mme.extraction.arrhenius import K_B
from mme.extraction.tests.test_gui import has_screen
from mme.extraction.verification import CORRECT, WRONG, Verifications
from mme.ranking import loader
from mme.ranking.tests.test_selection import row, write_database

TICKS = [(100.0, 500.0), (400.0, 500.0), (90.0, 450.0), (90.0, 150.0)]  # x: 2.0 → 3.5, y: -6 → -2
TEMPERATURES = (300, 330, 360, 400, 450)


def clicks(energy, x_of, y_of, x_ticks, y_ticks):
    """Where the points of a line of this energy fall on the page."""
    placed = []
    for t in TEMPERATURES:
        x, y = x_of(t), y_of(t, math.log(1e4) - energy / (K_B * t))
        placed.append((100 + 300 * (x - x_ticks[0]) / (x_ticks[1] - x_ticks[0]),
                       450 - 300 * (y - y_ticks[0]) / (y_ticks[1] - y_ticks[0])))
    return placed


def usual(energy=0.35):
    return clicks(energy, lambda t: 1000 / t, lambda t, ln: ln / math.log(10), (2.0, 3.5), (-6, -2))


def write(path, columns, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


class Sums(unittest.TestCase):
    def test_every_axis_gives_the_energy_the_line_was_drawn_with(self):
        across = {"1000/T (1/K)": (lambda t: 1000 / t, (2.0, 3.5)), "10000/T (1/K)": (lambda t: 10000 / t, (20, 35)),
                  "1/T (1/K)": (lambda t: 1 / t, (0.002, 0.0035)), "T (K)": (lambda t: t, (300, 450)),
                  "T (°C)": (lambda t: t - 273.15, (25, 175))}
        self.assertEqual(set(across), set(digitize.X_AXES))
        for x_axis, (x_of, x_ticks) in across.items():
            for y_axis, kind in digitize.Y_AXES.items():
                in_ln = kind.to_ln == 1.0
                y_ticks = (-14, -4) if in_ln else (-6, -2)
                points = clicks(0.35, x_of, lambda t, ln, i=in_ln: ln if i else ln / math.log(10), x_ticks, y_ticks)
                printed = ("1e-6", "10^-2") if kind.log_ticks else tuple(map(str, y_ticks))
                scales = digitize.scales(TICKS, [str(v) for v in x_ticks] + list(printed), y_axis)
                found = digitize.fit(points, *scales, x_axis, y_axis)
                self.assertAlmostEqual(found.energy_eV, 0.35, places=6, msg=(x_axis, y_axis))
                self.assertAlmostEqual(found.r_squared, 1.0, places=6)
                self.assertAlmostEqual(found.t_min, 300, places=3)

    def test_numbers_as_people_type_them(self):
        for said, value in (("2.5", 2.5), ("2,5", 2.5), ("−3", -3), ("1e-4", 1e-4), ("10^-4", 1e-4), ("2x10^-3", 2e-3)):
            self.assertAlmostEqual(digitize.number(said), value, places=12)
        for wrong in ("", "abc", "nan", "inf", "10^999"):
            with self.assertRaises(ValueError):
                digitize.number(wrong)

    def test_what_cannot_be_right_is_said(self):
        values = ["2.0", "3.5", "-6", "-2"]
        scales = digitize.scales(TICKS, values, "log10(σT)")
        for points, x_axis, says in ((usual()[:2], "1000/T (1/K)", "3 points"),
                                     ([(x, -y) for x, y in usual()], "1000/T (1/K)", "falls with temperature"),
                                     ([(150, 200), (150, 210), (150, 220)], "1000/T (1/K)", "one temperature"),
                                     ([(-300, 200), (-310, 210), (-320, 220)], "1000/T (1/K)", "impossible")):
            with self.assertRaisesRegex(ValueError, says):
                digitize.fit(points, *scales, x_axis, "log10(σT)")
        with self.assertRaisesRegex(ValueError, "same number"):
            digitize.scales(TICKS, ["2", "2", "-6", "-2"], "log10(σT)")
        with self.assertRaisesRegex(ValueError, "same place"):
            digitize.scales([TICKS[0], TICKS[0], *TICKS[2:]], values, "log10(σT)")
        with self.assertRaisesRegex(ValueError, "above zero"):
            digitize.scales(TICKS, values, "σT, ticks in powers of ten")


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / "home"
        self.db = write_database(self.tmp / "db", [row("Li6PS5Cl", 0.22)], papers=[
            {"paper_id": "A.pdf", "title": "A paper", "doi": "10.1/a", "publication_year": "2024"},
            {"paper_id": "B.pdf", "title": "B paper", "doi": "10.1/b", "publication_year": "2025"}])
        write(self.db / "figures.csv", ["paper_id", "title", "figure_number", "caption", "page"], [
            {"paper_id": "A.pdf", "title": "A paper", "figure_number": "2", "caption": "Arrhenius plots.", "page": "3"},
            {"paper_id": "B.pdf", "title": "B paper", "figure_number": "1", "caption": "XRD patterns.", "page": "1"},
            {"paper_id": "B.pdf", "title": "B paper", "figure_number": "4", "caption": "Arrhenius plot of LLZO.",
             "page": "2"}])
        write(self.db / "materials.csv", ["paper_id", "material_id", "normalized_formula", "elements", "structure",
                                          "confidence"], [
            {"paper_id": "B.pdf", "material_id": "MAT_1", "normalized_formula": "Li7La3Zr2O12", "confidence": "0.9",
             "elements": '{"La": 3.0, "Li": 7.0, "O": 12.0, "Zr": 2.0}', "structure": "cubic | garnet"},
            {"paper_id": "B.pdf", "material_id": "MAT_2", "normalized_formula": "NONE", "confidence": "0.9"}])

    def add(self, paper="B.pdf", formula="Li7La3Zr2O12", energy=0.35, **said):
        found = digitize.fit(usual(energy), *digitize.scales(TICKS, ["2.0", "3.5", "-6", "-2"], "log10(σT)"),
                             "1000/T (1/K)", "log10(σT)")
        return digitize.add(self.db, found, **{**dict(
            paper_id=paper, page=2, figure="4", material={"material_formula": formula}, ticks=TICKS, ion="Li+",
            tick_values=["2.0", "3.5", "-6", "-2"], points=usual(energy), home=self.home), **said})

    def energies(self):
        found, reports = loader.load([self.db], verifications=self.home)
        return sorted((v.paper_id, v.material, round(v.energy_eV, 3)) for v in found), reports[0]


class Kept(Folder):
    def test_a_value_is_kept_checked_and_deleted(self):
        key = self.add()
        self.assertEqual(self.add(), key)  # the same again: once
        kept, = digitize.values(self.db, self.home)
        self.assertEqual((kept["activation_energy_eV"], kept["temperature"]), ("0.350", "300.0-450.0 K"))
        self.assertIn("Figure 4: Li7La3Zr2O12, 5 points from 300 to 450 K, log10(σT) against 1000/T", kept["sentence"])
        self.assertEqual(Verifications.of(self.db, self.home).get(key).verdict, CORRECT)
        digitize.remove(self.db, key, self.home)
        self.assertEqual(digitize.values(self.db, self.home), [])
        self.assertIsNone(Verifications.of(self.db, self.home).get(key))
        for missing in ({"ion": ""}, {"formula": " "}):
            with self.assertRaises(ValueError):
                self.add(**missing)

    def test_a_formula_typed_by_hand_gets_its_composition(self):
        read = digitize.read_formula("LLZO")
        self.assertEqual(loader.material_key(read["material_formula"], read["composition"])[0],
                         loader.material_key("Li7La3Zr2O12", '{"La": 3.0, "Li": 7.0, "O": 12.0, "Zr": 2.0}')[0])
        self.assertEqual(digitize.read_formula("sample A2"), {"material_formula": "sample A2"})
        self.assertEqual(digitize.read_formula("LLZO and Li6PS5Cl"), {"material_formula": "LLZO and Li6PS5Cl"})

    def test_only_the_plots_of_papers_without_a_value_wait(self):
        waiting = digitize.plots_without_value(self.db, self.home)
        self.assertEqual([(p["paper_id"], p["figure_number"]) for p in waiting], [("B.pdf", "4")])
        self.add()
        self.assertEqual(digitize.plots_without_value(self.db, self.home), [])
        self.assertEqual([m["material_formula"] for m in digitize.materials_of(self.db, "B.pdf")], ["Li7La3Zr2O12"])

    def test_the_ranking_reads_it_only_where_the_paper_prints_none(self):
        self.add()
        self.add(paper="A.pdf", formula="Li6PS5Cl", energy=0.24)  # A.pdf prints 0.22 for it
        values, report = self.energies()
        self.assertEqual(values, [("A.pdf", "Li6PS5Cl", 0.22), ("B.pdf", "Li7La3Zr2O12", 0.35)])
        self.assertEqual(report.verified, 1)
        Verifications.of(self.db, self.home).set(row("Li6PS5Cl", 0.22), WRONG)  # the printed one was misread
        self.assertIn(("A.pdf", "Li6PS5Cl", 0.24), self.energies()[0])


@unittest.skipUnless(has_screen(), "the window needs a screen")
class Window(Folder):
    def setUp(self):
        super().setUp()
        from mme.extraction.pdflib import pymupdf
        pdfs = self.tmp / "pdfs"
        pdfs.mkdir()
        for name in ("A.pdf", "B.pdf"):
            document = pymupdf.open()
            for number in (1, 2, 3):
                document.new_page().insert_text((72, 100), f"Page {number}.")
            document.save(str(pdfs / name))
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.root.geometry("1200x800")
        self.addCleanup(self.root.destroy)
        from mme.extraction.gui.verify import VerifyView
        self.view = VerifyView(self.root, lambda: str(self.db), lambda: [str(pdfs)], verifications=self.home)
        self.view.pack(fill="both", expand=True)
        self.view.show()
        self.assertTrue(self.view.wait_loaded())
        self.root.update()
        self.view.digitize_button.invoke()
        self.window = self.view._digitizer
        self.assertTrue(self.window.wait_loaded())

    def click(self, x, y):
        w = self.window
        w._clicked(types.SimpleNamespace(x=x * w._zoom - w.canvas.canvasx(0), y=y * w._zoom - w.canvas.canvasy(0)))

    def test_its_button_says_arrhenius_and_is_in_view_in_the_smallest_window(self):
        button = self.view.digitize_button
        self.assertEqual(button.cget("text"), "Arrhenius plot…")
        self.assertIn("Arrhenius plot", self.window.title())
        for size in ("1200x800", "760x420"):
            self.root.geometry(size)
            self.root.update()
            self.assertTrue(button.winfo_viewable(), size)
            self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth(), size)  # not cut
            right = button.winfo_rootx() - self.root.winfo_rootx() + button.winfo_width()
            self.assertLessEqual(right, self.root.winfo_width(), size)

    def said_on_the_page(self):
        canvas = self.window.canvas
        return " ".join(canvas.itemcget(item, "text") for item in canvas.find_all() if canvas.type(item) == "text")

    def test_without_the_pdfs_it_says_where_to_put_them(self):
        self.window.close()
        for pdf in (self.tmp / "pdfs").iterdir():
            pdf.unlink()
        self.view.digitize_button.invoke()
        self.window = self.view._digitizer
        self.assertTrue(self.window.wait_loaded())
        said = self.said_on_the_page()
        self.assertIn("1 paper has an Arrhenius plot and no activation energy", said)
        self.assertIn("B.pdf", said)  # the name to give it
        self.assertIn("pdfs", said)   # and the folder
        self.assertEqual(self.window.say.get(), "No plot to show here yet.")
        self.assertTrue(self.window.open("A.pdf", 3))
        self.assertIn("named A.pdf", self.said_on_the_page())

    def test_from_the_first_click_to_the_value_in_the_list(self):
        w = self.window
        self.assertEqual((w.paper, w.page), ("A.pdf", 3))  # the paper of the value selected
        w.list.selection_set("0")
        self.root.update()
        self.assertEqual((w.paper, w.page, w.vars["material"].get()), ("B.pdf", 2, "Li7La3Zr2O12"))
        for tick in TICKS:
            self.click(*tick)
        for var, value in zip(w.tick_values, ("2.0", "3.5", "-6", "-2")):
            var.set(value)
        for point in usual()[:2]:
            self.click(*point)
        self.assertEqual(str(w.save_button.cget("state")), "disabled")  # two points are no line
        w.zoom(1)  # the places clicked hold
        for point in usual()[2:]:
            self.click(*point)
        self.assertAlmostEqual(w.found.energy_eV, 0.35, places=2)
        with mock.patch("tkinter.messagebox.showerror") as told:
            w.save()  # which ion?
        self.assertIn("which ion", told.call_args[0][1])
        w.vars["ion"].set("Li+")
        w.save()
        key, = w.kept.get_children()
        self.assertIn(key, self.view.rows)
        self.assertEqual(self.view._state(key), CORRECT)
        self.assertEqual((len(w.ticks), w.points), (4, []))  # ready for the next sample of the plot
        self.view.show()  # read again from the files
        self.assertTrue(self.view.wait_loaded())
        self.assertIn(key, self.view.rows)
        w.kept.selection_set(key)
        with mock.patch("tkinter.messagebox.askyesno", return_value=True):
            w.delete()
        self.assertNotIn(key, self.view.rows)

    def test_points_not_saved_are_not_lost_without_asking(self):
        w = self.window
        for place in (*TICKS, (200, 200)):
            self.click(*place)
        with mock.patch("tkinter.messagebox.askyesno", return_value=False) as asked:
            w.close()
            w.turn(-1)
            w.list.selection_set("0")
            self.root.update()
        self.assertEqual(asked.call_count, 3)
        self.assertEqual((w.paper, w.page, len(w.points)), ("A.pdf", 3, 1))
        w.undo()
        w.close()
        self.assertFalse(w.winfo_exists())


if __name__ == "__main__":
    unittest.main()
