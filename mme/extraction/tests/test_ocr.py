# mme/extraction/tests/test_ocr.py
"""Scanned pages on a computer without the program Tesseract: the one inside PyMuPDF reads them, column by column."""

import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pytesseract

from mme.extraction import extras, ocr
from mme.extraction.pdflib import pymupdf

LEFT = ["The bulk conductivity of the sintered", "garnet pellet reaches 0.45 mS/cm at", "room temperature after annealing in",
        "oxygen for twelve hours, and this is", "the highest value of the whole series", "of samples we prepared in this work."]
RIGHT = ["Its activation energy is 0.31 eV from", "the slope of the line between 25 and", "100 degrees, lower than the value of",
         "the undoped sample of the same series", "which was measured in the same cell", "with blocking electrodes of gold."]


def _tessdata() -> str:
    """The English data of the Tesseract of this computer; "" when it has none."""
    try:
        folder = pymupdf.get_tessdata()
    except Exception:
        return ""
    return folder if folder and (Path(folder) / "eng.traineddata").is_file() else ""


def _page(two_columns: bool, dpi: int = ocr._OCR_DPI) -> np.ndarray:
    """A page as the preparation gives it: black on white. A title across it, then one column or two."""
    page = pymupdf.open().new_page(width=595, height=842)
    page.insert_text((60, 80), "Lithium ion transport in a garnet electrolyte prepared from oxides", fontsize=15)
    for index, (left, right) in enumerate(zip(LEFT, RIGHT)):
        if two_columns:
            page.insert_text((60, 130 + 15 * index), left, fontsize=11)
            page.insert_text((320, 130 + 15 * index), right, fontsize=11)
        else:
            page.insert_text((60, 130 + 15 * index), left + " " + right, fontsize=11)
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    grey = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
    return np.where(grey < 140, 0, 255).astype(np.uint8)


class ReadingOrderTests(unittest.TestCase):
    def test_two_columns_are_read_one_after_the_other(self):
        image = _page(two_columns=True)
        height, width = image.shape
        title, left, right = ocr._in_reading_order(image)
        self.assertEqual((title[2], title[3]), (0, width))           # the title, across the page
        self.assertEqual((left[:2], left[2]), (right[:2], 0))        # side by side
        self.assertEqual((left[3], right[3]), (right[2], width))
        self.assertTrue(0.45 * width < left[3] < 0.54 * width, left[3] / width)
        self.assertEqual((title[0], right[1]), (0, height))          # nothing of the page is left out

    def test_one_column_is_not_cut(self):
        image = _page(two_columns=False)
        self.assertEqual(ocr._in_reading_order(image), [(0, image.shape[0], 0, image.shape[1])])

    def test_a_white_or_a_tiny_page_is_one_part(self):
        for shape in ((4400, 3300), (40, 40)):
            self.assertEqual(ocr._in_reading_order(np.full(shape, 255, np.uint8)), [(0, shape[0], 0, shape[1])])


class WithoutTesseractTests(unittest.TestCase):
    @unittest.skipUnless(_tessdata(), "no English data of Tesseract on this computer")
    def test_the_one_inside_pymupdf_reads_the_page(self):
        with mock.patch.object(extras, "ocr_data", return_value=Path(_tessdata())), \
                mock.patch.object(pytesseract, "image_to_string", side_effect=pytesseract.TesseractNotFoundError):
            text = " ".join(ocr._recognised(_page(two_columns=True)).split())
        self.assertIn("conductivity of the sintered garnet pellet reaches 0.45 mS/cm at room temperature", text)
        self.assertIn("activation energy is 0.31 eV from the slope of the line", text)
        self.assertLess(text.index("0.45"), text.index("0.31"))

    def test_a_poster_is_read_at_a_size_the_memory_holds(self):
        sizes = []
        for paper in ("a4", "a3", "a0"):
            width, height = pymupdf.paper_size(paper)
            document = pymupdf.open()
            page = document.new_page(width=width, height=height)
            with mock.patch.object(ocr.ImagePreprocessor, "process", side_effect=lambda pix: sizes.append((pix.width, pix.height))):
                with mock.patch.object(ocr, "_recognised", return_value=""):
                    self.assertEqual(ocr.run_ocr(page), "NONE")
        self.assertEqual(sizes[0][0], round(pymupdf.paper_size("a4")[0] / 72 * 400))  # as before, up to A3
        self.assertGreater(sizes[1][0], 4600)
        self.assertLess(sizes[2][0] * sizes[2][1], 33e6)

    def test_its_data_missing_offline_leaves_the_page_without_text(self):
        page = pymupdf.open().new_page(width=200, height=200)
        with mock.patch.object(extras, "ocr_data", return_value=None), \
                mock.patch.object(extras, "fetch_ocr_data", side_effect=extras.NotFetched("What reads scanned pages could not …")), \
                mock.patch.object(pytesseract, "image_to_string", side_effect=pytesseract.TesseractNotFoundError), \
                self.assertLogs(level="WARNING") as said:
            self.assertEqual(ocr.run_ocr(page), "NONE")
        self.assertIn("What reads scanned pages could not", said.output[0])


if __name__ == "__main__":
    unittest.main()
