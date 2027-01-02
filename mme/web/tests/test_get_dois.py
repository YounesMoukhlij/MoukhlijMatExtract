# mme/web/tests/test_get_dois.py
"""Fetch_DOIs (step 1 of the web window), offline: how many DOIs a run adds, where they come from, and
what is kept when a run is stopped. The sources are stand-ins; nothing goes on the network."""

import argparse
import io
import csv
import os
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from pathlib import Path
from unittest import mock

from mme.web.Fetch_DOIs import get_dois as gd


def paper(name, details=True):
    """A record a source returns for DOI 10.1234/<name>, with or without its details."""
    if details:
        return gd.record(f"10.1234/{name}", f"Paper {name}", "2024", ["A. Author"], "J. Test", "stand-in")
    return gd.record(f"10.1234/{name}", basis="stand-in")


def source(table, details=True):
    """A stand-in source: `table` maps a keyword to the names of the DOIs it finds."""
    def search(keyword, limit, years):
        return [paper(name, details) for name in table.get(keyword, [])][:limit]
    return search


def run(rows, keywords, table, count=None, extra=(), used=None):
    return gd.collect(rows, keywords, [("Stand-in", source(table))], limit=100, years=None,
                      count=count, extra=extra, used=used)


def new_dois(rows, before):
    return [doi for doi in rows if doi not in before]


