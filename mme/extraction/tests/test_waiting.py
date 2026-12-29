# mme/extraction/tests/test_waiting.py
"""The papers read are kept beside the database first and merged into it when enough of them wait: the files must be
those of a save at every batch, and a run cut short must lose none of the papers it had kept. Offline."""

import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from mme.extraction import waiting
from mme.extraction.exporter import StrictExporter, read_table
from mme.extraction.pipeline import NaLiXPipeline
from mme.extraction.tests.test_streamed_save import folder_bytes, paper


class DueTests(unittest.TestCase):
    def test_a_small_database_is_up_to_date_at_every_batch_and_a_large_one_at_500_papers_at_most(self):
        self.assertTrue(waiting.due(50, 0, 50))
        self.assertTrue(waiting.due(50, 500, 50))
        self.assertFalse(waiting.due(50, 3000, 50))
        self.assertTrue(waiting.due(300, 3000, 50))
        self.assertFalse(waiting.due(450, 30000, 50))
        self.assertTrue(waiting.due(500, 30000, 50))


class WaitingTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.out, self.other = os.path.join(self.root, "out"), os.path.join(self.root, "other")
        quiet = redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def papers_of(self, folder=None):
        return list(read_table(os.path.join(folder or self.out, "papers.csv")).paper_id)

    def test_merged_later_the_files_are_those_of_a_save_at_every_batch(self):
        batches = [[paper("b.pdf", "B"), paper("a.pdf", "A")], [paper("d.pdf", "D"), paper("b.pdf", "B again")],
                   [paper("c.pdf", "Température — Σ, σ₀"), paper("0.pdf", "first")]]
        for batch in batches:
            StrictExporter(self.other).export(batch, excel=False)
        StrictExporter(self.out).export(batches[0], excel=False)
        for batch in batches[1:]:
            StrictExporter(self.out).add_waiting(batch)
        self.assertEqual(self.papers_of(), ["a.pdf", "b.pdf"])  # not merged yet
        self.assertEqual(StrictExporter.merge_waiting(self.out), 4)
        self.assertEqual(folder_bytes(self.out), folder_bytes(self.other))
        self.assertFalse(os.path.exists(waiting.path_of(self.out)))
        self.assertEqual(StrictExporter.merge_waiting(self.out), 0)

    def test_merged_twice_no_paper_is_there_twice(self):
        """Stopped between the merge and the end of the waiting file: the next run merges it again."""
        exporter = StrictExporter(self.out)
        exporter.export([paper("a.pdf", "A")], excel=False)
        exporter.add_waiting([paper("b.pdf", "B"), paper("a.pdf", "A again")])
        with mock.patch.object(waiting, "clear"):
            StrictExporter.merge_waiting(self.out)
        once = {name: data for name, data in folder_bytes(self.out).items() if name != waiting.NAME}
        StrictExporter.merge_waiting(self.out)
        self.assertEqual(folder_bytes(self.out), once)
        self.assertEqual(self.papers_of(), ["a.pdf", "b.pdf"])

    def test_a_line_cut_short_is_left_out_and_the_next_paper_does_not_join_it(self):
        exporter = StrictExporter(self.out)
        exporter.add_waiting([paper("a.pdf", "A"), paper("b.pdf", "B")])
        path = waiting.path_of(self.out)
        with open(path, "rb+") as f:
            f.truncate(os.path.getsize(path) - 40)
        self.assertEqual([p["paper_id"] for p in waiting.papers(self.out)], ["a.pdf"])
        exporter.add_waiting([paper("c.pdf", "C")])
        StrictExporter.merge_waiting(self.out)
        self.assertEqual(self.papers_of(), ["a.pdf", "c.pdf"])

    def test_the_papers_waiting_are_archived_with_the_database(self):
        exporter = StrictExporter(self.out)
        exporter.export([paper("a.pdf", "A")], excel=False)
        exporter.add_waiting([paper("b.pdf", "B")])
        kept = StrictExporter.archive(self.out)
        self.assertEqual(self.papers_of(kept), ["a.pdf", "b.pdf"])
        self.assertFalse(os.path.exists(waiting.path_of(self.out)))


class RunTests(unittest.TestCase):
    """A run into a database large enough for its papers to wait (made small here: a tenth of 40 papers is 4)."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.pdfs, self.out = os.path.join(self.root, "papers"), os.path.join(self.root, "out")
        os.makedirs(self.pdfs)
        with redirect_stdout(io.StringIO()):
            StrictExporter(self.out).export([paper(f"old{i:02d}.pdf", f"Old {i}") for i in range(40)], excel=False)
        for i in range(7):
            with open(os.path.join(self.pdfs, f"p{i}.pdf"), "wb") as f:
                f.write(b"%PDF-1.4 " + str(i).encode())
        self.read = []

    def run_pipeline(self, **options):
        pipeline = NaLiXPipeline(self.pdfs, self.out)

        def reading(name, path=None):
            self.read.append(name)
            return paper(name, f"The article number {name}")
        pipeline.process_document = reading
        with redirect_stdout(io.StringIO()):
            return pipeline.execute(max_workers=1, batch_size=1, **options)

    def papers_of(self):
        return list(read_table(os.path.join(self.out, "papers.csv")).paper_id)

    def test_the_papers_are_merged_when_enough_wait_and_at_the_end(self):
        merges = []
        merge = StrictExporter._append

        def counted(exporter, frames, records, replaced, streaming=True):
            merges.append(len(records))
            return merge(exporter, frames, records, replaced, streaming)
        with mock.patch.object(StrictExporter, "_append", counted):
            self.assertEqual(self.run_pipeline(), 7)
        self.assertEqual(merges, [4, 3])
        self.assertEqual(len(self.papers_of()), 47)
        self.assertFalse(os.path.exists(waiting.path_of(self.out)))
        self.assertTrue(os.path.exists(os.path.join(self.out, "database.xlsx")))

    def test_a_run_killed_loses_none_of_the_papers_it_kept(self):
        with mock.patch.object(StrictExporter, "merge_waiting", side_effect=lambda folder: 0), \
                self.assertRaises(KeyboardInterrupt):
            pipeline = NaLiXPipeline(self.pdfs, self.out)
            pipeline.process_document = lambda name, path=None: self.read.append(name) or paper(name, f"Article {name}")
            with redirect_stdout(io.StringIO()):
                pipeline.execute(max_workers=1, batch_size=1, progress_callback=self._raise_after(3))
        kept = {p["paper_id"] for p in waiting.papers(self.out)}
        self.assertGreaterEqual(len(kept), 2)
        self.assertEqual(len(self.papers_of()), 40)
        self.read.clear()
        self.run_pipeline()
        self.assertFalse(kept & set(self.read))  # not read again
        self.assertEqual(len(self.papers_of()), 47)

    def _raise_after(self, papers):
        seen = []

        def callback(name, _paper):
            seen.append(name)
            if len(seen) >= papers:
                raise KeyboardInterrupt
        return callback

    def test_with_nothing_left_to_read_the_papers_waiting_are_merged_all_the_same(self):
        self.run_pipeline()
        with redirect_stdout(io.StringIO()):
            StrictExporter(self.out).add_waiting([paper("z.pdf", "Z")])
        self.assertEqual(self.run_pipeline(), 0)
        self.assertEqual(self.papers_of()[-1], "z.pdf")


if __name__ == "__main__":
    unittest.main()
