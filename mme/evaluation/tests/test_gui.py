# mme/evaluation/tests/test_gui.py
"""The steps the terminal and the Evaluate window share (mme/evaluation/steps.py), and the window itself."""

import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mme.evaluation import steps
from mme.evaluation.tests.test_evaluation import MISSED, VERDICTS, _annotate, _write_database
from mme.extraction.tests.test_gui import has_screen


class StepsTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.db = self.base / "web_output"
        _write_database(self.db)

    def test_no_database_says_where_it_looked(self):
        with self.assertRaisesRegex(steps.NoDatabase, "nowhere"):
            steps.make_sheet([self.base / "nowhere"], self.base / "a.xlsx")

    def test_make_annotate_score(self):
        book = self.base / "annotation.xlsx"
        counts = steps.make_sheet([self.db], book, papers=10)
        self.assertEqual((counts["papers"], counts["values"]), (4, 5))  # every paper has a legal copy (unpaywall)
        _annotate(book, book, VERDICTS, MISSED)
        metrics, paths, annotation, _, _ = steps.score_sheet(book, self.base / "scores")
        self.assertEqual(metrics["papers"], 4)
        self.assertTrue(paths["report"].exists())
        self.assertTrue((self.base / "scores" / "run_manifest.json").exists())
        rows = dict((name, (p, r, f, a)) for name, p, r, f, a in steps.summary_rows(metrics))
        self.assertAlmostEqual(rows["all"][0], 0.6)  # precision from the marks: 3 correct of 5
        self.assertAlmostEqual(rows["all"][3], 3 / 7)  # accuracy (Jaccard): TP / (TP + FP + FN)

    def test_a_workbook_with_nothing_done_is_refused(self):
        from mme.evaluation.score import AnnotationError
        book = self.base / "annotation.xlsx"
        steps.make_sheet([self.db], book)
        with self.assertRaisesRegex(AnnotationError, "marked done"):
            steps.score_sheet(book, self.base / "scores")

    def test_two_annotators_agree(self):
        from mme.evaluation.score import AnnotationError
        first, second = self.base / "annotation_A.xlsx", self.base / "annotation_B.xlsx"
        steps.make_sheet([self.db], first, papers=10)
        shutil.copy(first, second)
        with self.assertRaisesRegex(AnnotationError, "done by both"):  # nobody has finished a paper yet
            steps.agree_sheets(first, second)
        _annotate(first, first, VERDICTS, MISSED)
        _annotate(second, second, VERDICTS, MISSED)
        result = steps.agree_sheets(first, second)
        self.assertEqual((result["papers"], result["kappa"], result["record_f1"]), (4, 1.0, 1.0))

    def test_an_old_workbook_is_kept_deleted_or_left_alone(self):
        book = self.base / "annotation.xlsx"
        book.write_text("my checks")
        with self.assertRaises(steps.WorkbookExists):  # nothing said about it: nothing done
            steps.make_sheet([self.db], book, papers=10)
        self.assertEqual(book.read_text(), "my checks")
        counts = steps.make_sheet([self.db], book, papers=10, existing=steps.KEEP)
        self.assertEqual(counts["kept"].read_text(), "my checks")
        self.assertNotEqual(book.read_bytes(), b"my checks")
        before = sorted(self.base.glob("annotation.*.xlsx"))
        counts = steps.make_sheet([self.db], book, papers=10, existing=steps.DELETE)
        self.assertIsNone(counts["kept"])
        self.assertEqual(sorted(self.base.glob("annotation.*.xlsx")), before)  # deleted, not kept again
        self.assertEqual(sorted(p.name for p in self.base.iterdir() if p.name.startswith(".")), [])  # nothing left

    def test_the_old_workbook_stays_when_making_the_new_one_fails(self):
        book = self.base / "annotation.xlsx"
        book.write_text("my checks")
        with mock.patch("mme.evaluation.sheet.build", side_effect=RuntimeError("broken")):
            with self.assertRaises(RuntimeError):
                steps.make_sheet([self.db], book, papers=10, existing=steps.DELETE)
        self.assertEqual(book.read_text(), "my checks")
        self.assertEqual([p.name for p in self.base.iterdir() if p.suffix == ".xlsx"], ["annotation.xlsx"])

    def test_the_old_workbook_is_kept(self):
        book = self.base / "annotation.xlsx"
        book.write_text("x")
        kept = steps.keep_old(book)
        self.assertFalse(book.exists())
        self.assertTrue(kept.exists() and kept.name.startswith("annotation."))


