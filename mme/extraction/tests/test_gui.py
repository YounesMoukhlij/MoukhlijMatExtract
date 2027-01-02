# mme/extraction/tests/test_gui.py
"""Tests of the second gate of Project 1, the window: what it reads back from the database, what it
says about a paper, and the window itself — built transparent on a small made-up database and driven
through its panel. The extraction is replaced by a stand-in.

The window tests need a screen; without one (a server, a CI runner) they are skipped. Set
MME_NO_WINDOW_TESTS=1 to skip them anyway.

    python -m unittest discover -s mme/extraction/tests -t . -v   (or: pytest mme/extraction)
"""

import os
import json
import logging
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
os.environ["MME_OFFLINE"] = "1"  # the tests never go on the network

import pandas as pd

from mme.extraction import database
from mme.extraction.exporter import StrictExporter
from mme.extraction.extractor import ExtractorEngine
from mme.extraction.gui.summary import final_summary, summarize_paper
from mme.extraction.models import ExtractedField, PaperData
from mme.extraction.ranking import Ranker

try:
    import tkinter as tk
except ImportError:  # a Python built without Tk
    tk = None


def paper(filename: str, text: str, origin: str = "local") -> PaperData:
    ranked = Ranker.process(ExtractorEngine.extract_all([{"text": text, "page": 1, "section": "Results", "type": "Text"}]))
    return PaperData(
        filename=filename, metadata={"title": ExtractedField.empty()}, materials=ranked["materials"],
        electrochemical=ranked["ELECTROCHEMICAL"], thermodynamic=ranked["THERMODYNAMIC"], mechanical=ranked["MECHANICAL"],
        structural=ranked["STRUCTURAL"], electronic=ranked["ELECTRONIC"], thermal=ranked["THERMAL"],
        spectroscopy=ranked["SPECTROSCOPY"], dft=ranked["DFT"], aimd=ranked["AIMD"], ml=ranked["ML"],
        synthesis=ranked["SYNTHESIS"], characterization=ranked["CHARACTERIZATION"], battery_perf={}, interfaces={},
        relations=ranked["relations"], workflow=ranked["workflow"], figures=ranked["figures"], tables=ranked["tables"],
        equations=ranked["equations"], references=[], origin=origin)


LOCAL = "Li6PS5Cl has a migration barrier of 0.30 eV and Li6PS5Br an activation energy of 0.35 eV."
WEB = "The activation energy of Li7La3Zr2O12 is 0.41 eV."


def make_database(folder: str) -> None:
    """Both kinds of paper in one folder: what `overview` and the origin filter are for."""
    StrictExporter(folder).export([paper("mine.pdf", LOCAL, "local"), paper("10.1000_found.pdf", WEB, "web")])


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_an_empty_folder_is_an_empty_database(self):
        self.assertTrue(database.table(self.folder, "papers").empty)
        self.assertTrue(database.activation_energies(self.folder, "web").empty)
        self.assertEqual(database.overview(self.folder), {"papers": {}, "activation_energies": {}})

    def test_each_origin_reads_its_part_of_the_one_database(self):
        make_database(self.folder)
        local, web = (database.activation_energies(self.folder, origin) for origin in ("local", "web"))
        self.assertEqual(sorted(zip(local.material_formula, local.activation_energy_eV)), [("Li6PS5Br", "0.35"), ("Li6PS5Cl", "0.3")])
        self.assertEqual(list(zip(web.material_formula, web.activation_energy_eV, web.origin)), [("Li7La3Zr2O12", "0.41", "web")])
        self.assertEqual(len(database.activation_energies(self.folder)), 3)
        self.assertEqual(database.overview(self.folder), {"papers": {"local": 1, "web": 1},
                                                          "activation_energies": {"local": 2, "web": 1}})

    def test_a_paper_that_is_not_marked_web_is_local(self):
        make_database(self.folder)
        path = os.path.join(self.folder, "papers.csv")
        text = Path(path).read_text(encoding="utf-8-sig").replace(",local,", ",NONE,")  # as an earlier version wrote it
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        self.assertEqual(database.overview(self.folder)["papers"], {"local": 1, "web": 1})
        self.assertEqual(len(database.activation_energies(self.folder, "local")), 2)


class SummaryTests(unittest.TestCase):
    def test_what_is_said_about_a_paper(self):
        one = paper("mine.pdf", LOCAL)
        text = summarize_paper(one)
        self.assertIn("Materials (2): Li6PS5Cl, Li6PS5Br", text)
        self.assertIn("Activation_Energy: 0.3 eV [bulk] (+1 more)", text)
        self.assertIn("Papers with Activation Energy: 1 (2 values)", final_summary([one]))
        self.assertEqual(final_summary([]), "No papers were successfully processed.")


_SCREEN: dict = {}


