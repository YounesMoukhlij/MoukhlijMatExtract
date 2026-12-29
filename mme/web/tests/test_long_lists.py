# mme/web/tests/test_long_lists.py
"""Tests of the web scraping with a long list of papers (hundreds of thousands): nothing holds the whole list in memory
with its abstracts, the download hands its threads a few papers at a time, and the window draws the rows it shows."""

import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
os.environ["MME_OFFLINE"] = "1"  # the tests never go on the network

from mme.extraction.runcontrol import RunControl
from mme.extraction.tests.test_gui import has_screen, tk
from mme.web.averageScrap import download_log, harvest as module
from mme.web.averageScrap.fetch import Outcome
from mme.web.averageScrap.harvest import Harvest
from mme.web.averageScrap.job import ExtractConfig, FetchConfig, Job, ScreenConfig, SearchConfig
from mme.web.averageScrap.ledger import (APPROVED, CLOSED, DOWNLOADED, FAILED, SCREENED, Candidate, Ledger, Listed,
                                         listed)
from mme.web.averageScrap.resolve import FetchOption


def paper(n: int, **more) -> Candidate:
    return Candidate(**{**dict(key=f"10.1000/{n:04d}", doi=f"10.1000/{n:04d}", title=f"Paper {n}", year=2000 + n % 20,
                               score=float(n % 7), status=APPROVED, decision="yes", abstract=f"About {n}.",
                               authors=["A. Name"], flags=["preprint"] if n % 3 else []), **more})


class Folder(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)


class LedgerTests(Folder):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(os.path.join(self.folder, "ledger.sqlite"))
        self.addCleanup(self.ledger.close)

    def fill(self, count: int = 60) -> None:
        for n in range(count):
            self.ledger.add(paper(n, status=(SCREENED, APPROVED, CLOSED)[n % 3], decision="no" if n % 5 == 0 else "yes",
                                  model_yes=0.4 if n % 6 == 0 else -1.0, is_retracted=n == 4))

    def test_the_light_list_is_the_whole_one_without_its_long_fields(self):
        self.fill()
        for statuses in ((), (APPROVED,), (SCREENED, CLOSED)):
            whole = self.ledger.all(*statuses)
            self.assertEqual(self.ledger.listed(*statuses), [listed(c) for c in whole])
            self.assertEqual(self.ledger.keys(*statuses), [c.key for c in whole])
        self.assertNotIn("abstract", Listed._fields)
        self.assertIs(self.ledger.listed()[0].is_retracted, False)

    def test_papers_are_read_a_batch_at_a_time_in_the_order_asked(self):
        self.fill()
        keys = self.ledger.keys()[::-1]
        batches = list(self.ledger.batches(keys=[*keys, "gone since"], size=7))
        self.assertEqual([c.key for batch in batches for c in batch], keys)
        self.assertLessEqual(max(map(len, batches)), 7)
        self.assertEqual([c.key for c in self.ledger.each(CLOSED)], self.ledger.keys(CLOSED))

    def test_the_review_list_puts_first_what_waits_and_the_model_is_least_sure_of(self):
        self.fill()
        path = os.path.join(self.folder, "candidates.csv")
        waiting = self.ledger.write_review(path)
        self.assertEqual(waiting, len(self.ledger.keys(SCREENED)))
        wanted = sorted(self.ledger.all(), key=lambda c: (c.status != SCREENED, abs(c.model_yes - 0.5) if c.model_yes >= 0
                                                          else 1.0, -c.score, -c.year))
        rows = self.ledger._read_review(path)
        self.assertIsInstance(rows, types.GeneratorType)  # a row at a time: the list of a real job is 200 MB
        self.assertEqual([(r["key"], r["abstract"]) for r in rows], [(c.key, c.abstract) for c in wanted])

    def test_a_review_list_saved_by_an_older_excel_is_read(self):
        self.ledger.add(paper(1, status=SCREENED, decision="no"))
        path = os.path.join(self.folder, "candidates.csv")
        with open(path, "w", encoding="cp1252", newline="") as f:
            f.write("decision;title;key\r\nyes;L\u2019électrolyte à grenat;10.1000/0001\r\n")
        self.assertEqual(self.ledger.apply_decisions(path)["approved"], 1)

    def test_the_counts_of_the_pipeline_do_not_read_the_papers(self):
        for query in ("SELECT status, decision, COUNT(*) FROM candidates GROUP BY status, decision",
                      "SELECT status, COUNT(*) FROM candidates WHERE decided_by = 'x' GROUP BY status"):
            plan = " ".join(row["detail"] for row in self.ledger._db.execute(f"EXPLAIN QUERY PLAN {query}"))
            self.assertIn("COVERING INDEX", plan)

    def test_the_papers_without_an_abstract(self):
        for n, more in enumerate(({}, {"abstract": ""}, {"abstract": "", "doi": ""}, {"abstract": "", "status": DOWNLOADED})):
            self.ledger.add(paper(n, **more))
        self.assertEqual(self.ledger.without_abstract(), ["10.1000/0001"])


