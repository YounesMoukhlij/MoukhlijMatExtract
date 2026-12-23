# LocalExtraction/tests/test_candidates.py
"""The top candidates of the Verify tab: the values the best-ranked materials rest on, in the order of the ranking."""

import json
import os
import shutil
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from LocalExtraction import candidates
from LocalExtraction.tests.test_gui import has_screen
from LocalExtraction.verification import WRONG, Verifications, row_id
from SelectingTopMaterial.tests.test_selection import row, write_database


def energy(paper, value, formula, ion="Li+", component="total", **more):
    return row(formula, str(value), paper, mobile_ion=ion, composition="",
               transport_component=component, sentence=f"The activation energy of {formula} is {value} eV.", **more)


ROWS = [energy("A.pdf", 0.35, "Li7La3Zr2O12"), energy("B.pdf", 0.12, "Li6PS5Cl"), energy("C.pdf", 0.22, "Li10GeP2S12"),
        energy("D.pdf", 0.24, "Li10GeP2S12"), energy("E.pdf", 0.20, "Na3PS4", ion="Na+")]
LGPS = "Li+ · total transport"


class Base(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        self.db = write_database(self.home / "db", ROWS, columns=list(ROWS[0]))
        self.ids = [row_id(r) for r in ROWS]


class Ranking(Base):
    def names(self, found, ranking=LGPS):
        return [c.material for c in found.rankings[ranking]]

    def test_one_ranking_for_each_ion_and_component_the_best_first(self):
        found = candidates.rank(self.db, self.home)
        self.assertEqual(self.names(found), ["Li6PS5Cl", "Li10GeP2S12", "Li7La3Zr2O12"])
        self.assertEqual(self.names(found, "Na+ · total transport"), ["Na3PS4"])
        self.assertEqual(found.main(), LGPS)
        self.assertEqual(list(found.behind(LGPS, 2)), [self.ids[1], self.ids[2], self.ids[3]])
        self.assertEqual(set(found.behind("", 1)), {self.ids[1], self.ids[4]})  # the first of every ranking
        self.assertIn("default", found.settings)

    def test_a_value_marked_wrong_takes_its_material_down(self):
        Verifications.of(self.db, self.home).set(ROWS[1], WRONG)
        self.assertEqual(self.names(candidates.rank(self.db, self.home)), ["Li10GeP2S12", "Li7La3Zr2O12"])

    def saved(self, name, database, date, **filters):
        path = self.home / "SelectingTopMaterial" / "results" / name / "selection.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"quantity": {"key": "activation_energy"}, "databases": [{"name": database}],
                                    "criteria": {"policy": "optimistic"}, "one_material_is": "composition",
                                    "filters": {"description": "…", **filters}}), encoding="utf-8")
        os.utime(path, (date, date))

    def test_the_settings_of_the_last_ranking_of_this_database(self):
        self.saved("Li/total", "db", 100, elements=["Zr"], component="total", mobile_ion="Li+", verified_only=True)
        self.saved("Na/total", "another", 200, elements=["Cl"])
        found = candidates.rank(self.db, self.home)
        self.assertEqual({n: self.names(found, n) for n in found.rankings}, {LGPS: ["Li7La3Zr2O12"]})
        self.assertIn("your last ranking", found.settings)

    def test_a_folder_without_values_says_why(self):
        with self.assertRaises(ValueError):
            candidates.rank(self.home / "nothing", self.home)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class Window(Base):
    def setUp(self):
        super().setUp()
        from LocalExtraction.gui import verify
        self.verify = verify
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.root.geometry("1200x800")
        self.addCleanup(self.root.destroy)
        self.view = verify.VerifyView(self.root, lambda: str(self.db), lambda: [], verifications=self.home)
        self.view.pack(fill="both", expand=True)
        self.view.show()
        self.assertTrue(self.view.wait_loaded())

    def choose(self):
        self.view.set_var.set(self.verify.TOP)
        self.view.fill()
        self.assertTrue(self.view.wait_ranked())
        self.root.update()

    def test_checked_in_the_order_of_the_ranking_then_ranked_again(self):
        view, tree = self.view, self.view.table.tree
        self.assertFalse(view.top_line.winfo_manager())
        self.choose()
        self.assertEqual(view.ranking_var.get(), LGPS)
        self.assertEqual(tree.get_children(), (self.ids[1], self.ids[2], self.ids[3], self.ids[0]))
        self.assertEqual([tree.set(i, "rank") for i in tree.get_children()], ["1", "2", "2", "3"])
        self.assertIn("rank", tree.cget("displaycolumns"))
        self.assertIn("Rank 1 of Li+", view.details.get("1.0", "end"))
        view.mark(WRONG)
        self.assertIn("1 of 4 values checked", view.progress.get())
        self.assertIn("Your checks changed the ranking", view.progress.get())
        view.rank_button.invoke()
        self.assertTrue(view.wait_ranked())
        self.assertEqual([tree.set(i, "rank") for i in tree.get_children()], ["1", "1", "2"])
        self.assertNotIn("changed the ranking", view.progress.get())

    def test_the_line_and_the_column_go_with_the_choice(self):
        view = self.view
        self.choose()
        self.assertTrue(view.top_line.winfo_manager())
        view.go_to(self.ids[4])  # a value the list did not show
        self.assertFalse(view.top_line.winfo_manager())
        self.assertNotIn("rank", view.table.tree.cget("displaycolumns"))
        self.choose()
        view.property_var.set("Ionic conductivity")  # not ranked by the checks of this tab
        view.show()
        self.assertTrue(view.wait_loaded())
        self.assertEqual(view.set_var.get(), self.verify.EVERY)
        self.assertNotIn(self.verify.TOP, view.boxes["set"].cget("values"))

    def test_read_again_it_is_ranked_again(self):
        self.choose()
        Verifications.of(self.db, self.home).set(ROWS[1], WRONG)
        self.view.show()
        self.assertTrue(self.view.wait_loaded())
        self.assertTrue(self.view.wait_ranked())
        self.assertNotIn(self.ids[1], self.view.table.tree.get_children())


if __name__ == "__main__":
    unittest.main()