class AlreadyFetchedTests(unittest.TestCase):
    def test_a_second_run_adds_no_doi_twice(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print") as said:
            out = Path(folder, "dois.csv")
            rows = gd.load(out)
            run(rows, ["k1"], {"k1": ["a", "b"]})
            gd.save(rows, out)
            rows = gd.load(out)
            self.assertEqual(run(rows, ["k1"], {"k1": ["a", "b", "c"]}), 1)  # only c is new
            gd.save(rows, out)
            lines = out.with_suffix(".txt").read_text(encoding="utf-8").split()
        self.assertEqual(sorted(lines), ["10.1234/a", "10.1234/b", "10.1234/c"])
        self.assertTrue(any("2 already in the list — skipped" in str(c) for c in said.call_args_list))

    def test_a_doi_only_in_the_text_file_is_known_and_kept(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print"):
            out = Path(folder, "dois.csv")
            rows = gd.load(out)
            run(rows, ["k1"], {"k1": ["a"]})
            gd.save(rows, out)
            with out.with_suffix(".txt").open("a", encoding="utf-8") as f:
                f.write("10.1234/BY-HAND\n")  # added by hand, in another case
            rows = gd.load(out)
            self.assertIn("10.1234/by-hand", rows)
            self.assertEqual(run(rows, ["k2"], {"k2": ["by-hand", "a"]}), 0)  # both known: nothing added
            gd.save(rows, out)
            lines = out.with_suffix(".txt").read_text(encoding="utf-8").split()
        self.assertEqual(sorted(lines), ["10.1234/a", "10.1234/by-hand"])  # not dropped by the save

    def test_book_chapters_are_their_own_dois(self):
        rows = {}
        with mock.patch("builtins.print"):
            run(rows, ["k"], {"k": ["978-3-031-30477-4", "978-3-031-30477-4_3"]})
        self.assertEqual(len(rows), 2)  # a book and its chapter 3: two publications

    def test_a_keyword_a_source_already_answered_is_skipped(self):
        asked = []

        def search(keyword, limit, years):
            asked.append(keyword)
            return [paper(f"{keyword}-1"), paper(f"{keyword}-2")]
        searched, rows = {}, {}
        with mock.patch("builtins.print"):
            gd.collect(rows, ["k1", "k2"], [("Stand-in", search)], 100, None, searched=searched)
            self.assertEqual(asked, ["k1", "k2"])
            used = {}
            with mock.patch("builtins.print") as said:
                gd.collect(rows, ["k1", "k2", "k3"], [("Stand-in", search)], 100, None, used=used, searched=searched)
        self.assertEqual(asked, ["k1", "k2", "k3"])  # k1 and k2 were not asked again
        self.assertEqual(used["skipped"], 2)
        self.assertTrue(any("already fetched" in str(c) for c in said.call_args_list))
        with mock.patch("builtins.print"):
            gd.collect(rows, ["k1"], [("Stand-in", search)], 100, None, searched=searched, refresh=True)
        self.assertEqual(asked[-1], "k1")  # --refresh asks again

    def test_a_search_started_again_goes_on_from_the_searches_done(self):
        """A keyword every source answered is passed over; the count starts at the searches of the earlier runs."""
        keywords, searched = ["k1", "k2", "k3"], {}
        table = {word: [word] for word in [*keywords, "e1", "e2"]}
        asked, used, out = [], {}, io.StringIO()

        def second(keyword, limit, years):
            asked.append(keyword)
            return []
        with redirect_stdout(io.StringIO()):
            gd.collect({}, keywords, [("First", source(table))], 100, None, searched=searched, extra=["e1"])
            gd.collect({}, ["k1", "k2"], [("Second", source(table))], 100, None, searched=searched)
        with redirect_stdout(out):
            gd.collect({}, keywords, [("First", source(table)), ("Second", second)], 100, None, used=used,
                       searched=searched, extra=["e1", "e2"])
        self.assertEqual(asked, ["k3", "e2", "e1"])  # (e2, which no source has answered yet, before e1)
        said = out.getvalue()
        self.assertIn("6 of the 10 searches (keyword × source) were already fetched by the earlier runs", said)
        self.assertNotIn("] k1", said)
        self.assertIn("=== [3/3] k3   (searches done: 6 of 10; keyword 1 of 3; new DOIs so far: 0)", said)
        self.assertIn("=== [extra 1/2] e1   (searches done: 9 of 10; keyword 3 of 3;", said)
        self.assertEqual((used["base"], used["extra"], used["skipped"], used["asked"]), (3, 2, 6, 4))

    def test_a_search_cut_short_by_the_count_is_not_remembered(self):
        def search(keyword, limit, years):
            return [paper("a"), paper("b"), paper("c")]
        searched = {}
        with mock.patch("builtins.print"):
            gd.collect({}, ["k1"], [("Stand-in", search)], 100, None, count=1, searched=searched)
        self.assertEqual(searched, {})  # two of its DOIs were left out: asked again next time


class CountTests(unittest.TestCase):
    def setUp(self):
        gd._STOP.clear()

    def test_a_count_adds_exactly_that_many_new_dois_to_the_old_ones(self):
        rows = {}
        gd.add_all(rows, [paper("old1"), paper("old2")], "earlier run", "kw")
        before = set(rows)
        added = run(rows, ["k1", "k2"], {"k1": ["old1", "old2", "a", "b", "c"], "k2": ["d", "e", "f"]}, count=4)
        self.assertEqual(added, 4)
        self.assertEqual(len(new_dois(rows, before)), 4)
        self.assertTrue(before <= set(rows))  # the old DOIs are kept
        self.assertIn("k1", rows["10.1234/old1"]["keywords"])  # an old DOI found again gains the keyword

    def test_the_new_dois_are_shared_out_over_the_keywords(self):
        rows = {}
        table = {f"k{i}": [f"{i}-{n}" for n in range(10)] for i in range(4)}
        run(rows, list(table), table, count=4)
        # one new DOI from each keyword, not four from the first one
        self.assertEqual(sorted(rows), ["10.1234/0-0", "10.1234/1-0", "10.1234/2-0", "10.1234/3-0"])

    def test_a_keyword_that_adds_less_leaves_more_for_the_next(self):
        rows = {}
        table = {"k1": [], "k2": ["a", "b", "c", "d"]}
        self.assertEqual(run(rows, ["k1", "k2"], table, count=4), 4)

    def test_extra_keywords_are_used_when_the_base_ones_run_dry(self):
        rows = {}
        gd.add_all(rows, [paper("old")], "earlier run", "kw")
        used = {}
        added = run(rows, ["k1"], {"k1": ["old"], "e1": ["x", "y", "z"], "e2": ["w"]},
                    count=3, extra=["e1", "e2"], used=used)
        self.assertEqual(added, 3)
        self.assertEqual({k: used[k] for k in ("base", "extra") if k in used}, {"base": 1, "extra": 1})

    def test_without_a_count_every_keyword_is_used(self):
        rows, used = {}, {}
        added = run(rows, ["k1", "k2"], {"k1": ["a"], "k2": ["b"], "e1": ["c"], "e2": ["d"]},
                    extra=["e1", "e2"], used=used)
        self.assertEqual(added, 4)
        self.assertEqual({k: used[k] for k in ("base", "extra") if k in used}, {"base": 2, "extra": 2})

    def test_when_every_keyword_is_used_it_says_how_many_it_found(self):
        rows = {}
        self.assertEqual(run(rows, ["k1"], {"k1": ["a"], "e1": ["b"]}, count=10, extra=["e1"]), 2)

    def test_the_count_is_a_whole_number_from_one_up(self):
        self.assertEqual((gd.positive_count("1"), gd.positive_count("500")), (1, 500))
        for wrong in ("0", "-3", "abc", "2.5"):
            with self.assertRaises(argparse.ArgumentTypeError):
                gd.positive_count(wrong)


class StopTests(unittest.TestCase):
    def setUp(self):
        gd._STOP.clear()
        gd._CRITICAL.clear()

    tearDown = setUp

    def test_a_stop_during_a_change_waits_until_the_list_is_whole(self):
        rows = {}
        gd._STOP.set()  # the stop comes while the records are being added
        with self.assertRaises(gd.StopRequested):
            gd.add_all(rows, [paper("a"), paper("b")], "Stand-in", "k")
        self.assertEqual(sorted(rows), ["10.1234/a", "10.1234/b"])
        self.assertTrue(all(row["found_by"] and row["keywords"] for row in rows.values()))

    def test_a_stop_signal_raises_only_outside_a_change(self):
        gd._CRITICAL.set()
        gd._on_stop(None, None)  # no exception: the change is finished first
        gd._CRITICAL.clear()
        with self.assertRaises(gd.StopRequested):
            gd._check_stop()

    def test_what_was_found_before_a_stop_is_kept(self):
        rows = {}
        found = []

        def stops_on_the_second_keyword(keyword, limit, years):
            if found:
                raise gd.StopRequested()
            found.append(keyword)
            return [paper("a"), paper("b")]
        with self.assertRaises(gd.StopRequested):
            gd.collect(rows, ["k1", "k2"], [("Stand-in", stops_on_the_second_keyword)], 100, None)
        self.assertEqual(sorted(rows), ["10.1234/a", "10.1234/b"])


class FileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.csv = self.folder / "dois.csv"

    def test_the_list_and_the_bare_dois_are_saved_and_details_not_looked_up_say_so(self):
        rows = {}
        # ("whole", not "full": a DOI ending in /full is read as a publisher's link and trimmed)
        gd.add_all(rows, [paper("whole"), paper("bare", details=False)], "Stand-in", "k")
        gd.save(rows, self.csv, unlooked={"10.1234/bare"})
        with self.csv.open(encoding="utf-8-sig") as f:
            saved = {row["doi"]: row for row in csv.DictReader(f)}
        self.assertEqual(saved["10.1234/whole"]["title"], "Paper whole")
        self.assertEqual(saved["10.1234/bare"]["title"], gd.NOT_LOOKED_UP)
        self.assertEqual((self.folder / "dois.txt").read_text(encoding="utf-8").split(), ["10.1234/whole", "10.1234/bare"])
        # The next run looks the details up again: the mark is emptied and the DOI listed as unlooked.
        unlooked = set()
        loaded = gd.load(self.csv, unlooked)
        self.assertEqual((loaded["10.1234/bare"]["title"], unlooked), ("", {"10.1234/bare"}))

    def test_a_list_saved_again_from_excel_in_french_keeps_its_details(self):
        """Semicolons and Windows-1252: no row was recognised, and every detail was looked up again."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dois.csv"
            path.write_bytes("doi;title;year\r\n10.1000/a;Conductivité ionique;2023\r\n".encode("cp1252"))
            unlooked = set()
            rows = gd.load(path, unlooked)
        self.assertEqual([(doi, row["title"], row["year"]) for doi, row in rows.items()],
                         [("10.1000/a", "Conductivité ionique", "2023")])
        self.assertEqual(unlooked, set())

    def test_a_job_file_that_cannot_be_read_is_said_in_one_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "job.yaml"
            path.write_text("search:\n  queries: [a\n  years: [2015, 2026]\n", encoding="utf-8")
            with self.assertRaises(ValueError) as said:
                gd.load_job(path)
        self.assertIn("line 3, column 8", str(said.exception))

    def test_a_detail_looked_up_and_not_found_says_not_listed(self):
        rows = {}
        gd.add_all(rows, [paper("bare", details=False)], "Stand-in", "k")
        gd.save(rows, self.csv)  # its look-up ran: it is not in unlooked
        with self.csv.open(encoding="utf-8-sig") as f:
            self.assertEqual(next(csv.DictReader(f))["title"], gd.NOT_LISTED)


    def test_a_run_looks_up_only_the_details_never_looked_up(self):
        rows = {}
        gd.add_all(rows, [paper("whole"), paper("in-vain", details=False), paper("waiting", details=False)], "Stand-in", "k")
        gd.save(rows, self.csv, unlooked={"10.1234/waiting"})  # in-vain was looked up already: OpenAlex has no more
        with self.csv.with_suffix(".txt").open("a", encoding="utf-8") as f:
            f.write("10.1234/by-hand\n")  # added by hand: never looked up
        job = self.folder / "job.yaml"
        job.write_text("search:\n  queries: [garnet]\n", encoding="utf-8")
        for flags, wanted in (([], {"10.1234/waiting", "10.1234/by-hand"}),
                              (["--refresh"], {"10.1234/in-vain", "10.1234/waiting", "10.1234/by-hand"})):
            before = {path: path.read_bytes() for path in (self.csv, self.csv.with_suffix(".txt"))}
            asked = []
            with mock.patch.object(gd, "enter_project_home"), mock.patch.object(gd, "collect", return_value=0), \
                    mock.patch.object(gd, "recheck", return_value=0), \
                    mock.patch.object(gd, "fill_details", side_effect=lambda rows, only: asked.append(set(only))), \
                    redirect_stdout(io.StringIO()):
                gd.main(["--job", str(job), "--out", str(self.csv), *flags])
            self.assertEqual(asked, [wanted], flags)
            for path, content in before.items():  # each run starts from the same list
                path.write_bytes(content)


    def test_a_look_up_without_an_answer_is_still_to_do(self):
        import requests

        def refused(code):
            response = requests.Response()
            response.status_code = code
            return requests.HTTPError(str(code), response=response)

        def get(url, *args):
            if "openalex" in url:
                return mock.Mock(json=lambda: {"results": []})
            raise refused(404 if "unknown" in url else 503)
        rows = {}
        gd.add_all(rows, [paper(name, details=False) for name in ("unknown", "busy", "over")], "Stand-in", "k")
        with mock.patch.object(gd, "get", side_effect=get), mock.patch.object(gd, "CROSSREF_LOOKUPS", 2):
            self.assertEqual(gd.fill_details(rows), {"10.1234/busy", "10.1234/over"})
        with mock.patch.object(gd, "get", side_effect=requests.ConnectionError()):  # no network at all
            self.assertEqual(gd.fill_details(rows), set(rows))


class OpenSourcesTests(unittest.TestCase):
    def test_only_open_indexes_are_asked(self):
        self.assertEqual([name for name, _, _ in gd.SOURCES], ["OpenAlex", "Crossref", "Semantic Scholar", "arXiv"])


class KeywordTests(unittest.TestCase):
    def test_extra_keywords_mix_topics_and_properties_without_repeats(self):
        base = ["argyrodite ionic conductivity"]
        extra = gd.extra_keywords(base, ["argyrodite", "garnet", "ion transport"],
                                  ["ionic conductivity", "activation energy", "ion transport"])
        self.assertNotIn("argyrodite ionic conductivity", extra)  # a base keyword is not asked twice
        self.assertNotIn("ion transport ion transport", extra)    # nor a pair that repeats itself
        self.assertEqual(len(extra), len(set(extra)))
        # from one keyword to the next, the topic or the property changes
        self.assertTrue(all(a.split()[0] != b.split()[0] or a.split()[-1] != b.split()[-1]
                            for a, b in zip(extra, extra[1:])))
        self.assertIn("garnet activation energy", extra)

    def test_a_topic_off_the_main_one_is_kept_on_it(self):
        extra = gd.extra_keywords([], ["solid electrolyte", "solid-state electrolyte", "graph neural network"],
                                  ["shear modulus"], anchor="solid electrolyte")
        self.assertIn("graph neural network shear modulus solid electrolyte", extra)
        self.assertIn("solid electrolyte shear modulus", extra)         # already on the topic: no anchor
        self.assertIn("solid-state electrolyte shear modulus", extra)   # shares "electrolyte": no anchor


class OpenAlexTests(unittest.TestCase):
    def test_the_anchor_is_the_main_topic_only_when_most_queries_are_about_it(self):
        sse = ["solid electrolyte ionic conductivity", "solid electrolyte activation energy", "LLZO diffusion"]
        self.assertEqual(gd.main_topic(sse, ["solid electrolyte", "garnet"]), "solid electrolyte")
        # A job about two families: its first topic word is one family, not what every keyword is about.
        two = ["garnet electrolyte conductivity", "NASICON conductivity", "LATP activation energy", "NZSP diffusion"]
        self.assertIsNone(gd.main_topic(two, ["garnet", "NASICON", "LATP"]))
        extra = gd.extra_keywords(two, ["garnet", "NASICON"], ["ionic conductivity"], anchor=gd.main_topic(two, ["garnet", "NASICON"]))
        self.assertIn("NASICON ionic conductivity", extra)
        self.assertFalse(any("NASICON" in k and "garnet" in k for k in extra))

    def test_a_job_file_given_saves_into_its_own_doi_list(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder, "job.yaml")
            job.write_text("search:\n  queries: [garnet]\n  doi_list: lists/dois_garnet.csv\n", encoding="utf-8")
            loaded = gd.load_job(job)
        self.assertEqual(gd.list_of(loaded, None), gd.PROJECT_HOME / "lists" / "dois_garnet.csv")
        self.assertEqual(gd.list_of(loaded, Path("/tmp/mine.csv")), Path("/tmp/mine.csv"))  # --out wins
        self.assertEqual(gd.list_of({}, None), gd.OUTPUT)  # no job list: the shared one

    def test_pages_past_the_first_only_with_a_key(self):
        pages = [{"results": [{"doi": "https://doi.org/10.1234/a"}], "meta": {"next_cursor": "page-2"}},
                 {"results": [{"doi": "https://doi.org/10.1234/b"}], "meta": {"next_cursor": None}}]
        for key, wanted in (("", 1), ("key", 2)):  # OpenAlex refuses (HTTP 401) a second page without a key
            answers = iter(pages)
            with mock.patch.dict(os.environ, {"OPENALEX_API_KEY": key}), \
                    mock.patch.object(gd, "get", side_effect=lambda url, params: mock.Mock(json=lambda: next(answers))) as get:
                self.assertEqual(len(gd.from_openalex("garnet", 200, None)), wanted, key)
            self.assertEqual(get.call_count, wanted)



class WatcherTests(unittest.TestCase):
    def test_a_keyword_search_a_source_refused_is_asked_again_after_a_pause_and_counted(self):
        import requests
        answers = {"garnet": [429, None], "argyrodite": [None]}  # garnet: "too many requests", then an answer

        def search(keyword, limit, years):
            code = answers[keyword].pop(0)
            if code:
                response = requests.Response()
                response.status_code = code
                raise requests.HTTPError(f"{code} Too Many Requests", response=response)
            return [paper(f"{keyword}-1"), paper(f"{keyword}-2")]
        rows, used, searched, pauses = {}, {}, {}, []
        with mock.patch.object(gd.runcontrol, "sleep", pauses.append), redirect_stdout(io.StringIO()), \
                mock.patch.object(gd, "REFUSED_REST", 0):  # (sitting out is tested on its own)
            added = gd.collect(rows, ["garnet", "argyrodite"], [("Stand-in", search)], limit=100, years=None,
                               used=used, searched=searched)
            self.assertEqual((added, len(used["refused"])), (2, 1))  # argyrodite answered; garnet kept
            later = gd.recheck(rows, used, searched, None, added=added)
        self.assertEqual((later, pauses), (2, [120]))  # one round, after two minutes, brought garnet's two DOIs
        self.assertEqual(sorted(rows), ["10.1234/argyrodite-1", "10.1234/argyrodite-2", "10.1234/garnet-1", "10.1234/garnet-2"])
        self.assertIn(gd.search_key("Stand-in", "garnet", None), searched)  # answered: not asked again next run
        report = gd.watch_report(used, 0, len(rows))
        self.assertIn("keywords checked: 2", report)
        self.assertIn("3 asked, 2 answered, 1 of them on a later try, 0 still refused", report)
        self.assertIn("4 new, 4 in the list", report)

    def test_a_failure_that_is_an_answer_is_not_asked_again(self):
        import requests

        def search(keyword, limit, years):
            response = requests.Response()
            response.status_code = 400
            raise requests.HTTPError("400 Bad Request", response=response)
        used = {}
        with redirect_stdout(io.StringIO()):
            gd.collect({}, ["garnet"], [("Stand-in", search)], limit=100, years=None, used=used)
        self.assertEqual(used.get("refused") or [], [])


class ParallelSourceTests(unittest.TestCase):
    def setUp(self):
        gd._STOP.clear()

    def test_the_sources_of_a_keyword_are_asked_at_the_same_time(self):
        both = threading.Barrier(2, timeout=5)  # asked one after the other, the first would wait in vain

        def stand_in(name):
            def search(keyword, limit, years):
                both.wait()
                return [paper(f"{name}-{keyword}")]
            return search
        rows, out = {}, io.StringIO()
        with redirect_stdout(out):
            added = gd.collect(rows, ["k"], [("First", stand_in("a")), ("Second", stand_in("b"))], 100, None)
        self.assertEqual(added, 2)
        said = out.getvalue()
        self.assertLess(said.index("First:"), said.index("Second:"))  # answers are added in the order of the sources

    def test_a_share_filled_by_one_source_takes_no_new_doi_from_the_next(self):
        rows = {"10.1234/old": gd.new_row("10.1234/old")}
        sources = [("First", source({"k": ["x"]})), ("Second", source({"k": ["y", "old"]}))]
        with redirect_stdout(io.StringIO()):
            added = gd.collect(rows, ["k"], sources, 100, None, count=1)
        self.assertEqual((added, sorted(rows)), (1, ["10.1234/old", "10.1234/x"]))
        self.assertIn("Second", rows["10.1234/old"]["found_by"])  # a DOI already in the list still gains its source


    def test_a_source_that_refuses_its_key_is_asked_once(self):
        from mme.web.averageScrap.http import HttpError
        asked = []

        def refusing(keyword, limit, years):
            asked.append(keyword)
            raise HttpError("https://api.example.org/v1?key=SECRET", 403, '{ "message":"You cannot consume this service" }')
        refusing.key_name = "WOS_API_KEY"
        keywords, used, out = ["k1", "k2", "k3"], {}, io.StringIO()
        with redirect_stdout(out):
            added = gd.collect({}, keywords, [("Web of Science", refusing), ("Up", source({k: [k] for k in keywords}))],
                               100, None, used=used, extra=["e1"])
        self.assertEqual((asked, added), (["k1"], 3))
        said = out.getvalue()
        self.assertEqual(said.count("Web of Science"), 1)
        self.assertIn("Web of Science: refused (HTTP 403: You cannot consume this service) — not asked again in this run. "
                      "Is WOS_API_KEY right", said)
        self.assertNotIn("SECRET", said)
        self.assertEqual((used.get("refused") or [], used["asked"], used["answered"]), ([], 5, 4))
        self.assertIn("Web of Science refused its key (HTTP 403: You cannot consume this service) and was left out",
                      gd.watch_report(used, 0, 3))

    def test_the_searches_missed_are_listed_with_their_reason(self):
        import csv
        import tempfile
        from mme.web.averageScrap.http import HttpError

        def refusing(keyword, limit, years):
            raise HttpError("https://api.example.org/v1", 403, '{ "message":"You cannot consume this service" }')

        def one_fails(keyword, limit, years):
            if keyword == "k2":
                raise HttpError("https://api.example.org/v1", 400)
            return []
        sources = [("Web of Science", refusing), ("Moody", one_fails), ("Up", source({"k1": ["a"]}))]
        used, searched, out = {}, {}, io.StringIO()
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(out):
            path = gd.missed_path(Path(folder) / "dois_x.csv")
            gd.collect({}, ["k1", "k2"], sources, 100, None, used=used, searched=searched, extra=["e1"])
            gd.report_missed(gd.missed_searches(used, searched, sources, None), path)
            with path.open(encoding="utf-8-sig", newline="") as file:
                listed = list(csv.reader(file))
            self.assertEqual(path.name, "dois_x.missed.csv")
            gd.report_missed([], path)
            self.assertFalse(path.exists())  # nothing missed: the list of the run before goes
        refused = "key refused (HTTP 403: You cannot consume this service)"
        self.assertEqual(listed, [
            ["source", "keyword", "keyword_from", "why"], ["Web of Science", "k1", "the job", refused],
            ["Web of Science", "k2", "the job", refused], ["Moody", "k2", "the job", "failed (HTTP 400)"],
            ["Web of Science", "e1", "topic and property words", refused]])
        self.assertIn(f"Missed searches: 4, asked again by the next run — Web of Science: 3 ({refused}); "
                      "Moody: 1 (failed (HTTP 400)). Listed one by one in ", out.getvalue())

    def test_the_keywords_missed_by_the_most_sources_are_asked_first(self):
        asked = []

        def answering(name):
            def search(keyword, limit, years):
                asked.append((name, keyword))
                return []
            return name, search
        missed = {("A", "k4"): {}, ("B", "k4"): {}, ("B", "k 2"): {}, ("B", "e 3"): {}, ("Gone", "k1"): {}}
        searched = {gd.search_key("B", "e3", None): {"depth": 0, "at": ""}}
        with redirect_stdout(io.StringIO()):
            gd.collect({}, ["k1", "K-2", "k3", "k4"], [answering("A"), answering("B")], 100, None, extra=["e1", "e 3"],
                       used={}, searched=searched, missed=missed)
        self.assertEqual([keyword for name, keyword in asked if name == "B"], ["k4", "K-2", "k1", "k3", "e 3", "e1"])

    def test_a_run_stopped_early_keeps_the_searches_missed_before_that_it_did_not_come_to(self):
        import tempfile
        sources, years, depths = [("A", source({})), ("B", source({}))], [2000, 2020], {"k1": 100, "K-2": 100, "e1": 40}
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            path = Path(folder) / "dois_x.missed.csv"
            self.assertEqual(gd.load_missed(path), {})
            gd.report_missed([("A", "k1", True, "failed (HTTP 400)"), ("A", "k 2", True, "refused"), ("B", "e1", False, "not reached"),
                              ("B", "gone", False, "refused"), ("Left out", "k1", True, "refused")], path)
            before = gd.load_missed(path)
        self.assertEqual(len(before), 5)
        searched = {gd.search_key("A", "k1", years): {"depth": 100, "at": gd.datetime.now(gd.timezone.utc).isoformat()}}
        self.assertEqual(gd.still_missed(before, [], searched, sources, years, depths),
                         [("A", "K-2", True, "refused"), ("B", "e1", False, "not reached")])
        now = [("B", "e1", False, "refused: too many requests, or no answer")]  # missed again: said once, as it is now
        self.assertEqual(gd.still_missed(before, now, searched, sources, years, depths), [("A", "K-2", True, "refused")])

    def test_a_source_whose_limit_is_used_up_for_hours_is_not_waited_for(self):
        from mme.web.averageScrap.http import HttpError
        asked, waits = [], []

        def used_up(keyword, limit, years):
            asked.append(keyword)
            raise HttpError("https://api.example.org/v1", 429, rest=7200.0)
        used, searched, sources = {}, {}, [("Spent", used_up), ("Up", source({"k1": ["a"], "k2": ["b"], "k3": ["c"]}))]
        with redirect_stdout(io.StringIO()), mock.patch.object(gd.runcontrol, "sleep", waits.append):
            gd.collect({}, ["k1", "k2", "k3"], sources, 100, None, used=used, searched=searched)
            gd.recheck({}, used, searched, None)
        self.assertEqual((asked, waits), (["k1"], []))
        self.assertEqual([(name, keyword) for name, keyword, _, _ in gd.missed_searches(used, searched, sources, None)],
                         [("Spent", "k1"), ("Spent", "k2"), ("Spent", "k3")])

    def test_a_403_that_says_the_limit_is_used_up_is_asked_later_and_a_wrong_key_is_not(self):
        from mme.web.averageScrap.http import HttpError
        spent, wrong = HttpError("https://x", 403, "Developer Over Rate", over_limit=True), HttpError("https://x", 403, "Forbidden")
        self.assertEqual((gd.refused_now(spent), gd.denied(spent)), (True, False))
        self.assertEqual((gd.refused_now(wrong), gd.denied(wrong)), (False, True))

    def test_a_search_the_count_cut_short_or_never_reached_is_not_missed(self):
        used, searched = {}, {}
        sources = [("Up", source({"k1": ["a", "b", "c"], "k2": ["d"]}))]
        with redirect_stdout(io.StringIO()):
            gd.collect({}, ["k1", "k2"], sources, 100, None, count=1, used=used, searched=searched)
        self.assertEqual(gd.missed_searches(used, searched, sources, None), [])

    def test_a_source_that_answers_is_left_out_only_after_refusals_in_a_row(self):
        from mme.web.averageScrap.http import HttpError
        asked, refuses = [], {"k2", "k4", "k5", "k6"}

        def moody(keyword, limit, years):
            asked.append(keyword)
            if keyword in refuses:
                raise HttpError("https://api.example.org/", 403)
            return []
        with redirect_stdout(io.StringIO()):
            gd.collect({}, [f"k{n}" for n in range(1, 9)], [("Moody", moody)], 100, None)
        self.assertEqual(asked, ["k1", "k2", "k3", "k4", "k5", "k6"])

    def test_keywords_left_only_to_a_source_that_refused_its_key_are_passed_over(self):
        from mme.web.averageScrap.http import HttpError

        def refusing(keyword, limit, years):
            raise HttpError("https://api.example.org/", 401)
        searched, used, out = {}, {}, io.StringIO()
        with redirect_stdout(io.StringIO()):
            gd.collect({}, ["k1", "k2", "k3"], [("Up", source({}))], 100, None, searched=searched)
        with redirect_stdout(out):
            gd.collect({}, ["k1", "k2", "k3"], [("Down", refusing), ("Up", source({}))], 100, None, searched=searched,
                       used=used)
        self.assertEqual(out.getvalue().count("=== ["), 1)
        self.assertEqual(used["base"], 3)

    def test_a_source_that_refused_sits_out_the_next_keywords(self):
        import requests
        asked = []

        def down(keyword, limit, years):
            asked.append(keyword)
            raise requests.Timeout("read timed out")
        used, out = {}, io.StringIO()
        with redirect_stdout(out):
            gd.collect({}, ["k1", "k2", "k3"], [("Down", down), ("Up", source({"k2": ["a"]}))], 100, None, used=used)
        self.assertEqual(asked, ["k1"])  # asked once, then left out while it rests
        self.assertEqual([keyword for _, _, keyword, _ in used["refused"]], ["k1", "k2", "k3"])  # all for the watcher
        self.assertIn("sitting out", out.getvalue())

    def test_a_slow_source_does_not_hold_up_the_others_and_its_answers_are_all_added(self):
        fast_done, order = threading.Event(), []

        def fast(keyword, limit, years):
            order.append(keyword)
            if keyword == "k3":
                fast_done.set()
            return [paper(f"fast-{keyword}")]

        def slow(keyword, limit, years):
            self.assertTrue(fast_done.wait(10))  # its first answer comes only once the fast one had every keyword
            return [paper(f"slow-{keyword}")]
        rows, used, searched, out = {}, {}, {}, io.StringIO()
        with redirect_stdout(out), mock.patch.object(gd, "PATIENCE", 0.05):
            added = gd.collect(rows, ["k1", "k2", "k3"], [("Slow", slow), ("Fast", fast)], 100, None, used=used,
                               searched=searched)
        self.assertEqual((added, order), (6, ["k1", "k2", "k3"]))
        self.assertEqual(len(searched), 6)  # each search remembered as done
        self.assertEqual((used["base"], used["answered"]), (3, 6))
        self.assertIn("Waiting for the slower sources", out.getvalue())
        self.assertEqual(set(rows["10.1234/slow-k2"]["keywords"]), {"k2"})  # under its own keyword, however late

    def test_keywords_left_to_a_slow_source_do_not_hold_up_the_new_ones(self):
        """Started again: the fast source has done k1, k2 and e1; it gets e2 while the slow one is still on k1."""
        fast_done, asked, searched = threading.Event(), [], {}
        for word, depth in (("k1", 100), ("k2", 100), ("e1", 50)):
            searched[gd.search_key("Fast", word, None)] = {
                "depth": depth, "at": gd.datetime.now(gd.timezone.utc).isoformat()}

        def fast(keyword, limit, years):
            asked.append(keyword)
            fast_done.set()
            return [paper(f"fast-{keyword}")]

        def slow(keyword, limit, years):
            self.assertTrue(fast_done.wait(10), "the slow source held up the fast one")
            return [paper(f"slow-{keyword}")]
        rows, out = {}, io.StringIO()
        with redirect_stdout(out), mock.patch.object(gd, "PATIENCE", 0.05):
            gd.collect(rows, ["k1", "k2"], [("Slow", slow), ("Fast", fast)], 100, None, searched=searched,
                       extra=["e1", "e2"])
        self.assertEqual(asked, ["e2"])
        self.assertTrue({"10.1234/slow-k1", "10.1234/slow-k2", "10.1234/fast-e2"} <= set(rows))
        said = out.getvalue()
        self.assertLess(said.index("] e2"), said.index("] e1"))  # the one with the most sources left to ask

    def test_a_slow_source_is_waited_for_on_the_base_keywords_only(self):
        fast_done, asked = threading.Event(), []

        def fast(keyword, limit, years):
            if keyword == "e3":
                fast_done.set()
            return [paper(f"fast-{keyword}")]

        def slow(keyword, limit, years):
            asked.append(keyword)
            self.assertTrue(fast_done.wait(10))
            time.sleep(0.2)  # the fast source's last answer is taken in meanwhile
            return [paper(f"slow-{keyword}")]
        rows, used, searched, out = {}, {}, {}, io.StringIO()
        with redirect_stdout(out), mock.patch.object(gd, "PATIENCE", 0.05), mock.patch.object(gd, "WAITING_SAID", 0):
            added = gd.collect(rows, ["k1", "k2"], [("Slow", slow), ("Fast", fast)], 100, None, used=used,
                               searched=searched, extra=["e1", "e2", "e3"])
        self.assertEqual(asked, ["k1", "k2"])
        self.assertEqual((added, used["left"]), (7, {"Slow": 3}))
        self.assertNotIn(gd.search_key("Slow", "e1", None), searched)  # not done: the next run asks it
        self.assertEqual((used["asked"], used["answered"]), (7, 7))
        said = out.getvalue()
        self.assertIn("3 searches of the extra keywords, not reached by the slower sources, are left for the next run: "
                      "Slow (3)", said)
        self.assertIn("0 of 2 done, left: Slow (2)   (new DOIs so far: 5)", said)
        self.assertIn("1 of 2 done, left: Slow (1)   (new DOIs so far: 6)", said)  # said again as it goes
        self.assertIn("3 of the extra keywords left for the next run", gd.watch_report(used, 0, len(rows)))

    def test_the_watcher_asks_again_the_base_keywords_only_once_extra_ones_were_used(self):
        import requests

        def down(keyword, limit, years):
            raise requests.Timeout("read timed out")
        used = {}
        with redirect_stdout(io.StringIO()):
            gd.collect({}, ["k1"], [("Down", down), ("Up", source({"k1": ["a"], "e1": ["b"], "e2": ["c"]}))], 100, None,
                       used=used, extra=["e1", "e2"])
        self.assertEqual([keyword for _, _, keyword, _ in used["refused"]], ["k1"])
        self.assertEqual(used["left"], {"Down": 2})

    def test_a_late_answer_never_goes_over_the_count(self):
        def slow(keyword, limit, years):
            time.sleep(0.3)
            return [paper(f"slow-{keyword}-{n}") for n in range(5)]
        rows = {}
        with redirect_stdout(io.StringIO()), mock.patch.object(gd, "PATIENCE", 0.05):
            added = gd.collect(rows, ["k1", "k2"], [("Slow", slow), ("Fast", source({"k1": ["a"], "k2": []}))], 100, None,
                               count=3)
        self.assertEqual((added, len(rows)), (3, 3))

    def test_the_extra_keywords_wait_for_the_slower_sources_when_a_count_is_asked(self):
        def slow(keyword, limit, years):
            time.sleep(0.3)
            return [paper(f"slow-{keyword}-{n}") for n in range(5)]
        used = {}
        with redirect_stdout(io.StringIO()), mock.patch.object(gd, "PATIENCE", 0.05):
            added = gd.collect({}, ["k1"], [("Slow", slow), ("Fast", source({"k1": [], "e1": []}))], 100, None, count=5,
                               extra=["e1"], used=used)
        self.assertEqual((added, used.get("extra", 0)), (5, 0))  # the slow source had enough: no extra keyword

    def test_a_source_that_refused_goes_on_with_its_line_after_its_rest(self):
        import requests
        asked = []

        def once_down(keyword, limit, years):
            asked.append(keyword)
            if len(asked) == 1:
                raise requests.Timeout("read timed out")
            return [paper(f"back-{keyword}")]

        def other(keyword, limit, years):
            time.sleep(0.15)
            return []
        used = {}
        with redirect_stdout(io.StringIO()), mock.patch.object(gd, "REFUSED_REST", 0.2):
            added = gd.collect({}, ["k1", "k2", "k3", "k4"], [("Down", once_down), ("Up", other)], 100, None, used=used)
        self.assertEqual((asked, added), (["k1", "k2", "k3", "k4"], 3))
        self.assertEqual([keyword for _, _, keyword, _ in used["refused"]], ["k1"])  # only the refused one is left

    def test_a_source_that_keeps_refusing_is_left_to_the_watcher(self):
        import requests
        asked = []

        def down(keyword, limit, years):
            asked.append(keyword)
            raise requests.Timeout("read timed out")
        keywords, used = [f"k{n}" for n in range(6)], {}
        with redirect_stdout(io.StringIO()), mock.patch.object(gd, "REFUSED_REST", 0):
            gd.collect({}, keywords, [("Down", down)], 100, None, used=used)
        self.assertEqual(asked, keywords[:gd.REFUSALS_IN_A_ROW])
        self.assertEqual(sorted(k for _, _, k, _ in used["refused"]), keywords)
        asked.clear()
        with redirect_stdout(io.StringIO()), mock.patch.object(gd.runcontrol, "sleep"):
            gd.recheck({}, used, {}, None)
        self.assertEqual(len(asked), 4 * gd.REFUSALS_IN_A_ROW)  # a few a round, not its whole line each time
        self.assertEqual(len(used["refused"]), 6)

    def test_stop_in_the_window_ends_the_search_and_its_threads(self):
        control, ended = gd.runcontrol.RunControl(), []

        def endless(keyword, limit, years):
            try:
                gd.runcontrol.sleep(30)
            finally:
                ended.append(keyword)
        began = time.monotonic()
        with gd.runcontrol.bound(control), redirect_stdout(io.StringIO()):
            threading.Timer(0.3, control.set).start()
            with self.assertRaises(gd.runcontrol.StepStopped):
                gd.collect({}, ["k1", "k2"], [("Endless", endless)], 100, None)
        time.sleep(0.5)
        self.assertLess(time.monotonic() - began, 10)
        self.assertEqual(ended, ["k1"])

    def test_the_threads_left_when_the_count_is_reached_end_without_stopping_the_step(self):
        control, ended = gd.runcontrol.RunControl(), threading.Event()

        def endless(keyword, limit, years):
            try:
                gd.runcontrol.sleep(30)
            finally:
                ended.set()
        with gd.runcontrol.bound(control), redirect_stdout(io.StringIO()), mock.patch.object(gd, "PATIENCE", 0.05):
            added = gd.collect({}, ["k1"], [("Endless", endless), ("Fast", source({"k1": ["a"]}))], 100, None, count=1)
        self.assertTrue(ended.wait(5))
        self.assertEqual((added, control.is_set()), (1, False))


class RestTests(unittest.TestCase):
    URL = "https://api.example.org/works"

    def setUp(self):
        gd._RESTING.clear()
        self.addCleanup(gd._RESTING.clear)

    @staticmethod
    def answer(code, **headers):
        import requests
        response = requests.Response()
        response.status_code = code
        response.headers.update(headers)
        response.raw = io.BytesIO(b"")
        return response

    def test_a_limit_used_up_for_hours_rests_the_source_instead_of_retrying(self):
        asked = []

        def refuse(*a, **k):
            asked.append(1)
            return self.answer(429, **{"Retry-After": "7200"})
        with mock.patch.object(gd.SESSION, "get", refuse), mock.patch.object(gd.runcontrol, "sleep") as slept:
            with self.assertRaises(gd.SourceResting) as first:
                gd.get(self.URL)
            with self.assertRaises(gd.SourceResting):
                gd.get(self.URL + "?page=2")
        self.assertEqual(len(asked), 1)  # the second request was not sent
        slept.assert_not_called()  # no retry waited for
        self.assertTrue(gd.refused_now(first.exception))  # the watcher asks the search again later
        self.assertIn("2 h", str(first.exception))

    def test_a_budget_reset_sent_with_a_too_fast_refusal_does_not_rest_the_source(self):
        ok = self.answer(200)
        answers = [self.answer(429, **{"X-RateLimit-Reset": "8000", "X-RateLimit-Remaining": "900"}), ok]
        with mock.patch.object(gd.SESSION, "get", lambda *a, **k: answers.pop(0)), \
                mock.patch.object(gd.runcontrol, "sleep") as slept:
            self.assertIs(gd.get(self.URL), ok)
        slept.assert_called_once()  # a short wait, then asked again
        self.assertEqual(gd._RESTING, {})

    def test_a_budget_used_up_rests_the_source_until_its_reset(self):
        refused = self.answer(429, **{"X-RateLimit-Reset": "8000", "X-RateLimit-Remaining-USD": "0"})
        self.assertEqual(gd._limit_reset(refused), 8000)
        with mock.patch.object(gd.SESSION, "get", lambda *a, **k: refused):
            with self.assertRaises(gd.SourceResting):
                gd.get(self.URL)

    def test_a_rest_ends_at_its_time(self):
        gd._RESTING["api.example.org"] = 0.0  # its time has come
        ok = self.answer(200)
        with mock.patch.object(gd.SESSION, "get", return_value=ok):
            self.assertIs(gd.get(self.URL), ok)


class SmallCollectionTests(unittest.TestCase):
    def test_a_small_collection_is_asked_the_job_s_own_keywords_only(self):
        asked, rows, used, searched = [], {}, {}, {}

        def small(keyword, limit, years):
            asked.append(keyword)
            return []
        small.own_keywords_only = True
        sources = [("Large", source({"extra 1": ["a"]})), ("Small", small)]
        with mock.patch("builtins.print") as said:
            gd.collect(rows, ["k1", "k2"], sources, 100, None, extra=["extra 1"], used=used, searched=searched)
        self.assertEqual(asked, ["k1", "k2"])
        self.assertIn("10.1234/a", rows)
        self.assertTrue(any("searches done: 4 of 5" in str(c) for c in said.call_args_list), said.call_args_list)
        self.assertEqual(gd.missed_searches(used, searched, sources, None), [])  # not asked is not missed
        with mock.patch("builtins.print"):
            gd.collect(rows, ["k1", "k2"], sources, 100, None, extra=["extra 1"], used={}, searched=searched)
        self.assertEqual(asked, ["k1", "k2"])  # and an extra keyword the others answered is passed over


class ProgramSourceTests(unittest.TestCase):
    def test_the_job_s_other_sources_are_searched_and_those_without_their_key_are_named(self):
        from mme.web.tests.test_web import FakeSession, client_for
        with mock.patch.dict(os.environ, {"CORE_API_KEY": ""}):
            searches, skipped = gd.job_sources(["openalex", "hal", "core", "osti", "nothing-of-that-name"],
                                               client=client_for(FakeSession()))
        self.assertEqual([name for name, _ in searches], ["OpenAlex", "HAL", "OSTI"])
        self.assertEqual(skipped, ["CORE"])

    def test_a_job_with_none_of_the_four_still_asks_them(self):
        from mme.web.tests.test_web import FakeSession, client_for
        searches, _ = gd.job_sources(["hal"], client=client_for(FakeSession()))
        self.assertEqual([name for name, _ in searches], ["OpenAlex", "Crossref", "Semantic Scholar", "arXiv", "HAL"])

    def test_a_program_source_gives_its_dois_as_records(self):
        from mme.web.averageScrap.ledger import Candidate
        from mme.web.tests.test_web import FakeSession, client_for
        label, search = gd.program_source("hal", client_for(FakeSession()))
        found = [Candidate(key="a", doi="10.1/A", title="Paper A", year=2024, authors=["X"], journal="J"),
                 Candidate(key="b", title="No DOI")]
        with mock.patch("mme.web.averageScrap.sources.hal.HAL.search", return_value=iter(found)):
            records = search("k", 100, None)
        self.assertEqual(label, "HAL")
        self.assertEqual(records, [gd.record("10.1/A", "Paper A", 2024, ["X"], "J", "given by HAL")])

    def test_a_refusal_of_a_program_source_is_asked_again_later(self):
        from mme.web.averageScrap.http import HttpError
        self.assertTrue(gd.refused_now(HttpError("https://x", 429)))
        self.assertTrue(gd.refused_now(HttpError("https://x", 503)))
        self.assertFalse(gd.refused_now(HttpError("https://x", 400)))


class SettingsChangedDuringARun(unittest.TestCase):
    """The job file saved again while Fetch DOIs runs: the run goes on with the new settings."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.job, self.csv = self.folder / "job.yaml", self.folder / "dois.csv"
        self.saves, self.asked = 0, []

    def save(self, queries, sources=("a", "b"), years=(2000, 2020), most=50):
        self.job.write_text(f"search:\n  queries: [{', '.join(queries)}]\n  sources: [{', '.join(sources)}]\n"
                            f"  years: [{years[0]}, {years[1]}]\n  max_per_query: {most}\n", encoding="utf-8")
        self.saves += 1
        os.utime(self.job, (2_000_000_000 + self.saves,) * 2)

    def fetch(self, on_search, *flags, pauses=None):
        """Runs the command on stand-in sources; `on_search(name, keyword)` is called as each search is asked."""
        def searches(wanted, client=None, contact=""):
            def make(name):
                def search(keyword, limit, years):
                    self.asked.append((name, keyword, years, limit))
                    on_search(name, keyword)
                    return [paper(f"{name}-{keyword}-{years[0]}")]
                return search
            return [(name, make(name)) for name in wanted], []
        printed = io.StringIO()
        with mock.patch.object(gd, "enter_project_home"), mock.patch.object(gd, "job_sources", searches), \
                mock.patch.object(gd, "LOOK_EVERY", 0.0), mock.patch.object(gd, "fill_details", return_value=set()), \
                mock.patch("mme.web.averageScrap.keycheck.print_at_start"), \
                mock.patch.object(gd.runcontrol, "sleep", pauses or (lambda seconds: None)), redirect_stdout(printed):
            gd.main(["--job", str(self.job), "--out", str(self.csv), "--no-expand", *flags])
        return printed.getvalue()

    def once(self, name, keyword, change):
        """An `on_search` that saves other settings the first time `name` is asked `keyword`."""
        left = [change]

        def on_search(asked_of, asked):
            if (asked_of, asked) == (name, keyword) and left:
                left.pop()()
        return on_search

    def test_a_keyword_added_is_asked_and_one_taken_away_is_not(self):
        self.save(["k1", "k2", "k3"], sources=["a"])
        said = self.fetch(self.once("a", "k1", lambda: self.save(["k1", "k3", "k4"], sources=["a"])))
        self.assertEqual([keyword for _, keyword, _, _ in self.asked], ["k1", "k3", "k4"])
        self.assertIn("followed from now on: keywords (1 added, 1 taken away)", said)
        self.assertIn("3 of the 3 keywords", said)
        self.assertIn("3 asked, 3 answered", said)

    def test_a_source_taken_away_is_asked_no_more_and_put_back_is_asked_all_it_missed(self):
        self.save(["k1", "k2", "k3"])

        def on_search(name, keyword):
            if (name, keyword) == ("a", "k1") and self.saves == 1:
                self.save(["k1", "k2", "k3"], sources=["a"])
            if (name, keyword) == ("a", "k3") and self.saves == 2:
                self.save(["k1", "k2", "k3"])
        self.fetch(on_search)
        of_b = [keyword for name, keyword, _, _ in self.asked if name == "b"]
        self.assertEqual(sorted(set(of_b)), ["k1", "k2", "k3"])  # nothing it was not asked meanwhile is lost
        self.assertEqual([keyword for name, keyword, _, _ in self.asked if name == "a"], ["k1", "k2", "k3"])  # once each

    def test_other_years_ask_again_the_keywords_already_answered(self):
        self.save(["k1", "k2"], sources=["a"])
        self.fetch(self.once("a", "k2", lambda: self.save(["k1", "k2"], sources=["a"], years=(1990, 2020))))
        self.assertEqual([(keyword, years[0]) for _, keyword, years, _ in self.asked],
                         [("k1", 2000), ("k2", 2000), ("k1", 1990), ("k2", 1990)])

    def test_a_change_that_is_not_about_the_search_does_not_disturb_it(self):
        self.save(["k1", "k2"], sources=["a"])
        said = self.fetch(self.once("a", "k1", lambda: self.save(["k1", "k2"], sources=["a"])))
        self.assertEqual(len(self.asked), 2)
        self.assertNotIn("Settings changed", said)

    def test_no_keyword_left_keeps_the_settings_the_search_has(self):
        self.save(["k1", "k2"], sources=["a"])
        said = self.fetch(self.once("a", "k1", lambda: self.save([], sources=["a"])))
        self.assertEqual([keyword for _, keyword, _, _ in self.asked], ["k1", "k2"])
        self.assertIn("no keyword is left in it", said)

    def test_a_change_during_the_watchers_pause_is_followed_at_once(self):
        self.save(["k1"], sources=["a"])
        pauses = []

        def on_search(name, keyword):
            if keyword == "k1" and self.saves == 1:
                raise gd.requests.ConnectionError("down")

        def pause(seconds):
            pauses.append(seconds)
            self.save(["k1", "k2"], sources=["a"])
        self.fetch(on_search, pauses=pause)
        self.assertEqual(len(pauses), 1)  # not the rest of the 2, 5, 10 and 15 minutes
        self.assertEqual([keyword for _, keyword, _, _ in self.asked], ["k1", "k1", "k2"])

    def test_a_key_replaced_asks_again_the_source_that_had_refused_it(self):
        self.save(["k1", "k2", "k3"], sources=["ieee", "openalex"])
        path = self.folder / "keys.env"
        refused = gd.requests.HTTPError("no", response=mock.Mock(status_code=403, text=""))

        def on_search(name, keyword):
            if name == "ieee" and os.environ["IEEE_API_KEY"] == "old":
                raise refused
            if (name, keyword) == ("openalex", "k2") and os.environ["IEEE_API_KEY"] == "old":
                path.write_text("IEEE_API_KEY=new\n", encoding="utf-8")
        path.write_text("IEEE_API_KEY=old\n", encoding="utf-8")
        with mock.patch("mme.web.averageScrap.job.ENV_PATH", str(path)), \
                mock.patch.dict(os.environ, {"IEEE_API_KEY": "old"}):
            said = self.fetch(on_search)
        of_ieee = [keyword for name, keyword, _, _ in self.asked if name == "ieee"]
        self.assertEqual(sorted(of_ieee), ["k1", "k1", "k2", "k3"])  # refused once, then asked everything
        self.assertIn("API keys (IEEE_API_KEY)", said)
        self.assertNotIn("missed", said)
        self.assertEqual(len([one for one in self.asked if one[0] == "openalex"]), 3)

    def test_a_run_asks_first_what_the_run_before_missed(self):
        self.save(["k1", "k2", "k3"], sources=["a"])

        def refuses(name, keyword):
            if keyword == "k3":
                raise gd.requests.HTTPError("no", response=mock.Mock(status_code=400, text=""))
        self.fetch(refuses)
        self.asked.clear()
        said = self.fetch(lambda *asked: None, "--refresh")
        self.assertEqual([keyword for _, keyword, _, _ in self.asked], ["k3", "k1", "k2"])
        self.assertIn("1 searches missed by earlier runs are asked first: a (1)", said)
        self.assertFalse(gd.missed_path(self.csv).exists())  # answered now

    def test_the_number_of_dois_asked_for_holds_over_a_change(self):
        self.save(["k1", "k2", "k3", "k4"], sources=["a"])
        self.fetch(self.once("a", "k1", lambda: self.save(["k1", "k2", "k3", "k4", "k5"], sources=["a"])), "--count", "3")
        self.assertEqual(len(gd.load(self.csv, set())), 3)

    def test_refresh_asks_each_keyword_once_over_a_change(self):
        self.save(["k1", "k2"], sources=["a"])
        self.fetch(lambda *asked: None)
        with gd.searched_path(self.csv).open(encoding="utf-8") as file:
            old = gd.json.load(file)
        for one in old.values():  # answered yesterday
            one["at"] = (gd.datetime.now(gd.timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
        gd.save_searched(old, gd.searched_path(self.csv))
        self.asked.clear()
        self.fetch(self.once("a", "k1", lambda: self.save(["k1", "k2", "k3"], sources=["a"])), "--refresh")
        self.assertEqual([keyword for _, keyword, _, _ in self.asked], ["k1", "k2", "k3"])


if __name__ == "__main__":
    unittest.main()
