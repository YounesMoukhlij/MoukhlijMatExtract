# mme/extraction/tests/test_logline.py
"""The lines of the log: what the messages of the engine become, and how the widget joins those that repeat."""

import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))

from mme.extraction.gui import logline  # noqa: E402
from mme.extraction.tests.test_gui import has_screen  # noqa: E402


def said(message, level="INFO"):
    line = logline.read(message, level)
    text, detail = line.join([line.item]) if line.join is not None else (line.text, line.detail)
    return line.kind, text, detail


class ReadTests(unittest.TestCase):
    def test_the_messages_of_an_extraction(self):
        self.assertEqual(said("Low text density on page 43 of WebScraping/papers/10.1_a.pdf. Triggering OCR..."),
                         (logline.INFO, "Read as an image (OCR)", "10.1_a.pdf · page 43"))
        self.assertEqual(said("Saved 1850 paper(s) to the database so far."),
                         (logline.DONE, "1,850 papers saved in the database so far", ""))
        self.assertEqual(said("Saved 1 paper(s) to the database so far.")[1], "1 paper saved in the database so far")
        self.assertEqual(said("No data extracted from a.pdf (parse/extraction failed).", "WARNING"),
                         (logline.ERROR, "Could not be read  a.pdf", "parse/extraction failed"))
        self.assertEqual(said("Failed a.pdf: ValueError: no page", "ERROR"),
                         (logline.ERROR, "Could not be read  a.pdf", "ValueError: no page"))

    def test_the_messages_of_a_download_and_of_a_search(self):
        self.assertEqual(said("[3/1200] downloaded: 10.1/x via osti"),
                         (logline.DONE, "Downloaded  10.1/x", "via osti · 3 of 1,200"))
        self.assertEqual(said("[4/9] failed: 10.1/x osti: HTTP 503")[0], logline.WARNING)
        self.assertEqual(said("OpenAlex: \"Li's garnet\" -> 1200 found, 12 new"),
                         (logline.INFO, "Li's garnet", "OpenAlex: 12 new of 1,200"))
        self.assertEqual(said("=== [3/711] LLZO conductivity   (new DOIs so far: 230 of 500)"),
                         (logline.HEAD, "LLZO conductivity", "search 3 of 711 · 230 of 500 new DOIs so far"))
        self.assertEqual(said("=== [extra 3/9962] garnet diffusion   (searches done: 154995 of 245479; keyword 9 of 10543; "
                              "new DOIs so far: 230)"),
                         (logline.HEAD, "garnet diffusion", "154,995 of 245,479 searches done · 230 new DOIs so far"))
        self.assertEqual(said("  still asking Crossref, Zenodo   (searches done: 1200 of 2000; keyword 9 of 43; new DOIs so "
                              "far: 230)"),
                         (logline.MINOR, "Still asking the slower sites", "Crossref, Zenodo · 1,200 of 2,000 searches done"))
        self.assertEqual(said("Waiting for the slower sources to end their searches: 40 of 1354 done, left: "
                              "Crossref (1226), Zenodo (88)   (new DOIs so far: 230)"),
                         (logline.INFO, "Keywords done, waiting for the slower sites",
                          "40 of 1,354 searches · left: Crossref (1226), Zenodo (88) · 230 new DOIs so far"))
        self.assertEqual(said("  Crossref: refused (HTTPError: 429) — the watcher asks again later")[0], logline.WARNING)

    def test_a_message_it_does_not_know_is_kept_whole_only_tidied(self):
        self.assertEqual(said("Something new happened."), (logline.INFO, "Something new happened", ""))
        self.assertEqual(said("1 PDF(s) are damaged, 3 file(s) were left"),
                         (logline.INFO, "1 PDF is damaged, 3 files were left", ""))
        long = ("Not asking Unpaywall (it refused; 5 times in a row) for the next 10 minutes. The papers not asked are "
                "left for the end.")
        kind, text, detail = said(long, "WARNING")
        self.assertEqual((kind, text), (logline.WARNING, "Not asking Unpaywall (it refused; 5 times in a row) for the "
                                                         "next 10 minutes"))  # not cut inside the brackets
        self.assertEqual(detail, "The papers not asked are left for the end")
        self.assertIsNone(logline.read("\n"))

    def test_steps_stand_out_and_errors_say_the_error(self):
        self.assertEqual(said("--- Extraction of a into b: 3 new PDF(s)"), (logline.STEP, "Extraction of a into b", "3 new PDFs"))
        self.assertEqual(said("--- Outputs deleted.")[0], logline.INFO)
        failed = "An update failed\nTraceback (most recent call last):\n  File \"x.py\", line 3\nValueError: no page"
        self.assertEqual(said(failed, "ERROR"), (logline.ERROR, "An update failed", "ValueError: no page"))

    def test_pages_are_said_in_ranges(self):
        self.assertEqual(logline.pages(["19", "17", "18", "2", "17"]), "pages 2, 17–19")
        self.assertEqual(logline.pages(["5"]), "page 5")


