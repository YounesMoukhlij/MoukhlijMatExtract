# mme/extraction/tests/test_streamed_save.py
"""A save merges its batch into the database one paper and one row at a time, without holding the database in
memory. The files it writes must be the files the in-memory merge writes, byte for byte, in every case the merge
meets; the memory of a save must follow its batch and not the database; and the workbook must hold what the CSV
files hold. Offline: the papers are made here."""

import io
import json
import os
import shutil
import tempfile
import tracemalloc
import unittest
from contextlib import redirect_stdout

import pandas as pd

from mme.extraction import folderlock
from mme.extraction.exporter import COLUMNS, TABLE_NAMES, StrictExporter, read_table
from mme.extraction.models import ExtractedField, PaperData


def paper(filename: str, title: str = "A paper") -> PaperData:
    return PaperData(filename=filename, metadata={"title": ExtractedField(title, title, 1.0, "1", "Metadata", title, "Metadata")})


def folder_bytes(folder: str) -> dict:
    """Every file of a database folder, as bytes: but the workbook, compared on its own, and the lock, which says since
    when the folder is written (two saves a minute apart differ there)."""
    out = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if os.path.isfile(path) and name not in ("database.xlsx", folderlock.NAME):
            with open(path, "rb") as f:
                out[name] = f.read()
    return out


def edit_table(folder: str, name: str, change) -> None:
    """A table changed the way a spreadsheet or an earlier version would have left it."""
    path = os.path.join(folder, f"{name}.csv")
    frame = change(read_table(path))
    frame.to_csv(path, index=False, encoding="utf-8-sig")


class StreamedSaveTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.streamed, self.whole = os.path.join(self.root, "streamed"), os.path.join(self.root, "whole")

    def save(self, papers, streaming=True, folder=None):
        with redirect_stdout(io.StringIO()):
            StrictExporter(folder or self.streamed).export(papers, excel=False, streaming=streaming)

    def save_both(self, papers):
        """The same batch saved both ways; the two databases must then be the same, byte for byte."""
        self.save(papers, streaming=True, folder=self.streamed)
        self.save(papers, streaming=False, folder=self.whole)
        self.assertEqual(folder_bytes(self.streamed), folder_bytes(self.whole))

    def test_batches_saved_streamed_give_the_files_of_the_in_memory_merge(self):
        self.save_both([paper("b.pdf", "B"), paper("a.pdf", "A"), paper("c.pdf", "C")])
        self.save_both([paper("b.pdf", "B again"), paper("d.pdf", "D")])  # b replaced, d new, between a and c
        self.save_both([paper("0.pdf", "first of all"), paper("e.pdf", "E")])

    def test_a_column_added_by_hand_or_missing_from_an_earlier_version_is_answered_the_same_way(self):
        self.save_both([paper("a.pdf", "A"), paper("b.pdf", "B")])
        for folder in (self.streamed, self.whole):  # a column added by hand; a column an earlier version did not write
            edit_table(folder, "materials", lambda t: t.assign(checked_by="lab"))
            edit_table(folder, "properties", lambda t: t.drop(columns=[t.columns[-1]]))
        self.save_both([paper("c.pdf", "C")])

    def test_a_table_not_in_paper_order_is_merged_as_before(self):
        self.save_both([paper("a.pdf", "A"), paper("b.pdf", "B"), paper("c.pdf", "C")])
        for folder in (self.streamed, self.whole):
            edit_table(folder, "papers", lambda t: t.iloc[::-1].reset_index(drop=True))
        self.save_both([paper("d.pdf", "D")])

    def test_a_database_json_of_another_layout_is_merged_as_before(self):
        self.save_both([paper("a.pdf", "A")])
        for folder in (self.streamed, self.whole):  # the same papers, indented four spaces
            path = os.path.join(folder, "database.json")
            with open(path, encoding="utf-8") as f:
                papers = json.load(f)["papers"]
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"papers": papers}, f, indent=4, ensure_ascii=False)
        self.save_both([paper("b.pdf", "B")])

    def test_the_streamed_merge_of_the_json_is_the_same_for_an_empty_database(self):
        for folder in (self.streamed, self.whole):
            os.makedirs(folder)
            with open(os.path.join(folder, "database.json"), "w", encoding="utf-8") as f:
                f.write('{\n  "papers": []\n}')
        self.save_both([paper("a.pdf", "A")])

    def test_the_files_this_program_writes_are_merged_streamed_not_in_memory(self):
        """The streamed merge must take the database this program writes (a fallback would hold it all again)."""
        self.save([paper("b.pdf", "B"), paper("a.pdf", "A")])
        exporter = StrictExporter(self.streamed)
        frames = {name: exporter._strict_none(pd.DataFrame(rows, columns=COLUMNS[name]))  # as export() builds them
                  for name, rows in exporter._build_rows([paper("c.pdf", "C")], exporter.domain).items()}
        for name in frames:  # called directly: a _NotStreamable or a ValueError would fail the test
            path = os.path.join(self.streamed, f"{name}.csv")
            exporter._stream_table(path, frames[name], {"c.pdf"}, path + ".part")
            os.remove(path + ".part")
        path = os.path.join(self.streamed, "database.json")
        exporter._stream_json(path, [exporter._paper_to_nested_dict(paper("c.pdf", "C"))], {"c.pdf"}, path + ".part")
        os.remove(path + ".part")

    def test_a_save_holds_its_batch_and_not_the_database(self):
        """400 papers of about 20 kB each are in the database; a save adds 50. Its peak memory must be a fraction of
        what the in-memory merge needs for the whole database."""
        records = [{"paper_id": f"10.1000/{i:05d}.pdf", "filename": f"10.1000/{i:05d}.pdf", "origin": "web",
                    "notes": "x" * 20000} for i in range(450)]
        database = os.path.join(self.root, "database")
        os.makedirs(database)
        with open(os.path.join(database, "database.json"), "w", encoding="utf-8") as f:
            json.dump({"papers": records[:400]}, f, indent=2, ensure_ascii=False)
        batch = records[400:]
        peaks = {}
        for streaming, name in ((True, "streamed"), (False, "whole")):
            folder = os.path.join(self.root, name)
            shutil.copytree(database, folder)
            tracemalloc.start()
            try:
                StrictExporter(folder)._append({}, batch, set(), streaming=streaming)
                peaks[name] = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        self.assertEqual(folder_bytes(os.path.join(self.root, "streamed")), folder_bytes(os.path.join(self.root, "whole")))
        self.assertLess(peaks["streamed"] * 4, peaks["whole"], peaks)

    def test_the_workbook_holds_the_rows_of_the_csv_files(self):
        self.save([paper("a.pdf", "A"), paper("b.pdf", "B")])
        edit_table(self.streamed, "papers", lambda t: t.assign(title=t["title"].where(t["filename"] != "b.pdf", "x" * 40000)))
        with redirect_stdout(io.StringIO()):
            StrictExporter(self.streamed).export_excel()
        book = os.path.join(self.streamed, "database.xlsx")
        self.assertFalse(os.path.exists(book + ".part"))
        sheets = pd.read_excel(book, sheet_name=None, dtype=str, keep_default_na=False)
        self.assertEqual(list(sheets)[-1], "data_dictionary")
        for name in TABLE_NAMES:
            expected = StrictExporter._strict_none(read_table(os.path.join(self.streamed, f"{name}.csv")))
            got = sheets[name[:31]]
            self.assertEqual(list(got.columns), list(expected.columns), name)
            self.assertEqual(len(got), len(expected), name)
            if name == "papers":  # a cell longer than a workbook cell can hold is cut short, and said so
                self.assertEqual(len(got.loc[got["filename"] == "b.pdf", "title"].iloc[0]), 32767)
                expected = expected.assign(title=got["title"])  # the rest of the table is compared as it is
            self.assertTrue(got.equals(expected.reset_index(drop=True)), name)

    def test_a_table_that_cannot_be_read_has_no_sheet_and_the_others_are_kept(self):
        self.save([paper("a.pdf", "A")])
        with open(os.path.join(self.streamed, "materials.csv"), "a", encoding="utf-8") as f:
            f.write('"never closed,quote\n')  # pandas cannot read a quote that is never closed
        with redirect_stdout(io.StringIO()):
            StrictExporter(self.streamed).export_excel()
        sheets = pd.read_excel(os.path.join(self.streamed, "database.xlsx"), sheet_name=None, dtype=str, keep_default_na=False)
        self.assertNotIn("materials", sheets)
        self.assertIn("papers", sheets)
        self.assertIn("data_dictionary", sheets)


if __name__ == "__main__":
    unittest.main()
