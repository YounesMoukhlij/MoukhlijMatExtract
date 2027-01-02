# mme/app/tests/test_process_flow.py
"""The process flow and its “⇄ Flow” button: every step drawn once and joined by known arrows, inside its lane; the
window it is opened from marked “You are here”; a click on a step says where to click, and opens the part when it is
one; the button in the header band of every window, whole however narrow the window is, opening the flow on a click.

The window tests need a screen; without one they are skipped."""

import unittest
from unittest import mock

from mme.extraction.tests.test_gui import has_screen
from mme.app import process_flow as flow


class ContentTests(unittest.TestCase):
    def test_every_step_is_drawn_once_and_joined_by_known_arrows(self):
        self.assertEqual(set(flow.NODES), set(flow.BY_KEY))
        known = set(flow.NODES) | set(flow.PLACES)
        for a, b in flow.EDGES:
            self.assertIn(a, known)
            self.assertIn(b, known)
        self.assertIn(("gold", "zenodo"), flow.EDGES)   # the end of the process

    def test_each_step_says_where_what_and_why(self):
        for step in flow.STEPS:
            with self.subTest(step=step.key):
                self.assertTrue(step.where and step.what and step.why)
                self.assertIn(step.stage, flow.STAGE)
                self.assertIn(step.opens, ("", "local", "web", "rank", "classify", "ml"))

    def test_every_make_command_is_on_one_step(self):
        from collections import Counter

        from mme.app.make_commands import BY_TARGET
        shown = Counter(target for step in flow.STEPS for target in step.make)
        self.assertEqual([target for target, times in shown.items() if times > 1], [])
        self.assertEqual(set(shown), set(BY_TARGET))

    def test_every_step_has_the_command_of_the_installed_program(self):
        """The program is installed with pip: no step needs the source code."""
        self.assertEqual([step.key for step in flow.STEPS if not step.installed], [])
        for step in flow.STEPS:
            for command, what in step.installed:
                self.assertTrue(command.startswith(("mme ", "pip install ", "python -m spacy ")), command)
                self.assertTrue(what)
        self.assertEqual([flow.BY_KEY[k].main_command for k in ("install", "hub", "local", "download", "gold")],
                         [f"pip install {flow.PACKAGE}", "mme gui", "mme local", "mme web --stage fetch", "mme eval gold"])

    def test_the_windows_it_marks_are_steps(self):
        for title, keys in flow.HERE.items():
            for key in keys:
                self.assertIn(key, flow.BY_KEY, title)
        self.assertEqual(flow.here_of("Web scraping"), ("job", "dois", "search", "review", "download", "extract"))
        self.assertEqual(flow.here_of("A window it does not know"), ())


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)

    def pump(self, seconds=0.8):
        import time
        end = time.time() + seconds
        while time.time() < end:
            self.root.update()
            time.sleep(0.01)

    def test_every_step_is_inside_its_lane_and_the_window_it_came_from_is_marked(self):
        win = flow.open_flow(self.root, "Web scraping")
        win.attributes("-alpha", 0.0)
        self.root.update_idletasks()
        canvas = win.view.canvas
        for key in flow.NODES:
            x1, y1, x2, y2 = canvas.bbox(f"s:{key}")
            self.assertTrue(any(top - 1 <= y1 and y2 <= bottom + 1 for _, top, bottom in flow.LANES), key)
            self.assertLessEqual(x2, flow.WIDTH - 12)
        self.assertEqual(win.view.diagram.texts.count("You are here"), 6)
        self.assertIn("2 · Search", win.view.diagram.texts)
        self.assertTrue(any(words.startswith("mme web ") for words in win.view.diagram.texts))

    def test_a_step_says_where_and_opens_its_part(self):
        win = flow.open_flow(self.root, "Ranking the materials")
        win.attributes("-alpha", 0.0)
        win.view.diagram.choose("classify", tell=True)  # as a click on the step does
        self.assertEqual(win.view.chosen, "classify")
        from mme.app import hub
        with mock.patch.object(hub, "_open") as opened:
            win.view.show("classify")

            def find(widget):
                for child in widget.winfo_children():
                    if child.winfo_class() == "TButton" and str(child.cget("text")).startswith("Open "):
                        return child
                    found = find(child)
                    if found is not None:
                        return found
            button = find(win)
            self.assertEqual(button.cget("text"), "Open Classification")
            button.invoke()
        self.assertIs(opened.call_args[0][1], hub.open_classify)

    def test_a_step_gives_its_commands_to_copy(self):
        win = flow.open_flow(self.root)
        win.attributes("-alpha", 0.0)
        view = win.view
        view.show("rank")
        labels = [w for row in view.commands.winfo_children() for w in row.winfo_children()]
        said = [str(w.cget("text")) for w in labels]
        self.assertEqual([t.split()[1] for t in said if t.startswith("make ")], list(flow.BY_KEY["rank"].make))
        self.assertEqual([t for t in said if t.startswith("mme ")], [c for c, _ in flow.BY_KEY["rank"].installed])
        copy = [w for w in labels if w.cget("text") == "Copy"]
        with mock.patch.object(view.canvas, "clipboard_clear"), \
                mock.patch.object(view.canvas, "clipboard_append") as copied:  # never a person's own clipboard
            view._copy("mme rank", copy[0])
            view._copy("mme rank gui", copy[1])
        self.assertEqual(copied.call_args[0][0], "mme rank gui")
        self.assertEqual([w.cget("text") for w in copy[:2]], ["Copy", "✓ Copied"])
        view.show("review")  # done in the window, which a command opens
        said = [str(w.cget("text")) for row in view.commands.winfo_children() for w in row.winfo_children()]
        self.assertEqual([t for t in said if t != "Copy"], ["mme web gui"])

    def band(self, title="ML datasets", subtitle="", width=700):
        """The header band of a window of its own, drawn."""
        import tkinter as tk
        from mme.extraction.gui import design
        top = tk.Toplevel(self.root)
        top.attributes("-alpha", 0.0)
        top.geometry(f"{width}x400")
        band = design.header(top, title, subtitle)
        self.pump(0.3)
        return band

    def test_every_window_with_a_header_has_the_button_and_the_flow_window_none(self):
        self.assertIsNotNone(self.band("Classification", "the materials").flow)
        win = flow.open_flow(self.root)
        win.attributes("-alpha", 0.0)
        bands = [child for child in win.winfo_children() if hasattr(child, "title_text")]
        self.assertEqual([band.title_text for band in bands], ["Process flow"])
        self.assertFalse(hasattr(bands[0], "flow"))

    def test_the_button_is_whole_in_a_narrow_window(self):
        band = self.band("Ranking the materials", "a long line that says what the window is for, and is the part cut", width=480)
        button = band.flow
        self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
        self.assertLess(button.winfo_x() + button.winfo_width(), band.winfo_width())

    def test_a_click_opens_the_flow_with_the_steps_of_its_window(self):
        button = self.band("ML datasets").flow
        with mock.patch.object(flow, "open_flow") as opened:
            button.event_generate("<ButtonPress-1>", x=5, y=5)
            button.event_generate("<ButtonRelease-1>", x=5, y=5)
            self.assertEqual(opened.call_args[0][1], "ML datasets")
            opened.reset_mock()
            button.event_generate("<ButtonPress-1>", x=5, y=5)
            button.event_generate("<ButtonRelease-1>", x=-60, y=5)  # let go elsewhere: nothing, as a real button
            opened.assert_not_called()