@unittest.skipUnless(has_screen(), "the window needs a screen")
class LogPaneTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from mme.extraction.gui.logpane import LogPane
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.log = LogPane(self.root, clearable=True)
        self.log.pack()

    def lines(self):
        """What is on the screen, the times, the signs and the words of the kinds left out."""
        self.log._flush()
        return [line.split("\t", 3)[3] for line in self.log.shown().split("\n") if line]

    def ocr(self, page, name="a.pdf"):
        self.log.write(f"Low text density on page {page} of papers/{name}. Triggering OCR...", "INFO")

    def test_the_pages_of_a_pdf_are_one_line_even_with_others_between(self):
        self.ocr(17)
        self.ocr(3, "b.pdf")
        self.assertEqual(self.lines(), ["Read as an image (OCR)   a.pdf · page 17", "Read as an image (OCR)   b.pdf · page 3"])
        self.ocr(18)  # shown already: changed where it stands
        self.ocr(19)
        self.assertEqual(self.lines(), ["Read as an image (OCR)   a.pdf · pages 17–19",
                                        "Read as an image (OCR)   b.pdf · page 3"])
        self.assertFalse(self.log.shown().endswith("\n"))  # no empty row at the end
        self.assertEqual(self.log.contents().count("Low text density"), 4)  # each message is kept in full

    def test_the_count_of_papers_saved_is_one_line_the_last(self):
        self.log.write("Saved 50 paper(s) to the database so far.", "INFO")
        self.lines()
        self.log.write("a line")
        self.log.write("Saved 100 paper(s) to the database so far.", "INFO")
        self.assertEqual(self.lines(), ["a line", "100 papers saved in the database so far"])

    def test_a_new_step_and_a_long_time_start_new_lines(self):
        self.ocr(1)
        self.log.write("--- Extraction of a into b: 1 new PDF(s)")
        self.ocr(2)
        self.assertEqual(len(self.lines()), 3)
        with mock.patch("mme.extraction.gui.logpane.time.monotonic", return_value=time.monotonic() + 3600):
            self.ocr(3)
        self.assertEqual(len(self.lines()), 4)

    def test_a_line_cut_off_the_top_of_a_long_log_is_said_again_at_the_end(self):
        with mock.patch("mme.extraction.gui.logpane._MAX_LOG_LINES", 5):
            self.ocr(1)
            self.lines()
            for n in range(8):
                self.log.write(f"line {n}")
                self.lines()
            self.ocr(2)
            self.assertEqual(self.lines(), [f"line {n}" for n in range(4, 8)] + ["Read as an image (OCR)   a.pdf · pages 1–2"])
        self.assertLessEqual(len([t for t in self.log.text.tag_names() if t.startswith("entry ")]), 1)

    def test_the_defects_of_the_pdfs_are_counted_and_the_copy_holds_everything(self):
        for _ in range(3):
            self.log.write("Could not get FontBBox from font descriptor", logline.PDF_DEFECT)
        self.assertEqual(self.lines(), ["3 small defects in the PDFs worked around   nothing to do"])
        with mock.patch.object(self.log, "clipboard_clear"), mock.patch.object(self.log, "clipboard_append") as copied:
            self.log.copy_button.invoke()  # the clipboard of the person is left alone by this test
        self.assertEqual(copied.call_args[0][0].count("FontBBox"), 3)

    def test_what_a_library_warns_of_a_pdf_is_known_from_its_name(self):
        import logging
        from mme.extraction.gui.window import _ToWindow
        got = []
        handler = _ToWindow(lambda function, *arguments: function(*arguments), lambda *given: got.append(given))
        for name, level in (("pdfminer.pdffont", logging.WARNING), ("pdfminer.pdffont", logging.ERROR), ("root", logging.WARNING)):
            handler.emit(logging.LogRecord(name, level, "f.py", 1, "said", None, None))
        self.assertEqual(got, [("said", logline.PDF_DEFECT, False), ("said", "ERROR", False), ("said", "WARNING", False)])


if __name__ == "__main__":
    unittest.main()
