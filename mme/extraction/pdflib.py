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


PASSWORD = "it is protected by a password"


def _is_there(document, page) -> bool:
    """Whether the file holds what the page shows: one part of it at least (a blank page shows nothing)."""
    parts = page.get_contents()
    for part in parts:
        try:
            if document.xref_object(part) != "null":
                return True
        except RuntimeError:  # a part numbered after the last one of the file
            continue
    return not parts


def missing_page(document) -> str:
    """Why a PDF that opens is damaged all the same: a page of it cannot be loaded, or what it shows is not in the file
    (one cut short keeps its first pages, and PyMuPDF counts the others, blank). "" when every page is there."""
    pages = document.page_count  # as the file says it: PyMuPDF corrects it once a page is not found
    for number in range(pages):
        try:
            there = _is_there(document, document.load_page(number))
        except Exception:
            there = False
        if not there:
            return f"page {number + 1} of {pages} is missing: the file is cut short"
    return ""


def damage(document) -> str:
    """Why an opened document is no PDF to read; "" when it is one."""
    if not document.is_pdf:  # PyMuPDF also opens a web page or a text file saved under .pdf, as a document of its own
        return "it is not a PDF (a web page or another file saved under .pdf)"
    if document.needs_pass:
        return PASSWORD
    if document.page_count == 0:
        return "no page of it can be read: the file is damaged or incomplete"
    return missing_page(document)


def damage_of(path: str) -> str:
    """Why this file cannot be read as a PDF, looked at now; "" when it can."""
    try:
        document = pymupdf.open(path)
    except Exception:
        return "it does not open as a PDF"
    try:
        return damage(document)
    except Exception as error:
        return f"it cannot be read ({type(error).__name__})"
    finally:
        document.close()
