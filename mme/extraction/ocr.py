# mme/extraction/ocr.py

import logging
import math
import os
import sys
from typing import List, Tuple

import cv2
import numpy as np
import pytesseract
from PIL import Image

from . import extras
from .normalizer import normalize_scientific_text
from .pdflib import pymupdf as fitz

# 400 DPI (up from 300) gives small sub/superscript glyphs (e.g. "10−3", "Li+") enough pixel
# height for Tesseract's LSTM engine to resolve, at the cost of slower rendering.
_OCR_DPI = 400
# The points of the largest picture read, those of an A3 page at _OCR_DPI. A poster (A0) would take 250 million of them,
# gigabytes of memory and minutes: a larger page is read at fewer points an inch.
_MOST_POINTS = 32e6


def _configure_tesseract_cmd() -> None:
    """Unlike Homebrew (macOS) or apt (Linux), the official Windows Tesseract installer does not
    reliably add tesseract.exe to PATH, so pytesseract can't find it out of the box there. Honor
    an explicit TESSERACT_CMD env var on any platform, and fall back to Windows' default install
    location if present. A no-op on macOS/Linux when tesseract is already on PATH."""
    override = os.environ.get("TESSERACT_CMD")
    if override:
        pytesseract.pytesseract.tesseract_cmd = override
        return
    if sys.platform.startswith("win"):
        for default_path in (
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ):
            if os.path.isfile(default_path):
                pytesseract.pytesseract.tesseract_cmd = default_path
                return


_configure_tesseract_cmd()


class ImagePreprocessor:
    """Handles OpenCV image enhancements to maximize OCR accuracy on scanned scientific papers."""

    @staticmethod
    def process(pixmap: fitz.Pixmap) -> np.ndarray:
        # 1. Convert PyMuPDF Pixmap to OpenCV image array via PNG bytes
        img_bytes = pixmap.tobytes("png")
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        # 2. Convert to Grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # 3. Denoising (Removes grain/noise from older scanned papers)
        denoised = cv2.fastNlMeansDenoising(gray, h=30)

        # 4. Mild unsharp mask: sharpens fine strokes (subscripts/superscripts/Greek letters)
        # that denoising can soften, without amplifying background grain.
        blurred = cv2.GaussianBlur(denoised, (0, 0), sigmaX=3)
        sharpened = cv2.addWeighted(denoised, 1.5, blurred, -0.5, 0)

        # 5. Adaptive Thresholding (Handles uneven lighting/shadows in scanned pages)
        # Binarizes the image: text becomes perfectly black, background perfectly white
        thresh = cv2.adaptiveThreshold(
            sharpened, 255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY, 15, 4
        )

        return thresh


_CELL = 8  # pixels: half a millimetre at _OCR_DPI, enough to see the white between two columns


def _in_reading_order(image: np.ndarray) -> List[Tuple[int, int, int, int]]:
    """The parts of a page (top, bottom, left, right), in the order a person reads them: where the page is in two columns,
    the left one then the right one. Each stretch of the page has its own gap between columns: a figure is not cut where
    the text is."""
    height, width = image.shape
    rows, columns = height // _CELL, width // _CELL
    cells = image[:rows * _CELL, :columns * _CELL].reshape(rows, _CELL, columns, _CELL)
    ink = (cells < 128).mean(axis=(1, 3)) > 0.04
    gap = max(2, round(0.012 * columns))  # 2.5 mm on an A4 page: more than between two words
    least = max(5, round(0.04 * rows))    # four lines of text: in fewer, the spaces between words can be in line
    left, right = np.maximum.accumulate(ink, axis=1), np.maximum.accumulate(ink[:, ::-1], axis=1)[:, ::-1]
    gaps = []  # (x, whether each row has nothing there, whether it has something on both sides)
    for x in range(int(0.3 * columns), int(0.7 * columns) - gap):
        crossed = ink[:, x:x + gap].any(axis=1)
        gaps.append((x, ~crossed, ~crossed & left[:, x - 1] & right[:, x + gap]))

    def parts(top: int, bottom: int) -> List[Tuple[int, int, int, int]]:
        longest, start, end, at, until = 0, 0, 0, 0, 0
        for x, free, both in gaps:
            edges = np.flatnonzero(np.diff(np.concatenate(([0], free[top:bottom].view(np.int8), [0]))))
            for first, last in zip(edges[::2], edges[1::2]):
                if last - first >= least:
                    lines = int(both[top + first:top + last].sum())  # not the white of the page
                    if lines > longest:
                        longest, start, end, at, until = lines, top + int(first), top + int(last), x, x
                    elif lines == longest and x == until + 1 and (top + first, top + last) == (start, end):
                        until = x  # as good: the cut is in the middle of the gap, not against the left column
        if longest < least / 2:
            return [(top, bottom, 0, columns)] if bottom > top else []
        cut = (at + until + gap) // 2
        return [*parts(top, start), (start, end, 0, cut), (start, end, cut, columns), *parts(end, bottom)]

    return [(top * _CELL, height if bottom == rows else bottom * _CELL, first * _CELL, width if last == columns else last * _CELL)
            for top, bottom, first, last in parts(0, rows)]


