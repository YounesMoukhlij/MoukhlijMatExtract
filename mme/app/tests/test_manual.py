# mme/app/tests/test_manual.py
"""The hub's Manual: how to use the program, the flow of the project, and every command. Each command is listed with its python -m form and make shortcut, the options come
from each command's own --help, the make shortcuts from the Makefile, and asking a command for its
--help creates no folder. The window tests need a screen; without one they are skipped."""

import io
import shutil
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from mme.extraction.tests.test_gui import has_screen
from mme.app import manual

try:
    import tkinter  # noqa: F401
    _HAS_TK = True
except ImportError:  # a Python built without Tk: the windows cannot be opened
    _HAS_TK = False


class ContentTests(unittest.TestCase):
    def test_every_installed_command_is_in_the_manual(self):
        import tomllib
        project = tomllib.loads((manual.ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        listed = {command.name.split()[0] for command in manual.COMMANDS}
        self.assertEqual(set(project["project"]["scripts"]), listed)

    def test_every_make_shortcut_named_exists_in_the_makefile(self):
        makefile = (manual.ROOT / "Makefile").read_text(encoding="utf-8")
        for command in manual.COMMANDS:
            target = command.make.split()[1]
            self.assertRegex(makefile, rf"(?m)^{target}:", command.name)

    def test_each_command_says_where_it_is_in_the_windows_or_that_it_has_none(self):
        """The buttons named are in the code of the windows; the others are those the first message lists."""
        self.assertEqual([c.name for c in manual.terminal_only()],
                         ["mme-web update", "mme-web pdfs", "mme-eval benchmark", "mme-eval gold", "mme-eval reference"])
        code = "\n".join(path.read_text(encoding="utf-8") for folder in ("app", "extraction/gui", "web", "ranking",
                         "classification", "datasets", "evaluation") for path in (manual.ROOT / "mme" / folder).rglob("*.py")
                         if "tests" not in path.parts and path.name not in ("manual.py", "process_flow.py"))
        for command in manual.COMMANDS:
            if "›" in command.window:
                for button in command.window.split(" › ")[1].split(", "):
                    if button != "Commands":  # a tab of the Manual itself
                        self.assertRegex(code, rf'(text=|=) ?"[▶ ]*{button}', command.name)

    def test_the_overview_has_one_row_per_command(self):
        lines = manual.overview()
        self.assertEqual(len(lines), len(manual.COMMANDS) + 2)  # the header and its rule
        self.assertTrue(all("python -m" in line for line in lines[2:]))

    def test_the_make_shortcuts_are_read_from_the_makefile(self):
        lines = manual.make_lines()
        self.assertTrue(any(line.strip().startswith("make web-dois") for line in lines))
        self.assertFalse(any("$(" in line for line in lines))
        self.assertEqual(manual.make_lines(Path(tempfile.mkdtemp())), [])  # no Makefile: none

    def test_the_options_come_from_the_command_itself(self):
        command = manual.COMMANDS[0]  # mme-gui: the quickest to start
        with mock.patch.dict(manual._HELP, clear=True):
            ok, text = manual.help_text(command)
        self.assertTrue(ok, text)
        self.assertIn("--version", text)

    def test_each_help_names_the_command_a_user_types(self):
        # The manual reads each help with `python -m`; it still shows "usage: mme-rank …", not "python -m …".
        command = next(c for c in manual.COMMANDS if c.name == "mme-rank")
        with mock.patch.dict(manual._HELP, clear=True):
            ok, text = manual.help_text(command)
        self.assertTrue(ok, text)
        self.assertTrue(text.startswith("usage: mme-rank"), text[:80])

    def test_every_command_tells_its_version(self):
        from mme.extraction.about import version_text
        self.assertTrue(version_text("mme-local").startswith("MoukhlijMatExtract "))

    def test_a_command_that_fails_says_why(self):
        broken = manual.Command("mme-none", "no_such_module_here", (), "", "", "")
        ok, text = manual.help_text(broken)
        self.assertFalse(ok)
        self.assertIn("code", text)


class GuideTests(unittest.TestCase):
    def test_the_guide_names_what_the_program_needs(self):
        for needed in ("Tesseract", "The language model", "API keys",
                       "Local extraction", "Web scraping", "Ranking", "Classification"):
            self.assertIn(needed, manual.GUIDE, needed)
        # … and the features a newcomer would not find alone.
        for needed in ("Search settings", "Pause", "main results folder", "A window opens with its result", "Delete outputs",
                       "skipped"):
            self.assertIn(needed, manual.GUIDE, needed)


class ParagraphTests(unittest.TestCase):
    """The window wraps the texts at its own width: a line broken in the source is put back with the one it continues."""

    def test_a_broken_line_goes_back_to_its_paragraph(self):
        self.assertEqual(manual.paragraphs("""
§ A title
One sentence, broken
here.
• A point, broken
  here.
    - A sub-point, broken
      here.
Another paragraph.

$ mme gui          a command
• The last point.
"""), ["§ A title", "One sentence, broken here.", "• A point, broken here.", "    - A sub-point, broken here.",
       "Another paragraph.", "", "$ mme gui          a command", "• The last point."])

    def test_no_word_of_the_texts_is_lost(self):
        for block in (manual.GUIDE, manual.START):
            whole = manual.paragraphs(block)
            self.assertEqual(" ".join(whole).split(), block.split())
            self.assertTrue(all(line.startswith(("§ ", "• ", "$ ", "    - ")) or not line.startswith(" ") for line in whole))


class HelpMakesNoFolderTests(unittest.TestCase):
    """--help only prints: the main results folder is not made by asking a command for its options."""

    def setUp(self):
        from mme.extraction import about
        base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, base, True)
        self.home = base / "MoukhlijMatExtract"
        patch = mock.patch.object(about, "PROJECT_HOME", self.home)
        patch.start()
        self.addCleanup(patch.stop)

    def _help(self, main, argv):
        with redirect_stdout(io.StringIO()) as printed, self.assertRaises(SystemExit):
            main(argv)
        self.assertIn("usage:", printed.getvalue())
        self.assertFalse(self.home.exists(), argv)

    def test_ranking(self):
        from mme.ranking.cli import main
        self._help(main, ["--help"])
        if _HAS_TK:  # the window's own options are read by the window, which needs Tk
            self._help(main, ["gui", "--help"])

    def test_classification(self):
        from mme.classification.cli import main
        self._help(main, ["--help"])
        if _HAS_TK:
            self._help(main, ["gui", "--help"])

    def test_fetch_dois(self):
        from mme.web.Fetch_DOIs.get_dois import main
        self._help(main, ["--help"])


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)

    def _wait(self, window, seconds=10):
        end = time.time() + seconds
        while window.manual_pending and time.time() < end:
            self.root.update()
            time.sleep(0.01)

    def test_the_main_window_has_one_button_for_all_the_help(self):
        from mme.app import hub
        with mock.patch.object(manual, "help_text", lambda command: (True, f"usage: {command.name}")):
            hub.build(self.root)
            self.root.update()
            button = self.root._mme_manual
            self.assertIn("Manual", button.cget("text"))
            beside = [str(w.cget("text")) for w in button.master.winfo_children() if "text" in w.keys()]
            for gone in ("Requirements", "Make commands", "API keys"):
                self.assertFalse(any(gone in words for words in beside), gone)
            window = button.open()
            window.attributes("-alpha", 0.0)
            self._wait(window)
            window.destroy()

    def test_its_three_tabs_hold_the_guide_the_flow_and_the_commands(self):
        from mme.app.make_commands import COMMANDS as MAKE
        with mock.patch.object(manual, "help_text", lambda command: (True, "usage: x")):
            window = manual.open_manual(self.root)
            window.attributes("-alpha", 0.0)
            self._wait(window)
        self.assertEqual([window.tabs.tab(t, "text").strip() for t in window.tabs.tabs()],
                         ["How to use it", "Project flow", "Commands"])
        guide = window.guide_text.get("1.0", "end")
        self.assertIn("Tesseract", guide)
        self.assertIn("The language model", guide)
        window.flow.show("local")
        self.assertEqual(window.flow.chosen, "local")
        listed = window.manual_text.get("1.0", "end")
        first = listed.split("Start here")[0]  # what only a terminal does comes before everything else
        for command in manual.terminal_only():
            self.assertIn(f"{command.name}\n", first)
        self.assertIn("In the windows: 4 · Ranking › Rank\n", listed)
        for command in MAKE:
            self.assertIn(f"make {command.target}\n", listed)
        window.destroy()

    def test_the_window_fills_each_command_as_its_options_come(self):
        import threading
        go = threading.Event()

        def fake(command):
            go.wait(10)
            if command.name == "mme-rank":
                return False, "It ended with code 1."
            return True, f"usage: {command.name} [--an-option]"

        with mock.patch.object(manual, "help_text", fake):
            window = manual.open_manual(self.root)
            self.root.update()
            self.assertEqual(len(window.manual_pending), len(manual.COMMANDS))  # the window does not wait
            self.assertIn("Reading its options", window.manual_text.get("1.0", "end"))
            go.set()
            self._wait(window)
        self.assertFalse(window.manual_pending)
        shown = window.manual_text.get("1.0", "end")
        self.assertNotIn("Reading its options", shown)
        self.assertIn("usage: mme-web gui [--an-option]", shown)
        self.assertIn("In a terminal: mme-rank --help", shown)  # a failure says what to type instead
        self.assertIn("make commands", shown)
        window.destroy()

    def test_find_lights_every_match(self):
        with mock.patch.object(manual, "help_text", lambda command: (True, "usage: --findme")):
            window = manual.open_manual(self.root)
            self._wait(window)
        window.find_entry.insert(0, "--FINDME")
        self.root.update()
        self.assertEqual(len(window.manual_text.tag_ranges("found")) // 2, len(manual.COMMANDS))
        window.destroy()


if __name__ == "__main__":
    unittest.main()
