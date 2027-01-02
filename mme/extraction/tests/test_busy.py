"""The small “Working …” window: shown when an action freezes the program or a step it was asked for runs behind it,
and never while the program waits for the person."""

import json
import subprocess
import sys
import time
import tkinter as tk
import unittest
from tkinter import commondialog
from unittest import mock

from mme.extraction.gui import busy, busy_window
from mme.extraction.tests.test_layout import has_screen


class Orders:
    """In place of the process that draws the wheel: keeps what it was told."""

    def __init__(self):
        self.sent = []

    def start(self):
        pass

    def send(self, **order):
        self.sent.append(order)

    def gone(self):
        return False

    def close(self):
        pass


class WheelTests(unittest.TestCase):
    def test_it_is_in_the_middle_of_the_window_also_on_a_screen_on_the_left(self):
        self.assertEqual(busy_window.place([100, 50, 620, 350]), "420x150+200+150")
        self.assertEqual(busy_window.place([-1000, 0, 620, 350]), "420x150+-900+100")

    def test_a_long_text_is_shortened(self):
        self.assertEqual(busy_window.shorten("Refresh"), "Refresh")
        self.assertEqual(len(busy_window.shorten("x" * 200)), 90)
        self.assertEqual((busy_window.lasted(42), busy_window.lasted(125)), ("42 s", "2 min 05 s"))

    @unittest.skipUnless(has_screen(), "no screen")
    def test_its_process_takes_orders_and_ends_with_its_input(self):
        orders = [{"do": "show", "over": [-4000, -4000, 300, 200], "text": "Refresh", "dark": True}, {"do": "hide"}]
        done = subprocess.run([sys.executable, "-I", busy_window.__file__], capture_output=True, text=True,
                              input="".join(json.dumps(order) + "\n" for order in orders), timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    @unittest.skipUnless(has_screen(), "no screen")
    def test_its_process_ends_when_nothing_of_it_is_drawn(self):
        # The program itself, in which no drawing is ever told of (as macOS did after hours).
        code = ("import runpy, sys; made = runpy.run_path(sys.argv[1]); made['BusyWindow']._was_drawn = lambda *_: None; "
                "start = made['BusyWindow'].__init__\n"
                "def init(self, *args):\n    start(self, *args)\n    self.checks = True\n"
                "made['BusyWindow'].__init__ = init; made['main']()")
        process = subprocess.Popen([sys.executable, "-I", "-c", code, busy_window.__file__], stdin=subprocess.PIPE)
        self.addCleanup(process.kill)
        self.addCleanup(process.stdin.close)
        order = {"do": "show", "over": [-4000, -4000, 300, 200], "text": "Refresh", "dark": True}
        process.stdin.write((json.dumps(order) + "\n").encode())
        process.stdin.flush()
        self.assertEqual(process.wait(timeout=30), busy_window.NOTHING_DRAWN)

    def wheel(self, alpha=0.0):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        return root, busy_window.BusyWindow(root, alpha)

    @staticmethod
    def turn(root, until, limit=10):  # a slow computer: as long as it takes
        end = time.monotonic() + limit
        while not until() and time.monotonic() < end:
            root.update()
            time.sleep(0.01)
        return until()

    @unittest.skipUnless(has_screen(), "no screen")
    def test_it_is_not_seen_while_nothing_of_it_is_drawn_and_gives_up(self):
        root, window = self.wheel(alpha=0.05)  # once it is drawn; less before (conftest.py: never 0 on Windows)
        window.checks, given_up = True, []
        window.title.unbind("<Expose>")  # as if macOS drew nothing
        window.give_up = lambda: given_up.append(float(window.window.attributes("-alpha")))
        window.show([0, 0, 400, 300], "Refresh")
        self.assertTrue(self.turn(root, lambda: given_up))
        self.assertLess(given_up[0], 0.05)
        window.hide()
        self.assertTrue(self.turn(root, lambda: not window.window.winfo_viewable()))

    @unittest.skipUnless(has_screen() and sys.platform == "darwin", "the others draw it at once")
    def test_it_is_seen_once_its_words_are_drawn_each_time_it_is_shown(self):
        root, window = self.wheel(alpha=0.01)
        window.give_up = lambda: self.fail("it was drawn")
        for _ in range(2):
            window.drawn = None
            window.show([0, 0, 400, 300], "Refresh")
            self.assertIsNotNone(window.drawn)  # asked again each time (some macOS draw it before show() ends)
            self.assertEqual(float(window.window.attributes("-alpha")), 0.0)
            self.assertTrue(self.turn(root, lambda: window.drawn and float(window.window.attributes("-alpha")) > 0))
            window.hide()
            self.assertTrue(self.turn(root, lambda: not window.window.winfo_viewable()))

    @unittest.skipUnless(has_screen(), "no screen")
    def test_the_wheel_turns_while_it_is_shown(self):
        root, window = self.wheel()
        window.show([0, 0, 400, 300], "Refresh")
        colours = set()

        def turned():
            colours.add(window.wheel.itemcget(window.dots[0], "fill"))
            return len(colours) > 2
        self.assertTrue(self.turn(root, turned))
        self.assertEqual((window.name.cget("text"), window.title.cget("text")), ("MoukhlijMatExtract (MME)", "Refresh"))
        self.assertIn("Please wait", window.line.cget("text"))
        self.assertEqual(len(window.mark.find_all()), 5)  # the program's mark
        window.show([0, 0, 900, 600], "Reading the ionic conductivities of a very large database of garnets and NASICONs")
        root.update()
        self.assertGreaterEqual(window.window.winfo_height(), window.window.winfo_reqheight())  # nothing is cut
        self.assertGreaterEqual(window.window.winfo_width(), busy_window.WIDTH)
        window.hide()
        self.assertTrue(self.turn(root, lambda: not window.window.winfo_viewable()))


class PaceTests(unittest.TestCase):
    def test_a_window_rests_ten_times_what_its_last_reading_took(self):
        with mock.patch.object(busy.time, "monotonic") as now:
            now.return_value = 100.0
            pace = busy.Pace()
            self.assertTrue(pace.rested())  # nothing read yet
            pace.begin()
            now.return_value = 107.0
            pace.end()
            now.return_value = 176.0
            self.assertFalse(pace.rested())
            now.return_value = 177.0
            self.assertTrue(pace.rested())


@unittest.skipUnless(has_screen(), "no screen")
class WatcherTests(unittest.TestCase):
    def setUp(self):
        busy.install()
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.orders = Orders()
        self.watcher = busy.Watcher(self.root, self.orders)
        # The computer the tests run on is used by someone: which window has the keyboard is not theirs to say.
        front = mock.patch.object(busy.Watcher, "in_front", property(lambda s: True, lambda s, value: None), create=True)
        front.start()
        self.addCleanup(front.stop)
        with mock.patch.object(busy, "_START_MS", 1):  # its thread starts at once
            self.watcher.start()
        self.addCleanup(self.root.destroy)
        self.addCleanup(self.watcher.stop)
        self.turn(0.2)

    def turn(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def press(self, action):
        button = tk.Button(self.root, text="Classify", command=action)
        self.watcher.pressed = "Classify"
        button.invoke()  # through Tk, as a click: comes back when the action is over
        self.turn(0.3)

    def told(self):
        return [order["do"] for order in self.orders.sent]

    def test_an_action_that_freezes_the_window_shows_it_until_the_window_answers(self):
        during = []

        def freeze():
            time.sleep(1.0)
            during.extend(self.told())  # said while the window's own thread was held
        self.press(freeze)
        self.assertEqual(during, ["show"])
        self.assertEqual(self.orders.sent[0]["text"], "Classify")
        self.assertEqual(self.told(), ["show", "hide"])

    def test_a_quick_action_shows_nothing(self):
        self.press(lambda: time.sleep(0.05))
        self.assertEqual(self.told(), [])

    def test_a_question_that_waits_for_an_answer_shows_nothing(self):
        class Question(commondialog.Dialog):
            command = "tk_test_question"
        self.root.tk.createcommand("tk_test_question", lambda *args: time.sleep(0.9) or "")
        self.press(lambda: Question(self.root).show())
        self.assertEqual(self.told(), [])

    def test_a_dialog_that_is_open_shows_nothing_but_an_action_in_it_does(self):
        def ask():
            dialog = tk.Toplevel(self.root)
            dialog.attributes("-alpha", 0.0)
            dialog.after(700, dialog.destroy)
            dialog.wait_window()
        self.press(ask)
        self.turn(0.6)
        self.assertEqual(self.told(), [])

        def ask_and_work():
            dialog = tk.Toplevel(self.root)
            dialog.attributes("-alpha", 0.0)
            dialog.after(100, lambda: (time.sleep(0.9), dialog.destroy()))
            dialog.wait_window()
        self.press(ask_and_work)
        self.assertEqual(self.told(), ["show", "hide"])

    def test_work_on_another_thread_shows_it_until_it_ends_or_its_window_is_closed(self):
        still = [True]
        self.watcher.during(self.root, lambda: still[0], "Computing the scores")
        self.turn(0.8)
        self.assertEqual(self.told(), ["show"])
        self.assertEqual(self.orders.sent[0]["text"], "Computing the scores")
        still[0] = False
        self.turn(0.4)
        self.assertEqual(self.told(), ["show", "hide"])
        window = tk.Toplevel(self.root)
        self.watcher.during(window, lambda: True, "Reading")
        window.destroy()
        self.turn(0.7)
        self.assertEqual(self.told(), ["show", "hide"])

    def test_a_step_told_to_stop_shows_it_until_it_has_saved_and_ended(self):
        running = [True]
        with mock.patch.object(busy, "_watcher", self.watcher):
            busy.stopping(self.root, lambda: running[0])
        self.turn(0.8)
        self.assertEqual(self.told(), ["show"])
        self.assertEqual(self.orders.sent[0]["text"], busy.STOPPING)
        running[0] = False
        self.turn(0.4)
        self.assertEqual(self.told(), ["show", "hide"])

    def test_a_stop_asked_from_the_terminal_shows_it_though_the_terminal_has_the_keyboard(self):
        behind = mock.patch.object(busy.Watcher, "in_front", property(lambda s: False, lambda s, value: None))
        behind.start()
        self.addCleanup(behind.stop)
        running = [True]
        self.watcher.during(self.root, lambda: running[0], "Reading")  # asked in the window: not shown behind
        self.turn(0.8)
        self.assertEqual(self.told(), [])
        self.watcher.during(self.root, lambda: running[0], busy.STOPPING, behind=True)
        self.turn(0.8)
        self.assertEqual(self.told(), ["show"])
        running[0] = False
        self.turn(0.4)
        self.assertEqual(self.told(), ["show", "hide"])

    def test_an_action_that_fails_leaves_nothing_behind(self):
        self.root.report_callback_exception = lambda *error: None

        def fail():
            time.sleep(0.8)
            raise ValueError("no")
        self.press(fail)
        self.assertEqual(self.told(), ["show", "hide"])
        self.assertEqual(busy._stack, [])


class Process:
    """In place of the wheel's process: keeps what it was told, and ends when the test says so."""

    def __init__(self, returncode=None):
        self.returncode, self.told = returncode, []
        self.stdin = mock.Mock(write=lambda line: self.told.append(json.loads(line)["do"]))

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode


class HelperTests(unittest.TestCase):
    def helper(self, *codes):
        """A helper whose processes end at once with these codes (None: it stays)."""
        self.made = [Process(code) for code in codes]
        patch = mock.patch.object(busy.subprocess, "Popen", side_effect=self.made)
        self.popen = patch.start()
        self.addCleanup(patch.stop)
        return busy.Helper()

    def watcher(self, helper):
        watcher = busy.Watcher(mock.Mock(), helper)
        watcher.wanted = lambda now: "Reading"
        return watcher

    def test_a_wheel_of_which_nothing_was_drawn_is_replaced_and_told_again(self):
        watcher = self.watcher(self.helper(busy_window.NOTHING_DRAWN, None))
        for _ in range(4):
            watcher.look()
        self.assertEqual([process.told for process in self.made], [["show"], ["show"]])
        watcher.wanted = lambda now: None
        watcher.look()
        self.assertEqual(self.made[1].told, ["show", "hide"])

    def test_it_is_replaced_a_few_times_at_most_for_one_showing_then_again_at_the_next(self):
        helper = self.helper(*[busy_window.NOTHING_DRAWN] * 20)
        watcher = self.watcher(helper)
        for _ in range(10):
            watcher.look()
        self.assertEqual(self.popen.call_count, 1 + helper.AGAIN)
        watcher.wanted = lambda now: None
        watcher.look()
        watcher.wanted = lambda now: "Reading"
        watcher.look()
        self.assertGreater(self.popen.call_count, 1 + helper.AGAIN)

    def test_one_that_stops_as_soon_as_it_starts_is_not_started_again(self):
        watcher = self.watcher(self.helper(1, None))
        for _ in range(3):
            watcher.look()
        self.assertEqual(self.popen.call_count, 1)
        self.assertTrue(watcher.helper.failed)

    def test_one_that_was_stopped_after_a_while_is_replaced_at_the_next_showing(self):
        helper = self.helper(None, None)
        helper.start()
        self.made[0].returncode = -9
        helper._started -= 60
        helper.send(do="show", over=[0, 0, 1, 1])
        self.assertEqual((self.popen.call_count, self.made[1].told), (2, ["show"]))

    def test_a_wheel_that_cannot_start_changes_nothing(self):
        helper = busy.Helper()
        with mock.patch.object(busy.subprocess, "Popen", side_effect=OSError("no")):
            helper.send(do="show", over=[0, 0, 1, 1])
        self.assertTrue(helper.failed)
        helper.send(do="hide")
        helper.close()


if __name__ == "__main__":
    unittest.main()
