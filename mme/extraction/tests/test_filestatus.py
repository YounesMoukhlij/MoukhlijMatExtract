# mme/extraction/tests/test_filestatus.py
"""extraction_status.csv: every PDF of a run gets a line — extracted, no data, damaged, failed, a copy — with what to
do; the damaged ones come first; a later run keeps the lines of the PDFs it skips and says which PDFs are gone.
Offline: the PDFs are made here."""

import io
import logging
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from mme.extraction.pdflib import pymupdf

from mme.extraction import filestatus, safefile
from mme.extraction.parser import DamagedPDF
from mme.extraction.pipeline import NaLiXPipeline
from mme.extraction.tests.test_append import make_pdf


def make_text_pdf(path: str, text: str) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text, fontsize=10)
    document.save(path)


class ExtractionStatusTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.pdfs, self.out = os.path.join(self.root, "papers"), os.path.join(self.root, "out")
        os.makedirs(self.pdfs)

    def run_pipeline(self) -> int:
        with redirect_stdout(io.StringIO()), self.assertLogs(level="INFO") as said:
            added = NaLiXPipeline(self.pdfs, self.out).execute(max_workers=1)
        self.said = "\n".join(said.output)
        return added

    def rows(self):
        return filestatus.read(self.out)

    def test_no_pdf_is_read_for_a_folder_that_cannot_be_written(self):
        make_pdf(os.path.join(self.pdfs, "good.pdf"), "Lithium argyrodite conduction")
        pipeline = NaLiXPipeline(self.pdfs, self.out)
        with mock.patch.object(safefile, "try_writing", side_effect=PermissionError(13, "Permission denied", self.out)), \
                mock.patch.object(pipeline, "_execute") as read, self.assertRaises(PermissionError):
            pipeline.execute()
        read.assert_not_called()

    def test_every_pdf_gets_its_line_and_the_damaged_come_first(self):
        make_pdf(os.path.join(self.pdfs, "good.pdf"), "Lithium argyrodite conduction")
        shutil.copy(os.path.join(self.pdfs, "good.pdf"), os.path.join(self.pdfs, "good_2.pdf"))
        make_text_pdf(os.path.join(self.pdfs, "empty.pdf"),
                      "A history of the battery\n\nThis essay tells how the first cells were built, and by whom.")
        with open(os.path.join(self.pdfs, "broken.pdf"), "w", encoding="utf-8") as f:
            f.write("<html>An error page saved as a PDF</html>")
        self.assertEqual(self.run_pipeline(), 2)
        rows = self.rows()
        self.assertEqual([row["file"] for row in rows], ["broken.pdf", "empty.pdf", "good.pdf", "good_2.pdf"])
        by_file = {row["file"]: row for row in rows}
        broken = by_file["broken.pdf"]
        self.assertEqual(broken["result"], filestatus.DAMAGED)
        self.assertIn("it is not a PDF", broken["why"])
        self.assertIn("put a good copy in its place", broken["what_to_do"])
        self.assertEqual(broken["path"], os.path.abspath(os.path.join(self.pdfs, "broken.pdf")))
        self.assertEqual((by_file["empty.pdf"]["result"], by_file["empty.pdf"]["values"]), (filestatus.NO_DATA, "0"))
        good = by_file["good.pdf"]
        self.assertEqual(good["result"], filestatus.EXTRACTED)
        self.assertGreater(int(good["values"]), 0)
        self.assertEqual(by_file["good_2.pdf"]["result"], filestatus.COPY)
        self.assertIn("the same file as good.pdf", by_file["good_2.pdf"]["why"])
        self.assertEqual({row["pdf_in_folder"] for row in rows}, {"yes"})
        self.assertIn("1 damaged, 1 no data, 1 extracted, 1 copy", self.said)
        self.assertIn("1 PDF(s) are damaged", self.said)

        # The damaged PDF is deleted: the next run keeps every line, the deleted one marked as gone and last.
        os.remove(os.path.join(self.pdfs, "broken.pdf"))
        self.assertEqual(self.run_pipeline(), 0)
        rows = self.rows()
        self.assertEqual(rows[-1]["file"], "broken.pdf")
        self.assertEqual((rows[-1]["result"], rows[-1]["pdf_in_folder"]), (filestatus.DAMAGED, "no"))
        self.assertIn("downloaded again", rows[-1]["what_to_do"])
        self.assertEqual({row["file"]: row["result"] for row in rows[:-1]},
                         {"empty.pdf": filestatus.NO_DATA, "good.pdf": filestatus.EXTRACTED, "good_2.pdf": filestatus.COPY})

        # A good copy put in its place: read, and its line says so.
        make_pdf(os.path.join(self.pdfs, "broken.pdf"), "Sodium conductors", formula="Na3PS4", doi="10.1234/two.2024")
        self.assertEqual(self.run_pipeline(), 1)
        line = {row["file"]: row for row in self.rows()}["broken.pdf"]
        self.assertEqual((line["result"], line["pdf_in_folder"]), (filestatus.EXTRACTED, "yes"))

    def test_a_database_from_before_gets_lines_for_its_papers(self):
        make_pdf(os.path.join(self.pdfs, "old.pdf"), "Lithium argyrodite conduction")
        self.run_pipeline()
        os.remove(filestatus.path_of(self.out))  # a database written before the file existed
        self.run_pipeline()
        (line,) = self.rows()
        self.assertEqual((line["file"], line["result"]), ("old.pdf", filestatus.EXTRACTED))
        self.assertIn("earlier run", line["why"])

    def test_a_run_with_nothing_new_leaves_the_file_as_it_was(self):
        """The later steps go by the dates of the database's files: a file written again unchanged would run them again."""
        make_pdf(os.path.join(self.pdfs, "one.pdf"), "Lithium argyrodite conduction")
        self.run_pipeline()
        os.utime(filestatus.path_of(self.out), (1_000_000_000, 1_000_000_000))
        self.run_pipeline()
        self.assertEqual(os.stat(filestatus.path_of(self.out)).st_mtime, 1_000_000_000)

    def test_a_file_the_computer_does_not_open_stops_nothing(self):
        """Once: one PDF held by another program, or a folder named like a PDF, and no paper of the folder was read."""
        for name, title in (("good.pdf", "Lithium argyrodite conduction"), ("held.pdf", "Sodium ion transport in a glass")):
            make_pdf(os.path.join(self.pdfs, name), title)
        os.makedirs(os.path.join(self.pdfs, "a folder.pdf"))
        real = open

        def refused(path, *args, **kwargs):
            if str(path).endswith("held.pdf"):
                raise PermissionError(13, "Permission denied", str(path))
            return real(path, *args, **kwargs)
        with mock.patch("builtins.open", refused):
            self.assertEqual(self.run_pipeline(), 1)
        held = {row["file"]: row for row in self.rows()}["held.pdf"]
        self.assertEqual(held["result"], filestatus.FAILED)  # not damaged: the web part deletes those
        self.assertIn("could not be opened (Permission denied)", held["why"])
        self.assertEqual(len(self.rows()), 2)  # the folder is no PDF
        self.assertEqual(self.run_pipeline(), 1)  # free again: read
        with mock.patch("builtins.open", refused):
            self.assertEqual(self.run_pipeline(), 0)  # held again: its values are in the database, it is not failed
        self.assertIn("Already extracted: held.pdf (the file cannot be opened now: Permission denied)", self.said)
        self.assertEqual({row["result"] for row in self.rows()}, {filestatus.EXTRACTED})

    def test_a_pdf_that_asks_for_a_password_says_so(self):
        """It was a failure of the program: “'NoneType' object has no attribute 'get'”."""
        make_pdf(os.path.join(self.root, "open.pdf"), "Lithium argyrodite conduction")
        with pymupdf.open(os.path.join(self.root, "open.pdf")) as document:
            document.save(os.path.join(self.pdfs, "locked.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
        self.assertEqual(self.run_pipeline(), 0)
        self.assertEqual([(row["result"], row["why"]) for row in self.rows()],
                         [(filestatus.DAMAGED, "it is protected by a password — open it with its password and save a copy without one")])
        self.assertIn("No data extracted from locked.pdf (the file cannot be read)", self.said)

    def test_a_folder_without_a_pdf_says_so(self):
        """A folder named like a PDF is none: “All 0 PDF(s) in the folder are already extracted” was said of it."""
        os.makedirs(os.path.join(self.pdfs, "a folder.pdf"))
        self.assertEqual(self.run_pipeline(), 0)
        self.assertIn(f"No PDFs found in {self.pdfs}", self.said)

    def test_damage_is_told_from_a_failure_of_the_program(self):
        self.assertTrue(filestatus.is_damage(DamagedPDF("cut short")))
        self.assertFalse(filestatus.is_damage(KeyError("a bug")))
        status = filestatus.ExtractionStatus(self.out, self.pdfs)
        self.assertEqual(status.failed("a.pdf", os.path.join(self.pdfs, "a.pdf"), KeyError("x")), filestatus.FAILED)
        self.assertEqual(status.failed("b.pdf", os.path.join(self.pdfs, "b.pdf"), DamagedPDF("cut short")),
                         filestatus.DAMAGED)
        self.assertEqual(status.rows["b.pdf"]["why"], "cut short")
        reader_error = type("FileDataError", (RuntimeError,), {"__module__": "pymupdf"})("broken xref")
        self.assertEqual(status.failed("c.pdf", os.path.join(self.pdfs, "c.pdf"), reader_error), filestatus.DAMAGED)
        self.assertIn("damaged or incomplete", status.rows["c.pdf"]["why"])


if __name__ == "__main__":
    logging.disable(logging.NOTSET)
    unittest.main()
