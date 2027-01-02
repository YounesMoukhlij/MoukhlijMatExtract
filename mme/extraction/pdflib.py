# mme/extraction/pdflib.py
"""PyMuPDF, the library that opens the PDFs, without what it loads beside itself.

From its version 2 on it loads onnxruntime as soon as it is imported, for a model of page layouts this program does not
use. onnxruntime reports its use to Microsoft (its “telemetry”), and on macOS the end of the program sometimes waited for
that report for ever, a processor at full load. The values read are the same without it (compared on 19 papers), so it
is kept out while PyMuPDF is loaded: nothing is sent, and the program starts half a second sooner.

Nor does it print: for one damaged PDF it writes up to hundreds of lines of its own (“MuPDF error: syntax error: cannot load
shading function”) in the terminal. What is wrong with a file is said by the extraction, in one line.

    from mme.extraction.pdflib import pymupdf"""

import sys

_NOT_USED = "onnxruntime"


def _load():
    kept_out = "pymupdf" not in sys.modules and _NOT_USED not in sys.modules
    if kept_out:
        sys.modules[_NOT_USED] = None  # type: ignore[assignment]  # its import fails, which PyMuPDF expects
    try:
        import pymupdf
    finally:
        if kept_out:
            del sys.modules[_NOT_USED]
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    return pymupdf


pymupdf = _load()


def missing_page(document) -> str:
    """Why a PDF that opens is damaged all the same: a page of it cannot be loaded (a download cut short keeps its first
    pages, and PyMuPDF still counts them all). "" when every page is there."""
    pages = document.page_count  # as the file says it: PyMuPDF corrects it once a page is not found
    for number in range(pages):
        try:
            document.load_page(number)
        except Exception:
            return f"page {number + 1} of {pages} is missing: the file is cut short"
    return ""


def damage_of(path: str) -> str:
    """Why this file cannot be read as a PDF, looked at now; "" when it can."""
    try:
        document = pymupdf.open(path)
    except Exception:
        return "it does not open as a PDF"
    try:
        if not document.is_pdf:
            return "it is not a PDF"
        return missing_page(document) if document.page_count else "it has no page"
    except Exception as error:
        return f"it cannot be read ({type(error).__name__})"
    finally:
        document.close()
