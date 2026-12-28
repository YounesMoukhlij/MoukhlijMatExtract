# mme/app/tests/test_cautions.py
"""“Good to know”: the cautions of each system, and what is looked at on this computer."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mme.app import cautions, hub
from mme.extraction.tests.test_gui import has_screen


class CautionTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        off = mock.patch.object(cautions, "OFF", self.base / "flags" / "off")
        off.start()
        self.addCleanup(off.stop)

    def _found(self, home=None, tesseract=True, free=500.0, awake=True, platform="linux"):
        with mock.patch.object(cautions, "has_tesseract", return_value=tesseract), \
                mock.patch.object(cautions, "free_gb", return_value=free), \
                mock.patch("mme.extraction.keep_awake.KeepAwake.supported", return_value=awake):
            return [caution.title for caution in cautions.found_here(Path(home or self.base), platform)]

    def test_each_system_has_its_own_and_all_share_the_rest(self):
        titles = {system: [c.title for c in cautions.for_system(system)] for system in ("win32", "linux", "darwin")}
        self.assertIn("Close Excel before a step ends", titles["win32"])
        self.assertIn("Install what Ubuntu leaves out", titles["linux"])
        self.assertFalse(any("Windows" in title or "Ubuntu" in title for title in titles["darwin"]))
        for said in titles.values():
            self.assertIn("Check a value before you publish it", said)
            self.assertEqual(len(said), len(set(said)))

    def test_a_computer_with_all_it_needs_gets_no_warning(self):
        self.assertEqual(self._found(), [])

    def test_what_is_missing_here_is_said(self):
        self.assertEqual(self._found(tesseract=False), ["Scanned PDFs cannot be read yet"])
        self.assertEqual(self._found(free=2.0), ["The disk is almost full"])
        self.assertEqual(self._found(home=self.base / "OneDrive - USMS" / "MoukhlijMatExtract"),
                         ["Your results are in a synchronised folder"])
        self.assertEqual(self._found(awake=False), ["This computer may fall asleep"])

    def test_the_free_space_is_read_before_the_folder_is_made(self):
        self.assertGreater(cautions.free_gb(self.base / "not" / "made yet"), 0)

    def test_the_choice_is_remembered(self):
        self.assertTrue(cautions.wanted())
        cautions.want(False)
        self.assertFalse(cautions.wanted())
        cautions.want(True)
        self.assertTrue(cautions.wanted())


@unittest.skipUnless(has_screen(), "the window needs a screen")
class CautionWindowTests(CautionTests):
    def setUp(self):
        import tkinter as tk
        super().setUp()
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)

    def test_the_window_says_them_all_and_can_be_turned_off(self):
        for platform in ("win32", "linux", "darwin"):
            window = cautions.open_window(self.root, self.base, platform)
            self.root.update()
            self.assertGreaterEqual(len(window.rows), len(cautions.for_system(platform)))
            self.assertLess(window.winfo_reqheight(), 760)  # whole on the screen of a small laptop
            window.destroy()
        window = cautions.open_window(self.root, self.base)
        box = [w for frame in window.body.winfo_children() for w in frame.winfo_children() if w.winfo_class() == "TCheckbutton"][0]
        box.invoke()
        self.assertFalse(cautions.wanted())
        cautions.show_at_start(self.root)
        self.assertEqual(len(self.root.winfo_children()), 1)  # this window only: no other is opened

    def test_it_asks_for_the_api_keys_on_every_system(self):
        from mme.web.averageScrap import job
        env = str(self.base / ".env")
        no_keys = {name: "" for name, _, _ in job.ENV_SETTINGS}
        with mock.patch.object(job, "ENV_PATH", env), mock.patch.object(job, "_env_file", return_value=env), \
                mock.patch.dict("os.environ", no_keys):
            for platform in ("win32", "linux", "darwin"):
                window = cautions.open_window(self.root, self.base, platform)
                self.assertIn("Enter your API keys — 0 of", window.keys_title.cget("text"))
                self.assertTrue({"Elsevier", "Wiley", "OpenAlex", "Springer Nature", "Materials Project"} <= set(window.websites))
                self.assertNotIn("Your contact e-mail", window.websites)
                window.destroy()
            window = cautions.open_window(self.root, self.base)
            window.keys_button.invoke()
            keys = [w for w in self.root.winfo_children() if w.winfo_class() == "Toplevel" and w is not window][0]
            keys._vars["CORE_API_KEY"].set("a-key")
            keys._save()  # saved: this window says so at once
            self.assertIn("1 of", window.keys_title.cget("text"))
            self.assertTrue(window.websites["CORE"].cget("text").startswith("✓"))
            self.assertTrue(window.websites["Elsevier"].cget("text").startswith("○"))
            window.keys_button.invoke()
            window.destroy()
            keys = [w for w in self.root.winfo_children() if w.winfo_class() == "Toplevel"][0]
            keys._save()  # this window closed meanwhile: nothing to say, no error

    def test_it_waits_for_the_question_about_the_main_folder(self):
        self.root._mme_asking = True
        with mock.patch.object(cautions, "open_window") as opened:
            cautions.show_at_start(self.root)
            self.root.after(150, self.root.quit)
            self.root.mainloop()
            opened.assert_not_called()

    def test_the_main_window_has_its_button(self):
        hub.build(self.root)

        def buttons(widget):
            for child in widget.winfo_children():
                if child.winfo_class() == "TButton":
                    yield child
                yield from buttons(child)
        with mock.patch.object(cautions, "open_window", return_value=None) as opened:
            [b for b in buttons(self.root) if b.cget("text") == "Good to know"][0].invoke()
        opened.assert_called_once_with(self.root)


if __name__ == "__main__":
    unittest.main()