def has_screen() -> bool:
    """Whether windows can be made here (a screen, Tk). Asked once per run: the window made to find out is shown and
    its pending work done before it is destroyed — a window destroyed at once left Tk 9 a "show it" step for a window
    gone, and the next window of the run crashed Python (macOS: "Python quit unexpectedly")."""
    if "answer" not in _SCREEN:
        _SCREEN["answer"] = False
        if tk is not None and not os.environ.get("MME_NO_WINDOW_TESTS"):
            try:
                root = tk.Tk()
                root.update_idletasks()
                root.destroy()
                _SCREEN["answer"] = True
            except tk.TclError:
                pass
    return _SCREEN["answer"]


class WindowTest(unittest.TestCase):
    """What every window test needs: the message boxes answered, the window drawn but not seen,
    and its loop turned until something has happened. A subclass makes `self.app` in `make_app`."""

    def setUp(self):
        self.root_folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root_folder, True)
        self.asked = []
        self.answer = True
        for name in ("askyesno", "showinfo", "showerror"):
            patcher = mock.patch(f"tkinter.messagebox.{name}", side_effect=lambda *a, _n=name, **k: (
                self.asked.append((_n, k.get("message") or (a[1] if len(a) > 1 else ""))), self.answer)[1])
            patcher.start()
            self.addCleanup(patcher.stop)
        every_line = mock.patch("mme.extraction.gui.widgets.SAY_EVERY", 0.0)  # each progress line shown at once
        every_line.start()
        self.addCleanup(every_line.stop)
        self.choice = "add"  # the answer to "There is already data here": add / new / None (Cancel)
        self.choices = []
        patcher = mock.patch("mme.extraction.gui.dialogs.ask_choice", side_effect=lambda parent, title, message, options: (
            self.choices.append((message, [key for key, _, _ in options])), self.choice)[1])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.prepare()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)  # drawn, as in real use, but not seen
        self.app = self.make_app(self.root)
        self.addCleanup(self._close)
        self.pump(0.2)
        self.loaded()

    def loaded(self) -> None:
        """Waits for the window's count of its results, read on a thread of its own."""
        results = getattr(getattr(self.app, "panel", None), "results", None)
        if results is not None:
            self.assertTrue(results.wait_loaded())
            self.pump(0.05)

    def prepare(self) -> None:
        """The folders the window is opened on."""

    def make_app(self, root):
        raise NotImplementedError

    def _close(self):
        # A step still under way is stopped and waited for: its thread must not outlive the window.
        panel = getattr(self.app, "panel", None)
        if panel is not None and panel.running():
            panel.stop()
            self.pump(until=lambda: not panel.running(), limit=30)
        thread = getattr(panel, "_thread", None)
        if thread is not None:
            thread.join(30)
        self.app.close()
        self.pump(0.3)

    def pump(self, seconds=0.1, until=None, limit=20.0):
        end = time.time() + (limit if until else seconds)
        while time.time() < end:
            self.root.update()
            if until is not None and until():
                self.root.update()
                return True
            time.sleep(0.01)
        return until is None


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(WindowTest):
    def prepare(self):
        self.output = os.path.join(self.root_folder, "local_output")
        self.pdfs = os.path.join(self.root_folder, "pdfs")
        os.makedirs(self.pdfs)
        StrictExporter(self.output).export([paper("mine.pdf", LOCAL, "local")])

    def make_app(self, root):
        from mme.extraction.gui.app import App
        return App(root, input_dir=self.pdfs, output_dir=self.output, workers=2)

    # ------------------------------------------------------------------
    def test_the_values_are_judged_in_the_verify_tab_only(self):
        """No tab of the energies beside Verify, which shows them with what a reader needs; the line above the tabs
        counts them, and its menu leads to the tables, the files and the rebuild."""
        panel = self.app.panel
        self.assertEqual([panel.book.tab(tab, "text") for tab in panel.book.tabs()], ["Verify", "Activity"])
        self.assertIn("to look at · 0 checked by hand · 0 disputed by the Arrhenius check", panel.results.count.get())
        for column in ("kind", "page", "check", "arrhenius"):
            self.assertIn(column, panel.verify.table.columns)
        menu = panel.results.menu
        self.assertEqual([menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
                          if menu.type(i) == "command"],
                         ["Browse every table…", "Open the folder", "Open the workbook (Excel)", "Count again", "Rebuild…"])
        panel.show_outcome()
        actions = [label for label, _ in panel.card.outcome.actions]
        self.assertEqual(actions[:2], ["Check the values (Verify)", "Browse every table"])

    def test_an_extraction_that_failed_says_so_in_its_result(self):
        panel = self.app.panel
        panel._step_failed = "OSError: the disk is full"
        panel.show_outcome()
        self.assertEqual(panel.card.outcome.title, "Extraction failed")
        self.assertIn("the disk is full", panel.winfo_toplevel()._mme_result.results["Extraction"].outcome.detail)

    def test_the_window_opens_with_the_way_to_check_the_values_already_there(self):
        """No run needed: a folder that holds papers shows its card at once, its Verify button opening the tab
        with the values of the PDFs already extracted (read again when the tab is the one shown)."""
        panel = self.app.panel
        self.assertEqual(panel.card.winfo_manager(), "pack")
        outcome = panel.card.outcome
        self.assertEqual((outcome.title, outcome.when), ("Results in this folder", "already extracted"))
        self.assertEqual([stat.value for stat in outcome.stats[:2]], ["1", "2"])  # 1 article, 2 energies
        verify = dict(outcome.actions)["Check the values (Verify)"]
        verify()
        self.assertTrue(panel.verify.wait_loaded())
        self.assertEqual(panel.book.select(), str(panel.verify))
        self.assertEqual(len(panel.verify.rows), 2)
        with mock.patch.object(panel.verify, "show") as shown:  # the tab shown already: read again
            verify()
        shown.assert_called_once()

    def test_the_card_of_a_run_is_kept_and_an_emptied_folder_has_none(self):
        panel = self.app.panel
        panel.show_outcome()
        title = panel.card.outcome.title
        self.app.database_changed()  # a refresh does not put the folder's card over the run's
        self.loaded()
        self.assertEqual(panel.card.outcome.title, title)
        for name in os.listdir(self.output):
            os.remove(os.path.join(self.output, name))
        panel._outputs_deleted(True)
        self.loaded()
        self.assertFalse(panel.card.winfo_manager())

    def test_the_results_are_counted_while_the_window_answers(self):
        """Read on a thread of its own: show() returns at once, "Reading …" meanwhile, the newer reading shown."""
        from mme.extraction.gui import results
        line, slow = self.app.panel.results, results._count

        def read(folder):
            time.sleep(0.5)
            return slow(folder)
        after = []
        with mock.patch.object(results, "_count", read):
            began = time.monotonic()
            line.show(then=lambda: after.append("old"))
            self.assertLess(time.monotonic() - began, 0.3)  # the window was not held
            self.assertIn("Reading", line.count.get())
            line.show(then=lambda: after.append("new"))  # asked again meanwhile: this one is shown
            self.loaded()
            self.pump(0.7)  # the older reading ends too, and is dropped
        self.assertEqual(after, ["new"])
        self.assertIn("1 article read, 2 activation energies", line.count.get())

    def test_clear_the_log_empties_the_activity(self):
        activity = self.app.panel.activity
        activity.write("a line of the step")
        self.pump(0.3)
        activity.clear_button.invoke()
        self.pump(0.3)
        self.assertEqual((activity.contents(), activity.shown()), ("", ""))
        activity.write("after")  # what comes next is shown as before
        self.pump(0.3)
        self.assertIn("after", activity.shown())

    def test_the_log_is_in_the_activity_tab_only(self):
        from mme.extraction.gui.logpane import LogPane
        logs, waiting = [], [self.root]
        while waiting:
            widget = waiting.pop()
            waiting.extend(widget.winfo_children())
            if isinstance(widget, LogPane):
                logs.append(widget)
        self.assertEqual(logs, [self.app.panel.activity])

    def test_the_activity_tab_holds_the_lines_of_this_window_not_those_of_another(self):
        from mme.extraction import runcontrol
        activity, control = self.app.panel.activity, self.app.panel.stop_event

        def logged(message, part="extraction"):
            logging.getLogger().handle(logging.LogRecord("root", logging.INFO, f"/x/mme/{part}/f.py", 1, message, None, None))
        logged("no step runs")
        logged("the ranking's own", "ranking")
        logged("a click in Web scraping", "web")
        other = runcontrol.RunControl()
        self.addCleanup(runcontrol.register_step(lambda: True, lambda: None))  # a step of another window from here on
        logged("from no one in particular, while another window works")
        with runcontrol.bound(other):
            logged("the other window's step")
        with runcontrol.bound(control):
            logged("this window's step")
        self.app._say("what this window did")
        self.pump(0.3)
        self.assertEqual([line[10:] for line in activity.contents().splitlines()],
                         ["no step runs", "this window's step", "what this window did"])

    def test_its_results_are_read_once_it_is_drawn(self):
        """Read on their thread while the window was being drawn, they made it three times longer to open."""
        from mme.extraction.gui.app import App
        window = tk.Toplevel(self.root)
        window.attributes("-alpha", 0.0)
        with mock.patch.object(App, "database_changed") as read:
            app = App(window, self.root_folder, self.output)
            self.addCleanup(app.close)
            window.update_idletasks()  # its places are worked out
            read.assert_not_called()
            self.pump(0.1)
            read.assert_called_once_with()

    def test_the_window_shows_its_folder_of_results(self):
        self.assertIn("local_output: 1 article read, 2 activation energies from 1 of them",
                      self.app.panel.results.count.get())

    def test_an_older_database_too_different_can_only_be_moved_aside(self):
        output = self.output
        papers = os.path.join(output, "papers.csv")
        pd.read_csv(papers).drop(columns="metadata_basis").to_csv(papers, index=False)  # what an earlier version wrote
        self.app.database_changed()
        self.loaded()
        self.assertIn("earlier version", self.app.panel.results.count.get())
        self.choice = None  # Cancel
        self.assertFalse(self.app.ready_to_extract(output))
        self.assertEqual(self.choices[-1][1], ["new"])  # adding to it is not offered
        self.assertTrue(os.path.exists(os.path.join(output, "papers.csv")))
        self.choice = "new"
        self.assertTrue(self.app.ready_to_extract(output))
        self.assertFalse(os.path.exists(os.path.join(output, "papers.csv")))
        kept = [name for name in os.listdir(output) if name.startswith("previous_")]
        self.assertEqual(len(kept), 1)
        self.assertIn("papers.csv", os.listdir(os.path.join(output, kept[0])))  # moved, not deleted
        self.loaded()
        self.assertIn("Nothing extracted into", self.app.panel.results.count.get())

    def test_an_older_database_can_take_the_new_articles(self):
        output = self.output
        for name, columns in (("papers", ["extracted_with"]), ("activation_energy", ["mobile_ion", "plausibility"])):
            path = os.path.join(output, f"{name}.csv")
            pd.read_csv(path).drop(columns=columns).to_csv(path, index=False)  # what the previous version wrote
        self.assertTrue(StrictExporter.is_outdated(output))
        self.choice = "add"
        self.assertTrue(self.app.ready_to_extract(output, new_pdfs=2))
        self.assertEqual(self.choices[-1][1], ["add", "new"])
        self.assertIn("2 new PDFs are about to be extracted", self.choices[-1][0])
        self.assertFalse(StrictExporter.is_outdated(output))  # brought up to date, in place
        energies = pd.read_csv(os.path.join(output, "activation_energy.csv"), dtype=str)
        self.assertEqual(len(energies), 2)  # every value kept
        self.assertTrue(energies["mobile_ion"].str.endswith("+").all())
        self.assertTrue(energies["basis"].str.contains("ion: ").all())
        kept = [name for name in os.listdir(output) if name.startswith("previous_")]
        self.assertEqual(len(kept), 1)  # a copy of the files as they were
        self.assertNotIn("mobile_ion", pd.read_csv(os.path.join(output, kept[0], "activation_energy.csv")).columns)

    def test_existing_data_asks_whether_to_add_or_start_anew(self):
        output = self.output
        self.assertTrue(self.app.ready_to_extract(output, new_pdfs=0))  # nothing new to read: nothing asked
        self.assertTrue(self.app.ready_to_extract(output))  # the web part: asked only for an earlier version's data
        self.assertEqual(self.choices, [])
        self.choice = "add"
        self.assertTrue(self.app.ready_to_extract(output, new_pdfs=1))
        self.assertIn("already holds the data of 1 article", self.choices[-1][0])
        self.assertEqual(self.choices[-1][1], ["add", "new"])
        self.assertTrue(os.path.exists(os.path.join(output, "papers.csv")))  # kept as it was
        self.choice = None
        self.assertFalse(self.app.ready_to_extract(output, new_pdfs=1))  # Cancel: nothing starts
        self.choice = "new"
        self.assertTrue(self.app.ready_to_extract(output, new_pdfs=1))
        self.assertFalse(os.path.exists(os.path.join(output, "papers.csv")))
        self.assertEqual(len([n for n in os.listdir(output) if n.startswith("previous_")]), 1)

    def test_it_runs_the_extraction_of_the_terminal_gate(self):
        open(os.path.join(self.pdfs, "new.pdf"), "wb").close()
        calls = []

        def extraction(folder, output, max_workers=4, stop_event=None, progress_callback=None, **more):
            calls.append((folder, output, max_workers() if callable(max_workers) else max_workers))  # read live
            progress_callback("new.pdf", paper("new.pdf", LOCAL))
            return 0

        panel = self.app.panel
        with mock.patch("mme.extraction.gui.panel.run_extraction", side_effect=extraction):
            panel.start()
            self.assertTrue(self.pump(until=lambda: not panel.running() and panel.status.get() == "Idle."))
        self.assertEqual(calls, [(self.pdfs, self.output, 2)])
        self.assertEqual((panel._done, panel._total), (1, 1))
        said = panel.activity.contents()
        self.assertIn("[DONE] new.pdf", said)
        self.assertIn("Papers with Activation Energy: 1 (2 values)", said)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class PauseTests(WindowTest):
    """Pause holds the extraction between two PDFs; the status says so, and that the internet is gone."""

    def make_app(self, root):
        from mme.extraction.gui.app import App
        folder = os.path.join(self.root_folder, "papers")
        os.makedirs(folder)
        Path(folder, "a.pdf").write_bytes(b"%PDF-1.4")
        return App(root, folder, os.path.join(self.root_folder, "out"))

    def test_pause_holds_then_resume_goes_on(self):
        import threading
        from mme.extraction import runcontrol
        panel, done = self.app.panel, []
        paused = threading.Event()  # the first PDF lasts until Pause is pressed (under load, the three
        # could otherwise be read before the pause lands)

        def extraction(folder, output, max_workers, stop_event, progress_callback, **more):
            for name in ("a.pdf", "b.pdf", "c.pdf"):
                runcontrol.checkpoint(stop_event)
                done.append(name)
                if name == "a.pdf":
                    paused.wait(10)
                time.sleep(0.1)
            return 0
        with mock.patch("mme.extraction.gui.panel.run_extraction", side_effect=extraction):
            panel.start()
            self.pump(until=lambda: done)
            from mme.extraction.gui.theme import CURRENT, MAIN, MAIN_RUNNING
            self.assertEqual(panel.start_button.cget("style"), MAIN_RUNNING)  # the step that runs: its button is green
            panel.toggle_pause()
            paused.set()
            self.assertEqual(panel._pause.cget("text"), "Resume")
            self.assertEqual(panel._pause.cget("style"), CURRENT)  # blue while paused
            self.assertTrue(panel.status.get().startswith("Paused"))
            self.pump(0.5)
            held = len(done)
            self.pump(0.5)
            self.assertEqual(len(done), held)  # nothing more while paused
            runcontrol._tell(False)
            self.pump(0.2)
            self.assertTrue(panel.status.get().startswith("Paused"))  # the pause notice stays first
            panel.toggle_pause()
            # waited for, not timed: under load the status may take longer than a fixed 0.2 s to change
            self.assertTrue(self.pump(until=lambda: panel.status.get().startswith("No internet")), panel.status.get())
            runcontrol._tell(True)
            self.assertTrue(self.pump(until=lambda: not panel.running()))
        self.assertEqual(done, ["a.pdf", "b.pdf", "c.pdf"])
        self.assertTrue(self.pump(until=lambda: str(panel._pause.cget("state")) == "disabled"))
        self.assertEqual((str(panel.start_button.cget("style")), str(panel._pause.cget("style"))), (MAIN, "TButton"))


