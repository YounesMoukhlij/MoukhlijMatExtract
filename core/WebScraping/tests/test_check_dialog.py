# WebScraping/tests/test_check_dialog.py
"""“Check setup” (gui/check_dialog.py): each line as its service answers, what needs a look, what only waits for a key."""

import threading
import time
import tkinter as tk
import unittest
from unittest import mock

from LocalExtraction.tests.test_gui import has_screen
from WebScraping.averageScrap.doctor import COPIES, ESSENTIAL, MISSING, PROBLEM, SEARCH, WORKS, Finding
from WebScraping.averageScrap.gui.check_dialog import CheckDialog, explain, verdict
from WebScraping.averageScrap.job import Job, SearchConfig

ALEX = Finding(True, "OpenAlex: reachable", ESSENTIAL, essential=True)
FOLDER = Finding(True, "download folder papers: writable", ESSENTIAL, essential=True)
REFUSED = Finding(False, "CORE: HTTP 401 (the key was refused)", SEARCH)
NO_KEY = Finding(False, "NASA ADS: ADS_API_TOKEN is not set, so it is skipped. A key is free: https://… put ADS_API_TOKEN=...",
                 SEARCH, key="ADS_API_TOKEN")
HAL = Finding(True, "HAL (France): reachable", COPIES)


class WordsTests(unittest.TestCase):
    def test_what_the_banner_says(self):
        self.assertEqual(verdict([ALEX, FOLDER])[:2], (WORKS, "Ready"))
        state, title, detail = verdict([ALEX, NO_KEY])  # a missing key is no fault
        self.assertEqual((state, title), (WORKS, "Ready"))
        self.assertIn("1 service waits for a key", detail)
        self.assertEqual(verdict([ALEX, REFUSED])[:2], ("warn", "Ready, with 1 thing to look at"))
        self.assertEqual(verdict([Finding(False, "OpenAlex: HTTP 503", ESSENTIAL, essential=True), HAL])[:2],
                         (PROBLEM, "Not ready yet"))

    def test_what_a_line_says(self):
        self.assertEqual((NO_KEY.state, NO_KEY.what), (MISSING, "NASA ADS"))
        self.assertEqual(explain(NO_KEY), "No key yet: this service is skipped. The key is free.")
        self.assertNotIn("free", explain(Finding(False, "BASE: …", SEARCH, key="BASE_ACCESS")))
        self.assertEqual(explain(REFUSED), "HTTP 401 (the key was refused)")


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)
        self.job = Job(name="t", search=SearchConfig(queries=["x"]))

    def pump(self, until, limit=10.0):
        end = time.time() + limit
        while time.time() < end and not until():
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        self.assertTrue(until())

    def open(self, ask, **options):
        dialog = CheckDialog(self.root, self.job, "out", ask=ask, **options)
        dialog.attributes("-alpha", 0.0)
        return dialog

    def lines(self, dialog):
        return [found.what for found, line in dialog.rows if line.winfo_manager()]

    def buttons(self, widget):
        found = [widget.cget("text")] if widget.winfo_class() == "TButton" else []
        return found + [text for child in widget.winfo_children() for text in self.buttons(child)]

    def test_each_line_is_shown_as_its_service_answers(self):
        go_on = threading.Event()

        def ask(job, output):
            yield ALEX
            go_on.wait(10)
            yield REFUSED
            yield NO_KEY
            yield HAL
        dialog = self.open(ask, open_keys=lambda: None)
        self.pump(lambda: dialog.rows)
        self.assertEqual((self.lines(dialog), dialog.running), (["OpenAlex"], True))
        self.assertEqual(dialog.title_text.get(), "Checking the setup")
        self.assertIn("disabled", dialog.again.state())
        go_on.set()
        self.pump(lambda: not dialog.running)
        self.assertEqual([dialog.counts[s].get() for s in (WORKS, PROBLEM, MISSING)], ["2", "1", "1"])
        self.assertEqual(dialog.title_text.get(), "Ready, with 1 thing to look at")
        self.assertEqual(dialog.groups[SEARCH]["count"].get(), "0 of 2 work")
        self.assertEqual([self.buttons(line) for _, line in dialog.rows], [[], ["API keys…"], ["Get a key ↗"], []])

        dialog.only.set(True)
        dialog._filter()
        self.assertEqual(self.lines(dialog), ["CORE", "NASA ADS"])
        self.assertFalse(dialog.groups[ESSENTIAL]["box"].winfo_manager())  # nothing to see there: left out
        dialog.only.set(False)
        dialog._filter()
        self.assertEqual(self.lines(dialog), ["OpenAlex", "CORE", "NASA ADS", "HAL (France)"])

        with mock.patch.object(dialog, "clipboard_clear"), mock.patch.object(dialog, "clipboard_append") as copied:
            dialog.copy_button.invoke()  # (the clipboard of whoever runs the tests is left alone)
        self.assertIn("[!!] CORE: HTTP 401 (the key was refused)", copied.call_args.args[0])
        dialog.again.invoke()  # a new check starts from nothing
        self.assertEqual(dialog.rows, [])
        self.pump(lambda: not dialog.running)
        self.assertEqual(len(dialog.rows), 4)

    def test_a_check_that_fails_says_so(self):
        def ask(job, output):
            yield ALEX
            raise OSError("no disk")
        dialog = self.open(ask)
        self.pump(lambda: not dialog.running)
        self.assertEqual(dialog.title_text.get(), "Not ready yet")
        self.assertIn("no disk", dialog.found[-1].said)

    def test_closed_meanwhile_it_asks_nothing_more(self):
        go_on, asked, ended = threading.Event(), [], threading.Event()

        def ask(job, output):
            try:
                yield ALEX
                go_on.wait(10)
                yield HAL
                asked.append("one more")
                yield HAL
            finally:
                ended.set()
        dialog = self.open(ask)
        self.pump(lambda: dialog.rows)
        dialog.destroy()
        go_on.set()
        self.assertTrue(ended.wait(10))
        self.assertEqual(asked, [])


if __name__ == "__main__":
    unittest.main()