def _inside_pymupdf(image: np.ndarray) -> str:
    """The text of the picture, read by the Tesseract that PyMuPDF holds: a computer without the program Tesseract reads
    scanned pages too. Its English data is downloaded the first time (extras.py). It reads a picture line by line from
    side to side, so the columns of a page are given to it one by one."""
    data = _for_tesseract(str(extras.ocr_data() or extras.fetch_ocr_data()))
    found = []
    for top, bottom, left, right in _in_reading_order(image):
        part = np.pad(image[top:bottom, left:right], 30, constant_values=255)
        if (part < 128).sum() < 400:  # nothing but specks
            continue
        # In colour: it finds no word in a picture in shades of grey.
        picture = fitz.Pixmap(fitz.csRGB, part.shape[1], part.shape[0], np.repeat(part[:, :, None], 3, axis=2).tobytes(), False)
        picture.set_dpi(_OCR_DPI, _OCR_DPI)
        with fitz.open("pdf", picture.pdfocr_tobytes(compress=False, language="eng", tessdata=data)) as read:
            found += [block[4].strip() for block in read[0].get_text("blocks") if block[6] == 0]
    return "\n\n".join(block for block in found if block)


def _for_tesseract(folder: str) -> str:
    """Windows: Tesseract does not open a folder whose name has an accent (C:\\Users\\Zoé): its short name, without."""
    if sys.platform != "win32" or folder.isascii():
        return folder
    import ctypes
    short = ctypes.create_unicode_buffer(1024)
    found = ctypes.windll.kernel32.GetShortPathNameW(folder, short, len(short))
    return short.value if 0 < found < len(short) else folder


def _recognised(image: np.ndarray) -> str:
    """The text Tesseract reads in the picture: the program of this computer, else the one inside PyMuPDF."""
    # Tesseract Configuration for Scientific Papers:
    # --oem 3 : Use Default (LSTM) Neural Net OCR Engine
    # --psm 3 : Fully automatic page segmentation (handles multi-column papers well)
    # -l eng  : English language (Add '+equ' if the equations trained-data pack is installed)
    try:
        return pytesseract.image_to_string(Image.fromarray(image), config=r'--oem 3 --psm 3 -l eng')
    except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError):  # not here; or here without English
        return _inside_pymupdf(image)


def run_ocr(fitz_page: fitz.Page) -> str:
    """
    Renders a PDF page to an image, preprocesses it, and extracts text using Tesseract.
    Returns "NONE" if extraction fails, adhering to the strict default rule.

    Note (schema section 13, known limitation): this is a best-effort improvement (higher DPI,
    sharpening, unicode normalization shared with the rest of the pipeline) — true equation/Greek
    OCR accuracy is inherently limited without installing Tesseract's dedicated 'equ' trained data,
    which this pipeline does not assume is present.
    """
    try:
        scale = min(_OCR_DPI / 72, math.sqrt(_MOST_POINTS / max(1.0, fitz_page.rect.width * fitz_page.rect.height)))
        mat = fitz.Matrix(scale, scale)
        pix = fitz_page.get_pixmap(matrix=mat, alpha=False)

        # Apply OpenCV preprocessing pipeline
        processed_img_array = ImagePreprocessor.process(pix)

        text = normalize_scientific_text(_recognised(processed_img_array)).strip()

        return text if text else "NONE"

    except Exception as e:
        logging.warning(f"OCR Pipeline failed on page {fitz_page.number}: {str(e)}")
        return "NONE"
