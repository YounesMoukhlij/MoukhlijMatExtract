# LocalExtraction/tests/test_livesettings.py
"""Settings changed while a step runs hold for it (livesettings.py, RunControl.watch)."""

import os
import shutil
import tempfile
import threading
import time
import unittest
from dataclasses import dataclass, field
from typing import List
from unittest import mock

from LocalExtraction import livesettings, runcontrol


@dataclass
class Inner:
    on: bool = True
    words: List[str] = field(default_factory=list)


@dataclass
class Outer:
    name: str = "a"
    folder: str = "x"
    inner: Inner = field(default_factory=Inner)


class UpdateInPlaceTests(unittest.TestCase):
    def test_the_objects_a_step_holds_get_the_new_settings(self):
        target = Outer(inner=Inner(words=["garnet", "nasicon"]))
        inner, words = target.inner, target.inner.words  # what a step under way holds
        changed = livesettings.update_in_place(target, Outer(name="b", folder="y", inner=Inner(False, ["garnet"])),
                                               keep=("folder",))
        self.assertEqual(sorted(changed), ["inner.on", "inner.words", "name"])
        self.assertIs(target.inner, inner)
        self.assertIs(target.inner.words, words)
        self.assertEqual((inner.on, words, target.name), (False, ["garnet"], "b"))
        self.assertEqual(target.folder, "x")  # kept for the step

    def test_nothing_changed_says_so(self):
        self.assertEqual(livesettings.update_in_place(Outer(), Outer()), [])


class FileWatchTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.path = os.path.join(self.root, "job.txt")
        self.write("one")

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)
        stamp = time.time() + len(text)  # a new modification time, even within one tick of the clock
        os.utime(self.path, (stamp, stamp))

    def test_a_file_saved_again_is_applied_once(self):
        got = []
        watch = livesettings.FileWatch(self.path, lambda p: open(p, encoding="utf-8").read(), got.append)
        self.assertFalse(watch())  # as it was when the step started
        self.write("two")
        self.assertTrue(watch())
        self.assertFalse(watch())
        self.assertEqual(got, ["two"])

    def test_a_file_that_cannot_be_read_is_left_for_the_next_save(self):
        got = []

        def load(path):
            text = open(path, encoding="utf-8").read()
            if text == "broken":
                raise ValueError("not a job")
            return text
        watch = livesettings.FileWatch(self.path, load, got.append)
        self.write("broken")
        with self.assertLogs("MoukhlijMatExtract", "WARNING"):
            self.assertFalse(watch())
        self.write("fixed!")
        self.assertTrue(watch())
        self.assertEqual(got, ["fixed!"])


class ThrottleTests(unittest.TestCase):
    def test_the_limit_is_read_as_each_piece_starts(self):
        limit = [1]
        throttle = livesettings.Throttle(lambda: limit[0])
        most, lock, go = [0], threading.Lock(), threading.Event()

        def piece():
            with throttle:
                with lock:
                    most[0] = max(most[0], throttle.active)
                go.wait(2)
        threads = [threading.Thread(target=piece) for _ in range(4)]
        for thread in threads:
            thread.start()
        time.sleep(0.4)
        self.assertEqual(throttle.active, 1)  # one at a time
        limit[0] = 3  # raised during the step
        time.sleep(0.6)
        self.assertEqual(throttle.active, 3)
        go.set()
        for thread in threads:
            thread.join(3)
        self.assertEqual(most[0], 3)

    def test_a_waiting_piece_ends_when_the_step_is_stopped(self):
        control = runcontrol.RunControl()
        throttle = livesettings.Throttle(lambda: 1, wait=lambda: runcontrol.check(control))
        ended = []
        with throttle:
            def second():
                try:
                    with throttle:
                        ended.append("ran")
                except runcontrol.StepStopped:
                    ended.append("stopped")
            thread = threading.Thread(target=second)
            thread.start()
            time.sleep(0.4)
            control.set()
            thread.join(3)
        self.assertEqual(ended, ["stopped"])
        self.assertEqual(throttle.active, 0)


class RunControlWatchTests(unittest.TestCase):
    def test_a_checkpoint_looks_at_the_settings(self):
        control = runcontrol.RunControl()
        looked = []
        forget = control.watch(lambda: looked.append(1))
        with mock.patch.object(runcontrol, "WATCH_EVERY", 0.0):
            runcontrol.check(control)
            with runcontrol.bound(control):
                runcontrol.check()  # the thread's own step
            forget()
            runcontrol.check(control)
        self.assertEqual(len(looked), 2)

    def test_the_settings_are_looked_at_most_every_second(self):
        control = runcontrol.RunControl()
        looked = []
        control.watch(lambda: looked.append(1))
        for _ in range(50):
            runcontrol.check(control)
        self.assertEqual(len(looked), 1)

    def test_a_watcher_that_fails_does_not_stop_the_step(self):
        control = runcontrol.RunControl()
        control.watch(lambda: 1 / 0)
        with self.assertLogs("MoukhlijMatExtract", "WARNING"):
            runcontrol.check(control)


from LocalExtraction.tests.test_gui import has_screen  # noqa: E402


@unittest.skipUnless(has_screen(), "the window needs a screen")
class RerunOnChangeTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def settle(self):
        end = time.monotonic() + 0.5
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def test_a_setting_changed_during_a_short_step_makes_it_again_once(self):
        import tkinter as tk
        from LocalExtraction.gui.live import AGAIN, RerunOnChange
        running, made, said = [False], [], []
        live = RerunOnChange(self.root, lambda: running[0], lambda: made.append("again"), say=said.append)
        setting = tk.BooleanVar(self.root, value=True)
        live.watch(setting)
        setting.set(False)  # no step running: nothing to make again
        self.assertFalse(live.finished())
        running[0] = True
        setting.set(True)
        setting.set(False)  # two changes during one step: made again once
        running[0] = False
        self.assertTrue(live.finished())
        self.settle()
        self.assertEqual((made, said), (["again"], [AGAIN]))
        self.assertFalse(live.finished())


if __name__ == "__main__":
    unittest.main()
