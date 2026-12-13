# LocalExtraction/tests/test_tk_roots.py
"""The tests make one Tk window each; the program makes one per process. A Tk variable made without its window
(tk.StringVar(value=…), as the windows of the program do) must work whatever windows the tests before made and
destroyed (conftest.py: _default_root_kept)."""

import unittest

from LocalExtraction.tests.test_gui import has_screen, tk


@unittest.skipUnless(has_screen(), "the window needs a screen")
class DefaultRootTests(unittest.TestCase):
    def test_a_variable_without_its_window_works_after_the_first_window_is_destroyed(self):
        first = tk.Tk()
        first.withdraw()
        second = tk.Tk()
        second.withdraw()
        self.addCleanup(second.destroy)
        first.destroy()  # the default window gone, the second still open
        value = tk.StringVar(value="kept")
        self.assertEqual(value.get(), "kept")


if __name__ == "__main__":
    unittest.main()
