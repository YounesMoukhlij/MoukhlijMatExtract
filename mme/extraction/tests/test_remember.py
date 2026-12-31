# mme/extraction/tests/test_remember.py
"""The settings of the windows, kept from one time to the next (gui/remember.py): each window is changed, closed and
opened again."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import tkinter as tk
except ImportError:  # a Python built without Tk
    raise unittest.SkipTest("no Tk")

from mme.extraction.gui import remember
from mme.extraction.gui.remember import Remembered


class Screen(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)


class RememberedTests(Screen):
    def test_a_change_is_kept_and_put_back(self):
        for made, first, then in ((tk.BooleanVar, True, False), (tk.IntVar, 4, 7), (tk.StringVar, "", "50 µm")):
            with self.subTest(made=made.__name__):
                variable = made(self.root, value=first)
                Remembered("a").follow(made.__name__, variable)
                self.assertIsNone(Remembered("a").get(made.__name__))  # nothing changed: nothing written
                variable.set(then)
                again = made(self.root, value=first)
                Remembered("a").follow(made.__name__, again)
                self.assertEqual(again.get(), then)
                other = made(self.root, value=first)
                Remembered("b").follow(made.__name__, other)  # another window has its own
                self.assertEqual(other.get(), first)

    def test_the_command_line_wins_for_that_opening(self):
        Remembered("a").set("workers", 7)
        given = tk.IntVar(self.root, value=2)
        Remembered("a").follow("workers", given, given=True)
        self.assertEqual((given.get(), Remembered("a").get("workers")), (2, 7))
        given.set(3)  # changed in the window: kept
        self.assertEqual(Remembered("a").get("workers"), 3)

    def test_what_makes_no_sense_is_neither_kept_nor_put_back(self):
        number = tk.IntVar(self.root, value=4)
        Remembered("a").follow("n", number, valid=lambda n: n >= 1)
        number.set(6)
        self.root.globalsetvar(str(number), "")  # the field emptied, a new number about to be typed
        number.set(0)
        self.assertEqual(Remembered("a").get("n"), 6)
        choice = tk.StringVar(self.root, value="any")
        for kept in ("gone since", 3, None, ["any"]):
            Remembered("a").set("choice", kept)
            Remembered("a").follow("choice", choice, among=("any", "bulk"))
            self.assertEqual(choice.get(), "any")

    def test_a_damaged_file_or_a_read_only_home_only_forgets(self):
        Remembered("a").set("n", 1)
        for text in ("{", "[1]", ""):
            Remembered("a").path.write_text(text)
            self.assertIsNone(Remembered("a").get("n"))
        Remembered("a").set("n", 2)
        self.assertEqual(json.loads(Remembered("a").path.read_text()), {"n": 2})
        with mock.patch.object(remember, "replace", side_effect=PermissionError("read-only")):
            Remembered("a").set("n", 3)
        self.assertEqual(Remembered("a").get("n"), 2)


class LocalWindowTests(Screen):
    def open(self, **options):
        from mme.extraction.gui.app import App
        top = tk.Toplevel(self.root)
        top.attributes("-alpha", 0.0)
        app = App(top, str(self.tmp / "papers"), str(self.tmp / "out"), **options)
        self.root.update()
        return app

    def test_the_pdfs_read_at_once_and_the_verify_tab(self):
        app = self.open()
        self.assertEqual(app.workers(), 4)
        app.workers_var.set(6)
        view = app.panel.verify
        view.show_var.set("Checked")
        view.boxes["show"].event_generate("<<ComboboxSelected>>")
        view.set_var.set("every value")  # by the window itself, not taken in the box: not kept
        app.close()
        again = self.open()
        self.assertEqual((again.workers(), again.workers_var.get()), (6, 6))
        self.assertEqual(again.panel.verify.show_var.get(), "Checked")
        self.assertIsNone(Remembered("verify-local").get("set"))
        self.assertEqual(self.open(workers=2).workers(), 2)  # --workers 2


class AwakeTests(Screen):
    def test_the_switch_is_put_back_once_as_the_program_starts(self):
        from mme.extraction import keep_awake
        from mme.extraction.gui import design
        with mock.patch.object(keep_awake.shutil, "which", return_value="/usr/bin/caffeinate"), \
                mock.patch.object(keep_awake.subprocess, "Popen"):
            for left in (True, False):  # as it was left when the program ended
                before = keep_awake.KeepAwake(platform="darwin")
                with mock.patch.object(keep_awake, "AWAKE", before):
                    switch = design.keep_awake_switch(self.root)
                    self.assertEqual(before.on, not left)  # off the first time, on the second
                    switch.invoke()
                    before.set(False)  # the program ends: not the person's choice, not kept
                after = keep_awake.KeepAwake(platform="darwin")
                with mock.patch.object(keep_awake, "AWAKE", after):
                    self.assertEqual(design.keep_awake_switch(self.root).var.get(), left)
                    after.set(False)
                    self.assertFalse(design.keep_awake_switch(self.root).var.get())  # another window: as it is now


if __name__ == "__main__":
    unittest.main()