class DownloadTests(Folder):
    def setUp(self):
        super().setUp()
        job = Job(search=SearchConfig(queries=["garnet"], sources=["openalex"]), screen=ScreenConfig(),
                  fetch=FetchConfig(folder=os.path.join(self.folder, "papers"), sources=["openalex"]),
                  extract=ExtractConfig())
        self.harvest = Harvest(job, os.path.join(self.folder, "out"))
        self.addCleanup(self.harvest.ledger.close)
        for patch in (mock.patch("mme.web.averageScrap.elsewhere._home", return_value=Path(self.folder, "home")),
                      mock.patch.object(module.fulltext_xml, "fetch", return_value=0),
                      mock.patch.object(self.harvest.watcher, "wait"), mock.patch.object(self.harvest.client, "pause")):
            patch.start()
            self.addCleanup(patch.stop)

    def download(self, fetch, **options):
        """(the papers Semantic Scholar was asked about in one go, the results of the download)"""
        asked = []
        with mock.patch.object(module.Downloader, "fetch", autospec=True, side_effect=fetch), \
                mock.patch.object(module.Resolver, "prefetch", lambda resolver, papers: asked.append(len(papers))):
            return asked, self.harvest.fetch(**options)

    def test_a_paper_is_read_whole_when_its_turn_comes(self):
        for n in range(90):
            self.harvest.ledger.add(paper(n))
        seen, handed, most = [], [0], [0]
        submit = module.ThreadPoolExecutor.submit

        def counted(pool, *args):
            handed[0] += 1
            most[0] = max(most[0], handed[0])
            future = submit(pool, *args)
            future.add_done_callback(lambda _: handed.__setitem__(0, handed[0] - 1))
            return future

        def fetch(downloader, candidate, *resume):
            seen.append(candidate)
            return Outcome(candidate.key, FAILED, error="publisher: HTTP 404")
        with mock.patch.object(module.ThreadPoolExecutor, "submit", counted), mock.patch.object(module, "IN_LINE", 8):
            _, results = self.download(fetch)
        self.assertEqual(results[FAILED], 90)
        self.assertEqual(len({c.key for c in seen}), 90)
        self.assertTrue(all(isinstance(c, Candidate) and c.abstract and c.authors for c in seen))
        self.assertLessEqual(most[0], 8)  # never the whole list handed to the threads
        self.assertEqual({c.attempts for c in self.harvest.ledger.each(FAILED)}, {1})

    def test_only_the_papers_asked_for_are_looked_up_ahead(self):
        """“Download at most 5”: Semantic Scholar was asked about every paper in line, 300 requests for five papers."""
        os.makedirs(self.harvest.folder, exist_ok=True)
        for n in range(40):
            self.harvest.ledger.add(paper(n))

        def fetch(downloader, candidate, *resume):
            name = f"{candidate.key[8:]}.pdf"
            Path(self.harvest.folder, name).write_bytes(b"%PDF-1.4")
            return Outcome(candidate.key, DOWNLOADED, service="osti", file=name)
        with mock.patch.object(module, "S2_BATCH_SIZE", 10):
            asked, results = self.download(fetch, limit=lambda: 5)
        self.assertEqual((asked, results[DOWNLOADED]), ([5], 5))
        self.assertEqual(len(self.harvest.ledger.keys(APPROVED)), 35)
        with mock.patch.object(module, "S2_BATCH_SIZE", 10):
            asked, results = self.download(fetch)
        self.assertEqual((asked, results[DOWNLOADED]), ([10, 10, 10, 5], 35))

    def test_stopped_while_the_papers_set_aside_are_taken_up_none_is_lost(self):
        """Their sites wanted time; the download is stopped as their turn comes, most of them not handed to a thread yet:
        each is filed as waiting, asked first by the next download."""
        for n in range(20):
            self.harvest.ledger.add(paper(n))
        stop, taken_up = RunControl(), []

        def fetch(downloader, candidate, *resume):
            if resume:
                taken_up.append(candidate.key)
                stop.set()
                return resume[0]
            return Outcome(candidate.key, FAILED, error="busy", tried=["osti"],
                           later=[FetchOption("osti", "https://www.osti.gov/1.pdf")])
        with mock.patch.object(module, "IN_LINE", 3):
            self.download(fetch, stop_event=stop)
        self.assertLess(len(taken_up), 20)
        self.assertEqual(len(self.harvest.watcher.pending("download")), 20)
        self.assertEqual({(c.attempts, c.error.split(":")[0]) for c in self.harvest.ledger.each(FAILED)}, {(0, "waiting")})

    def test_stopped_the_papers_not_started_stay_in_line(self):
        for n in range(200):
            self.harvest.ledger.add(paper(n))
        stop = threading.Event()

        def fetch(downloader, candidate, *resume):
            stop.set()
            time.sleep(0.02)
            return Outcome(candidate.key, DOWNLOADED, service="osti", file="x.pdf")
        self.download(fetch, stop_event=stop)
        done = len(self.harvest.ledger.keys(DOWNLOADED))
        self.assertTrue(1 <= done <= module.IN_LINE)
        self.assertEqual(len(self.harvest.ledger.keys(APPROVED)), 200 - done)

    def test_the_papers_already_there_are_counted_once_twenty_are_named(self):
        os.makedirs(self.harvest.folder, exist_ok=True)
        for n in range(50):
            self.harvest.ledger.add(paper(n, status=DOWNLOADED, file=f"{n}.pdf"))
            with open(os.path.join(self.harvest.folder, f"{n}.pdf"), "wb") as f:
                f.write(b"%PDF-1.4")
        with self.assertLogs(level="INFO") as said:
            self.download(lambda *a: None)
        text = "\n".join(said.output)
        self.assertEqual(text.count("Already fetched: "), 20)
        self.assertIn("30 more paper(s) fetched already are skipped.", text)


