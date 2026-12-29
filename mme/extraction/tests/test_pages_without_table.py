"""The pages that cannot hold a table are not read for one; every other page is."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction.pdflib import pymupdf as fitz

from mme.extraction import parser as parsing
from mme.extraction.parser import DocumentParser as Parser

TEXT = "The ionic conductivity of the pellet was measured by impedance spectroscopy between 25 and 100 °C in argon."


def _page(doc, text, ruled=False):
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 550, 120), text)
    if ruled:
        for y in (200, 230, 260):
            page.draw_line((50, y), (350, y))
        for x in (50, 200, 350):
            page.draw_line((x, 200), (x, 260))
        for (x, y), word in {(60, 220): "Material", (210, 220): "Ea (eV)", (60, 250): "LLZO", (210, 250): "0.36"}.items():
            page.insert_text((x, y), word)
    return page


class PagesWithoutTable(unittest.TestCase):
    def test_only_a_page_with_nothing_drawn_and_no_caption_is_passed_over(self):
        doc = fitz.open()
        self.assertFalse(Parser._can_hold_a_table(_page(doc, TEXT)))
        self.assertTrue(Parser._can_hold_a_table(_page(doc, TEXT, ruled=True)))
        self.assertTrue(Parser._can_hold_a_table(_page(doc, "Table 1 Ionic conductivities")))
        self.assertTrue(Parser._can_hold_a_table(_page(doc, "T able 1 Ionic conductivities")))

    def test_the_table_of_a_paper_is_found_and_the_plain_pages_not_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "paper.pdf"
            doc = fitz.open()
            for ruled in (False, True, False):
                _page(doc, TEXT, ruled)
            doc.save(path)
            doc.close()
            with mock.patch.object(parsing, "caption_tables", return_value=[]) as read:
                _, blocks, _ = Parser(str(path)).parse()
        tables = [b for b in blocks if b["type"] == "Table"]
        self.assertEqual([(t["page"], t["rows"]) for t in tables], [(2, [{"Material": "LLZO", "Ea (eV)": "0.36"}])])
        self.assertEqual(read.call_count, 1)


if __name__ == "__main__":
    unittest.main()
