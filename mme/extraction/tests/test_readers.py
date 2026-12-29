# mme/extraction/tests/test_readers.py
"""PDFs read at once, each in a program of its own (readers.py): the database is the one a single program writes, a
damaged PDF is said to be damaged, a reader that ends costs its PDF only, and Stop ends the readers. Offline: the PDFs
are made here."""

import io
import logging
import os
import shutil
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

from mme.extraction import filestatus, readers
from mme.extraction.parser import DamagedPDF
from mme.extraction.pdflib import pymupdf
from mme.extraction.pipeline import NaLiXPipeline
from mme.extraction.runcontrol import RunControl, StepStopped
from mme.extraction.tests.test_streamed_save import folder_bytes


def write_pdf(path: str, number: int) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 90), f"Fast sodium conduction in garnet number {number}", fontsize=18)
    page.insert_text((72, 140), "Results and discussion", fontsize=12)
    page.insert_textbox((72, 160, 520, 400), f"The ionic conductivity of Li7La3Zr2O12 is {number + 1}.5 x 10-4 S/cm at 25 °C. "
                        f"The activation energy of Li7La3Zr2O12 is 0.3{number} eV.", fontsize=11)
    document.save(path)
    document.close()


class ReadersTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.pdfs = os.path.join(self.root, "papers")
        os.makedirs(self.pdfs)

    def pdf(self, number: int) -> str:
        path = os.path.join(self.pdfs, f"p{number}.pdf")
        write_pdf(path, number)
        return path

    def test_a_run_with_readers_writes_the_database_of_a_single_program(self):
        for number in range(8):
            self.pdf(number)
        with open(os.path.join(self.pdfs, "page.pdf"), "w", encoding="utf-8") as f:
            f.write("<html>not a PDF</html>")
        folders = {}
        for name, single in (("readers", ""), ("single", "1")):
            out = os.path.join(self.root, name)
            started = []
            with mock.patch.dict(os.environ, {readers.OFF: single}), mock.patch.object(readers, "most", lambda: 2), \
                    mock.patch.object(readers.Reader, "open", autospec=True, side_effect=lambda reader, *a, open=readers.Reader.open:
                                      started.append(reader.process.pid) or open(reader, *a)), redirect_stdout(io.StringIO()):
                self.assertEqual(NaLiXPipeline(self.pdfs, out).execute(max_workers=4), 8)
            self.assertEqual(len(started), 0 if single else 9)
            self.assertLessEqual(len(set(started)), 2)  # as many as the computer can run, used again
            self.assertEqual({row["file"]: row["result"] for row in filestatus.read(out)}["page.pdf"], filestatus.DAMAGED)
            folders[name] = {file: data for file, data in folder_bytes(out).items() if file.endswith((".csv", ".json"))
                             and file not in (*filestatus.RECORDS, "run_manifest.json")}
        self.assertEqual(folders["readers"], folders["single"])
        self.assertIn(b"Li7La3Zr2O12", folders["readers"]["ionic_conductivity.csv"])

    def test_what_a_reader_says_is_said_here_and_a_damaged_pdf_is_damaged(self):
        bad = os.path.join(self.pdfs, "bad.pdf")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("<html>")
        reader = readers.Reader()
        self.addCleanup(reader.close)
        with self.assertRaises(DamagedPDF) as said:
            reader.open(bad)
        self.assertTrue(filestatus.is_damage(said.exception))
        self.assertTrue(filestatus.is_damage(readers._error_of("unreadable", "code=7: no objects found")))
        self.assertFalse(filestatus.is_damage(readers._error_of("failed", "list index out of range")))
        reading = reader.open(self.pdf(3))  # it goes on with the next PDF
        self.assertIn("Fast sodium conduction", reading.first_page)
        self.assertTrue(reader.extract(reading.raw_meta["title"])["materials"])

    def test_a_reader_that_ends_costs_its_pdf_only(self):
        pool = readers.Readers(limit=lambda: 1)
        self.addCleanup(pool.close)
        path = self.pdf(1)
        with self.assertRaises(readers.ReaderEnded), pool.reader() as first:
            first.process.kill()
            first.open(path)
        with pool.reader() as second:
            self.assertIsNot(second, first)
            self.assertIn("garnet number 1", second.open(path).first_page)

    def test_stop_ends_a_reader_at_once_and_a_closed_run_starts_none(self):
        control = RunControl()

        def check():
            if control.is_set():
                raise StepStopped()
        pool = readers.Readers(limit=lambda: 1, check=check)
        with pool.reader() as reader:
            threading.Timer(0.5, control.set).start()
            began = time.monotonic()
            with self.assertRaises(StepStopped):
                reader._answer()  # it has nothing to answer: as a PDF that takes for ever
            self.assertLess(time.monotonic() - began, 5)
        self.assertFalse(reader.running)
        pool.close()
        with self.assertRaises(StepStopped), pool.reader():
            pass

    def test_where_no_reader_can_be_started_the_pdfs_are_read_here(self):
        pool = readers.Readers(limit=lambda: 2)
        with mock.patch.object(readers.sys, "executable", os.path.join(self.root, "no_python")), \
                self.assertLogs(level=logging.WARNING) as said, pool.reader() as reader:
            self.assertIsInstance(reader, readers.Here)
            self.assertIn("garnet number 2", reader.open(self.pdf(2)).first_page)
        self.assertIn("no reader could be started", said.output[0])

    def test_readers_are_for_several_pdfs(self):
        with mock.patch.object(readers, "most", lambda: 4), mock.patch.dict(os.environ, {readers.OFF: ""}):
            self.assertTrue(readers.wanted(8, 4))
            self.assertFalse(readers.wanted(7, 4))
            self.assertFalse(readers.wanted(800, 1))
        with mock.patch.object(readers, "memory_of_the_computer", lambda: 8.0), mock.patch.object(readers.os, "cpu_count", lambda: 8):
            self.assertEqual(readers.most(), 4)
        self.assertGreater(readers.memory_of_the_computer(), 0.5)


if __name__ == "__main__":
    unittest.main()
