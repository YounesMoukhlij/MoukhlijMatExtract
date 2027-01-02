# mme/extraction/tests/test_pdflib.py
"""PyMuPDF is loaded without onnxruntime (pdflib.py), wherever the program loads it; and what makes a PDF no PDF to read."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mme.extraction import pdflib

PACKAGE = Path(__file__).resolve().parents[2]


class PdfLibraryTests(unittest.TestCase):
    def test_reading_pdfs_does_not_load_onnxruntime(self):
        script = ("import sys, mme.extraction.parser, mme.extraction.ocr\n"
                  "print([name for name in sys.modules if name.startswith('onnxruntime')], 'pymupdf' in sys.modules)")
        done = subprocess.run([sys.executable, "-c", script], cwd=PACKAGE.parent, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.stdout.strip().splitlines()[-1:], ["[] True"], done.stderr[-800:])

    def test_no_file_loads_pymupdf_by_itself(self):
        alone = re.compile(r"^\s*(?:import (?:pymupdf|fitz)\b|from (?:pymupdf|fitz)\b)", re.M)
        found = [str(path.relative_to(PACKAGE)) for path in PACKAGE.rglob("*.py")
                 if path.name != "pdflib.py" and alone.search(path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [])


def written(pages: int) -> bytes:
    """A PDF as many publishers' programs write it: every page listed first, and what they show after."""
    shows = [f"BT /F1 12 Tf 72 700 Td (Page {n + 1}) Tj ET".encode() for n in range(pages)]
    objects = [b"<</Type/Catalog/Pages 2 0 R>>",
               b"<</Type/Pages/Count %d/Kids[%s]>>" % (pages, b" ".join(b"%d 0 R" % (4 + n) for n in range(pages))),
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    objects += [b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 3 0 R>>>>/Contents %d 0 R>>"
                % (4 + pages + n) for n in range(pages)]
    objects += [b"<</Length %d>>stream\n%s\nendstream" % (len(show), show) for show in shows]
    data, places = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        places.append(len(data))
        data += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    return data + b"xref\n0 %d\n0000000000 65535 f \n%strailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1, table, len(objects) + 1, len(data))


class DamageTests(unittest.TestCase):
    def damage(self, data: bytes) -> str:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "paper.pdf")
            path.write_bytes(data)
            return pdflib.damage_of(str(path))

    def test_a_whole_pdf_is_not_damaged_nor_is_a_blank_page(self):
        self.assertEqual(self.damage(written(4)), "")
        document = pdflib.pymupdf.open()
        document.new_page().insert_text((72, 72), "text")
        document.new_page()
        self.assertEqual(self.damage(document.tobytes()), "")

    def test_one_cut_short_that_still_lists_all_its_pages_is(self):
        """PyMuPDF repairs it: four pages, the last ones blank. Its first page made a paper of the database, in full."""
        whole = written(4)
        cut = whole[:whole.index(b"(Page 3)")]
        self.assertEqual(pdflib.pymupdf.open(stream=cut, filetype="pdf").page_count, 4)
        self.assertRegex(self.damage(cut), r"^page [34] of 4 is missing: the file is cut short$")

    def test_one_that_asks_for_a_password_is_and_one_that_only_forbids_printing_is_not(self):
        document = pdflib.pymupdf.open(stream=written(2), filetype="pdf")
        aes = pdflib.pymupdf.PDF_ENCRYPT_AES_256
        self.assertEqual(self.damage(document.tobytes(encryption=aes, user_pw="secret", owner_pw="owner")), pdflib.PASSWORD)
        self.assertEqual(self.damage(document.tobytes(encryption=aes, owner_pw="owner", permissions=0)), "")


class QuietTests(unittest.TestCase):
    def test_a_damaged_pdf_fills_no_terminal(self):
        """PyMuPDF wrote its own errors there: 41 lines for one article cut short."""
        code = ("from mme.extraction.pdflib import pymupdf, damage_of\nimport os, tempfile\n"
                "d = pymupdf.open(); [d.new_page().insert_text((72, 72), 'text') for _ in range(5)]; data = d.tobytes()\n"
                "path = os.path.join(tempfile.mkdtemp(), 'cut.pdf'); open(path, 'wb').write(data[:len(data) * 2 // 3])\n"
                "print('said:', damage_of(path))")
        done = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=PACKAGE.parent, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("MuPDF", done.stdout + done.stderr)
        self.assertTrue(done.stdout.startswith("said:"), done.stdout)


if __name__ == "__main__":
    unittest.main()
