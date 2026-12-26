# mme/extraction/tests/test_appname.py
"""The program's own name on macOS — the Dock, the app switcher, the menu bar — in place of “python”."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction.gui import appname
from mme.extraction.tests.test_gui import has_screen

ROOT = Path(__file__).resolve().parents[3]  # the repository: the package mme is imported from here


class NameTests(unittest.TestCase):
    def test_nothing_is_done_outside_macos(self):
        self.assertFalse(appname.set_app_name(platform="linux"))
        self.assertFalse(appname.set_app_name(platform="win32"))

    @unittest.skipUnless(sys.platform == "darwin" and has_screen(), "the Dock of macOS")
    def test_macos_shows_the_program_by_its_name(self):
        script = ("import os, subprocess, tkinter as tk\n"
                  "from mme.extraction.about import require_tk\n"
                  "require_tk('test')\n"
                  "root = tk.Tk(); root.withdraw()\n"
                  "from mme.extraction.gui import theme\n"
                  "theme.apply(root); root.update()\n"
                  "print(subprocess.run(['lsappinfo', 'info', '-only', 'name', str(os.getpid())],"
                  " capture_output=True, text=True).stdout)\n"
                  "root.destroy()\n")
        run = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertIn('"MME"', run.stdout, run.stderr)

    def test_the_mac_app_keeps_its_own_name(self):
        self.assertEqual(appname.app_name(), "MME")
        with mock.patch.object(sys, "executable", "/Applications/MoukhlijMatExtract.app/Contents/MacOS/python"):
            self.assertEqual(appname.app_name(), "MoukhlijMatExtract")


class SharpTextTests(unittest.TestCase):
    """Windows: the text at the size of a scaled screen. Tried in a Python of its own: a process can say it once."""

    def test_nothing_is_asked_elsewhere(self):
        self.assertFalse(appname.sharp_text("linux") or appname.sharp_text("darwin"))

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_windows_agrees_and_the_window_keeps_its_measures(self):
        import subprocess
        script = ("from mme.extraction.gui.appname import sharp_text; import tkinter as tk; said = sharp_text(); "
                  "root = tk.Tk(); print(said, round(root.winfo_fpixels('1i')))")
        done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
        self.assertEqual(done.stdout.split(), ["True", "96"], done.stderr)


if __name__ == "__main__":
    unittest.main()