@unittest.skipUnless(has_screen(), "the window needs a screen")
class ThemeTests(unittest.TestCase):
    """Every button lights up under the mouse, darkens when pressed, and the running step's stays blue."""

    def test_the_buttons_answer_the_mouse(self):
        from tkinter import ttk
        from mme.extraction.gui import theme
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        theme.apply(root)
        theme.apply(root)  # a second window of the same program: nothing done twice
        style = ttk.Style(root)
        colours = {state: style.lookup("TButton", "background", [state]) for state in ("active", "pressed", "disabled")}
        rest = style.lookup("TButton", "background")
        self.assertEqual(len({rest, *colours.values()}), 4)  # at rest, hover, pressed, disabled: four colours
        button = ttk.Button(root, text="2 · Download")
        theme.mark(button)
        self.assertEqual(button.cget("style"), theme.CURRENT)
        self.assertNotIn(style.lookup(theme.CURRENT, "background"), (rest, *colours.values()))
        theme.unmark(button)
        self.assertEqual(button.cget("style"), "TButton")

    def test_a_main_button_stands_out_and_turns_green_while_its_step_runs(self):
        from tkinter import font, ttk
        from mme.extraction.gui import theme
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        theme.apply(root)
        style = ttk.Style(root)
        plain, main = ttk.Button(root, text="4 · Extract"), ttk.Button(root, text="4 · Extract", style=theme.MAIN)
        self.assertGreater(main.winfo_reqheight(), plain.winfo_reqheight())
        self.assertEqual(font.nametofont(theme.MAIN_FONT, root=root).actual("weight"), "bold")
        colours = [str(style.lookup(name, "background")) for name in ("TButton", theme.MAIN, theme.MAIN_RUNNING)]
        self.assertEqual(len(set(colours)), 3)  # an ordinary one, a main one, a main one whose step runs
        size = main.winfo_reqwidth(), main.winfo_reqheight()
        theme.mark(main)
        main.configure(state="disabled")  # as the windows do while the step runs: it stays green, and readable
        self.assertEqual(main.cget("style"), theme.MAIN_RUNNING)
        self.assertEqual([str(style.lookup(theme.MAIN_RUNNING, part, ["disabled"])) for part in ("background", "foreground")],
                         [colours[2], "white"])
        self.assertEqual((main.winfo_reqwidth(), main.winfo_reqheight()), size)  # nothing moves around it
        theme.mark(plain, [main])  # another step runs: this one is a main button at rest again
        self.assertEqual((plain.cget("style"), main.cget("style")), (theme.CURRENT, theme.MAIN))
        self.assertNotEqual(str(style.lookup(theme.MAIN, "background", ["disabled"])), colours[1])  # faded


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WorkerThreadTests(unittest.TestCase):
    """A Tk variable, image or font freed on a worker thread is released by the main thread, without an error, and
    the window does not wait long for a thread that computes."""

    def test_a_font_freed_on_a_worker_thread(self):
        import gc
        import threading
        from tkinter import font as tkfont

        from mme.extraction.gui import theme, tkthreads
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        theme.apply(root)
        tkthreads.release_waiting()
        font = tkfont.Font(root, size=17)
        name = font.name
        box = [font]
        del font
        worker = threading.Thread(target=lambda: (box.clear(), gc.collect()), daemon=True)
        worker.start()
        worker.join(5)
        self.assertFalse(worker.is_alive())  # it does not wait for the window
        self.assertIn(name, tkfont.names(root))  # not yet: waiting
        self.assertEqual(tkthreads.release_waiting(), 1)
        self.assertNotIn(name, tkfont.names(root))

    def test_the_window_has_its_turn_at_once(self):
        from mme.extraction.gui import theme, tkthreads
        before = sys.getswitchinterval()
        self.addCleanup(sys.setswitchinterval, before)
        sys.setswitchinterval(0.005)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        theme.apply(root)
        self.assertAlmostEqual(sys.getswitchinterval(), tkthreads.TURN)

    def test_a_variable_freed_on_a_worker_thread(self):
        import gc
        import threading

        from mme.extraction.gui import theme, tkthreads
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        theme.apply(root)
        variable = tk.StringVar(root, value="x")
        name = variable._name
        box = [variable]
        del variable
        problems = []
        hook, threading.excepthook = threading.excepthook, lambda args: problems.append(args.exc_value)
        self.addCleanup(setattr, threading, "excepthook", hook)
        worker = threading.Thread(target=lambda: (box.clear(), gc.collect()))
        worker.start()
        worker.join()
        self.assertEqual(problems, [])
        self.assertTrue(root.getboolean(root.tk.call("info", "exists", name)))  # not yet: waiting
        self.assertEqual(tkthreads.release_waiting(), 1)
        self.assertFalse(root.getboolean(root.tk.call("info", "exists", name)))

    def test_an_image_freed_on_a_worker_thread(self):
        import gc
        import threading

        from mme.extraction.gui import theme, tkthreads
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        theme.apply(root)
        tkthreads.release_waiting()
        image = tk.PhotoImage(master=root, width=4, height=4)
        name = image.name
        box = [image]
        del image
        problems = []
        hook, threading.excepthook = threading.excepthook, lambda args: problems.append(args.exc_value)
        self.addCleanup(setattr, threading, "excepthook", hook)
        unraisable = []
        old_hook, sys.unraisablehook = sys.unraisablehook, lambda info: unraisable.append(info.exc_value)
        self.addCleanup(setattr, sys, "unraisablehook", old_hook)
        worker = threading.Thread(target=lambda: (box.clear(), gc.collect()))
        worker.start()
        worker.join()
        self.assertEqual((problems, unraisable), ([], []))  # no "main thread is not in main loop"
        self.assertIn(name, root.tk.splitlist(root.tk.call("image", "names")))  # not yet: waiting
        self.assertEqual(tkthreads.release_waiting(), 1)
        self.assertNotIn(name, root.tk.splitlist(root.tk.call("image", "names")))


