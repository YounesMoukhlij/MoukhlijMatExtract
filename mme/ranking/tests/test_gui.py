# mme/ranking/tests/test_gui.py
"""Tests of the window of the selection, built transparent on a small made-up database in a
temporary folder. Without a screen they are skipped (as they are with
MME_NO_WINDOW_TESTS=1).

    python -m unittest discover -s mme/ranking/tests -t .     # or: pytest mme/ranking
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mme.ranking import gui
from mme.ranking.tests.test_selection import row, write_database

try:
    import tkinter as tk
except ImportError:  # a Python built without Tk
    tk = None


from mme.extraction.tests.test_gui import has_screen as _has_screen  # noqa: E402  (one check, made safely)


class FieldTests(unittest.TestCase):
    def test_the_elements_of_a_field(self):
        self.assertEqual(gui.elements("li, Na  na"), ("Li", "Na"))
        self.assertEqual(gui.elements(""), ())
        with self.assertRaises(ValueError):
            gui.elements("Li Xx")


@unittest.skipUnless(_has_screen(), "the window needs a screen")
class WindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.database = write_database(self.tmp / "local_output", [
            row("Li6PS5Cl", 0.22), row("Li6PS5Cl", 0.24, paper="B.pdf"),
            row("Li7La3Zr2O12", 0.35, data_origin="simulation"), row("LiFePO4", 0.6)])
        self.out = self.tmp / "results"
        self.asked = []
        for name in ("showerror", "showinfo"):
            patcher = mock.patch(f"tkinter.messagebox.{name}",
                                 side_effect=lambda *a, _n=name, **k: self.asked.append((_n, a[1] if len(a) > 1 else "")))
            patcher.start()
            self.addCleanup(patcher.stop)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)  # drawn, as in real use, but not seen
        self.addCleanup(self.root.destroy)
        self.app = gui.App(self.root, sources=[self.database], out_dir=self.out, strict=False)
        self.app.rank(write=False)  # the window waits for it: test_nothing_is_ranked_until_rank_is_pressed
        self.assertTrue(self.app.wait_ranked())  # the ranking runs on its own thread

    def open_again(self, **options) -> "gui.App":
        top = tk.Toplevel(self.root)
        top.attributes("-alpha", 0.0)
        known = mock.patch.object(gui.loader, "KNOWN_DATABASES", (str(self.database), str(self.tmp / "none")))
        with known, mock.patch.object(gui.loader, "job_databases", return_value=[]):
            app = gui.App(top, **options)
        self.assertFalse(app._ranking)
        return app

    def test_nothing_is_ranked_until_rank_is_pressed(self):
        with mock.patch.object(gui, "select_from_each", side_effect=AssertionError("ranked by itself")) as ranked:
            app = self.open_again(sources=[self.database], out_dir=self.out)
            self.assertIn("press Rank", app.summary.get())
            self.assertEqual((app.selections, app.table.get_children(), str(app.rank_button["state"])), ({}, (), "normal"))
            self.assertEqual(app.book.tab(app.tabs["bulk"]["frame"], "text"), "Bulk")  # not “(0)”: it was not ranked
            # Another quantity does not start it either, and the ranking shown by the other one is gone.
            self.app.rank_by_var.set("ionic_conductivity")
            self.app._rank_by_changed()
            self.root.update()
            self.assertEqual((self.app.selections, self.rows()), ({}, []))
            self.assertIn("press Rank to rank by ionic conductivity", self.app.summary.get())
            ranked.assert_not_called()
        for _, ticked, _ in app.sources:
            ticked.set(False)
        app._wait_for_rank()
        self.assertIn("Tick at least one", app.summary.get())

    def test_the_policy_is_shown_before_rank_is_pressed(self):
        app = self.open_again(sources=[self.database], out_dir=self.out)
        self.assertEqual(app.policy_var.get(), app.criteria().policy)
        app.policy_var.set("")
        app.rank_by_var.set("ionic_conductivity")
        app._rank_by_changed()
        self.assertEqual(app.policy_var.get(), app.criteria().policy)
        self.assertEqual(self.asked, [])

    def test_evaluate_opens_the_evaluation_of_the_database_ticked(self):
        from mme.evaluation import gui as evaluation
        with mock.patch.object(evaluation, "EvaluationDialog") as dialog, \
                mock.patch.object(evaluation, "open_once", side_effect=lambda key, name, parent, make: make()):
            self.app.evaluate_button.invoke()
            self.assertEqual(self.asked[-1][0], "showinfo")  # no papers.csv in it: said, nothing opened
            dialog.assert_not_called()
            (self.database / "papers.csv").write_text("paper_id\n", encoding="utf-8")
            self.app.evaluate_button.invoke()
        self.assertEqual(dialog.call_args.args[1:], (str(self.database), "local", "local articles"))

    def test_the_options_are_those_of_the_last_time(self):
        app = self.open_again()
        app.strict_var.set(False)
        app.origin_var.set("experimental")
        app.elements_var.set("Li")
        app.elements_var.set("Li, Xx")  # no such element: the last ones are kept
        app.confidence_var.set("0.5")
        app.top_var.set("3")
        app.write_var.set(False)
        app.out_var.set(str(self.tmp / "mine"))
        app.policy_var.set("optimistic")
        app._keep_policy()
        added = write_database(self.tmp / "added", [row("Li6PS5Cl", 0.3)])
        with mock.patch.object(gui.filedialog, "askdirectory", return_value=str(added)):
            app._pick_source()
            app._pick_source()  # there already: not listed twice
        app.sources[0][1].set(False)
        again = self.open_again()
        self.assertEqual((again.strict_var.get(), again.origin_var.get(), again.elements_var.get(),
                          again.confidence_var.get(), again.top_var.get(), again.write_var.get(), again.out_var.get(),
                          again.policy_var.get()),
                         (False, "experimental", "Li", "0.5", "3", False, str(self.tmp / "mine"), "optimistic"))
        self.assertEqual([(folder.name, var.get()) for folder, var, _ in again.sources],
                         [("local_output", False), ("none", False), ("added", True)])
        self.assertEqual(self.asked, [])

        again.rank_by_var.set("ionic_conductivity")
        again._rank_by_changed()
        third = self.open_again()
        self.assertEqual((third.quantity.key, third.out_var.get()), ("ionic_conductivity", str(self.tmp / "mine")))
        named = self.open_again(sources=[self.database], out_dir=self.out, quantity="activation_energy", strict=True)
        self.assertEqual((named.quantity.key, named.out_var.get(), named.strict_var.get(), len(named.sources)),
                         ("activation_energy", str(self.out), True, 1))  # the command line, for this opening

    def rows(self) -> list[tuple]:
        return [self.app.table.item(i, "values") for i in self.app.table.get_children()]

    def test_the_result_opens_in_a_window_once_rank_is_pressed(self):
        self.assertFalse(hasattr(self.root, "_mme_result"))
        self.app.rank_button.invoke()
        self.app.live.pending = True  # a setting changed meanwhile: ranked again, still what the person asked for
        # The second ranking is held back until the first was looked at: on a busy computer it could end before.
        rank_again, held = self.app.live.rerun, []
        self.app.live.rerun = lambda: held.append(True)
        self.assertTrue(self.app.wait_ranked())
        end = time.monotonic() + 20
        while not held and time.monotonic() < end:
            self.root.update()
        self.assertFalse(hasattr(self.root, "_mme_result"))
        rank_again()
        while not hasattr(self.root, "_mme_result") and time.monotonic() < end:
            self.root.update()
        self.assertIn("Ranking by", self.root._mme_result.results["Ranking"].outcome.title)
        self.assertIn("Ranking by", self.app.tracker.results["Ranking"].title)  # “Progress details” says it too

    def test_the_activity_tab_says_what_the_ranking_did(self):
        def lines():
            self.app.activity._flush()
            return [line.split("\t")[2:] for line in self.app.activity.shown().split("\n") if line]
        self.assertEqual(self.app.book.tab(self.app.activity, "text"), "Activity")
        self.assertEqual([word for word, _ in lines()][:2], ["STEP", "INFO"])
        self.assertTrue(lines()[-1][1].startswith("Ranking done"))
        self.assertIn("no file written", lines()[-1][1])
        self.app.activity.clear()
        self.app.rank(write=True)
        self.assertTrue(self.app.wait_ranked())
        self.assertIn(f"files in {self.out}", lines()[-1][1].replace(str(self.out.resolve()), str(self.out)))
        self.app.activity.clear()
        with mock.patch.object(gui, "select_from_each", side_effect=ValueError("a broken table")), \
                self.assertLogs("mme.extraction.crashlog", "ERROR"):
            self.app.rank(write=False)
            self.assertTrue(self.app.wait_ranked())
        self.assertEqual(lines()[-1][0], "ERROR")
        self.assertIn("a broken table", lines()[-1][1])

    def test_it_ranks_what_the_folder_holds_and_writes_only_when_asked(self):
        rows = self.rows()
        self.assertEqual([(r[1], r[2]) for r in rows],
                         [("Li6PS5Cl", "Superionic"), ("Li7La3Zr2O12", "Acceptable"), ("LiFePO4", "Rejected")])
        self.assertEqual(rows[0][6], "2")  # two values behind the first one
        self.assertIn("3 materials", self.app.summary.get())
        self.assertFalse(self.out.exists())
        self.assertEqual(str(self.app.open_report_button["state"]), "disabled")
        self.assertIn("4 values", self.app.sources[0][2].get())  # what the folder gave

    def test_at_its_smallest_the_window_still_shows_the_ranking(self):
        """The settings and the card of the last ranking above, the ranked materials below: the table keeps room
        for a few rows whatever the card holds."""
        self.app.book.select(self.app.tabs[self.app.component]["frame"])
        width, height = self.root.minsize()
        for size, card_in_view in ((f"{width}x{height}", False), ("1320x820", True)):  # smallest, then as it opens
            self.root.geometry(size)
            for _ in range(20):
                self.root.update()
            self.assertGreater(self.app.table.winfo_height(), 150, size)
            self.assertTrue(self.app.rank_button.winfo_ismapped(), size)  # the settings and their buttons stay whole
            self.assertTrue(self.app.mp_key_button.winfo_ismapped(), size)  # and the Materials Project key
            rows = (self.app._actions, self.app._files_row)
            for button in (w for row in rows for w in row.winfo_children() if w.winfo_class() == "TButton"):
                self.assertLessEqual(button.winfo_reqwidth(), button.winfo_width() + 2, (size, button.cget("text")))
            if card_in_view:  # the card of the ranking done when it opened (smaller: drag the divider up to it)
                self.assertTrue(self.app.card.winfo_ismapped())

    def test_rank_stands_out_and_is_never_out_of_sight(self):
        """Nothing is ranked until it is pressed: seen without scrolling, as the window opens and at its smallest."""
        from mme.extraction.gui import theme
        button = self.app.rank_button
        self.assertEqual(str(button.cget("style")), theme.MAIN)
        width, height = self.root.minsize()
        self.root.minsize(983, 675)  # what a 1024 × 768 screen allows, whatever the screen of this computer is
        for waiting in (False, True):  # a ranking is shown (its card says what it did), then none is
            if waiting:
                self.app._wait_for_rank()
            for size in ("983x675", f"{width}x{height}", "1320x820"):
                self.root.geometry(size)
                for _ in range(20):
                    self.root.update()
                divider = self.app._split.winfo_rooty() + self.app._split.sashpos(0)
                self.assertGreaterEqual(button.winfo_rooty(), divider, size)  # below the part that scrolls
                line, tables = self.app.summary_label, self.app.book
                self.assertEqual(line.winfo_ismapped(), waiting, size)
                under = line if waiting else tables
                self.assertLessEqual(button.winfo_rooty() + button.winfo_height(), under.winfo_rooty(), size)
                if waiting:  # “… press Rank”: between the button and the tables
                    self.assertLessEqual(line.winfo_rooty() + line.winfo_height(), tables.winfo_rooty(), size)
                # The line takes its height from the tables while they are empty; a ranking shown has it back.
                self.assertGreater(self.app.table.winfo_height(), 120 if waiting else 150, size)

    def test_the_materials_project_key_is_typed_in_a_window_of_its_own_hidden_and_saved(self):
        from mme.web.averageScrap import job as web_job
        env = Path(tempfile.mkdtemp()) / ".env"
        self.addCleanup(shutil.rmtree, env.parent, True)
        env.write_text("CORE_API_KEY=another\n", encoding="utf-8")
        with mock.patch.object(web_job, "ENV_PATH", str(env)), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MP_API_KEY", None)
            self.app._mp_read()
            self.assertEqual(self.app.mp_status.get(), "no key yet")
            self.app.mp_key_button.button.invoke()
            window = self.app.open_mp_key()  # one window, brought to the front
            self.assertEqual(list(window._vars), ["MP_API_KEY"])  # this key alone
            self.assertEqual([entry.cget("show") for entry in window._secret_entries], ["•"])  # never shown as typed
            window._vars["MP_API_KEY"].set("  my-own-key  ")
            window._save()
            self.assertEqual(env.read_text(encoding="utf-8").splitlines(), ["CORE_API_KEY=another", "MP_API_KEY=my-own-key"])
            self.assertEqual(self.app.mp_key_var.get(), "my-own-key")  # the next ranking uses it
            self.assertEqual(self.app.mp_status.get(), "✓ key set")

    def test_with_the_box_ticked_the_ranking_writes_the_materials_project_entries(self):
        from mme.ranking import materials_project
        calls = []
        with mock.patch.object(materials_project, "link", side_effect=lambda selections, out_dir, **k: calls.append(
                out_dir) or Path(out_dir) / materials_project.FILE):
            self.app.rank(write=True)
            self.app.wait_ranked()
            self.assertEqual(calls, [])  # not asked for
            self.app.mp_var.set(True)
            with mock.patch.dict(os.environ, {"MP_API_KEY": ""}):
                self.app.rank(write=True)  # no key: said, and ranked without the entries
                self.app.wait_ranked()
            self.assertEqual(calls, [])
            self.assertIn("Materials Project key…", self.asked[-1][1])
            with mock.patch.dict(os.environ, {"MP_API_KEY": "a-key"}):  # saved, in this window or in another
                self.app.rank(write=True)
                self.app.wait_ranked()
        self.assertEqual(calls, [self.out])
        self.assertIn("Open the Materials Project entries", [label for label, _ in self.app.card.outcome.actions])

    def test_a_ranking_asked_for_after_the_main_folder_was_deleted_asks_first(self):
        from mme.extraction.gui import home_guard
        asked = []
        with mock.patch.object(home_guard, "home_lost", return_value=True), \
                mock.patch("tkinter.messagebox.askyesno", side_effect=lambda *a, **k: asked.append(a) or False), \
                mock.patch.object(gui, "write_rankings") as write:
            self.app.rank(write=True)
            self.app.wait_ranked()
        self.assertEqual(len(asked), 1)  # "… was deleted while this window was open … make it again?"
        write.assert_not_called()        # said no: nothing ranked into a folder that is gone

    def test_rank_writes_the_files_and_opens_them(self):
        self.app.rank()
        self.app.wait_ranked()
        self.assertTrue((self.out / "Li" / "total" / "top_materials.csv").is_file())  # one folder per component
        self.assertTrue((self.out / "Li" / "total" / "report.html").is_file())
        self.assertTrue((self.out / "summary.csv").is_file())
        self.assertIn("Written to", self.app.summary.get())
        self.assertEqual(str(self.app.open_report_button["state"]), "normal")
        with mock.patch.object(gui, "open_path") as opened:
            self.app._open(".html")
        opened.assert_called_once_with(self.out / "Li" / "total" / "report.html")

    def test_the_fields_choose_the_values(self):
        self.app.origin_var.set("experimental")
        self.app.rejected_var.set(False)
        self.app.rank(write=False)
        self.app.wait_ranked()
        self.assertEqual([r[1] for r in self.rows()], ["Li6PS5Cl"])
        self.app.elements_var.set("Xx")
        self.app.rank(write=False)
        self.app.wait_ranked()
        self.assertEqual(self.asked, [("showerror", "Elements: 'Xx' is not the symbol of an element (Li, Na, ...)")])

    def test_a_material_shows_its_values_and_where_they_were_read(self):
        window = self.app.details(self.app._shown_materials[0])
        text = window.winfo_children()[0].get("1.0", "end")
        self.assertIn("Li6PS5Cl shows an activation energy of 0.22 eV.", text)
        self.assertIn("page 3", text)

    def test_the_window_answers_while_it_ranks(self):
        import time
        real = gui.select_from_each

        def slow(*args, **kwargs):
            time.sleep(1.0)  # a large database
            return real(*args, **kwargs)
        with mock.patch.object(gui, "select_from_each", side_effect=slow):
            start = time.perf_counter()
            self.app.rank(write=False)
            self.assertLess(time.perf_counter() - start, 0.3)  # back to the window at once
            self.assertEqual(str(self.app.rank_button["state"]), "disabled")
            self.assertTrue(self.app.wait_ranked())
        self.assertEqual(str(self.app.rank_button["state"]), "normal")
        self.assertEqual(len(self.rows()), 3)

    def test_while_it_ranks_it_says_so_and_a_failed_ranking_says_it_failed(self):
        with mock.patch.object(gui, "select_from_each", side_effect=RuntimeError("the database is unreadable")):
            self.app.rank(write=False)
            said = self.app.summary.get()
            self.assertTrue(said.startswith("Reading the databases and ranking the materials · estimated "), said)
            self.assertIn("done around", said)  # its estimate, from the ranking made when the window opened
            from mme.extraction.gui.progress import gold
            self.assertEqual(str(self.app.summary_label.cget("foreground")), gold(self.root))  # dark yellow
            self.assertTrue(self.app.rank_progress.winfo_manager())  # the bar, beside Rank
            self.assertTrue(self.app.wait_ranked())
        self.assertFalse(self.app.rank_progress.winfo_manager())
        self.assertEqual(self.app.tracker.outcome, "failed")
        said = self.app.summary.get()
        self.assertNotIn("Reading the databases", said)  # not the step it was at
        self.assertIn("The ranking failed", said)
        self.assertIn("Press Rank to try again", said)
        self.assertTrue(any(name == "showerror" for name, _ in self.asked))

    def test_the_ranking_is_never_written_into_a_database(self):
        self.app.out_var.set(str(self.database))
        self.app.rank()
        self.app.wait_ranked()
        self.assertEqual(self.asked[0][0], "showerror")
        self.assertEqual(sorted(p.name for p in self.database.iterdir()), ["activation_energy.csv"])

    def test_the_window_has_the_filters_of_the_command(self):
        """The kind of energy (the screening ranks Arrhenius values only), the flagged values and the domain's
        classes, as mme-rank --kind, --include-flagged and --domain."""
        from mme.ranking.criteria import DOMAIN_CRITERIA, Criteria
        self.assertEqual(self.app.filters().kind, "")  # the same defaults as the command
        self.assertFalse(self.app.filters().include_flagged)
        self.assertEqual(self.app.criteria(), Criteria.load(DOMAIN_CRITERIA["electrolyte"]))
        self.app.kind_var.set("arrhenius")
        self.app.flagged_var.set(True)
        self.app.domain_var.set("cathode")
        filters = self.app.filters()
        self.assertEqual((filters.kind, filters.include_flagged), ("arrhenius", True))
        self.assertEqual(self.app.criteria(), Criteria.load(DOMAIN_CRITERIA["cathode"]))
        self.app.kind_var.set("migration_barrier")
        self.app.domain_var.set("electrolyte")
        self.app.rejected_var.set(False)
        self.app.rank(write=False)
        self.app.wait_ranked()
        self.assertEqual(self.rows(), [])  # no value of that kind

    def test_a_ranking_written_from_the_window_is_recorded_like_one_of_the_command(self):
        """The command skips a ranking already done with the same settings. The window writes the same files: it must
        say what it wrote, or the command would take the window's ranking for its own and skip."""
        import json
        from mme.extraction.done import STAMP
        self.out.mkdir()
        (self.out / "summary.csv").write_text("written by the command\n")
        (self.out / STAMP).write_text(json.dumps({"rank": {"fingerprint": "the command's", "written": ["summary.csv"],
                                                           "at": "earlier"}}))
        self.app.origin_var.set("experimental")
        self.app.rank()
        self.app.wait_ranked()
        stamp = json.loads((self.out / STAMP).read_text())["rank"]
        self.assertNotEqual(stamp["fingerprint"], "the command's")
        self.assertIn("Li/total/top_materials.csv", stamp["written"])
        run = json.loads((self.out / "run_manifest.json").read_text())["runs"][-1]
        self.assertEqual(run["part"], "ranking")
        self.assertIn("origin='experimental'", run["settings"]["filters"])


if __name__ == "__main__":
    unittest.main()
