# mme/extraction/tables.py
"""Tables printed without ruling lines, found from their caption.

pdfplumber's own table finder (parser._extract_tables) sees a table by the lines drawn around its cells.
Most journals print their tables without them: only the alignment of the text makes the columns. Such a
table is looked for under each "Table N" caption of a page: the lines below it, down to the first line of
running text (or the next caption, or the title of the next section), are its rows; the words of a row that stand close together make a cell,
and the cells are put in columns by where they stand across the rows. The first rows that hold no number
are the header (a header written on two lines, "σbulk" over "(S cm−1)", is one cell per column)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

_CAPTION = re.compile(r"^(?:Table|TABLE)\s+([0-9]+|[IVX]+)\b")
_FIGURE = re.compile(r"^(?:Fig\.?|Figure|FIGURE|Scheme)\s*[0-9]")
# The title of a section: "3.4. Chemical Stability in the Melt of LiCl", "4. Conclusions".
_SECTION_TITLE = re.compile(r"^\d{1,2}(?:\.\d{1,2})*\.?$")
_NUMBER = re.compile(r"\d")
_NUMBER_CELL = re.compile(r"^[<>~≈∼±]?\s*[-−–]?\s?\d")  # a cell that is a number: "0.31", "~1.2 × 10−3", no "σ (S cm−1)"
_LONG_WORD = re.compile(r"[A-Za-z]{3,}")
_WORD_SPACE = 3.5  # points: words closer than this are one cell ("1.38 × 10−3", "Li 4 SiO 4")
_CELL_GAP = 8.0  # points: words further apart than this are two cells, even in a line of justified text
_HEADER_LINES = 4  # a header is printed on a few lines at most

Word = Dict[str, Any]


def _lines(words: Sequence[Word]) -> List[List[Word]]:
    """The words grouped into printed lines: a word belongs to the line whose middle it overlaps (a
    subscript, a superscript, sits a little lower or higher on the same line)."""
    grown: List[List[Any]] = []  # [top, bottom, its words] of each line, the bounds kept as words join it
    for word in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        middle = (word["top"] + word["bottom"]) / 2
        for line in grown:
            if line[0] - 0.5 <= middle <= line[1] + 0.5:
                line[0], line[1] = min(line[0], word["top"]), max(line[1], word["bottom"])
                line[2].append(word)
                break
        else:
            grown.append([word["top"], word["bottom"], [word]])
    grown.sort(key=lambda line: line[0])
    return [sorted(line[2], key=lambda w: w["x0"]) for line in grown]


def _cells(line: Sequence[Word], gap: float) -> List[Tuple[float, float, str]]:
    """(x0, x1, text) of each cell of a line: words closer than `gap` belong to one cell."""
    cells: List[List[Any]] = []
    for word in line:
        if cells and word["x0"] - cells[-1][1] < gap:
            cells[-1][1] = max(cells[-1][1], word["x1"])
            cells[-1][2] += " " + word["text"]
        else:
            cells.append([word["x0"], word["x1"], word["text"]])
    return [(c[0], c[1], c[2]) for c in cells]


def _text(line: Sequence[Word]) -> str:
    return " ".join(w["text"] for w in line)


def _is_prose(line: Sequence[Word], width: float, cells: int) -> bool:
    """A line of running text: one stretch of words over most of the width, with many words."""
    span = max(w["x1"] for w in line) - min(w["x0"] for w in line)
    return cells <= 2 and span > 0.55 * width and len(_LONG_WORD.findall(_text(line))) >= 6


def _is_section_title(line: Sequence[Word]) -> bool:
    """The title of a numbered section, below the table: its number, then words in one stretch. A row that
    begins with a number ("1. Li6PS5Cl    0.31") has other cells further on."""
    if len(line) < 2 or not _SECTION_TITLE.match(line[0]["text"]) or not re.match(r"[A-Z][A-Za-z-]{2}", line[1]["text"]):
        return False
    return "." in line[0]["text"] and len(_cells(line[1:], _CELL_GAP)) == 1


def _data_rows(rows: List[List[Word]]) -> List[int]:
    """Which lines are rows of data: two words with a number in them, and a cell that is a number. The lines of a
    header are none, even with numbers in them ("−log σ (S·cm−1)", "Ea (eV) ± 0.01"), nor is a line of running text
    ("at x = 0.20 (Fig. S4)"). Where no line has such a cell, every line with two numbers is one."""
    numbered = [i for i, row in enumerate(rows) if sum(1 for w in row if _NUMBER.search(w["text"])) >= 2]
    data = [i for i in numbered if any(_NUMBER_CELL.match(cell[2]) for cell in _cells(rows[i], _CELL_GAP)[1:])
            or _NUMBER_CELL.match(rows[i][0]["text"]) and len(_cells(rows[i], _CELL_GAP)) > 1]
    return data or numbered or list(range(len(rows)))


def _columns(rows: List[List[Word]]) -> List[Tuple[float, float]]:
    """The columns, as x ranges: where the words of the data rows stand, the stretches no word of them
    crosses being the gaps between columns (a gap narrower than a word space is inside a cell)."""
    spans = sorted((w["x0"], w["x1"]) for i in _data_rows(rows) for w in rows[i])
    columns: List[List[float]] = []
    for x0, x1 in spans:
        if columns and x0 <= columns[-1][1] + _WORD_SPACE:
            columns[-1][1] = max(columns[-1][1], x1)
        else:
            columns.append([x0, x1])
    return [(c[0], c[1]) for c in columns]


def _grid(rows: List[List[Word]]) -> List[List[str]]:
    """The rows as lists of cell texts, one per column: each word goes to the column it overlaps most
    (a word of a header spanning several columns, to the one it covers most). A name of the header wider
    than its column ("−log σ (S·cm−1)" over "2.72") stays whole: it goes to the one column it stands over."""
    columns, header = _columns(rows), _data_rows(rows)[0]
    grid = []
    for number, row in enumerate(rows):
        cells = [""] * len(columns)
        pieces = [(w["x0"], w["x1"], w["text"]) for w in row]
        if number < header:
            pieces = [piece for cell in _cells(row, _WORD_SPACE)
                      for piece in ([cell] if sum(1 for c in columns if cell[0] < c[1] and cell[1] > c[0]) == 1 else
                                    [q for q in pieces if cell[0] <= q[0] and q[1] <= cell[1]])]
        for x0, x1, text in pieces:
            index = max(range(len(columns)),
                        key=lambda i: (min(x1, columns[i][1]) - max(x0, columns[i][0]), -abs(columns[i][0] - x0)))
            cells[index] = f"{cells[index]} {text}".strip()
        grid.append(cells)
    return grid


def _with_header(grid: List[List[str]]) -> Optional[List[List[str]]]:
    """The header row first (the leading rows without a number, merged column by column; a unit line
    "(S cm−1)" under its name counts as header too), then the data rows. None when no row holds a number.
    Names with a number in them ("−log σ (S·cm−1)", "Ea (eV) ± 0.01") are no row of data: one of its cells is a number,
    at most _HEADER_LINES lines further down (a table of words has none, or a stray one)."""
    numbered = [i for i, row in enumerate(grid)
                if sum(1 for cell in row if _NUMBER.search(cell) and not re.fullmatch(r"\(.*\)", cell)) >= 2]
    first_data = next((i for i in numbered if i <= numbered[0] + _HEADER_LINES
                       and any(_NUMBER_CELL.match(cell) for cell in grid[i])), numbered[0] if numbered else None)
    if first_data is None:
        return None
    header = [""] * len(grid[0])
    for row in grid[:first_data]:
        header = [f"{h} {c}".strip() for h, c in zip(header, row)]
    data = [row for row in grid[first_data:] if any(row)]
    return [header] + data


def _overlap(a: Sequence[float], b: Sequence[float]) -> float:
    """The share of the smaller of two boxes (x0, top, x1, bottom) that the other covers."""
    width, height = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return width * height / smaller if smaller > 0 else 0.0


def caption_tables(page: Any, skip: Sequence[Tuple[float, float, float, float]] = ()) -> List[Tuple[str, List[List[str]]]]:
    """(caption number, rows — header first) of every table printed without ruling lines on a pdfplumber
    `page`, found under its "Table N" caption. A caption whose table lies in one of the `skip` boxes (the
    ruled tables already read) is left out."""
    words = page.extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
    if not words:
        return []
    lines = _lines(words)
    width, middle = float(page.width), float(page.width) / 2
    # One column of text, or two: in two, hardly a stretch of running text crosses the middle of the page.
    stretches = [cell for line in lines for cell in _cells(line, _CELL_GAP) if len(cell[2]) > 30]
    crossing = sum(1 for x0, x1, _ in stretches if x0 < middle - 20 and x1 > middle + 20)
    two_columns = bool(stretches) and crossing < 0.25 * len(stretches)
    found = []
    for index, line in enumerate(lines):
        # The caption is the stretch of the line that starts with "Table N" (the other column's text may
        # share its height).
        stretch = next((cell for cell in _cells(line, _CELL_GAP) if _CAPTION.match(cell[2])), None)
        if not stretch:
            continue
        caption = _CAPTION.match(stretch[2])
        first = next(w for w in line if w["x0"] >= stretch[0] - 0.1)
        wide = not two_columns or (stretch[0] < middle - 10 and stretch[1] > middle + 10)
        left, right = (0.0, width) if wide else ((0.0, middle + 2) if stretch[0] < middle else (middle - 2, width))
        if any(box[1] <= first["bottom"] + 40 and box[3] >= first["bottom"] and box[0] < right and box[2] > left
               for box in skip):
            continue  # a ruled table under this caption: already read
        # The caption's own lines: one stretch of text right under it.
        position = index + 1
        while position < len(lines):
            words_in = [w for w in lines[position] if left <= w["x0"] < right]
            if not words_in or len(_cells(words_in, 4.0)) > 1 or \
                    min(w["top"] for w in words_in) - max(w["bottom"] for w in lines[position - 1]) > 4:
                break
            position += 1
        rows: List[List[Word]] = []
        for candidate in lines[position:]:
            in_column = [w for w in candidate if left <= w["x0"] < right]
            if not in_column:
                continue
            text = _text(in_column)
            if _CAPTION.match(text) or _FIGURE.match(text):
                break
            if _is_section_title(in_column) or _is_prose(in_column, right - left, len(_cells(in_column, _CELL_GAP))):
                break
            rows.append(in_column)
        if len(rows) < 2:
            continue
        # A ruled table already read where these rows stand (its caption further away than the test above
        # allows): not read twice.
        area = (min(w["x0"] for r in rows for w in r), min(w["top"] for r in rows for w in r),
                max(w["x1"] for r in rows for w in r), max(w["bottom"] for r in rows for w in r))
        if any(_overlap(area, box) > 0.3 for box in skip):
            continue
        table = _with_header(_grid(rows))
        if table and len(table[0]) >= 2 and len(table) >= 2:
            found.append((caption.group(1), table))
    return found