class ReportFolderTests(unittest.TestCase):
    def test_each_workbook_has_its_report_beside_it(self):
        from mme.evaluation.gui import scores_for
        base = Path("/x/Evaluation")
        self.assertEqual(scores_for(base / "annotation.xlsx"), base / "scores")  # as mme-eval score writes it
        self.assertEqual(scores_for(base / "annotation_A.xlsx"), base / "scores_A")
        self.assertEqual(scores_for(base / "annotation_web_garnet.xlsx"), base / "scores_web_garnet")
        self.assertEqual(scores_for(Path("/elsewhere/mine.xlsx")), Path("/elsewhere/scores_mine"))


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from mme.evaluation import gui
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.db = self.base / "local_output"
        _write_database(self.db)
        patch = mock.patch.object(gui, "DEFAULT_DIR", self.base / "Evaluation")
        patch.start()
        self.addCleanup(patch.stop)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)
        self.gui = gui

    def _until(self, condition, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            self.root.update()
            if condition():
                return
            time.sleep(0.05)
        self.fail("timed out")

    def test_the_three_steps(self):
        dialog = self.gui.EvaluationDialog(self.root, str(self.db), "local", "local articles")
        book = self.base / "Evaluation" / "annotation_local.xlsx"
        self.assertEqual(str(dialog.score_button["state"]), "disabled")  # nothing to score before the workbook
        dialog.count.set(10)
        dialog.make()
        self._until(lambda: book.exists() and not dialog._busy)
        self.assertIn("4 papers drawn", dialog.result.get("1.0", "end"))  # local: every PDF is the user's own
        self.assertEqual(str(dialog.score_button["state"]), "normal")

        _annotate(book, book, VERDICTS, MISSED)
        dialog.score()
        self._until(lambda: not dialog._busy)
        text = dialog.result.get("1.0", "end")
        self.assertIn("4 papers checked", text)
        self.assertRegex(text, r"all\s+60\.0 %\s+60\.0 %\s+60\.0 %\s+42\.9 %")  # precision, recall, F1, accuracy
        metrics = json.loads((self.base / "Evaluation" / "scores_local" / "metrics.json").read_text())
        self.assertEqual(metrics["papers"], 4)
        results = dialog._mme_result.results
        self.assertEqual(results["Excel file"].outcome.stats[0].value, "4")
        self.assertEqual([s.value for s in results["Scores"].outcome.stats], ["60.0 %", "60.0 %", "60.0 %", "42.9 %"])

        dialog.activity._flush()
        said = [line.split("\t")[2:] for line in dialog.activity.shown().split("\n")]
        self.assertEqual([text.split("   ")[0] for word, text in said if word == "STEP"],
                         ["Drawing the papers and writing the Excel file", "Computing the scores"])
        self.assertEqual(said[-1], ["DONE", "Scores computed   precision 60.0 % · recall 60.0 % · F1 60.0 % · accuracy 42.9 %"])

        made = book.read_bytes()
        with mock.patch("mme.extraction.gui.dialogs.ask_choice", return_value=None) as asked:  # cancelled
            dialog.make()
        asked.assert_called_once()
        self.assertEqual(book.read_bytes(), made)
        self.assertFalse(dialog._busy)
        with mock.patch("mme.extraction.gui.dialogs.ask_choice", return_value="keep"):
            dialog.make()
        self._until(lambda: not dialog._busy)
        self.assertEqual(len(list(book.parent.glob("annotation_local.*.xlsx"))), 1)
        self.assertIn("old file is kept", dialog.result.get("1.0", "end"))
        with mock.patch("mme.extraction.gui.dialogs.ask_choice", return_value="delete"):
            dialog.make()
        self._until(lambda: not dialog._busy)
        self.assertEqual(len(list(book.parent.glob("annotation_local.*.xlsx"))), 1)
        self.assertIn("old file was deleted", dialog.result.get("1.0", "end"))
        self.assertTrue(book.exists())
        dialog.destroy()

        again = self.gui.EvaluationDialog(self.root, str(self.db), "local", "local articles")
        self.assertIn("4 papers checked", again.result.get("1.0", "end"))  # opens on the last scores
        again.destroy()

    def test_the_downloads_say_how_far_they_are_and_stop(self):
        from mme.extraction import runcontrol
        from mme.evaluation import steps

        def endless(*_args, say=None, **_options):
            say("Downloading the deleted PDFs again: 2 of 9")
            runcontrol.sleep(60)
        dialog = self.gui.EvaluationDialog(self.root, str(self.db), "web", "web articles")
        self.assertEqual(str(dialog.stop_button["state"]), "disabled")
        with mock.patch.object(steps, "make_sheet", endless):
            dialog.make()
            self._until(lambda: "2 of 9" in dialog.status.get())
            self.assertEqual(str(dialog.stop_button["state"]), "normal")
            dialog.stop_button.invoke()
            self._until(lambda: not dialog._busy)
        self.assertIn("Stopped", dialog.status.get())
        self.assertIn("stopped", dialog._mme_result.results["Excel file"].outcome.title)
        self.assertEqual(str(dialog.stop_button["state"]), "disabled")
        self.assertFalse(dialog.workbook.exists())
        dialog.destroy()

    def test_each_database_has_its_own_workbook_and_scores(self):
        """Two web databases (the general one and a job's own) are two evaluations: the scores of one must never be
        shown, or scored again, as those of the other."""
        base = self.base / "Evaluation"
        self.assertEqual(self.gui.workbook_of("web", "WebScraping/web_output"), base / "annotation_web.xlsx")
        self.assertEqual(self.gui.workbook_of("web", "/x/WebScraping/web_output_garnet_nasicon"),
                         base / "annotation_web_garnet_nasicon.xlsx")
        self.assertEqual(self.gui.scores_of("web", "/x/WebScraping/web_output_garnet_nasicon"),
                         base / "scores_web_garnet_nasicon")
        self.assertEqual(self.gui.workbook_of("local", "/x/elsewhere"), base / "annotation_local_elsewhere.xlsx")
        other = self.base / "web_output_garnet"
        _write_database(other)
        dialog = self.gui.EvaluationDialog(self.root, str(other), "web", "web articles")
        self.assertEqual(dialog.workbook, base / "annotation_web_garnet.xlsx")
        dialog.destroy()

    def test_the_settings_are_those_of_the_last_time(self):
        def opened(folder=self.db):
            return self.gui.EvaluationDialog(self.root, str(folder), "local", "local articles")
        dialog = opened()
        dialog.book_text.set("annotation_A")  # not made yet
        dialog.seed.set(11)
        dialog.count.set(4)
        dialog.rescore.set(True)
        dialog.draw_from.set(str(self.db))
        dialog.destroy()
        again = opened()
        self.assertEqual((again.workbook.name, again.seed.get(), again.count.get(), again.rescore.get()),
                         ("annotation_A.xlsx", 11, 4, True))
        again.make()
        self._until(lambda: again.workbook.exists() and not again._busy)
        book = again.workbook
        again.destroy()
        third = opened()
        self.assertEqual(third.seed.get(), 11)
        third.seed.set(12)  # for the next draw
        copy = book.with_name("annotation_B.xlsx")
        shutil.copy(book, copy)
        third.set_second(copy)
        third.destroy()
        fourth = opened()
        self.assertEqual((fourth.seed.get(), fourth.second), (12, copy))
        fourth.destroy()
        from mme.evaluation.steps import make_sheet
        make_sheet([self.db], book, papers=4, seed=99, legal_only=False, existing="delete")  # drawn again elsewhere
        fifth = opened()
        self.assertEqual(fifth.seed.get(), 99)  # the seed of the file is the one it is scored with
        fifth.destroy()
        other = opened(self.base / "local_output_other")  # another results folder has its own settings
        self.assertEqual((other.workbook.name, other.count.get()), ("annotation_local_other.xlsx", 60))
        other.destroy()

    def test_a_protocol_its_file_folder_and_seed_and_a_second_annotator(self):
        """An article's protocol: one file per annotator, a held-out folder, its own seed — and the two annotators
        compared, as mme-eval sheet --out --source --seed, score --seed and agree do."""
        base = self.base / "Evaluation"
        heldout = self.base / "heldout_source"
        shutil.copytree(self.db, heldout)
        dialog = self.gui.EvaluationDialog(self.root, str(self.db), "local", "local articles")
        dialog.book_text.set("annotation_A")  # a name alone: in the Evaluation folder, .xlsx added
        self.assertEqual((dialog.workbook, dialog.scores), (base / "annotation_A.xlsx", base / "scores_A"))
        dialog.seed.set(20261114)
        dialog.draw_from.set(str(heldout))
        dialog.count.set(10)
        dialog.make()
        self._until(lambda: dialog.workbook.exists() and not dialog._busy)
        book = base / "annotation_A.xlsx"
        about = self.gui.workbook_about(book)
        self.assertEqual(about["seed"], "20261114")
        self.assertEqual(about["databases"], str(heldout))
        self.assertIn("seed 20261114", dialog.result.get("1.0", "end"))

        _annotate(book, book, VERDICTS, MISSED)
        dialog.score()
        self._until(lambda: not dialog._busy)
        self.assertIn("4 papers checked", dialog.result.get("1.0", "end"))
        self.assertIn("20261114", (base / "scores_A" / "run_manifest.json").read_text())  # the bootstrap's seed

        second = base / "annotation_B.xlsx"
        shutil.copy(book, second)
        self.assertEqual(str(dialog.compare_button["state"]), "disabled")  # no second file yet
        with mock.patch("tkinter.messagebox.showerror") as refused:
            dialog.set_second(book)  # one's own file is not a second annotator
        refused.assert_called_once()
        self.assertIsNone(dialog.second)
        dialog.set_second(second)
        self.assertEqual(str(dialog.compare_button["state"]), "normal")
        dialog.compare()
        self._until(lambda: not dialog._busy)
        text = dialog.result.get("1.0", "end")
        self.assertIn("Cohen's κ of the verdicts: 1.000", text)
        self.assertIn("4 papers done by both", text)
        dialog.destroy()

        # Opened again, the window is back on annotation_A.xlsx, with the seed and folder it was drawn with.
        again = self.gui.EvaluationDialog(self.root, str(self.db), "local", "local articles")
        self.assertEqual(again.workbook, book)
        self.assertEqual(again.seed.get(), 20261114)
        self.assertEqual(again.draw_from.get(), str(heldout))
        self.assertIn("Scores — annotation_A.xlsx", again.result.get("1.0", "end"))
        again.destroy()



@unittest.skipUnless(has_screen(), "the window needs a screen")
class FromTheRankingAndTheClassificationTests(unittest.TestCase):
    """Evaluate… in the windows that read databases: the evaluation the part's own window opens."""

    def setUp(self):
        import tkinter as tk
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.base, True)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)
        self.databases = []
        for name in ("LocalExtraction/local_output", "WebScraping/web_output_garnet"):
            _write_database(self.base / name)
            self.databases.append(self.base / name)

    def test_it_is_the_window_and_the_excel_file_of_the_part(self):
        from mme.evaluation import gui
        self.assertEqual([gui.part_of(folder) for folder in self.databases], ["local", "web"])
        web = self.databases[1]
        window = gui.open_evaluation(self.root, web)
        self.addCleanup(window.destroy)
        self.assertEqual(window.workbook.name, "annotation_web_garnet.xlsx")
        from_the_web_window = gui.evaluate_button(self.root, lambda: str(web), "web", "web articles")
        with mock.patch.object(gui, "EvaluationDialog", side_effect=AssertionError("a second window")):
            from_the_web_window.invoke()  # the one open comes to the front

    def test_with_several_databases_ticked_a_menu_asks_which(self):
        from mme.evaluation import gui
        ticked = [*self.databases, self.base / "not extracted yet"]
        button = gui.evaluate_databases_button(self.root, lambda: ticked, lambda folder: folder.name)
        menu = button.choices()
        self.assertEqual([menu.entrycget(i, "label") for i in range(menu.index("end") + 1)],
                         ["Evaluate local_output", "Evaluate web_output_garnet"])
        with mock.patch.object(gui, "open_evaluation") as opened:
            menu.invoke(1)
        opened.assert_called_once_with(self.root, self.databases[1])
