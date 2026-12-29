# mme/extraction/tests/test_result_window.py
"""The window that opens when a step ends: one per window of the program, a tab per step, whole on the screen."""

import time
import tkinter as tk
import unittest
from unittest import mock

from mme.extraction.gui.result_card import DONE, WARNING, Outcome, ResultCard, Stat
from mme.extraction.tests.test_gui import has_screen


def buttons(widget):
    for child in widget.winfo_children():
        if child.winfo_class() == "TButton":
            yield child
        yield from buttons(child)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class ResultWindowTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.geometry("900x600+40+40")
        self.root.attributes("-alpha", 0.0)
        self.card = ResultCard(self.root)
        self.root.update()
        self.pressed = []

    def outcome(self, title="Search finished", step="2 · Search", status=DONE):
        return Outcome(title, status, "23 new papers found. " * 8, [
            Stat("23", "new papers", hint="83,498 in the list"), Stat("20", "proposed", hint="waiting to be downloaded"),
            Stat("0", "no open copy known"), Stat("150,978", "DOIs searched with", hint="saved by “1 · Fetch DOIs”")],
            [f"Best match: a rather long title of a paper about solid electrolytes and their conductivity, {n}" for n in range(4)],
            [("Download the 20 proposed", lambda: self.pressed.append("download")), ("Show the log", lambda: None)], step=step)

    def window(self):
        found = getattr(self.root, "_mme_result", None)
        return found if found is not None and found.winfo_exists() else None

    def settle(self):
        for _ in range(5):
            self.root.update()

    def test_a_step_that_ends_opens_its_result_and_what_a_folder_holds_does_not(self):
        self.card.show(self.outcome("Results in this folder"), bell=False)
        self.assertIsNone(self.window())
        self.card.show(self.outcome())
        window = self.window()
        self.assertEqual(window.title(), "MoukhlijMatExtract · Search finished")
        self.assertEqual(self.root.grab_current(), None)  # nothing waits for an answer: the next step goes on
        self.assertEqual(self.card.winfo_manager(), "pack")  # the card is there too, once the window is closed

    def test_the_steps_that_follow_share_one_window_a_tab_each(self):
        self.card.show(self.outcome())
        first = self.window()
        self.card.announce(self.outcome("Download finished", "3 · Download"))
        self.card.show(self.outcome("Search stopped", "2 · Search", WARNING))  # run again: in the place of the first
        self.assertIs(self.window(), first)
        self.assertEqual([first.book.tab(tab, "text").strip() for tab in first.book.tabs()], ["3 · Download", "2 · Search"])
        self.assertEqual(first.results["2 · Search"].outcome.title, "Search stopped")
        self.assertEqual(first.book.select(), str(first.results["2 · Search"]))

    def test_a_button_closes_the_window_then_does_what_it_says(self):
        self.card.show(self.outcome())
        window = self.window()
        next(b for b in buttons(window) if b.cget("text") == "Download the 20 proposed").invoke()
        self.assertIsNone(self.window())
        self.assertEqual(self.pressed, ["download"])
        self.card.show(self.outcome())  # closed: the next step opens another
        self.assertIsNotNone(self.window())

    def test_everything_in_it_is_in_view(self):
        self.card.show(self.outcome())
        window = self.window()
        self.settle()
        self.assertTrue(window.winfo_viewable())
        self.assertLessEqual(window.winfo_rootx() + window.winfo_width(), window.winfo_screenwidth())
        self.assertLessEqual(window.winfo_rooty() + window.winfo_height(), window.winfo_screenheight())
        self.assertGreaterEqual(window.winfo_width(), window.winfo_reqwidth())
        self.assertGreaterEqual(window.winfo_height(), window.winfo_reqheight())
        for button in buttons(window):
            self.assertLessEqual(button.winfo_rootx() + button.winfo_width(), window.winfo_rootx() + window.winfo_width())

    def test_no_word_of_a_tile_is_cut(self):
        outcome = self.outcome()
        outcome.stats[2] = Stat("1,204,117", "papers with no open copy known")
        for width in (900, 1240):
            self.root.geometry(f"{width}x600")
            self.card.show(outcome)
            self.settle()
            for card in (self.card, self.window().results["2 · Search"]):
                for tile in card._tiles:
                    self.assertGreaterEqual(tile.winfo_width() + 1, tile.winfo_reqwidth())

    def test_the_tiles_are_placed_by_the_width_alone(self):
        """Placed by the width each tile had after the last placing, they went from two on a line to one and back without
        end with the wide letters of Ubuntu: the window froze, and the tests with it."""
        outcome = self.outcome()
        outcome.stats[0] = Stat("23", "new papers", hint="83,498 in the list, every source of the search together " * 2)
        self.card.show(outcome, bell=False)
        needed, placed = self.card._needed, {}
        for width in (300, 420, 560, 640, 900, 1240, 900, 640, 560, 420, 300):
            self.root.geometry(f"{width}x600")
            self.settle()
            columns = 1 + max(int(tile.grid_info()["column"]) for tile in self.card._tiles)
            self.assertEqual(placed.setdefault(width, columns), columns)  # the same on the way back
            self.assertEqual(self.card._needed, needed)
        self.assertGreater(placed[1240], placed[300])

    def test_no_result_makes_its_window_wider_whatever_the_letters_of_the_system(self):
        """Three tiles that needed 20 pixels more than the window had: it grew, they were placed for the new width, it
        shrank, without end (Ubuntu). The tiles are now placed once, and never need more than the window has."""
        from mme.extraction.gui import result_window
        for tile_width in range(200, 400, 7):  # the letters of a system decide how wide a tile is
            with mock.patch.object(result_window, "TILE_WIDTH", tile_width):
                window = result_window.show_result(self.card, self.outcome())
            self.root.update_idletasks()
            card = window.results["2 · Search"]
            self.assertLessEqual(card.winfo_reqwidth(), window._width - 2, tile_width)
            places = [(tile.grid_info()["row"], tile.grid_info()["column"]) for tile in card._tiles]
            card._tile_area.event_generate("<Configure>", width=3000, height=50)
            self.assertEqual([(tile.grid_info()["row"], tile.grid_info()["column"]) for tile in card._tiles], places)
        window.destroy()

    def test_a_result_opens_in_view_while_the_main_window_is_minimised(self):
        self.root.iconify()
        end = time.monotonic() + 3
        while self.root.state() != "iconic" and time.monotonic() < end:
            self.root.update()
        if self.root.state() != "iconic":
            self.skipTest("this screen has no window manager: nothing is minimised")
        self.card.announce(self.outcome())
        end = time.monotonic() + 3
        while not self.window().winfo_viewable() and time.monotonic() < end:
            self.root.update()
        self.assertTrue(self.window().winfo_viewable())

    def test_a_result_that_comes_once_the_window_is_closed_is_not_an_error(self):
        from mme.extraction.gui.result_window import show_result
        gone = tk.Toplevel(self.root)
        gone.destroy()
        self.assertIsNone(show_result(gone, self.outcome()))


if __name__ == "__main__":
    unittest.main()
