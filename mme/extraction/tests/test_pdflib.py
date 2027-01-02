# mme/extraction/tests/test_pdflib.py
"""PyMuPDF is loaded without onnxruntime (pdflib.py), wherever the program loads it."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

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
