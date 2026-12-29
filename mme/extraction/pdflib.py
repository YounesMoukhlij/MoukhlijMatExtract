# mme/extraction/pdflib.py
"""PyMuPDF, the library that opens the PDFs, without what it loads beside itself.

From its version 2 on it loads onnxruntime as soon as it is imported, for a model of page layouts this program does not
use. onnxruntime reports its use to Microsoft (its “telemetry”), and on macOS the end of the program sometimes waited for
that report for ever, a processor at full load. The values read are the same without it (compared on 19 papers), so it
is kept out while PyMuPDF is loaded: nothing is sent, and the program starts half a second sooner.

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
    return pymupdf


pymupdf = _load()
