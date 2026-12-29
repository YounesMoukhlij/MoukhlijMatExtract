# mme/extraction/workbook.py
"""database.xlsx, written a row at a time: a workbook held in memory takes several gigabytes for 30,000 papers.

openpyxl makes the workbook with the first row of every sheet (the column names, in bold). The rows under it are text only,
and are put in here as text: openpyxl makes an object of every cell, nine million of them for 30,000 papers, and takes a
cell that begins with “=” for a formula, which a sentence or an equation of a paper is not."""

import io
import logging
import re
import zipfile
from typing import Callable, Iterable, List, Sequence, Tuple

# Characters XML (and therefore .xlsx) cannot store: the control characters, the lone surrogates and the two
# non-characters U+FFFE / U+FFFF (PDF text sometimes holds them; openpyxl's own filter misses them, lxml refuses them).
ILLEGAL_XML_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
CELL_LIMIT = 32767  # the characters one cell of a workbook can hold
ROW_LIMIT = 1_048_576  # the rows one sheet can hold, the column names among them
_SPACE = ' xml:space="preserve"'  # for a text that begins or ends with a space
_COMPRESSION = 3  # a tenth more than the usual 6 on the disk, in less than half the time

# A sheet: its name, its column names, and what gives its rows, each cell a text.
Sheet = Tuple[str, List[str], Callable[[], Iterable[Sequence[str]]]]


def clean(text: str) -> str:
    """The text without the characters a workbook cannot store."""
    return text if text.isprintable() else ILLEGAL_XML_CHARS.sub("", text)


def _frame(sheets: Sequence[Sheet]) -> io.BytesIO:
    """The workbook with the column names only."""
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font
    book = Workbook(write_only=True)
    for name, columns, _ in sheets:
        sheet, heads = book.create_sheet(name[:31]), []
        for title in columns:
            cell = WriteOnlyCell(sheet, value=clean(title))
            cell.font = Font(bold=True)
            cell.data_type = "s"
            heads.append(cell)
        sheet.append(heads)
    made = io.BytesIO()
    book.save(made)
    return made


def _write_rows(out, name: str, width: int, rows: Iterable[Sequence[str]]) -> None:
    from openpyxl.utils import get_column_letter
    line = "".join(f'<c r="{get_column_letter(n)}#" t="inlineStr"><is><t%s>%s</t></is></c>' for n in range(1, width + 1))
    line = f'<row r="#">{line}</row>'
    plain = line.replace("<t%s>", "<t>")
    cut = left_out = 0
    waiting: List[str] = []
    for number, row in enumerate(rows, 2):
        if number > ROW_LIMIT:
            left_out += 1
            continue
        whole = "".join(row)
        if len(whole) > CELL_LIMIT and any(len(cell) > CELL_LIMIT for cell in row):
            cut += sum(len(cell) > CELL_LIMIT for cell in row)
            row = [cell if len(cell) <= CELL_LIMIT else cell[:CELL_LIMIT - 1] + "…" for cell in row]
        # The cells of a row are made ready as one text, parted by a character none of them can hold.
        text = "\x00".join(row if whole.isprintable() else [ILLEGAL_XML_CHARS.sub("", cell) for cell in row])
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\r", "&#13;")
        cells = text.split("\x00")
        if whole.isprintable() and not (" \x00" in text or "\x00 " in text or text[:1] == " " or text[-1:] == " "):
            waiting.append(plain.replace("#", str(number)) % tuple(cells))
        else:
            waiting.append(line.replace("#", str(number)) % tuple(
                part for cell in cells for part in (_SPACE if cell != cell.strip() else "", cell)))
        if len(waiting) >= 500:
            out.write("".join(waiting).encode("utf-8"))
            waiting.clear()
    out.write("".join(waiting).encode("utf-8"))
    if cut:
        logging.info(f"{cut} cell(s) of the {name} sheet hold more text than a workbook cell can and are cut short "
                     f"there; {name}.csv has them in full.")
    if left_out:
        logging.warning(f"The {name} sheet is full: its last {left_out} rows are in {name}.csv only.")


def write(path: str, sheets: Sequence[Sheet]) -> None:
    """Writes the workbook at `path`."""
    under = {f"xl/worksheets/sheet{number}.xml": sheet for number, sheet in enumerate(sheets, 1)}
    with zipfile.ZipFile(_frame(sheets)) as frame, \
            zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=_COMPRESSION) as book:
        for entry in frame.namelist():
            content = frame.read(entry)
            if entry not in under or not under[entry][1]:
                book.writestr(entry, content)
                continue
            name, columns, rows = under[entry]
            before, end, after = content.rpartition(b"</sheetData>")
            if not end:
                raise ValueError(f"the sheet {name} made by openpyxl has no rows to add to")
            with book.open(entry, "w") as out:
                out.write(before)
                _write_rows(out, name, len(columns), rows())
                out.write(end + after)