class AboutTests(unittest.TestCase):
    """“About & methods”: what it says is read from the program and from what was measured — never a figure that
    was not measured on this computer."""

    def test_no_accuracy_is_claimed_before_one_is_measured(self):
        from mme.extraction.gui.about_window import measured_accuracy
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        self.assertEqual(measured_accuracy(folder), [])
        scores = folder / "scores_web_garnet_nasicon"
        scores.mkdir()
        (scores / "metrics.json").write_text(json.dumps({"papers": 60, "gold": 214, "levels": {"record": {"all": {
            "precision": 0.43, "recall": 0.5, "f1": 0.46, "ci95": {"precision": [0.31, 0.56], "recall": [0.4, 0.6]}}}}}))
        line, = measured_accuracy(folder)
        self.assertIn("scores_web_garnet_nasicon: 60 papers, 214 reference values", line)
        self.assertIn("precision 43 % (95 % CI 31–56 %)", line)
        (scores / "metrics.json").write_text(json.dumps({"papers": 60, "gold": 214, "marks": {"all": {
            "precision": 0.8, "recall": 0.73, "f1": 0.76, "accuracy": 0.67,
            "ci95": {"precision": [0.75, 0.85], "recall": [0.68, 0.78], "accuracy": [0.61, 0.72]}}}, "levels": {}}))
        line, = measured_accuracy(folder)
        self.assertIn("precision 80 % (95 % CI 75–85 %), recall 73 % (95 % CI 68–78 %), accuracy 67 % (95 % CI 61–72 %)",
                      line)

    def test_the_citation_is_read_from_the_citation_file(self):
        from mme.extraction.gui.about_window import citation
        text, bibtex = citation()
        self.assertIn("Moukhlij, Y.", text)
        self.assertIn("[Computer software]", text)
        self.assertTrue(bibtex.startswith("@software{moukhlijmatextract,"))
        self.assertIn("author  = {Moukhlij, Younes}", bibtex)

    @unittest.skipUnless(has_screen(), "the window needs a screen")
    def test_the_window_opens_with_every_section_and_the_environment(self):
        from mme.extraction.gui.about_window import open_about
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        with mock.patch("mme.extraction.provenance.environment", return_value={
                "software": "MoukhlijMatExtract 9.9", "python": "3.13.1", "platform": "Test", "packages": {"spacy": "3.8.0"},
                "language_model": "en_core_web_sm 3.8.0", "tesseract": "5.5.0"}):
            window = open_about(root)
            end = time.time() + 10
            while not window.environment and time.time() < end:
                root.update()
                time.sleep(0.02)
        shown = next(w for w in _all(window) if isinstance(w, tk.Text)).get("1.0", "end")
        for section in ("Software", "How to cite", "Method", "Sources, records and research ethics",
                        "Accuracy measured on this computer", "Environment"):
            self.assertIn(section, shown)
        self.assertIn("Python 3.13.1", window.environment)
        self.assertIn("language model en_core_web_sm 3.8.0", window.environment)


