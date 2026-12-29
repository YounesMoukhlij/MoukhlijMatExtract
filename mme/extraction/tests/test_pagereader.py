# mme/extraction/tests/test_pagereader.py
"""The faster reading of a page's drawings gives the objects pdfminer's own reading gives, on every way of writing them."""

import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import pdfplumber
from pdfminer.pdfinterp import PDFPageInterpreter

from mme.extraction import pagereader
from mme.extraction.pdflib import pymupdf as fitz


def _objects(kind, sample: bytes):
    """The objects of the sample. (pdfminer names an inline image after its place in memory, new each time.)"""
    return [(name, re.sub(r"(?<='name': ')\d+|(?<=LTFigure\()\d+|(?<=LTImage\()\d+", "", said)) for name, said in pagereader._read(kind, sample)]


class SamePageTest(unittest.TestCase):
    def same(self, sample: bytes):
        here, there = _objects(pagereader._Interpreter, sample), _objects(PDFPageInterpreter, sample)
        self.assertEqual(here, there)
        return here

    def test_the_reader_suits_the_pdfminer_installed(self):
        self.assertTrue(pagereader.usable())

    def test_wherever_the_buffer_is_cut(self):
        sample = pagereader._SAMPLE
        expected = pagereader._read(PDFPageInterpreter, sample)
        for size in (1, 2, 3, 5, 7, 11, 64):
            with mock.patch.object(pagereader._Parser, "BUFSIZ", size):
                self.assertEqual(pagereader._read(pagereader._Interpreter, sample), expected, f"{size} bytes at a time")

    def test_wherever_the_streams_of_the_page_are_cut(self):
        # A page's instructions may come in several streams, cut between two words.
        sample = b"q 1 0 0 1 3 4 cm 10 10 m 20.5 30 l S Q 5 5 40 40 re f 1 1 m 2 2 l S " * 5
        for length in range(len(sample) // 5):
            self.same(sample[length:] + b" " * 200)

    def test_what_is_not_plain_numbers(self):
        for sample in (
            b"[1 2] 0 d 0 0 m 5 5 l S",
            b"/GS0 gs 0 0 m 5 5 l S",
            b"BI /W 2 /H 2 /BPC 8 /CS /G ID 1 1 m 9 9 l S\nEI 0 0 m 5 5 l S",
            b"/P <</A [1 2 m] /B (3 3 l)>> BDC 0 0 m 5 5 l S EMC",
            b"(1 1 m 2 2 l S) 0 0 m 5 5 l S",
            b"<31203120> 0 0 m 5 5 l S",
            b"true 0 0 m false 5 5 l null S",
            b"% 9 9 m\n0 0 m % 8 8 l\r5 5 l S",
        ):
            self.same(sample + b" " * 200)

    def test_numbers_written_strangely(self):
        for sample in (b"1. .5 m +3 -.25 l S", b"1 2 3 4 5 m 6 6 l S", b"1 m 6 6 l S", b"--5 3 m 6 6 l S", b"1e3 2 m 6 6 l S",
                       b"1.2.3 4 m 6 6 l S", b"4 4 mm 1 1 m 6 6 l S", b"1 1 m 6 6 lS 7 7 l S", b"00012 0.00000 m 6 6 l S",
                       b"123456789012345678901 1 m 6 6 l S", b"- 3 m 6 6 l S", b". 3 m 6 6 l S", b"1 1 m 6 6 l S"):
            try:
                there = pagereader._read(PDFPageInterpreter, sample + b" " * 200)
            except Exception as error:
                with self.assertRaises(type(error), msg=sample):
                    pagereader._read(pagereader._Interpreter, sample + b" " * 200)
            else:
                self.assertEqual(pagereader._read(pagereader._Interpreter, sample + b" " * 200), there, sample)

    def test_an_empty_page(self):
        self.assertEqual(self.same(b" " * 300), [])

    def test_a_long_row_of_numbers_without_an_operator(self):
        started = time.perf_counter()
        self.same(b"1234567 " * 20_000 + b"0 0 m 5 5 l S")
        self.assertLess(time.perf_counter() - started, 10)


class PreparedPageTest(unittest.TestCase):
    """The same through pdfplumber, on a page with text, a ruled table, a figure, and a drawing within the page."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.path = Path(cls.folder.name) / "page.pdf"
        figure = fitz.open()
        drawn = figure.new_page(width=200, height=200)
        drawn.draw_line((10, 10), (190, 150), color=(1, 0, 0))
        drawn.insert_text((20, 100), "within")
        document = fitz.open()
        page = document.new_page()
        for row in range(4):
            page.draw_line((100, 100 + 20 * row), (300, 100 + 20 * row))
            for column in range(2):
                if row < 3:
                    page.insert_text((105 + 100 * column, 115 + 20 * row), f"r{row}c{column}")
        for x in (100, 200, 300):
            page.draw_line((x, 100), (x, 160))
        page.draw_bezier((50, 400), (80, 300), (120, 500), (200, 400), color=(0, 0, 1), fill=(0, 1, 0))
        page.draw_circle((300, 500), 40)
        page.show_pdf_page(fitz.Rect(300, 600, 500, 800), figure, 0)
        document.save(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def read(self, prepared: bool):
        with pdfplumber.open(self.path) as pdf:
            page = pdf.pages[0]
            if prepared:
                pagereader.prepare(page)
                self.was_read = hasattr(page, "_layout")
            return {kind: [repr(item) for item in items] for kind, items in page.objects.items()}, [
                table.extract() for table in page.find_tables()]

    def test_the_same_objects_and_tables(self):
        objects, tables = self.read(prepared=True)
        self.assertTrue(self.was_read)
        self.assertEqual((objects, tables), self.read(prepared=False))
        self.assertTrue({"char", "line", "curve"} <= set(objects))
        self.assertEqual(tables, [[["r0c0", "r0c1"], ["r1c0", "r1c1"], ["r2c0", "r2c1"]]])

    def test_a_page_it_fails_on_is_read_the_ordinary_way(self):
        with mock.patch.object(pagereader._Parser, "_run", side_effect=ValueError("no")):
            objects, tables = self.read(prepared=True)
        self.assertFalse(self.was_read)
        self.assertEqual((objects, tables), self.read(prepared=False))

    def test_a_pdfminer_it_does_not_suit_is_used_as_it_is(self):
        pagereader.usable.cache_clear()
        self.addCleanup(pagereader.usable.cache_clear)
        with mock.patch.object(pagereader._Interpreter, "execute", side_effect=AttributeError("curpath")):
            self.assertFalse(pagereader.usable())
            self.read(prepared=True)
        self.assertFalse(self.was_read)


if __name__ == "__main__":
    unittest.main()
