# LocalExtraction/tests/test_compare.py
"""One material across the papers: what is compared with what, which values are far, how a check changes it, and the
window. Offline, in a folder made here."""

import shutil
import sys
import tempfile
import time
import tkinter as tk
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from LocalExtraction.compare import FLOOR_EV, Comparison
from LocalExtraction.tests.test_gui import has_screen
from LocalExtraction.verification import CORRECT, CORRECTED, ENERGY, IONIC, WRONG, Verdict, row_id
from SelectingTopMaterial.tests.test_selection import row, write_database


def energy(paper, value, formula="Li6PS5Cl", **said):
    return {k: str(v) for k, v in row(formula, value, paper=paper, **{
        "energy_kind": "arrhenius", "mobile_ion": "Li+", **said}).items()}


def table(rows, prop=ENERGY):
    return {row_id(r, prop): r for r in rows}


FOUR = [energy(f"P{n}.pdf", value) for n, value in enumerate((0.30, 0.31, 0.32, 0.33))]


class Compared(unittest.TestCase):
    def of(self, *rows, said=None, prop=ENERGY):
        self.said = said or {}
        found = table([*rows], prop)
        return Comparison(found, self.said.get, prop), list(found)

    def test_a_value_far_from_the_other_papers(self):
        c, ids = self.of(*FOUR, energy("X.pdf", 0.80))
        self.assertEqual([c.far(i) for i in ids], [False] * 4 + [True])
        place = c.place(ids[-1])
        self.assertEqual((place.papers, round(place.median, 3), round(place.limit, 2)), (4, 0.315, FLOOR_EV))
        c, ids = self.of(*FOUR, energy("X.pdf", 0.45))
        self.assertFalse(c.far(ids[-1]))  # papers commonly differ by that much

    def test_a_wide_spread_takes_more_to_be_far(self):
        c, ids = self.of(*(energy(f"P{n}.pdf", v) for n, v in enumerate((0.2, 0.3, 0.4, 0.5, 0.6))), energy("X.pdf", 0.8))
        self.assertFalse(c.far(ids[-1]))

    def test_one_paper_counts_once_and_a_citation_is_no_evidence(self):
        many = [energy("P0.pdf", 0.30 + n / 1000) for n in range(9)]
        c, ids = self.of(*many, energy("P1.pdf", 0.31), energy("X.pdf", 0.80))
        self.assertIsNone(c.place(ids[-1]))  # two other papers only
        cited = [energy(f"C{n}.pdf", 0.30, attribution="cited") for n in range(5)]
        c, ids = self.of(*cited, energy("P1.pdf", 0.31), energy("X.pdf", 0.80))
        self.assertIsNone(c.place(ids[-1]))
        c, ids = self.of(*FOUR, energy("X.pdf", 0.80, attribution="cited"))
        self.assertTrue(c.far(ids[-1]))  # but a cited value is judged

    def test_only_like_is_compared_with_like(self):
        for other in ({"transport_component": "grain_boundary"}, {"data_origin": "simulation"}, {"mobile_ion": "Na+"},
                      {"energy_kind": "migration_barrier"}, {"formula": "Li7La3Zr2O12"},
                      {"formula": "Br-doped Li6PS5Cl", "composition": FOUR[0]["composition"]}):
            c, ids = self.of(*FOUR, energy("X.pdf", 0.80, **other))
            self.assertIsNone(c.place(ids[-1]), other)

    def test_two_phases_are_two_things_when_both_are_stated(self):
        cubic = [{**r, "structure": "cubic | garnet"} for r in FOUR]
        c, ids = self.of(*cubic, energy("X.pdf", 0.80, structure="tetragonal | garnet"))
        self.assertIsNone(c.place(ids[-1]))
        c, ids = self.of(*cubic, energy("X.pdf", 0.80, structure="garnet"))
        self.assertTrue(c.far(ids[-1]))

    def test_conductivities_near_room_temperature_on_a_log_scale(self):
        def sigma(paper, value, temperature="298 K"):
            return {**energy(paper, 1, temperature=temperature), "ionic_conductivity_S_cm": str(value)}
        four = [sigma(f"P{n}.pdf", v) for n, v in enumerate((1e-3, 2e-3, 3e-3, 4e-3))]
        c, ids = self.of(*four, sigma("X.pdf", 1e-5), sigma("Y.pdf", 1e-5, "500 K"), sigma("Z.pdf", 9e-3), prop=IONIC)
        self.assertEqual([c.far(i) for i in ids[4:]], [True, False, False])
        self.assertIsNone(c.place(ids[5]))

    def test_a_check_changes_the_comparison(self):
        rows = [*FOUR[:3], energy("X.pdf", 0.80)]
        c, ids = self.of(*rows)
        self.assertTrue(c.far(ids[-1]))
        self.said[ids[0]] = Verdict(WRONG, {})
        c.changed(ids[0])
        self.assertIsNone(c.place(ids[-1]))  # two papers are left
        self.assertIsNone(c.group_of(ids[0]))
        del self.said[ids[0]]
        c.changed(ids[0])
        self.assertTrue(c.far(ids[-1]))
        self.said[ids[-1]] = Verdict(CORRECTED, {"activation_energy_eV": "0.33"})
        c.changed(ids[-1])
        self.assertFalse(c.far(ids[-1]))
        fresh = Comparison(c.rows, self.said.get, ENERGY)  # the same as judged anew
        self.assertEqual([c.place(i) for i in ids], [fresh.place(i) for i in ids])

    def test_rows_without_a_usable_value_are_left_out(self):
        c, ids = self.of(energy("A.pdf", "n/a"), energy("B.pdf", -1), energy("C.pdf", 0.3, formula="NONE"))
        self.assertEqual([c.group_of(i) for i in ids], [None] * 3)
        self.assertEqual(c.groups(), [])


