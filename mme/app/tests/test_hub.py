# mme/app/tests/test_hub.py
"""The hub window: its size, what each part says, its main folder button, its banner in the terminal.

The window tests need a screen; without one they are skipped."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction.tests import docs_here
from mme.extraction.tests.test_gui import has_screen
from mme.app import hub


class BannerTests(unittest.TestCase):
    """mme-gui prints a banner that stays in the terminal while the window is open, and a line when it closes."""

    def test_the_banner_says_what_runs_where_and_how_to_close_it(self):
        import io
        from contextlib import redirect_stdout
        said = io.StringIO()
        with redirect_stdout(said):
            opened = hub.print_live_banner(Path("/home/folder"), "9.9")
            hub.print_closed(opened - 3 * 3600 - 5 * 60)
        text = said.getvalue()
        # The folder as this computer writes it (\\home\\folder on Windows).
        for words in ("MoukhlijMatExtract (MME) 9.9 · mme-gui", "● Running since", str(Path("/home/folder")),
                      "Keep this terminal open",
                      "Ctrl-C", "the window was closed (open 3 h 05 min)"):
            self.assertIn(words, text)

    def test_without_a_terminal_nothing_fails(self):
        with mock.patch("sys.stdout", None):
            hub.print_closed(hub.print_live_banner(Path("/x"), "v"))


def _widgets(widget):
    for child in widget.winfo_children():
        yield child
        yield from _widgets(child)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)

    def test_at_its_smallest_each_part_says_what_it_does_whole(self):
        """The line under each part's name wraps to the room it has, rather than being cut at the card's edge."""
        from mme.extraction.gui import layout
        with mock.patch.object(layout, "ANSWER", 0.0):  # as a person does, some time after it opened
            hub.build(self.root)
            for _ in range(10):
                self.root.update()
            body = next(w for w in _widgets(self.root) if hasattr(w, "scrolls"))
            width, height = self.root.minsize()
            self.root.geometry(f"{width}x{height}")
            end = time.monotonic() + 5
            while time.monotonic() < end and not body.scrolls():
                self.root.update()
                time.sleep(0.01)
            for _ in range(10):
                self.root.update()
        descriptions = {d for _, d, _, _ in hub.PARTS}
        labels = [w for w in _widgets(self.root) if w.winfo_class() == "TLabel" and str(w.cget("text")) in descriptions]
        self.assertEqual(len(labels), len(descriptions))
        for label in labels:
            self.assertLessEqual(label.winfo_reqwidth(), label.winfo_width() + 2, label.cget("text"))
        # Smaller than all it holds: the rest is a scroll away, never cut off.
        self.assertTrue(body.scrolls())

    def test_it_opens_tall_enough_for_all_it_holds_as_far_as_the_screen_allows(self):
        from mme.extraction.gui import layout
        hub.build(self.root)
        for _ in range(20):
            self.root.update()
        body = next(w for w in _widgets(self.root) if hasattr(w, "scrolls"))
        content = body.inner.winfo_reqheight()
        if content + 200 < layout.usable(self.root)[1]:  # a screen tall enough: everything in view, no bar
            self.assertFalse(body.scrolls())
        self.assertLessEqual(self.root.winfo_height(), layout.usable(self.root)[1] + 2)

    def test_the_window_of_a_part_is_seen_once_it_is_built(self):
        seen = []

        def build(window):
            self.root.update()
            seen.append(window.state())
        window = hub._on_new_window(self.root, build)
        window.attributes("-alpha", 0.0)
        self.assertEqual((seen, window.state()), (["withdrawn"], "normal"))


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(has_screen(), "the window needs a screen")
class FolderButtonTests(unittest.TestCase):
    """The main results folder button: "Create …" while ~/MoukhlijMatExtract is missing, then "Open …"."""

    def setUp(self):
        import tkinter as tk
        import shutil
        from mme.extraction import about
        base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, base, True)
        self.home = base / "MoukhlijMatExtract"
        patch = mock.patch.object(about, "PROJECT_HOME", self.home)
        patch.start()
        self.addCleanup(patch.stop)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)

    def button(self, row):
        return [w for w in row.winfo_children() if w.winfo_class() == "TButton"][0]

    def test_create_then_open(self):
        row = hub.folder_button(self.root, self.root)
        self.assertEqual(self.button(row).cget("text"), "Create the main results folder")
        with mock.patch("tkinter.messagebox.showinfo") as told:
            self.button(row).invoke()
        told.assert_called_once()
        self.assertTrue((self.home / "LocalExtraction" / "papers").is_dir())
        self.assertTrue((self.home / "configs" / "electrolyte" / "garnet_nasicon.yaml").is_file())  # the job files with it
        if docs_here.HERE:  # … and the documents (docs/ is kept out of git: none to copy without it)
            self.assertTrue((self.home / "docs" / "MANUAL.md").is_file())
        self.assertTrue((self.home / "Classification").is_dir())
        self.assertEqual(self.button(row).cget("text"), "Open the main results folder")
        with mock.patch("mme.extraction.gui.widgets.open_path") as opened:
            self.button(row).invoke()
        opened.assert_called_once_with(str(self.home))

    def test_the_hub_does_not_make_the_folder_but_asks_before_a_part_opens(self):
        hub.build(self.root)
        self.assertFalse(self.home.exists())
        opened = []
        with mock.patch("tkinter.messagebox.askyesno", return_value=False) as asked:
            hub._open(self.root, opened.append, what="Web scraping")
        self.assertIn("Web scraping needs it", asked.call_args[0][1])
        self.assertEqual((opened, self.home.exists()), ([], False))  # “No”: not opened, nothing made
        with mock.patch("tkinter.messagebox.askyesno", return_value=True):
            hub._open(self.root, opened.append, what="Web scraping")
        self.assertEqual(len(opened), 1)
        self.assertTrue((self.home / "configs" / "electrolyte" / "garnet_nasicon.yaml").is_file())
        if docs_here.HERE:  # docs/ is kept out of git: no document to copy without it
            self.assertTrue((self.home / "docs" / "MANUAL.md").is_file())

    def test_deleted_job_files_are_said_and_made_again_without_touching_the_edited_ones(self):
        import mme.home
        row = hub.folder_button(self.root, self.root)
        with mock.patch("tkinter.messagebox.showinfo") as told:
            self.button(row).invoke()  # “Create the main results folder”
        made = told.call_args[1].get("message") or told.call_args[0][1]
        jobs, documents = len(mme.home.shipped(mme.home.CONFIGS)), len(mme.home.shipped(mme.home.DOCS))
        self.assertIn(f"configs — the {jobs} job files", made)
        self.assertIn("garnet_nasicon.yaml", made)
        self.assertIn(f"docs — the {documents} documents", made)
        status = [w for w in row.winfo_children() if w.winfo_class() == "TLabel"][0]
        self.assertTrue(status.cget("text").startswith(f"✓ {jobs} job files in configs/"))

        (self.home / "configs" / "electrolyte" / "halide.yaml").unlink()
        (self.home / "configs" / "electrolyte" / "garnet.yaml").write_text("name: mine\n", encoding="utf-8")
        row.refresh()
        self.assertIn(f"1 of the {jobs} job files are missing", status.cget("text"))
        self.assertTrue(status.cget("text").startswith("⚠"))
        restore = [w for w in row.winfo_children() if w.winfo_class() == "TButton"][1]
        self.assertEqual(restore.cget("text"), "Restore the job files")
        with mock.patch("tkinter.messagebox.showinfo") as told:
            restore.invoke()
        self.assertIn("halide.yaml", told.call_args[0][1] if len(told.call_args[0]) > 1 else told.call_args[1]["message"])
        self.assertTrue((self.home / "configs" / "electrolyte" / "halide.yaml").is_file())
        self.assertEqual((self.home / "configs" / "electrolyte" / "garnet.yaml").read_text(encoding="utf-8"), "name: mine\n")
        self.assertEqual(mme.home.status(self.home)["configs"], [])

    def test_the_main_window_warns_at_its_start_when_the_folder_is_missing(self):
        hub.build(self.root)
        with mock.patch("tkinter.messagebox.askyesno", return_value=True) as asked, \
                mock.patch("tkinter.messagebox.showinfo"):
            hub.warn_if_missing(self.root)
        self.assertIn("does not exist", asked.call_args[0][1])
        self.assertTrue((self.home / "configs" / "electrolyte" / "sse.yaml").is_file())
        with mock.patch("tkinter.messagebox.askyesno") as asked:
            hub.warn_if_missing(self.root)  # nothing missing: nothing asked
        asked.assert_not_called()


@unittest.skipUnless(has_screen(), "the window needs a screen")
class ResultsButtonTests(unittest.TestCase):
    def test_each_part_has_a_results_button_that_opens_its_tables(self):
        import tkinter as tk
        from mme.extraction.gui.browser import ResultsBrowser
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        hub.build(root)

        def walk(widget):
            yield widget
            for child in widget.winfo_children():
                yield from walk(child)
        buttons = [w for w in walk(root) if w.winfo_class() == "TButton" and w.cget("text") == "Results…"]
        self.assertEqual(len(buttons), 5)  # the five parts
        buttons[0].invoke()
        root.update()
        self.assertTrue(any(isinstance(w, ResultsBrowser) for w in walk(root)))


class PartStatusTests(unittest.TestCase):
    def test_each_part_says_what_its_folder_holds(self):
        import tempfile
        from mme.extraction.gui import browser
        home = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, home, True)
        web = home / "WebScraping" / "web_output"
        web.mkdir(parents=True)
        (web / "papers.csv").write_text("paper_id\na\nb\n", encoding="utf-8")
        (web / "activation_energy.csv").write_text("paper_id\na\n", encoding="utf-8")
        real = browser.part_tables
        with mock.patch.object(browser, "part_tables", side_effect=lambda part: real(part, home)):
            self.assertEqual(hub.part_status("web"), "database: 2 papers, 1 activation energies · 0 checked by hand")
            self.assertEqual(hub.part_status("local"), "no database yet")
            self.assertEqual(hub.part_status("rank"), "no ranking written yet")
            self.assertEqual(hub.part_status("classify"), "no classes written yet")
