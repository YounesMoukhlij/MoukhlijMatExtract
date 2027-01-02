# mme/web/tests/test_keys_button.py
"""The “API keys…” button of the Web scraping and Classification windows: the keys checked in the background, a red
badge counting the refused ones, and what the check says on each card of the API keys window. The check is a
stand-in; nothing goes on the network."""

import os
import tempfile
import time
import unittest
from unittest import mock

from mme.extraction.tests.test_gui import has_screen
from mme.web.averageScrap import keycheck
from mme.web.averageScrap.gui.keys_button import KeyChecker, add_keys_button

NAMES = ["CORE_API_KEY", "IEEE_API_KEY", "WOS_API_KEY", "ADS_API_TOKEN", "LENS_API_TOKEN"]


def refused(count):
    return [keycheck.KeyStatus(name, name, keycheck.REFUSED, "HTTP 401") for name in NAMES[:count]] \
        + [keycheck.KeyStatus("OPENALEX_API_KEY", "OpenAlex", keycheck.WORKS, "HTTP 200")]


@unittest.skipUnless(has_screen(), "the window needs a screen")
class KeysButtonTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)  # not withdrawn: macOS draws a dialog of a hidden window without end
        self.addCleanup(self.root.destroy)
        self.opened = []
        self.env = os.path.join(tempfile.mkdtemp(), ".env")
        for patcher in (mock.patch("builtins.print"), mock.patch.dict(os.environ)):
            patcher.start()
            self.addCleanup(patcher.stop)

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
        holder = add_keys_button(self.root, checker, lambda: self.opened.append("keys"))
        holder.pack()
        return holder

    def checked(self, holder):
        self.assertTrue(holder.checker.start())
        self.assertTrue(self.pump(lambda: not holder.checker.running))

    def test_the_badge_counts_the_refused_keys(self):
        for count in (1, 5):
            holder = self.button([refused(count)])
            self.checked(holder)
            self.assertEqual(holder.badge_count(), count)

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

    def test_two_buttons_share_a_check_and_one_may_close(self):
        first = self.button([refused(1)])
        second = add_keys_button(self.root, first.checker, lambda: None)
        first.destroy()
        self.checked(second)
        self.assertEqual(second.badge_count(), 1)

    def test_the_automatic_check_can_be_turned_off_and_the_button_still_opens_the_keys(self):
        holder = self.button([refused(1)])
        self.assertFalse(holder.checker.check_and_watch())  # MME_SKIP_KEY_CHECK is set for the tests
        holder.button.invoke()
        self.assertEqual(self.opened, ["keys"])

    def test_the_cards_say_what_each_service_answered(self):
        from mme.web.averageScrap.gui.dialogs import SettingsDialog
        holder = self.button([refused(1), refused(0)])
        self.checked(holder)
        dialog = SettingsDialog(self.root, path=self.env, checker=holder.checker)
        dialog.attributes("-alpha", 0.0)
        self.assertEqual(dialog.checked.cget("text"), "1 key refused: CORE_API_KEY")
        self.assertIn("Refused by the service (HTTP 401)", dialog.verdicts["CORE_API_KEY"].cget("text"))
        self.assertIn("a new key may not be active yet", dialog.verdicts["CORE_API_KEY"].cget("text"))
        self.assertIn("Accepted", dialog.verdicts["OPENALEX_API_KEY"].cget("text"))
        self.assertEqual(dialog.verdicts["IEEE_API_KEY"].cget("text"), "")  # not set: nothing to say
        dialog.again.invoke()
        self.assertEqual(str(dialog.again.cget("state")), "disabled")
        self.assertTrue(self.pump(lambda: not holder.checker.running))
        self.assertEqual(dialog.checked.cget("text"), "No key refused · 1 accepted")
        dialog.destroy()
        self.checked(holder)  # the closed window is told nothing more
        self.assertEqual(holder.checker.error, None)

    def test_the_structure_keys_are_checked_alone(self):
        names = ["MP_API_KEY", "MPDS_API_KEY"]
        os.environ.update({"MP_API_KEY": "mp", "CORE_API_KEY": "core"})
        with mock.patch("mme.web.averageScrap.job.load_env"), \
                mock.patch.object(keycheck, "_ask", side_effect=lambda name, *_: keycheck.KeyStatus(
                    name, name, keycheck.REFUSED, "HTTP 401")) as asked:
            holder = add_keys_button(self.root, KeyChecker(self.root, names=names), lambda: None)
            self.checked(holder)
        self.assertEqual([call.args[0] for call in asked.call_args_list], ["MP_API_KEY"])
        self.assertEqual(holder.badge_count(), 1)

    def test_a_key_saved_from_any_window_is_checked_again(self):
        holder = add_keys_button(self.root, KeyChecker(self.root), lambda: None)
        with mock.patch.dict(os.environ, {"MME_SKIP_KEY_CHECK": "", "CORE_API_KEY": "old"}), \
                mock.patch("mme.web.averageScrap.job.load_env"), \
                mock.patch("mme.web.averageScrap.gui.keys_button._WATCH_MS", 50), \
                mock.patch.object(keycheck, "check", side_effect=[refused(1), refused(0)]) as asked:
            self.assertTrue(holder.checker.check_and_watch())
            self.assertTrue(self.pump(lambda: holder.badge_count() == 1))
            self.pump(lambda: False, limit=0.4)
            self.assertEqual(asked.call_count, 1)  # nothing changed: not asked again
            os.environ["CORE_API_KEY"] = "new"
            self.assertTrue(self.pump(lambda: asked.call_count == 2 and holder.badge_count() == 0))

    def test_a_check_that_fails_says_so_and_keeps_the_window_working(self):
        def broken():
            raise RuntimeError("no network stack")
        holder = add_keys_button(self.root, KeyChecker(self.root, check=broken), lambda: None)
        self.checked(holder)
        self.assertEqual((holder.badge_count(), str(holder.checker.error)), (0, "no network stack"))


if __name__ == "__main__":
    unittest.main()
