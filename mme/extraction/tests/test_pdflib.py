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


if __name__ == "__main__":
    unittest.main()
