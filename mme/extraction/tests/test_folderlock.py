# mme/extraction/tests/test_folderlock.py
"""One program at a time writes a results folder: two that save into the same one lose no paper."""

import csv
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

from mme.extraction import folderlock, runcontrol
from mme.extraction.exporter import StrictExporter
from mme.extraction.folderlock import FolderBusy, busy, hold
from mme.extraction.pipeline import NaLiXPipeline

ROOT = Path(__file__).resolve().parents[3]
SAVES = """
import sys
from mme.extraction.exporter import StrictExporter
from mme.extraction.models import ExtractedField, PaperData
name, folder = sys.argv[1:]
print("ready", flush=True); sys.stdin.readline()
for n in range(6):
    paper = f"{name}{n}.pdf"
    said = {key: ExtractedField(value, value, 1.0, "1", "Metadata", value, "Metadata")
            for key, value in (("title", f"The paper {name}{n}"), ("doi", f"10.1/{name}{n}"))}
    empty = {key: {} for key in ("electrochemical", "thermodynamic", "mechanical", "structural", "electronic", "thermal",
                                 "spectroscopy", "dft", "aimd", "ml", "synthesis", "characterization", "battery_perf", "interfaces")}
    StrictExporter(folder).export([PaperData(filename=paper, metadata=said, materials=[], **empty)], excel=False)
"""
HOLDS = """
import sys
from mme.extraction.folderlock import hold
with hold(sys.argv[1]):
    print("held", flush=True)
    sys.stdin.readline()
"""


def program(code, *arguments):
    return subprocess.Popen([sys.executable, "-c", code, *arguments], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                            cwd=ROOT)


class FolderLockTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def other_program(self):
        other = program(HOLDS, self.folder)
        self.addCleanup(lambda: (other.kill(), other.wait(), other.stdin.close(), other.stdout.close()))
        self.assertEqual(other.stdout.readline().strip(), "held")
        return other

    def test_two_programs_that_save_into_one_folder_lose_no_paper(self):
        both = [program(SAVES, name, self.folder) for name in ("a", "b")]
        for one in both:
            self.assertEqual(one.stdout.readline().strip(), "ready")
        for one in both:
            one.stdin.write("\n")
            one.stdin.flush()
        for one in both:
            one.communicate(timeout=120)
            self.assertEqual(one.returncode, 0)
        with open(os.path.join(self.folder, "papers.csv"), encoding="utf-8-sig", newline="") as f:
            self.assertEqual([row["paper_id"] for row in csv.DictReader(f)], [f"{n}{i}.pdf" for n in "ab" for i in range(6)])
        self.assertEqual([name for name in os.listdir(self.folder) if name.endswith(".part")], [])

    def test_a_folder_held_by_another_program_is_said_and_waited_for(self):
        other = self.other_program()
        self.assertTrue(busy(self.folder))
        with self.assertRaisesRegex(FolderBusy, f"process {other.pid}"):
            with hold(self.folder, wait=False):
                pass
        Path(self.folder, "papers.csv").write_text("paper_id\nx.pdf\n")
        with self.assertRaises(FolderBusy):  # not moved from under the one that writes it
            StrictExporter.archive(self.folder)
        threading.Timer(0.5, lambda: (other.stdin.write("\n"), other.stdin.flush())).start()
        with self.assertLogs(level="INFO") as said:
            with hold(self.folder):
                self.assertIsNone(other.wait(timeout=0.01) if other.poll() is None else None)
        self.assertIn("waits until it is done", said.output[0])
        self.assertFalse(busy(self.folder))

    def test_a_program_that_ends_without_letting_go_leaves_the_folder_free(self):
        other = self.other_program()
        other.kill()
        other.wait()
        with hold(self.folder, wait=False):
            pass

    def test_stop_ends_the_wait_of_an_extraction_and_nothing_is_read(self):
        self.other_program()
        control = runcontrol.RunControl()
        threading.Timer(0.4, control.set).start()
        began = time.monotonic()
        self.assertEqual(NaLiXPipeline(self.folder, self.folder).execute(stop_event=control), 0)
        self.assertLess(time.monotonic() - began, 10)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "papers.csv")))

    def test_a_save_within_a_run_and_another_thread(self):
        with hold(self.folder):
            with hold(self.folder, wait=False):  # the save of a run that holds the folder
                pass
            found = []
            thread = threading.Thread(target=lambda: found.append(busy(self.folder)))
            thread.start()
            thread.join()
            self.assertEqual(found, [True])  # another step of the same program waits too
        self.assertFalse(busy(self.folder))

    def test_a_folder_that_cannot_be_locked_is_used_without(self):
        with unittest.mock.patch.object(folderlock, "_open", return_value=None):
            with hold(self.folder):
                pass


if __name__ == "__main__":
    unittest.main()
