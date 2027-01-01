# mme/extraction/tests/test_logpane.py
"""The looks of the activity log: each kind of line has its word and its colours, readable in light and in dark; the
buttons above show the warnings or the errors only; a window without the frame of window.py says what it does, and hears
what its own part of the program logs, no other's. (What each message becomes: test_logline.py.)"""

import logging
import threading
import unittest

from mme.extraction.gui import logline, logpane
from mme.extraction.tests.test_gui import has_screen


def _light(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one: str, other: str) -> float:
    """The contrast of two colours (WCAG 2): 4.5 or more is read without effort."""
    high, low = sorted((_light(one), _light(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class ColourTests(unittest.TestCase):
    def test_every_text_is_read_on_its_row_in_light_and_in_dark(self):
        for look, colours in logpane.COLOURS.items():
            self.assertEqual(set(colours) - {"paper"}, set(logpane.LABELS))
            for kind in logpane.LABELS:
                row, *texts, _edge = colours[kind]
                for text in texts:
                    with self.subTest(look=look, kind=kind, text=text):
                        self.assertGreaterEqual(contrast(row, text), 4.5)

    def test_every_kind_has_a_word_and_a_bar_of_its_own(self):
        self.assertEqual(len({word for _, word in logpane.LABELS.values()}), len(logpane.LABELS))
        for colours in logpane.COLOURS.values():
            self.assertEqual(len({colours[kind][-1] for kind in logpane.LABELS}), len(logpane.LABELS))


@unittest.skipUnless(has_screen(), "the window needs a screen")
class PaneTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)

    def pane(self, **options):
        log = logpane.LogPane(self.root, clearable=True, **options)
        log.pack(fill="both", expand=True)
        return log

    @staticmethod
    def seen(log):
        """The lines on the screen: those a filter hides left out."""
        log._flush()
        last = int(log.text.index("end-1c").split(".")[0])
        lines = [log.text.get(f"{n}.0", f"{n}.end") for n in range(1, last + 1)
                 if log.text.count(f"{n}.0", f"{n}.end+1c", "displaychars") not in (None, (0,), 0)]
        return [line.split("\t", 3)[3] for line in lines if line]

    def fill(self, log):
        log.write("--- Download of 3 papers")
        log.write("[1/3] downloaded: 10.1/a", "INFO")
        log.write("[2/3] failed: 10.1/b the site answered 503", "WARNING")
        log.write("Failed c.pdf: the file is damaged", "ERROR")

    def test_a_line_says_when_what_kind_and_what(self):
        log = self.pane()
        self.fill(log)
        log._flush()
        rows = [line.split("\t") for line in log.shown().split("\n")]
        self.assertEqual([(sign, word) for _, sign, word, _ in rows],
                         [("▶", "STEP"), ("✓", "DONE"), ("!", "WARNING"), ("✕", "ERROR")])
        for clock, *_ in rows:
            self.assertRegex(clock.strip(), r"^\d\d:\d\d:\d\d$")

    def test_each_row_has_its_colours_up_to_the_last(self):
        log = self.pane()
        self.fill(log)
        log._flush()
        for number, kind in enumerate((logline.STEP, logline.DONE, logline.WARNING, logline.ERROR), 1):
            self.assertIn(f"edge {kind}", log.text.tag_names(f"{number}.0"))
            self.assertIn(f"row {kind}", log.text.tag_names(f"{number}.end"))  # its colour goes to the edge
        log.write("a line more")  # the end of the text is no longer that of an error
        log._flush()
        self.assertEqual(log.text.tag_names("end-1c"), (f"row {logline.INFO}",))
        log.clear()
        self.assertEqual(log.text.tag_names("end-1c"), ())

    def test_the_warnings_or_the_errors_alone(self):
        log = self.pane()
        self.fill(log)
        self.assertEqual(len(self.seen(log)), 4)
        said = {kind: button.cget("text") for kind, button in log._filters.items()}
        self.assertEqual(said, {None: "4 lines", logline.WARNING: "1 warning", logline.ERROR: "1 error"})
        log._filters[logline.ERROR].press()
        self.assertEqual(self.seen(log), ["Could not be read  c.pdf   the file is damaged"])
        log.write("Failed d.pdf: no page", "ERROR")  # written meanwhile: shown, and counted
        log.write("another line")
        self.assertEqual(len(self.seen(log)), 2)
        self.assertEqual(log._filters[logline.ERROR].cget("text"), "2 errors")
        log._filters[logline.ERROR].press()  # pressed again: every line is back
        self.assertEqual(len(self.seen(log)), 6)
        self.assertIn("another line", log.contents())

    def test_a_button_with_nothing_to_show_does_nothing(self):
        log = self.pane()
        log.write("a line")
        self.assertEqual(self.seen(log), ["a line"])
        log._filters[logline.ERROR].press()
        self.assertEqual(self.seen(log), ["a line"])

    def test_a_line_said_again_is_counted_once(self):
        log = self.pane()
        for n in (50, 100, 150):
            log.write(f"Saved {n} paper(s) to the database so far.", "INFO")
            log._flush()
        self.assertEqual(log._filters[None].cget("text"), "1 line")

    def test_an_empty_log_says_what_it_is_for(self):
        log = self.pane(empty="Nothing yet.")
        self.root.update()
        self.assertTrue(log.empty.winfo_manager())
        log.write("a line")
        log._flush()
        self.assertFalse(log.empty.winfo_manager())
        log.show_only(logline.ERROR)
        log.clear_button.invoke()
        self.assertTrue(log.empty.winfo_manager())
        self.assertIsNone(log._shown)  # the next lines are all shown
        self.assertEqual(log._filters[None].cget("text"), "0 lines")


@unittest.skipUnless(has_screen(), "the window needs a screen")
class ActivityTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)
        level = logging.getLogger().level
        self.addCleanup(logging.getLogger().setLevel, level)
        self.log = logpane.Activity(self.root, ("ranking",))
        self.log.pack()

    def lines(self):
        self.log._flush()
        return [tuple(line.split("\t")[2:]) for line in self.log.shown().split("\n") if line]

    @staticmethod
    def logged(where, message, level=logging.INFO, file="f.py"):
        logging.getLogger().handle(logging.LogRecord("root", level, f"/x/mme/{where}/{file}", 1, message, None, None))

    def test_what_its_part_logs_during_the_step_is_written_in_its_place(self):
        self.logged("ranking", "before the step")
        self.log.begin("Ranking", "2 folders")
        worker = threading.Thread(target=self.logged, args=("ranking", "no key", logging.WARNING))  # from any thread
        worker.start()
        worker.join()
        self.logged("web", "another window's step")
        self.logged("ranking", "what the window says itself", file="gui.py")
        self.log.say("Read a folder")
        self.log.end("Ranking done")
        self.logged("ranking", "after the step")
        self.assertEqual(self.lines(), [("STEP", "Ranking   2 folders"), ("WARNING", "no key"), ("INFO", "Read a folder"),
                                        ("DONE", "Ranking done")])
        self.assertIn("WARNING: no key", self.log.contents())

    def test_how_far_a_step_is_stays_one_line(self):
        self.log.begin("A check")
        for n in (1, 2, 3):
            self.log.say("Reading", f"{n} of 3", key="how far")
            self.log._flush()
        self.assertEqual(self.lines(), [("STEP", "A check"), ("INFO", "Reading   3 of 3")])

    def test_a_step_begun_again_or_a_window_closed_leaves_nothing_listening(self):
        before = list(logging.getLogger().handlers)
        self.log.begin("once")
        self.log.begin("again")
        self.assertEqual(len(logging.getLogger().handlers), len(before) + 1)
        self.log.destroy()
        self.assertEqual(logging.getLogger().handlers, before)


if __name__ == "__main__":
    unittest.main()
