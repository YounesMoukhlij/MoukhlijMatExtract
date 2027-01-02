# mme/app/tests/test_small_screens.py
"""The windows on a small screen: a laptop whose text is enlarged to 150 % (1280 × 720 for the program), and the smallest
screen MME is made for (1024 × 768). No button, box or field is cut, nor missing for want of room, in any tab. And on any
screen, what a window holds takes its room: thin borders, nothing under the tabs but the footer. The windows opened from a
button of the others are whole too."""

import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction.tests.test_gui import has_screen, make_database, tk
from mme.extraction.tests.whole import not_whole

SCREENS = ((1280, 720), (1024, 768))


class Windows(unittest.TestCase):
    """Opens each window on a small database, in a folder of its own, unseen."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder)  # the folders of a job are relative: made here
        self.database = self.folder / "out"
        make_database(str(self.database))
        made = tk.Toplevel.__init__

        def unseen(window, *args, **options):
            made(window, *args, **options)
            window.attributes("-alpha", 0.0)
        for patch in (mock.patch.object(tk.Toplevel, "__init__", unseen), mock.patch("tkinter.messagebox.showinfo")):
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def draw(root, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            root.update()
            time.sleep(0.01)

    def books(self, widget) -> list:
        found = [widget] if widget.winfo_class() == "TNotebook" and widget.winfo_ismapped() else []
        return found + [book for child in widget.winfo_children() if child.winfo_class() != "Toplevel" for book in self.books(child)]

    # Each builds its window in `root`, or returns the one it opened.
    @staticmethod
    def main_window(root):
        from mme.app import hub
        hub.build(root)

    def local(self, root):
        from mme.extraction.gui.app import App
        App(root, input_dir=str(self.folder), output_dir=str(self.database), workers=2)

    def web(self, root):
        import mme.home
        from mme.web.averageScrap.gui.app import App
        job = self.folder / "configs" / "electrolyte" / "sse.yaml"
        job.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(mme.home.folder("configs")) / "electrolyte" / "sse.yaml", job)
        App(root, job_path=str(job), output_dir=str(self.database), workers=2)

    def classification(self, root):
        from mme.classification.gui import App
        App(root, [self.database], self.folder / "classes")

    def ranking(self, root):
        from mme.ranking.gui import App
        App(root, [self.database], self.folder / "ranking")

    def ml_datasets(self, root):
        from mme.datasets.gui import MLWindow
        MLWindow(root, home=self.folder)

    def evaluation(self, root):
        from mme.evaluation.gui import open_evaluation
        return open_evaluation(root, self.database)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class SmallScreenTests(Windows):
    def check(self, make) -> None:
        for width, height in SCREENS:
            with self.subTest(screen=f"{width} × {height}"), \
                    mock.patch.object(tk.Misc, "winfo_screenwidth", lambda widget, w=width: w), \
                    mock.patch.object(tk.Misc, "winfo_screenheight", lambda widget, h=height: h):
                root = tk.Tk()
                root.attributes("-alpha", 0.0)
                try:
                    window = make(root) or root
                    self.draw(root, 1.0)
                    self.assertTrue(window.winfo_width() <= width and window.winfo_height() <= height, window.geometry())
                    for book in self.books(window)[:1]:
                        for tab in book.tabs():
                            book.select(tab)
                            self.draw(root, 0.3)
                            self.assertEqual(not_whole(window), [], book.tab(tab, "text").strip())
                    self.assertEqual(not_whole(window), [])
                finally:
                    self.draw(root, 0.2)
                    root.destroy()

    def test_the_main_window(self):
        self.check(self.main_window)

    def test_local_extraction(self):
        self.check(self.local)

    def test_web_scraping(self):
        self.check(self.web)

    def test_classification(self):
        self.check(self.classification)

    def test_ranking(self):
        self.check(self.ranking)

    def test_ml_datasets(self):
        self.check(self.ml_datasets)

    def test_evaluation(self):
        self.check(self.evaluation)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class RoomTests(Windows):
    BORDER = 12   # pixels beside a list, and its scroll bar, at the most (Windows draws an edge round the tabs)
    FOOTER = 50   # what is under the tabs: the footer, whatever its font

    def check(self, make) -> None:
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        try:
            window = make(root) or root
            self.draw(root, 0.8)
            left, right = window.winfo_rootx(), window.winfo_rootx() + window.winfo_width()
            lists = [widget for widget in self.every(window) if widget.winfo_class() in ("Treeview", "Text")]
            self.assertTrue(lists)
            bars = [widget for widget in self.every(window) if widget.winfo_class() in ("TScrollbar", "Scrollbar")]
            self.assertLessEqual(min(w.winfo_rootx() for w in lists) - left, self.BORDER)
            self.assertLessEqual(right - max(w.winfo_rootx() + w.winfo_width() for w in lists + bars), self.BORDER)
            tabs = self.books(window)[0]
            self.assertLessEqual(window.winfo_rooty() + window.winfo_height() - tabs.winfo_rooty() - tabs.winfo_height(),
                                 self.FOOTER)
        finally:
            self.draw(root, 0.2)
            root.destroy()

    def every(self, widget):
        for child in widget.winfo_children():
            if child.winfo_class() != "Toplevel" and child.winfo_viewable():
                yield child
                yield from self.every(child)

    def test_local_extraction(self):
        self.check(self.local)

    def test_web_scraping(self):
        self.check(self.web)

    def test_classification(self):
        self.check(self.classification)

    def test_ranking(self):
        self.check(self.ranking)

    def test_the_main_window_is_as_tall_as_what_it_holds(self):
        """No empty strip is left under its texts, whatever the screen and the letters; and it opens so: 136 pixels too tall,
        it shrank in five steps as it was shown."""
        from mme.extraction.gui import layout
        placed, place = [], layout.place
        root = tk.Tk()
        root.withdraw()
        with mock.patch.object(layout, "place", lambda *given, **options: placed.append(place(*given, **options))):
            self.main_window(root)
        root.attributes("-alpha", 0.0)
        root.deiconify()
        try:
            self.draw(root, 0.8)
            page = next(child for child in root.winfo_children() if type(child).__name__ == "Scrolled")
            needs = page.inner.winfo_reqheight()
            said = f"{root.geometry()}, placed {placed}, the page {page.winfo_height()}, what it holds {needs}"
            self.assertLessEqual(page.winfo_height() - needs, 4, said)
            self.assertLessEqual(root.winfo_height(), placed[0][1] + 20, said)  # (20: a line of text at the most)
            if not page.scrolls():  # a screen tall enough for it all (on a shorter one, a Mac cuts it above its Dock)
                self.assertGreaterEqual(page.winfo_height() + 2, needs, said)
                self.assertGreaterEqual(root.winfo_height(), placed[0][1] - 20, said)
            for text in (each for each in self.every(page.inner) if each.winfo_class() == "TLabel"):
                self.assertLessEqual(text.winfo_reqwidth(), text.winfo_width() + 1, text.cget("text"))  # no end of a line is cut
        finally:
            root.destroy()


@unittest.skipUnless(has_screen(), "the window needs a screen")
class SecondWindowTests(Windows):
    """Whole as it opens, and at the smallest size a person can give it. `as_it_is`: it is as large as what it holds, and
    stays so. Any other has a smallest size of its own (the one Windows gives to every window is 120 × 1 pixels)."""

    def check(self, make, as_it_is: bool = False) -> None:
        given, minsize = set(), tk.Wm.minsize

        def noted(window, *size):
            if size:
                given.add(str(window))
            return minsize(window, *size)
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        try:
            with mock.patch.object(tk.Wm, "minsize", noted):
                window = make(root)
                self.draw(root, 0.8)
            self.assertEqual(not_whole(window), [], "as it opens")
            self.assertEqual(any(window.resizable()), not as_it_is)
            if as_it_is:
                self.assertLessEqual(window.winfo_height() - window.winfo_reqheight(), 2)  # no empty strip under its texts
            else:
                self.assertIn(str(window), given)
                window.geometry("{}x{}".format(*window.minsize()))
                self.draw(root, 0.5)
                self.assertEqual(not_whole(window), [], "at its smallest")
        finally:
            self.draw(root, 0.2)
            root.destroy()

    def job(self) -> str:
        import mme.home
        job = self.folder / "sse.yaml"
        shutil.copy(Path(mme.home.folder("configs")) / "electrolyte" / "sse.yaml", job)
        return str(job)

    def test_the_csv_files(self):
        from mme.extraction.gui.csv_browser import CsvBrowser
        self.check(lambda root: CsvBrowser(root, "1 · Local extraction", self.database))

    def test_the_search_settings(self):
        from mme.web.averageScrap.gui.job_dialog import open_job_settings
        self.check(lambda root: open_job_settings(root, self.job()))

    def test_the_webscraping_settings(self):
        from mme.web.averageScrap.gui.webscraping_settings import open_webscraping_settings
        self.check(lambda root: open_webscraping_settings(root, self.job(), lambda path: None), as_it_is=True)

    def test_the_api_keys(self):
        from mme.web.averageScrap.gui.dialogs import SettingsDialog
        self.check(lambda root: SettingsDialog(root, path=str(self.folder / ".env")))

    def test_before_the_web_scraping(self):
        from mme.web.averageScrap.gui.dialogs import StartDialog
        self.check(lambda root: StartDialog(root, lambda: None, lambda: None, str(self.folder / ".env")), as_it_is=True)

    def test_the_check_of_the_setup(self):
        from mme.web.averageScrap.gui.check_dialog import CheckDialog
        from mme.web.averageScrap.job import Job
        self.check(lambda root: CheckDialog(root, Job(), str(self.database), lambda: None, lambda job, folder: iter(())))

    def test_all_that_is_known_of_a_paper(self):
        from mme.extraction.gui.dialogs import DetailsDialog
        actions = [(name, lambda: None) for name in ("Open its page", "✓ Yes", "✗ No")]
        self.check(lambda root: DetailsDialog(root, "A paper", [("Title", "Ionic conductivity of a garnet " * 9)] * 5, actions))

    def test_the_correction_of_a_value(self):
        from mme.extraction.gui.verify import CorrectionDialog
        from mme.extraction.verification import ENERGY
        self.check(lambda root: CorrectionDialog(root, {}, ENERGY, lambda fields, note: True), as_it_is=True)

    def test_the_arrhenius_plots(self):
        from mme.extraction.gui.digitize import DigitizeWindow
        self.check(lambda root: DigitizeWindow(root, self.database, lambda: [str(self.folder)], lambda: None, self.folder))

    def test_the_ai_opinion(self):
        from mme.extraction.gui.opinion import OpinionWindow
        from mme.extraction.opinion import Computer, Unavailable
        none = mock.Mock(**{"version.side_effect": Unavailable("Ollama is not running on this computer.")})
        self.check(lambda root: OpinionWindow(root, lambda: None, lambda tag: "", self.folder, none, Computer(8.59, 14)),
                   as_it_is=True)

    def test_the_materials_project_check(self):
        from mme.classification.mp_window import MaterialsProjectWindow

        def window(root):
            made = MaterialsProjectWindow(root, lambda: self.folder / "classes", lambda: False, lambda: False)
            self.draw(root, 0.5)
            self.assertGreaterEqual(made.table.tree.column("mp_check", "width"), 210)  # what the check said, whole
            return made
        self.check(window)


if __name__ == "__main__":
    unittest.main()
