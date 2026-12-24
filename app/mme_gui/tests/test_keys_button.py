# mme_gui/tests/test_keys_button.py
"""The “API keys” button of the main window: the keys checked in the background, a red badge counting the refused
ones, and the window listing every key. The check is a stand-in; nothing goes on the network."""

import time
import unittest
from unittest import mock

from LocalExtraction.tests.test_gui import has_screen
from mme_gui.keys_button import KeyChecker, add_keys_button
from WebScraping.averageScrap import keycheck

NAMES = ["CORE_API_KEY", "IEEE_API_KEY", "WOS_API_KEY", "ADS_API_TOKEN", "LENS_API_TOKEN"]


def refused(count):
    return [keycheck.KeyStatus(name, name, keycheck.REFUSED, "HTTP 401") for name in NAMES[:count]] \
        + [keycheck.KeyStatus("OPENALEX_API_KEY", "OpenAlex", keycheck.WORKS, "HTTP 200")]


@unittest.skipUnless(has_screen(), "the window needs a screen")
class KeysButtonTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        quiet = mock.patch("builtins.print")
        quiet.start()
        self.addCleanup(quiet.stop)

    def pump(self, until, limit=5.0):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            self.root.update()
            if until():
                return True
            time.sleep(0.02)
        return False

    def button(self, results):
        answers = list(results)
        checker = KeyChecker(self.root, check=lambda: answers.pop(0) if len(answers) > 1 else answers[0])
        holder = add_keys_button(self.root, self.root, checker)
        holder.pack()
        return holder

    def checked(self, holder):
        self.assertTrue(holder.checker.start())
        self.assertEqual(holder.button.cget("text"), "Checking…")
        self.assertTrue(self.pump(lambda: not holder.checker.running))

    def test_the_badge_counts_the_refused_keys(self):
        for count in (1, 5):
            holder = self.button([refused(count)])
            self.checked(holder)
            self.assertEqual(holder.badge_count(), count)
            self.assertEqual(holder.button.cget("text"), "API keys")

    def test_no_badge_when_every_key_works(self):
        holder = self.button([refused(0)])
        self.checked(holder)
        self.assertEqual(holder.badge_count(), 0)

    def test_the_badge_goes_once_the_key_is_replaced(self):
        holder = self.button([refused(2), refused(0)])
        self.checked(holder)
        self.assertEqual(holder.badge_count(), 2)
        self.checked(holder)  # as after the API keys window is saved
        self.assertEqual(holder.badge_count(), 0)

    def test_the_automatic_check_can_be_turned_off_and_a_click_still_checks(self):
        holder = self.button([refused(1)])
        self.assertFalse(holder.check())  # MME_SKIP_KEY_CHECK is set for the tests
        window = holder.open()
        self.assertTrue(self.pump(lambda: not holder.checker.running))
        self.assertEqual(holder.badge_count(), 1)
        self.root.update()
        text = " ".join(str(w.cget("text")) for w in _all(window) if "text" in w.keys())
        self.assertIn("1 key refused", text)
        self.assertIn("CORE_API_KEY was refused (HTTP 401)", text)
        window.destroy()

    def test_a_key_saved_from_any_window_is_checked_again(self):
        import os
        holder = add_keys_button(self.root, self.root)
        with mock.patch.dict(os.environ, {"MME_SKIP_KEY_CHECK": "", "CORE_API_KEY": "old"}), \
                mock.patch("WebScraping.averageScrap.job.load_env"), mock.patch("mme_gui.keys_button._WATCH_MS", 50), \
                mock.patch.object(keycheck, "check", side_effect=[refused(1), refused(0)]) as asked:
            self.assertTrue(holder.check())
            self.assertTrue(self.pump(lambda: holder.badge_count() == 1))
            self.pump(lambda: False, limit=0.4)
            self.assertEqual(asked.call_count, 1)  # nothing changed: not asked again
            os.environ["CORE_API_KEY"] = "new"
            self.assertTrue(self.pump(lambda: asked.call_count == 2 and holder.badge_count() == 0))

    def test_a_check_that_fails_says_so_and_keeps_the_window_working(self):
        def broken():
            raise RuntimeError("no network stack")
        checker = KeyChecker(self.root, check=broken)
        holder = add_keys_button(self.root, self.root, checker)
        checker.start()
        self.assertTrue(self.pump(lambda: not checker.running))
        self.assertEqual((holder.badge_count(), str(checker.error)), (0, "no network stack"))


def _all(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _all(child)


if __name__ == "__main__":
    unittest.main()
