# mme/extraction/tests/test_workbook.py
"""The workbook holds the cells it is given, as text, and is the file openpyxl would have written."""

import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from openpyxl import Workbook, load_workbook

from mme.extraction import workbook
from mme.extraction.exporter import StrictExporter, _NotStreamable, _plain_rows, _strict_row, _table_rows, read_table

ROWS = [
    ["a & <b> \"c\" 'd'", " led by a space", "followed by one ", "\ttab"],
    ["two\nlines", "with a\r\nreturn", "é ∆ 10⁻³ 𝜎", "50 % of #7 %s"],
    ["NONE", "", "0.36", "_x000D_"],
    ["a\x00b\x0bc", "\ufffe\uffff", "no\u00a0break", "\u2028"],
]


class WorkbookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "book.xlsx"

    def cells(self, name="first"):
        book = load_workbook(self.path)
        self.addCleanup(book.close)
        return [[cell.value for cell in row] for row in book[name].iter_rows()]

    def test_every_cell_is_the_text_given(self):
        workbook.write(str(self.path), [("first", ["a", "b & c", "d", "e"], lambda: iter(ROWS)), ("second", ["z"], lambda: [])])
        head, *rows = self.cells()
        self.assertEqual(head, ["a", "b & c", "d", "e"])
        self.assertEqual([[cell or "" for cell in row] for row in rows],
                         [[workbook.ILLEGAL_XML_CHARS.sub("", cell) for cell in row] for row in ROWS])
        self.assertEqual(self.cells("second"), [["z"]])

    def test_a_text_that_begins_with_an_equals_sign_is_no_formula(self):
        # “= 0.35 eV” is an equation of the paper, not a formula for Excel to work out.
        workbook.write(str(self.path), [("first", ["=a"], lambda: [["= 0.35 eV"], ["=1+1"], ["#N/A"]])])
        book = load_workbook(self.path)
        self.addCleanup(book.close)
        self.assertEqual([(cell.value, cell.data_type) for cell in book["first"]["A"]],
                         [("=a", "s"), ("= 0.35 eV", "s"), ("=1+1", "s"), ("#N/A", "s")])

    def test_the_sheet_is_the_one_openpyxl_writes(self):
        rows = [row for row in ROWS if not workbook.ILLEGAL_XML_CHARS.search("".join(row)) and "" not in row]
        workbook.write(str(self.path), [("first", ["a", "b", "c", "d"], lambda: rows)])
        book = Workbook(write_only=True)
        sheet = book.create_sheet("first")
        for row in rows:
            sheet.append(row)
        other = self.folder / "other.xlsx"
        book.save(other)

        def read(path):
            with zipfile.ZipFile(path) as z:
                self.assertIsNone(z.testzip())
                xml = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
            return re.sub(r"&#(\d+);", lambda m: chr(int(m[1])), xml)
        mine, its = read(self.path), read(other)
        its = re.sub(r'(r="[A-Z]*)(\d+)"', lambda m: f'{m[1]}{int(m[2]) + 1}"', its)  # it has no row of names
        body = its[its.index("<row "):its.index("</sheetData>")]
        self.assertIn(body, mine)

    def test_what_a_sheet_cannot_hold_is_left_out_and_said(self):
        with mock.patch.object(workbook, "ROW_LIMIT", 3), self.assertLogs(level="INFO") as said:
            workbook.write(str(self.path), [("first", ["a"], lambda: [["x" * 40000], ["2"], ["3"], ["4"]])])
        rows = self.cells()
        self.assertEqual((len(rows), len(rows[1][0]), rows[1][0][-1]), (3, 32767, "…"))
        self.assertIn("last 2 rows are in first.csv only", " ".join(said.output))


class RowsOfATableTest(unittest.TestCase):
    """The rows read one at a time are those pandas gives."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "materials.csv"

    def write(self, text: str, encoding="utf-8-sig"):
        with open(self.path, "w", encoding=encoding, newline="") as f:
            f.write(text)
        return str(self.path)

    def same(self, path: str):
        columns, rows = _table_rows(path)
        expected = StrictExporter._strict_none(read_table(path))
        self.assertEqual((columns, [list(row) for row in rows()]), (list(expected.columns), expected.values.tolist()))
        self.assertEqual([list(row) for row in rows()], expected.values.tolist())  # and again

    def test_as_pandas_reads_them(self):
        self.same(self.write('paper_id,b,c\n1,"two\nlines, and ""quotes""",\n2,a"b,\x0b\n3, x ,NA\n'))
        self.same(self.write("paper_id;b;c\r\n1;é;\r\n2;a,b;3,5\r\n", "cp1252"))  # saved by a spreadsheet
        self.same(self.write("paper_id,b,c\n1,2\n\n2,3,4\n"))  # a row cut short, an empty line: pandas mends them
        self.same(self.write("paper_id,b,b\n1,2,3\n"))  # a column name twice
        self.same(self.write("paper_id,b\n"))

    def test_what_pandas_would_mend_is_left_to_it(self):
        for text in ("a,b\n1\n", "a,b\n1,2,3\n", "a,b\n\n1,2\n", 'a,b\n1,"never closed\n'):
            with self.assertRaises(_NotStreamable, msg=text):
                list(_plain_rows(self.write(text), "utf-8-sig", ",", 2))

    def test_every_cell_is_answered(self):
        self.assertEqual(_strict_row(["", "a\x00", "\u00a0", "b"]), ["NONE", "a", "\u00a0", "b"])


if __name__ == "__main__":
    unittest.main()