@unittest.skipUnless(has_screen(), "the window needs a screen")
class Window(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        rows = [*FOUR, energy("X.pdf", 0.80), energy("P0.pdf", 0.4, "Li7La3Zr2O12"), energy("P1.pdf", 0.41, "Li7La3Zr2O12")]
        self.far = row_id(rows[4])
        db = write_database(tmp / "db", rows, columns=list(rows[0]))
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.root.geometry("1200x800")
        self.addCleanup(self.root.destroy)
        from LocalExtraction.gui.verify import VerifyView
        self.view = VerifyView(self.root, lambda: str(db), lambda: [], verifications=tmp / "home")
        self.view.pack(fill="both", expand=True)
        self.view.show()
        self.assertTrue(self.view.wait_loaded())
        self.root.update()

    def test_the_far_values_first_and_the_reason_said(self):
        from LocalExtraction.gui import verify
        view = self.view
        self.assertEqual(view.table.tree.get_children()[0], self.far)  # before the lowest one
        self.assertIn("far", view.table.tree.item(self.far, "tags"))
        self.assertIn("far from them: this one is 0.49 eV above their median, 0.32 eV (4 papers", view.details.get("1.0", "end"))
        view.set_var.set(verify.FAR)
        view.fill()
        self.assertEqual(view.table.tree.get_children(), (self.far,))
        view.mark(WRONG)
        self.assertEqual(len(view.table), 0)
        view.fill()

    def test_the_materials_side_by_side(self):
        view = self.view
        view.table.tree.selection_set(self.far)
        view.table.tree.focus(self.far)
        view.compare_button.invoke()
        window = view._comparer
        self.root.update()
        self.assertEqual((window.group.name, len(window.values)), ("Li6PS5Cl", 5))
        self.assertEqual(window.values.selected(), [self.far])
        self.assertEqual(len(window.materials), 2)
        window.only_far.set(True)
        window._list()
        self.assertEqual(len(window.materials), 1)
        dot = next(d for d, key in window._dots.items() if key == self.far)
        x0, y0, x1, y1 = window.canvas.coords(dot)
        window.values.tree.selection_set(())
        window._dot_clicked(types.SimpleNamespace(x=(x0 + x1) / 2, y=(y0 + y1) / 2))
        self.assertEqual(window.values.selected(), [self.far])
        view.search_var.set("something else")
        view.fill()
        window.check()  # found again, whatever the list was showing
        self.assertEqual(view.current(), self.far)
        view.mark(WRONG)  # seen here at once
        self.assertEqual(len(window.values), 4)
        self.assertIn("None is far", window.said.get())
        view.property_var.set("Ionic conductivity")
        view.show()
        self.assertTrue(view.wait_loaded())
        self.assertEqual((window.group, len(window.materials)), (None, 0))

    def test_one_absurd_value_does_not_press_the_others_together(self):
        from LocalExtraction.compare import Item
        self.view.go_to(self.far)
        self.view.compare()
        window = self.view._comparer
        window.group.items.append(Item(self.far, "Y.pdf", 288.0, 288.0, "", True))
        self.root.update()
        window._draw()
        texts = [window.canvas.itemcget(i, "text") for i in window.canvas.find_all() if window.canvas.type(i) == "text"]
        self.assertIn("1 higher ▶", texts)
        places = [window.canvas.coords(d)[0] for d, key in window._dots.items() if key != self.far]
        self.assertGreater(max(places) - min(places), 20)  # 0.30 and 0.33 are still told apart

    def test_a_value_checked_says_so(self):
        self.view.go_to(self.far)
        self.view.mark(CORRECT)
        self.assertEqual(self.view.verdict_of(self.far), CORRECT)


if __name__ == "__main__":
    unittest.main()