class LogTests(Folder):
    def line(self, key: str, run: str = "r1", title: str = "A title") -> None:
        download_log.add(self.folder, {"time": "2026-12-29 10:00:00", "run": run, "result": "downloaded", "key": key,
                                       "title": title})

    def test_the_log_is_read_on_from_where_it_was(self):
        follower = download_log.Follower()
        self.assertEqual(follower.last_run(self.folder), [])
        path = download_log.path_of(self.folder)
        for n, (key, run, title) in enumerate((("a", "r1", "One"), ("b", "r1", 'Two "2"\r\nlines, é'), ("a", "r1", "Again"),
                                               ("c", "r2", "Three"), ("d", "r1", "Beside it"), ("e", "r2", "Five"))):
            self.line(key, run, title)
            whole = download_log.last_run(download_log.read(self.folder))
            with mock.patch.object(download_log, "read", side_effect=AssertionError("read as a whole")):
                self.assertEqual(follower.last_run(self.folder), whole, n)
        self.assertEqual([row["key"] for row in whole], ["c", "e"])
        os.remove(path)
        self.line("z", "r3")
        self.assertEqual([row["key"] for row in follower.last_run(self.folder)], ["z"])  # a log begun again

    def test_a_line_half_written_is_read_once_it_is_whole(self):
        follower, path = download_log.Follower(), download_log.path_of(self.folder)
        self.line("a")
        whole = open(path, "rb").read()
        self.line("b", title='A "quoted"\r\ntitle')
        both = open(path, "rb").read()
        for cut in range(len(whole), len(both)):
            with open(path, "wb") as f:
                f.write(both[:cut])
            self.assertEqual([row["key"] for row in follower.last_run(self.folder)], ["a"], cut)
        with open(path, "wb") as f:
            f.write(both)
        self.assertEqual([row["title"] for row in follower.last_run(self.folder)], ["A title", 'A "quoted"\r\ntitle'])


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WidgetTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)

    def pump(self, until, seconds: float = 5.0) -> bool:
        end = time.monotonic() + seconds
        while not until() and time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        return bool(until())

    def test_a_long_table_draws_the_rows_as_they_are_scrolled_to(self):
        from mme.extraction.gui.widgets import LongTable
        made = []

        def row(key):
            made.append(key)
            return key, [key, str(int(key) % 100)], ()
        table = LongTable(self.root, [("key", "key", 80), ("n", "n", 80)])
        table.pack(fill="both", expand=True)
        keys = [str(n) for n in range(5000)]
        table.fill_from(keys, row)
        self.root.update()
        self.assertEqual((len(table), len(table.tree.get_children()), len(made)), (5000, 1000, 1000))
        table.tree.yview_moveto(1.0)
        self.assertTrue(self.pump(lambda: len(table.tree.get_children()) >= 2000))
        self.root.update()
        self.assertEqual(len(table.tree.get_children()), 2000)  # no more than what was scrolled to asks for
        self.assertEqual(table.tree.get_children(), tuple(keys[:2000]))
        table.tree.selection_set(["1500"])
        table.fill_from(keys, row)  # filled again (a step ended): the same place, the same row selected
        self.assertEqual(table.selected(), ["1500"])
        self.assertGreater(table.tree.yview()[0], 0)
        table.update_row(("1500", ["1500", "changed"], ()))
        self.assertEqual(table.tree.item("1500", "values")[1], "changed")
        table.update_row(("4999", ["4999", "changed"], ()))  # not drawn yet: nothing to change
        table.sort_by("key")
        table.sort_by("key")
        self.assertEqual(table.tree.get_children()[:2], ("4999", "4998"))  # sorted among all, not among those drawn
        table.remove_row("4998")
        self.assertEqual((len(table), table.tree.get_children()[1]), (4999, "4997"))
        table.fill([("a", ["a", "1"], ())])
        self.assertEqual(table.tree.get_children(), ("a",))

    def test_a_widget_that_shows_it_already_is_left_alone(self):
        from tkinter import ttk
        from mme.extraction.gui.progress import change
        label, bar = ttk.Label(self.root, text="12", font=("TkDefaultFont", 11, "bold")), ttk.Progressbar(self.root, value=30)
        for widget, same, other in ((label, {"text": 12, "font": ("TkDefaultFont", 11, "bold")}, {"text": "13"}),
                                    (bar, {"value": 30, "mode": "determinate"}, {"value": 31})):
            with mock.patch.object(widget, "configure", wraps=widget.configure) as configure:
                change(widget, **same)
                configure.assert_not_called()
                change(widget, **{**same, **other})
                configure.assert_called_once_with(**other)

    def test_a_bar_turns_until_it_is_told_to_stop(self):
        from tkinter import ttk
        from mme.extraction.gui import theme
        from mme.extraction.gui.progress import show_fraction, turn
        theme.apply(self.root)
        self.assertEqual(int(ttk.Style(self.root).lookup("TProgressbar", "period")), 0)  # it does not shimmer
        bar = ttk.Progressbar(self.root)
        bar.pack()
        looks = lambda: (str(bar.cget("phase")), str(bar.cget("value")))  # noqa: E731
        turn(bar)
        first = looks()
        self.assertTrue(self.pump(lambda: looks() != first))
        self.assertEqual(str(bar.cget("mode")), "indeterminate")
        show_fraction(bar, mock.Mock(fraction=lambda: 0.25))
        rest = looks()
        self.pump(lambda: False, 0.5)
        self.assertEqual((str(bar.cget("mode")), looks()), ("determinate", rest))
        self.assertEqual(float(bar.cget("value")), 250.0)

    def test_progress_lines_are_shown_once_a_second_the_latest_one(self):
        from tkinter import ttk
        from mme.extraction.gui import widgets

        class Panel(ttk.Frame, widgets.Pausable):
            def __init__(self, parent):
                super().__init__(parent)
                self.status, self.stop_event, self.on = tk.StringVar(), RunControl(), True
                self.pause_button(self)

            def running(self):
                return self.on
        panel, shown = Panel(self.root), []
        panel.status.trace_add("write", lambda *_: shown.append(panel.status.get()))
        with mock.patch.object(widgets, "SAY_EVERY", 0.3):
            for n in range(20):
                panel.show_status(f"line {n}")
            self.assertEqual(shown, ["line 0"])
            self.assertTrue(self.pump(lambda: len(shown) > 1))
            self.assertEqual(shown, ["line 0", "line 19"])
            panel.show_status("line 20")
            panel.status.set("Stopping …")  # said by the window itself: a line held back does not hide it
            self.pump(lambda: False, 0.5)
            self.assertEqual(shown[-1], "Stopping …")


if __name__ == "__main__":
    unittest.main()