def _all(widget):
    for child in widget.winfo_children():
        yield child
        yield from _all(child)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class VerifyTabTests(unittest.TestCase):
    """The Verify tab: the values most worth checking first, each beside its page, its check kept."""

    def setUp(self):
        from mme.extraction.pdflib import pymupdf
        from mme.ranking.tests.test_selection import row, write_database
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.rows = [row("Li6PS5Cl", 0.22), row("Li3PS4", 0.05, sentence="Li3PS4 shows an activation energy of 0.05 eV.")]
        self.db = write_database(self.tmp / "local_output", self.rows,
                                 papers=[{"paper_id": "A.pdf", "title": "A paper", "doi": "10.1/a", "publication_year": "2024"}])
        pdfs = self.tmp / "pdfs"
        pdfs.mkdir()
        document = pymupdf.open()
        for number in (1, 2, 3):
            page = document.new_page()
            page.insert_text((72, 100), f"Page {number}.")
            if number == 3:
                page.insert_text((72, 140), "Li3PS4 shows an activation energy of 0.05 eV.")
        document.save(str(pdfs / "A.pdf"))
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.root.geometry("1200x800")
        self.addCleanup(self.root.destroy)
        from mme.extraction.gui.verify import VerifyView
        self.view = VerifyView(self.root, lambda: str(self.db), lambda: [str(pdfs)], verifications=self.tmp / "home")
        self.view.pack(fill="both", expand=True)
        self.root.update()
        self.view.show()
        self.assertTrue(self.view.wait_loaded())
        self.root.update()

    def test_the_lowest_value_first_beside_its_page_and_each_check_kept(self):
        from mme.extraction.verification import CORRECTED, WRONG, Verifications
        view = self.view
        first = view.current()
        self.assertEqual(view.rows[first]["material_formula"], "Li3PS4")  # the lowest energy leads
        self.assertIsNotNone(view._page_image)  # page 3 of A.pdf, drawn
        self.assertTrue(view.canvas.find_withtag("all")[1:])  # … with the sentence marked on it
        self.assertIn("0 of 2 values checked", view.progress.get())
        view.mark(WRONG)
        store = Verifications.of(self.db, self.tmp / "home")
        self.assertEqual(store.get(first).verdict, WRONG)
        second = view.current()
        self.assertEqual(view.rows[second]["material_formula"], "Li6PS5Cl")  # on to the next
        self.assertEqual(len(view.table), 1)  # “to check” no longer lists the one checked
        self.assertTrue(view._corrected(second, {"activation_energy_eV": "0.25", "material_formula": "Li6PS5Cl"},
                                        "the bulk value"))
        store = Verifications.of(self.db, self.tmp / "home")
        self.assertEqual((store.get(second).verdict, store.get(second).corrections), (CORRECTED, {"activation_energy_eV": "0.25"}))
        self.assertIn("2 of 2 values checked", view.progress.get())
        view.show_var.set("Checked")
        view.fill()
        view.table.tree.selection_set(first)
        view.table.tree.focus(first)
        view.undo()
        self.assertIsNone(Verifications.of(self.db, self.tmp / "home").get(first))

    def test_conductivities_the_clean_set_and_a_family(self):
        import csv
        from mme.extraction.gui import verify
        from mme.extraction.verification import CORRECT, IONIC, Verifications
        base = {"paper_id": "A.pdf", "page": "3", "sentence": "It reaches 2.5 × 10−3 S/cm.", "raw_value": "2.5 × 10−3 S/cm",
                "material_formula": "Li6PS5Cl", "ionic_conductivity_S_cm": "0.0025", "temperature": "room temperature",
                "basis": "temperature: assumed (none)", "transport_component": "bulk", "data_origin": "experimental",
                "attribution": "this work", "needs_check": "no", "mobile_ion": "Li+", "structure": "argyrodite"}
        rows = [base, dict(base, ionic_conductivity_S_cm="0.0007", structure="garnet", material_formula="Li7La3Zr2O12"),
                dict(base, ionic_conductivity_S_cm="0.09", needs_check="yes: out of range")]
        with open(self.db / "ionic_conductivity.csv", "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(base))
            writer.writeheader()
            writer.writerows(rows)
        view = self.view
        view.property_var.set("Ionic conductivity")
        view.show()
        self.assertTrue(view.wait_loaded())
        self.assertEqual(view.rows[view.current()]["ionic_conductivity_S_cm"], "0.09")  # the flagged one first
        self.assertNotIn("kind", view.table.tree.cget("displaycolumns"))  # of activation energies only
        view.set_var.set(verify.CLEAN)
        view.fill()
        self.assertIn("0 of 2 values checked", view.progress.get())
        self.assertEqual(view.boxes["family"].cget("values")[0], verify.EVERY_FAMILY)
        view.family_var.set("argyrodite")
        view.fill()
        key = view.current()
        self.assertIn("0 of 1 values checked", view.progress.get())
        self.assertIn("room temperature (assumed, not stated)", view.details.get("1.0", "end"))
        self.assertEqual(view.details.get(*view.details.tag_ranges("number")), "2.5 × 10−3 S/cm")
        view.mark(CORRECT)
        self.assertIn("1 of 1 values checked", view.progress.get())
        self.assertEqual(len(view.table), 0)
        self.assertEqual(Verifications.of(self.db, self.tmp / "home", IONIC).get(key).verdict, CORRECT)
        self.assertEqual(len(Verifications.of(self.db, self.tmp / "home")), 0)

    def test_a_large_database_is_read_while_the_window_answers(self):
        """The reading runs on its own thread: show() returns at once, the list follows; a newer reading wins over an
        older one, and no verdict is given while the list is being read again."""
        from mme.extraction.gui import verify
        from mme.extraction.gui.verify import VerifyView
        view, slow = self.view, VerifyView._read
        self.view.show()
        self.assertTrue(view.wait_loaded())
        shown = len(view.rows)

        def read(self_, folder, prop):
            time.sleep(0.5)
            return slow(self_, folder, prop)
        with mock.patch.object(VerifyView, "_read", read):
            began = time.monotonic()
            view.show()
            self.assertLess(time.monotonic() - began, 0.3)  # the window was not held
            self.assertIn("Reading the", view.progress.get())
            with mock.patch.object(view.store, "set") as given:
                view.mark(verify.CORRECT)
            given.assert_not_called()
            view.property_var.set("Ionic conductivity")
            view.show()  # asked again meanwhile: this one is shown
            self.assertTrue(view.wait_loaded(10))
        self.assertEqual(view.prop.label, "Ionic conductivity")
        self.assertNotEqual(view.legend_disputed.cget("text"), "■ disputed by the Arrhenius check")
        view.property_var.set(verify.ENERGY.label)
        view.show()
        self.assertTrue(view.wait_loaded())
        self.assertEqual(len(view.rows), shown)
        self.assertEqual(view.legend_disputed.cget("text"), "■ disputed by the Arrhenius check")

    def test_the_legend_gives_way_to_the_list_in_a_short_tab(self):
        view = self.view
        if not view.winfo_manager():
            view.pack(fill="both", expand=True)
        for size, shown in (("1200x800", True), ("1200x240", False), ("1200x800", True)):
            self.root.geometry(size)
            end = time.time() + 5
            while bool(view._legend_line.winfo_manager()) != shown and time.time() < end:
                self.root.update()
                time.sleep(0.02)
            self.assertEqual(bool(view._legend_line.winfo_manager()), shown, size)

    def test_the_article_opens_online_when_its_pdf_is_gone(self):
        from unittest import mock
        self.assertEqual(self.view.buttons[-1].cget("text"), "Open the PDF")
        (self.tmp / "pdfs" / "A.pdf").unlink()
        self.view.show()
        self.assertTrue(self.view.wait_loaded())
        self.assertEqual(self.view.buttons[-1].cget("text"), "Open the article (DOI)")
        with mock.patch("webbrowser.open") as opened:
            self.view.open_pdf()
        opened.assert_called_once_with("https://doi.org/10.1/a")

    def test_the_correction_window_offers_what_the_property_has(self):
        from mme.extraction.gui.verify import CorrectionDialog
        from mme.extraction.verification import ELECTRONIC, ENERGY
        for prop, kind, ion in ((ENERGY, True, True), (ELECTRONIC, False, False)):
            dialog = CorrectionDialog(self.root, {"transport_component": "grain_boundary"}, prop, lambda fields, note: True)
            self.assertEqual(set(dialog.vars), set(prop.fields))
            self.assertEqual(("energy_kind" in dialog.vars, "mobile_ion" in dialog.vars), (kind, ion))
            dialog.destroy()

    def test_in_a_small_window_the_list_and_the_buttons_keep_their_room(self):
        """The counts line is long: it wraps across the tab, not into a column one letter wide that pushes the list
        and the buttons out of the window."""
        self.root.geometry("820x420")
        self.view.progress.set("0 of 915 values checked — correct, wrong or corrected; checks kept in "
                               "/a/rather/long/path/to/the/home/folder/Verification/web_output.csv")
        for _ in range(5):
            self.root.update()
        self.assertGreater(self.view.table.tree.winfo_height(), 100)
        from mme.extraction.tests.test_layout import seen
        for widget in (*self.view.boxes.values(), self.view.search, self.view.refresh):  # the choices, on one line
            self.assertGreater(widget.winfo_width(), 50)
            self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                 self.view.winfo_rootx() + self.view.winfo_width())
            self.assertTrue(seen(widget), widget)
        for button in self.view.buttons:
            self.assertTrue(button.winfo_ismapped() and button.winfo_height() > 10, button.cget("text"))
            bottom = button.winfo_rooty() + button.winfo_height()
            self.assertLessEqual(bottom, self.view.winfo_rooty() + self.view.winfo_height(), button.cget("text"))
            self.assertTrue(seen(button), button.cget("text"))  # whole and in view, not cut at the pane's edge
