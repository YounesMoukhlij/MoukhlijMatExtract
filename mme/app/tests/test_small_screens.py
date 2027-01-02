# mme/app/tests/test_small_screens.py
"""The windows on a small screen: a laptop whose text is enlarged to 150 % (1280 × 720 for the program), and the smallest
screen MME is made for (1024 × 768). No button, box or field is cut, nor missing for want of room, in any tab."""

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


@unittest.skipUnless(has_screen(), "the window needs a screen")
class SmallScreenTests(unittest.TestCase):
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

    def check(self, make) -> None:
        """`make(root)` builds the window in `root`, or returns the one it opened."""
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

    @staticmethod
    def draw(root, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            root.update()
            time.sleep(0.01)

    def books(self, widget) -> list:
        found = [widget] if widget.winfo_class() == "TNotebook" and widget.winfo_ismapped() else []
        return found + [book for child in widget.winfo_children() if child.winfo_class() != "Toplevel" for book in self.books(child)]

    # ------------------------------------------------------------------
    def test_the_main_window(self):
        from mme.app import hub
        self.check(lambda root: hub.build(root) and None)

    def test_local_extraction(self):
        from mme.extraction.gui.app import App
        self.check(lambda root: App(root, input_dir=str(self.folder), output_dir=str(self.database), workers=2) and None)

    def test_web_scraping(self):
        import mme.home
        from mme.web.averageScrap.gui.app import App
        job = self.folder / "configs" / "electrolyte" / "sse.yaml"
        job.parent.mkdir(parents=True)
        shutil.copy(Path(mme.home.folder("configs")) / "electrolyte" / "sse.yaml", job)
        self.check(lambda root: App(root, job_path=str(job), output_dir=str(self.database), workers=2) and None)

    def test_classification(self):
        from mme.classification.gui import App
        self.check(lambda root: App(root, [self.database], self.folder / "classes") and None)

    def test_ranking(self):
        from mme.ranking.gui import App
        self.check(lambda root: App(root, [self.database], self.folder / "ranking") and None)

    def test_ml_datasets(self):
        from mme.datasets.gui import MLWindow
        self.check(lambda root: MLWindow(root, home=self.folder) and None)

    def test_evaluation(self):
        from mme.evaluation.gui import open_evaluation
        self.check(lambda root: open_evaluation(root, self.database))


if __name__ == "__main__":
    unittest.main()
