# mme/web/tests/test_live_settings.py
"""The settings of a job changed while a step runs hold for that step (Harvest.follow / apply_settings)."""

import os
import shutil
import tempfile
import time
import unittest
from concurrent.futures import wait
from unittest import mock

from mme.extraction import runcontrol
from mme.web.averageScrap.fetch import Downloader, Outcome
from mme.web.averageScrap.harvest import Harvest
from mme.web.averageScrap.http import HttpError
from mme.web.averageScrap.job import (ENV_SETTINGS, ExtractConfig, FetchConfig, Job, KeysWatch, ScreenConfig,
                                          SearchConfig, dump_job, save_env)
from mme.web.averageScrap.ledger import APPROVED, CLOSED, DOWNLOADED, FAILED, NO, REJECTED, YES, Candidate
from mme.web.tests.test_web import FakeSession, client_for


class LiveSettingsTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.job_path = os.path.join(self.root, "job.yaml")
        self.job = Job(name="live", search=SearchConfig(queries=["q1", "q2", "q3"], sources=["openalex"]),
                       screen=ScreenConfig(topic_words=["electrolyte"], property_words=["conductivity"]),
                       fetch=FetchConfig(folder=os.path.join(self.root, "papers"), sources=["openalex"], workers=3),
                       extract=ExtractConfig(domain="electrolyte"))
        self.save(self.job)
        self.harvest = Harvest(self.job, os.path.join(self.root, "out"), client=client_for(FakeSession()))
        self.addCleanup(self.harvest.ledger.close)
        self.control = runcontrol.RunControl()
        for patch in (mock.patch.object(runcontrol, "WATCH_EVERY", 0.0),
                      mock.patch("mme.web.averageScrap.harvest.ROUNDS_MINUTES", ())):
            patch.start()
            self.addCleanup(patch.stop)

    def save(self, job):
        with open(self.job_path, "w", encoding="utf-8") as f:
            f.write(dump_job(job))
        stamp = time.time() + 5 + len(job.search.queries)  # a new modification time, whatever the clock's tick
        os.utime(self.job_path, (stamp, stamp))

    def changed(self, **search):
        """The job file as a settings window saves it during the step."""
        job = Job(name="live", search=SearchConfig(**{**vars(self.job.search), **search}),
                  screen=ScreenConfig(**vars(self.job.screen)), fetch=FetchConfig(**vars(self.job.fetch)),
                  extract=ExtractConfig(**vars(self.job.extract)))
        return job

    def search_with(self, on_query, search=None):
        asked = []
        harvest = self.harvest

        class Source:
            def available(self):
                return True

            def search(self, query, years, limit, preprints):
                asked.append(query)
                on_query(query)
                yield Candidate(key=f"10.9/{query}", doi=f"10.9/{query}", title=f"{query} electrolyte")
        with mock.patch("mme.web.averageScrap.harvest.sources.make", lambda *a, **k: Source()), \
                runcontrol.bound(self.control):
            forget = harvest.follow(self.job_path, self.control)
            try:
                (search or (lambda: harvest._search_all(refresh=False)))()
            finally:
                forget()
        return asked

    def test_a_keyword_taken_away_during_the_search_is_not_asked_and_one_added_is(self):
        def on_query(query):
            if query == "q1":  # saved while the search runs
                self.save(self.changed(queries=["q1", "q2", "q4"]))
        asked = self.search_with(on_query)
        self.assertEqual(asked, ["q1", "q2", "q4"])
        self.assertEqual(self.harvest.job.search.queries, ["q1", "q2", "q4"])

    def test_other_years_or_more_results_ask_again_the_keywords_already_asked(self):
        for changes in ({"years": (1990, 2020)}, {"include_preprints": False}, {"max_per_query": 900}):
            with self.subTest(changes):
                self.setUp()
                left = [changes]

                def on_query(query):
                    if query == "q2" and left:
                        self.save(self.changed(**left.pop()))
                        self.control.look(force=True)
                self.assertEqual(self.search_with(on_query), ["q1", "q2", "q1", "q2", "q3"])

    def test_a_keyword_added_while_the_abstracts_are_looked_up_is_asked_by_that_search(self):
        looked = []

        def abstracts():
            looked.append(1)
            if len(looked) == 1:
                self.harvest.apply_settings(self.changed(queries=["q1", "q2", "q3", "q4"]))
        self.harvest._complete_abstracts = abstracts
        asked = self.search_with(lambda query: None, lambda: self.harvest.discover())
        self.assertEqual((asked, len(looked)), (["q1", "q2", "q3", "q4"], 2))

    def test_the_settings_the_step_holds_are_the_same_objects_with_the_new_values(self):
        screen = self.harvest.job.screen  # what screening.screen is handed

        def on_query(query):
            if query == "q1":
                job = self.changed()
                job.screen.relevance_score = False  # the selection criterion turned off during the search
                job.screen.approve_rejected = True
                self.save(job)
        with self.assertLogs(level="INFO") as logs:
            self.search_with(on_query)
        self.assertIs(self.harvest.job.screen, screen)
        self.assertEqual((screen.relevance_score, screen.approve_rejected), (False, True))
        self.assertTrue(any("followed from now on" in line and "screen.relevance_score" in line for line in logs.output))

    def test_a_source_taken_away_during_the_search_is_asked_no_more(self):
        self.job.search.sources[:] = ["openalex", "crossref"]
        asked_of = []
        harvest = self.harvest

        class Source:
            def __init__(self, name):
                self.name = name

            def available(self):
                return True

            def search(self, query, years, limit, preprints):
                asked_of.append((self.name, query))
                if (self.name, query) == ("openalex", "q1"):
                    job = Job(name="live", search=SearchConfig(**{**vars(harvest.job.search), "sources": ["openalex"]}),
                              screen=harvest.job.screen, fetch=harvest.job.fetch, extract=harvest.job.extract)
                    self.save(job)
                yield from ()
        test = self
        Source.save = lambda self_, job: test.save(job)
        with mock.patch("mme.web.averageScrap.harvest.sources.make", lambda name, *a, **k: Source(name)), \
                runcontrol.bound(self.control):
            forget = harvest.follow(self.job_path, self.control)
            harvest._search_all(refresh=False)
            forget()
        self.assertNotIn("crossref", {name for name, _ in asked_of})

    def test_the_folder_is_kept_and_the_sources_of_copies_follow(self):
        folder = self.harvest.folder
        job = self.changed()
        job.fetch.folder = os.path.join(self.root, "elsewhere")
        job.fetch.sources = ["openalex", "elsevier"]
        job.fetch.workers, job.fetch.max_pdf_mb = 1, 5
        with mock.patch("mme.web.averageScrap.harvest.Elsevier.from_env", return_value=object()):
            changed = self.harvest.apply_settings(job)
        self.assertNotIn("fetch.folder", changed)
        self.assertEqual((self.harvest.job.fetch.folder, self.harvest.folder), (self.job.fetch.folder, folder))
        self.assertIsNotNone(self.harvest.elsevier)  # turned on during the step: made
        self.assertEqual((self.harvest.job.fetch.workers, self.harvest.job.fetch.max_pdf_mb), (1, 5))
        job = self.changed()
        job.fetch.sources = ["openalex"]
        self.harvest.apply_settings(job)
        self.assertIsNone(self.harvest.elsevier)  # turned off: let go

    def test_the_domain_holds_for_the_extraction_under_way_and_then_follows(self):
        pipeline = mock.Mock()
        self.harvest._pipeline = pipeline  # an extraction under way
        job = self.changed()
        job.extract.domain, job.extract.properties = "cathode", ["Ionic_Conductivity"]
        with self.assertLogs(level="WARNING"):
            self.harvest.apply_settings(job)
        self.assertEqual(self.harvest.job.extract.domain, "electrolyte")
        pipeline.set_options.assert_called_with(["Ionic_Conductivity"], False)  # the properties follow at once

    def test_the_largest_pdf_is_read_for_each_file(self):
        most = [60]
        downloader = Downloader(self.root, client_for(FakeSession()), mock.Mock(), lambda: most[0])
        self.assertEqual(downloader.max_bytes, 60 * 1024 * 1024)
        most[0] = 5
        self.assertEqual(downloader.max_bytes, 5 * 1024 * 1024)
        self.assertEqual(Downloader(self.root, client_for(FakeSession()), mock.Mock(), 7).max_bytes, 7 * 1024 * 1024)

    # -- the API keys --------------------------------------------------------
    def keys_file(self, **keys):
        """The .env file of these tests; the harvest is made again to follow it."""
        path = os.path.join(self.root, "keys.env")
        for patch in (mock.patch("mme.web.averageScrap.job.ENV_PATH", path),
                      mock.patch.dict(os.environ, {name: "" for name, _, _ in ENV_SETTINGS})):
            patch.start()
            self.addCleanup(patch.stop)
        save_env(keys, path)
        self.harvest._keys = KeysWatch()
        return path

    def test_a_key_saved_during_a_download_holds_from_the_next_paper(self):
        path = self.keys_file(CORE_API_KEY="old")
        self.job.fetch.sources[:] = ["wiley", "core"]
        for name in ("a", "b"):
            self.paper(name)
        seen = []

        def look(candidate, downloader):
            seen.append((downloader.resolver.wiley is not None, downloader.resolver._core_key))
            if len(seen) == 1:
                self.harvest.blocks.refused("api.wiley.com")
                with open(path, "w", encoding="utf-8") as f:  # as another window, or an editor, saves it
                    f.write("WILEY_TDM_TOKEN=token\nCORE_API_KEY=new\n")
                self.control.look(force=True)
            return Outcome(candidate.key, DOWNLOADED, file="x.pdf")
        with self.assertLogs(level="INFO") as logs:
            self.download(lambda *asked: None, outcome=look)
        self.assertEqual(seen[0], (False, {"Authorization": "Bearer old"}))
        self.assertEqual(seen[1], (True, {"Authorization": "Bearer new"}))
        said = "\n".join(logs.output)
        self.assertIn("WILEY_TDM_TOKEN (set)", said)
        self.assertNotIn("token\n", said)

    def test_a_key_removed_during_a_step_is_used_no_more(self):
        path = self.keys_file(WILEY_TDM_TOKEN="token")
        self.job.fetch.sources[:] = ["wiley"]
        self.harvest.follow_keys()
        save_env({"WILEY_TDM_TOKEN": "again"}, path)
        self.harvest.follow_keys()
        self.assertEqual(self.harvest.wiley.token, "again")
        save_env({"WILEY_TDM_TOKEN": ""}, path)
        self.harvest.follow_keys()
        self.assertIsNone(self.harvest.wiley)

    def test_a_search_source_is_asked_what_it_missed_once_its_key_is_set_or_replaced(self):
        path = self.keys_file(IEEE_API_KEY="refused")
        self.job.search.sources[:] = ["scopus", "ieee", "openalex"]  # scopus: no key; ieee: a key it refuses
        asked, control, harvest = [], self.control, self.harvest

        class Source:
            def __init__(self, name):
                self.name, self.key_name = name, {"scopus": "ELSEVIER_API_KEY", "ieee": "IEEE_API_KEY"}.get(name, "")
                self.key = os.environ.get(self.key_name, "")

            def available(self):
                return bool(self.key) or not self.key_name

            def search(self, query, years, limit, preprints):
                asked.append((self.name, query))
                if self.key == "refused":
                    raise HttpError("https://x", 401, "no")
                if (self.name, query) == ("openalex", "q2"):
                    save_env({"IEEE_API_KEY": "good", "ELSEVIER_API_KEY": "good"}, path)
                    control.look(force=True)
                yield from ()
        with mock.patch("mme.web.averageScrap.harvest.sources.make", lambda name, *a, **k: Source(name)), \
                runcontrol.bound(control):
            forget = harvest.follow(self.job_path, control)
            harvest._search_all(refresh=False)
            forget()
        for name in ("scopus", "ieee"):
            self.assertEqual([q for n, q in asked if n == name][-3:], ["q1", "q2", "q3"])
        self.assertEqual([q for n, q in asked if n == "openalex"], ["q1", "q2", "q3"])  # answered: once each

    # -- a download under way ------------------------------------------------
    def paper(self, name, status=APPROVED, **more):
        title = f"Paper {name}" if status == REJECTED else f"electrolyte conductivity {name}"  # as the screening decides
        more = {"decision": NO if status == REJECTED else YES, "access": "open", "title": title,
                "oa_urls": ["https://x/a.pdf"] if more.get("access") != "closed" else [], **more}
        self.harvest.ledger.add(Candidate(key=f"10.1/{name}", doi=f"10.1/{name}", status=status, **more))

    def download(self, on_paper, outcome=None, limit=None, retry=True, **screen):
        """Runs a download, one paper at a time; `on_paper(name, how many so far)` is called as each one starts. Returns
        the names of the papers asked for, and the (done, total) said."""
        for name, value in {"workers": 1}.items():
            setattr(self.job.fetch, name, value)
        for name, value in screen.items():
            setattr(self.job.screen, name, value)
        self.save(self.job)
        asked, progress, harvest = [], [], self.harvest

        def fetch(downloader, candidate, resume=None):
            name = candidate.key.split("/")[1]
            asked.append(name)
            on_paper(name, len(asked))
            return (outcome or (lambda one, which: Outcome(one.key, CLOSED, error="none")))(candidate, downloader)
        with mock.patch.object(Downloader, "fetch", fetch), runcontrol.bound(self.control):
            forget = harvest.follow(self.job_path, self.control)
            try:
                self.results = harvest.fetch(limit=limit, stop_event=self.control, retry_failed=retry,
                                             progress_callback=lambda c, o, done, total: progress.append((done, total)))
            finally:
                forget()
        return asked, progress

    def set_during(self, at, **screen):
        """An `on_paper` that saves these screening settings as the paper number `at` starts."""
        def on_paper(name, number):
            if number == at:
                job = self.changed()
                for setting, value in screen.items():
                    setattr(job.screen, setting, value)
                self.save(job)
                os.utime(self.job_path, (3_000_000_000 + number,) * 2)
                until = time.monotonic() + 5  # the paper lasts until the step has seen them
                while any(getattr(self.harvest.job.screen, s) != v for s, v in screen.items()) and time.monotonic() < until:
                    self.control.look(force=True)
                    time.sleep(0.005)
        return on_paper

    def status(self, name):
        return self.harvest.ledger.get(f"10.1/{name}").status

    # Papers put back in line (Harvest.put_back)
    def copy(self, name, of, **more):
        self.paper(name, REJECTED, flags=["preprint", f"duplicate-of:10.1/{of}"], **more)

    def test_the_papers_given_up_on_are_put_back_in_line_with_new_tries(self):
        self.paper("failed", FAILED, attempts=2, error="HTTP 403")
        self.paper("closed", CLOSED, attempts=3, error="no legal copy found")
        self.paper("there", DOWNLOADED)
        self.paper("off-topic", REJECTED)
        self.paper("no-by-hand", REJECTED, decided_by="hand", title="electrolyte conductivity")
        self.harvest.ledger.watch_add("download", "10.1/failed", "CORE", "busy")
        self.harvest.ledger.watch_add("search", "10.1/failed", "CORE", "busy")
        self.assertEqual(self.harvest.to_put_back(), {FAILED: 1, CLOSED: 1, REJECTED: 2, "copies": 0, "hand": 1})
        self.assertEqual(self.harvest.put_back([FAILED])[FAILED], 1)
        self.assertEqual((self.status("failed"), self.status("closed")), (APPROVED, CLOSED))  # only what was asked
        self.assertEqual([row["kind"] for row in self.harvest.ledger.watch_list()], ["search"])
        back = self.harvest.put_back([CLOSED, REJECTED])
        self.assertEqual(back, {FAILED: 0, CLOSED: 1, REJECTED: 0, "copies": 0, "rejected_left": 2})
        again = self.harvest.ledger.get("10.1/closed")
        self.assertEqual((again.status, again.attempts, again.error), (APPROVED, 0, ""))
        self.assertEqual((self.status("there"), self.status("off-topic"), self.status("no-by-hand")),
                         (DOWNLOADED, REJECTED, REJECTED))
        self.assertEqual(self.harvest.put_back([REJECTED], hand=True)[REJECTED], 1)
        self.assertEqual(self.status("no-by-hand"), APPROVED)
        self.harvest.ledger.apply_decisions(self.harvest.review_path)  # the list written says the same
        self.assertEqual((self.status("no-by-hand"), self.status("closed")), (APPROVED, APPROVED))
        self.assertEqual(self.harvest.ledger.get("10.1/no-by-hand").decided_by, "")

    def test_a_second_copy_is_put_in_line_only_when_its_paper_was_not_had(self):
        for name, status in (("got", DOWNLOADED), ("waits", APPROVED), ("shut", CLOSED), ("bad", FAILED)):
            self.paper(name, status)
            self.copy(f"copy-of-{name}", name)
        self.copy("worse-copy-of-shut", "shut", access="closed")
        self.copy("retracted-copy", "bad", is_retracted=True, score=99.0)
        self.job.screen.propose_closed = True
        self.assertEqual(self.harvest.to_put_back()["copies"], 2)
        self.assertEqual(self.harvest.put_back([REJECTED])["copies"], 2)
        ledger = self.harvest.ledger
        self.assertEqual(sorted(k for k in ledger.keys(APPROVED)), ["10.1/copy-of-bad", "10.1/copy-of-shut", "10.1/waits"])
        self.assertEqual(self.harvest.put_back([REJECTED])["copies"], 0)  # one at a time for each paper

    def got_if(self, *names):
        """An `outcome`: these papers are downloaded, the others are not to be had."""
        def outcome(candidate, downloader):
            name = candidate.key.split("/")[1]
            if name not in names:
                return Outcome(candidate.key, CLOSED, error="none")
            with open(os.path.join(self.job.fetch.folder, f"{name}.pdf"), "wb") as f:
                f.write(b"%PDF-1.4")
            return Outcome(candidate.key, DOWNLOADED, file=f"{name}.pdf", service="arxiv")
        return outcome

    def test_a_paper_and_its_second_copy_are_never_both_downloaded(self):
        for got, asked_for, there in ((("p", "copy"), ["p"], "p"), (("copy",), ["p", "copy"], "copy")):
            with self.subTest(got=got):
                self.setUp()
                self.harvest._mark_extracted = lambda: None  # (no database in this test)
                self.paper("p", CLOSED)
                self.copy("copy", "p")
                self.harvest.put_back([CLOSED, REJECTED])
                asked, progress = self.download(lambda *asked: None, self.got_if(*got))
                self.assertEqual(asked, asked_for)  # the paper first
                self.assertEqual(progress[-1], (len(asked), len(asked)))
                other = "copy" if there == "p" else "p"
                self.assertEqual((self.status(there), self.status(other)), (DOWNLOADED, REJECTED))
                flags = {name: self.harvest.ledger.get(f"10.1/{name}").flags for name in ("p", "copy")}
                self.assertIn(f"duplicate-of:10.1/{there}", flags[other])
                self.assertFalse([flag for flag in flags[there] if flag.startswith("duplicate-of")])
                self.assertEqual(self.results[CLOSED], 0)  # the paper was had
                self.assertEqual(self.download(lambda *asked: None, self.got_if())[0], [])

    def test_a_second_copy_whose_paper_came_in_meanwhile_is_not_downloaded(self):
        self.harvest._mark_extracted = lambda: None
        self.paper("p", CLOSED)
        self.copy("copy", "p")
        self.harvest.put_back([REJECTED])
        with open(os.path.join(self.job.fetch.folder, "p.pdf"), "wb") as f:
            f.write(b"%PDF-1.4")
        self.harvest.ledger.update("10.1/p", status=DOWNLOADED, file="p.pdf")  # by hand
        self.assertEqual(self.download(lambda *asked: None)[0], [])
        self.assertEqual(self.status("copy"), REJECTED)

    def test_the_rejected_papers_join_a_download_when_their_setting_is_turned_on_during_it(self):
        for name in ("a", "b", "c"):
            self.paper(name)
        self.paper("left-out", REJECTED)
        self.paper("no-by-hand", REJECTED, decided_by="hand")
        asked, progress = self.download(self.set_during(1, approve_rejected=True))
        self.assertEqual(sorted(asked), ["a", "b", "c", "left-out"])
        self.assertEqual(asked[-1], "left-out")  # after those already in line
        self.assertEqual(progress[-1], (4, 4))
        self.assertEqual(self.status("no-by-hand"), REJECTED)
        self.assertEqual(self.results[CLOSED], 4)  # counted with the others

    def test_the_rejected_papers_leave_a_download_when_their_setting_is_turned_off_during_it(self):
        self.paper("a")
        for name in ("r1", "r2", "r3"):
            self.paper(name, REJECTED)
        self.paper("yes-by-hand", decided_by="hand")
        asked, progress = self.download(self.set_during(2, approve_rejected=False), approve_rejected=True)
        kept = [name for name in ("r1", "r2", "r3") if name not in asked[:2]]
        self.assertFalse(set(asked[2:]) & {"r1", "r2", "r3"})  # those in line are not downloaded
        self.assertTrue({"a", "yes-by-hand"} <= set(asked))
        self.assertEqual({self.status(name) for name in kept}, {REJECTED})
        self.assertEqual(progress[-1][0], progress[-1][1])
        self.harvest._mark_extracted = lambda: None  # (no database in this test)
        self.assertEqual(self.download(lambda *asked: None, approve_rejected=False)[0], [])  # nor by the next download
        self.assertNotIn("kept for download", self.harvest.ledger.get(f"10.1/{kept[0]}").why)

    def test_the_count_ends_full_when_the_last_papers_in_line_leave(self):
        """The papers left out come last in line: their turn comes after the last paper downloaded is counted."""
        turn = Harvest._left_out

        def late(harvest, candidate):
            out = turn(harvest, candidate)
            if out:
                time.sleep(0.05)  # the paper before it is filed first
            return out
        self.paper("a", score=9.0)
        for name in ("r1", "r2", "r3"):
            self.paper(name, REJECTED)

        def on_paper(name, number):
            if name == "a":
                self.set_during(number, approve_rejected=False)(name, number)
        with mock.patch.object(Harvest, "_left_out", late):
            asked, progress = self.download(on_paper, approve_rejected=True)
        self.assertEqual(progress[-1], (len(progress), len(progress)))  # (a paper rejected before it is filed: not counted)
        self.assertLessEqual(len(progress), len(asked))

    def rejected_under_way(self, last):
        """The counts said when the rejected papers leave as the third paper starts, those under way then being filed
        after the others (`last`) or before them."""
        def ended(futures, return_when=None):
            return mock.Mock(done=sorted(wait(futures).done, key=lambda one: one.result() is not None
                                         and one.result().key.startswith("10.1/r") == last))
        for name in ("a", "b"):
            self.paper(name)
        for name in ("r1", "r2", "r3"):
            self.paper(name, REJECTED)
        with mock.patch("mme.web.averageScrap.harvest.wait", ended):
            return self.download(self.set_during(3, approve_rejected=False), approve_rejected=True)[1]

    def test_a_paper_rejected_while_under_way_and_filed_last_is_not_counted(self):
        self.assertEqual(self.rejected_under_way(last=True), [(1, 2), (2, 2)])

    def test_a_paper_rejected_while_under_way_and_filed_first_is_not_counted(self):
        self.assertEqual(self.rejected_under_way(last=False), [(1, 2), (2, 2)])

    def test_the_count_ends_full_when_papers_leave_and_others_join(self):
        for name in ("a", "b"):
            self.paper(name, score=9.0)
        for name in ("r1", "r2", "r3"):
            self.paper(name, REJECTED)
        self.paper("weak", REJECTED, title="electrolyte conductivity weak", access="closed", oa_urls=[])

        def on_paper(name, number):
            if number == 1:  # the rejected papers leave, a closed one joins
                self.set_during(1, approve_rejected=False, propose_closed=True)(name, number)
        asked, progress = self.download(on_paper, approve_rejected=True, propose_closed=False)
        self.assertIn("weak", asked)
        self.assertEqual(progress[-1], (len(progress), len(progress)))
        self.assertTrue(all(done <= total for done, total in progress), progress)

    def test_turned_off_then_on_during_a_download_they_are_downloaded_after_all(self):
        for name in ("a", "b", "c", "d"):
            self.paper(name, score=9.0)
        for name in ("r1", "r2"):
            self.paper(name, REJECTED)

        def on_paper(name, number):
            if number in (1, 4):
                self.set_during(number, approve_rejected=number == 4)(name, number)
        asked, _ = self.download(on_paper, approve_rejected=True)
        self.assertEqual(sorted(asked), ["a", "b", "c", "d", "r1", "r2"])

    def test_a_failed_paper_the_setting_kept_is_not_tried_again_once_it_is_off(self):
        self.paper("kept", FAILED, decided_by="setting", attempts=1, title="Something else")
        self.paper("mine", FAILED, decided_by="hand", attempts=1)
        self.assertEqual(self.download(lambda *asked: None)[0], ["mine"])
        self.assertEqual(self.status("kept"), REJECTED)

    def test_a_filter_turned_off_during_a_download_brings_in_the_papers_it_had_left_out(self):
        for setting, value in (("relevance_score", False), ("min_score", 1.0), ("topic_words", ["electrolyte", "paper"]),
                               ("exclude_words", []), ("propose_closed", True)):
            with self.subTest(setting=setting):
                self.setUp()
                self.job.screen.min_score, self.job.screen.exclude_words = 4.0, ["polymer"]
                self.save(self.job)
                self.harvest.keep_decisions()
                self.paper("a", title="electrolyte conductivity")
                more = {"relevance_score": {"title": "Something else"},
                        "min_score": {"title": "Something", "abstract": "electrolyte conductivity"},
                        "topic_words": {"title": "Paper of conductivity"},
                        "exclude_words": {"title": "electrolyte conductivity", "abstract": "polymer"},
                        "propose_closed": {"title": "electrolyte conductivity", "access": "closed"}}[setting]
                if setting != "propose_closed":
                    more["oa_urls"] = ["https://x/a.pdf"]
                self.paper("ignored", REJECTED, **more)
                self.paper("no-by-hand", REJECTED, **{**more, "decided_by": "hand"})
                asked, progress = self.download(self.set_during(1, **{setting: value}))
                self.assertEqual(asked, ["a", "ignored"])
                self.assertEqual(progress[-1], (2, 2))
                self.assertEqual(self.status("no-by-hand"), REJECTED)

    def test_a_filter_turned_on_during_a_download_leaves_out_the_papers_in_line(self):
        for name in ("a", "b", "c"):
            self.paper(name, title="electrolyte conductivity", oa_urls=["https://x"], score=9.0)
        for name in ("d", "e"):
            self.paper(name, title="Something else", oa_urls=["https://x"])
        asked, _ = self.download(self.set_during(1, relevance_score=True), relevance_score=False)
        self.assertEqual(set(asked[1:]) & {"d", "e"}, set())  # (the first one may be one of them)
        self.assertIn(REJECTED, {self.status("d"), self.status("e")})

    def test_the_papers_it_kept_that_pass_on_their_own_stay_when_the_setting_is_turned_off(self):
        for name in ("a", "b", "c"):
            self.paper(name, title="Something else", oa_urls=["https://x"], decided_by="setting")
        self.job.screen.relevance_score = False
        self.harvest.keep_decisions()
        asked, _ = self.download(self.set_during(1, approve_rejected=False), approve_rejected=True)
        self.assertEqual(sorted(asked), ["a", "b", "c"])  # the relevance score is off: nothing rejects them

    def test_settings_changed_between_two_steps_are_followed_by_the_next_download(self):
        self.paper("ignored", REJECTED, title="Something else", oa_urls=["https://x"])
        self.assertEqual(self.download(lambda *asked: None)[0], [])
        self.assertEqual(self.download(lambda *asked: None, relevance_score=False)[0], ["ignored"])

    def test_a_paper_left_blank_in_the_review_list_still_waits(self):
        self.paper("waiting", "screened", title="electrolyte conductivity", oa_urls=["https://x"])
        ledger, path = self.harvest.ledger, self.harvest.review_path
        ledger.write_review(path)
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write(text.replace("\nyes,", "\n,"))
        self.assertEqual(self.download(lambda *asked: None, min_score=1.0)[0], [])
        self.assertEqual(self.status("waiting"), "screened")

    def test_a_search_decides_again_the_papers_an_earlier_one_left_out(self):
        self.paper("ignored", REJECTED, title="Something else", oa_urls=["https://x"])
        self.harvest.screen()
        self.assertEqual(self.status("ignored"), REJECTED)
        self.job.screen.relevance_score = False
        self.harvest.screen()
        self.assertEqual((self.harvest.ledger.get("10.1/ignored").decision, self.status("ignored")), (YES, "screened"))
        self.assertEqual(self.harvest.decide(final=True), (0, 0))  # done: not again without a change

    def ways_during(self, at, **fetch):
        """An `on_paper` that saves these download settings as the paper number `at` starts."""
        def on_paper(name, number):
            if number == at:
                job = self.changed()
                for setting, value in fetch.items():
                    setattr(job.fetch, setting, value)
                self.save(job)
                os.utime(self.job_path, (3_000_000_000 + number,) * 2)
                until = time.monotonic() + 5
                while any(getattr(self.harvest.job.fetch, s) != v for s, v in fetch.items()) and time.monotonic() < until:
                    self.control.look(force=True)
                    time.sleep(0.005)
        return on_paper

    def test_a_source_ticked_during_a_download_is_asked_the_papers_already_missed(self):
        for name in ("a", "b"):
            self.paper(name)
        self.paper("given-up", CLOSED)
        asked, _ = self.download(self.ways_during(2, sources=["openalex", "crossref"]))
        self.assertEqual(sorted(asked[:2]), ["a", "b"])
        self.assertEqual(sorted(asked[2:]), ["a", "b", "given-up"])
        self.assertEqual(self.download(lambda *asked: None)[0], [])  # once: the next download has nothing new

    def test_a_download_tries_the_missed_papers_first_and_keeps_when_they_were_tried(self):
        old = "2026-01-01T00:00:00+00:00"
        for name in ("n1", "n2", "n3"):
            self.paper(name)
        self.paper("failed", FAILED, tried_at=old, misses=1)
        self.paper("three-times", CLOSED, tried_at=old, misses=3, attempts=3, error="crossref: HTTP 500")
        self.paper("no-copy", CLOSED, tried_at=old, misses=1, attempts=1, error="no legal copy found")
        self.harvest.watcher.defer("download", "10.1/failed", "", "OSTI")

        def line(most=None):
            return [c.key.split("/")[1] for c in self.harvest._line(most)]
        self.assertEqual(line(), ["failed", "three-times", "n1", "n2", "n3", "no-copy"])
        self.assertEqual(line(3)[:3], ["failed", "three-times", "n1"])
        self.assertEqual(line(2)[:2], ["failed", "n1"])  # half of the places for the new ones
        # (the first papers of the line start together: the order they are asked in is not the test's)
        asked, _ = self.download(lambda *asked: None, outcome=lambda one, which: Outcome(one.key, FAILED, error="HTTP 500"))
        self.assertEqual(sorted(asked), ["failed", "n1", "n2", "n3", "no-copy", "three-times"])
        tries = {name: self.harvest.ledger.get(f"10.1/{name}") for name in ("n1", "failed", "three-times")}
        self.assertEqual({name: c.misses for name, c in tries.items()}, {"n1": 1, "failed": 2, "three-times": 4})
        self.assertTrue(all(c.tried_at > old for c in tries.values()))
        self.paper("n4")
        now = line()  # those missed once first, those missed twice today after the new one; the closed one waits for its day
        self.assertEqual((sorted(now[:3]), now[3], sorted(now[4:])), (["n1", "n2", "n3"], "n4", ["failed", "no-copy"]))

    def test_the_failed_downloads_are_left_alone_when_the_box_is_off(self):
        self.paper("new")
        self.paper("failed", FAILED, tried_at="2026-01-01T00:00:00+00:00", misses=1)
        self.assertEqual(self.download(lambda *asked: None, retry=False)[0], ["new"])
        self.assertEqual(self.status("failed"), FAILED)
        self.assertEqual(self.download(lambda *asked: None)[0], ["failed"])  # on again: tried

    def test_the_box_of_the_failed_downloads_holds_for_the_download_under_way(self):
        old = "2026-01-01T00:00:00+00:00"
        box = {"on": True}
        for name in ("f1", "f2", "f3"):
            self.paper(name, FAILED, tried_at=old, misses=1)
        self.paper("new")
        asked, _ = self.download(lambda *asked: box.update(on=False), retry=lambda: box["on"])
        self.assertIn("new", asked)
        self.assertEqual(len(asked), 2)  # unticked as the first one started: the other two are left alone
        box["on"] = False
        self.paper("new2")
        asked, _ = self.download(lambda *asked: box.update(on=True), retry=lambda: box["on"])
        self.assertEqual((asked[0], len(asked)), ("new2", 3))  # ticked as it started: the two left join, once each

    def test_a_stop_or_a_later_round_is_no_other_miss(self):
        self.paper("a", FAILED, misses=1)
        for outcome, later, misses in ((Outcome("10.1/a", FAILED, later=[mock.Mock(url="https://slow.org/a.pdf")]), False, 1),
                                       (Outcome("10.1/a", FAILED, error="HTTP 500"), True, 1),
                                       (Outcome("10.1/a", FAILED, error="HTTP 500"), False, 2),
                                       (Outcome("10.1/a", DOWNLOADED, file="a.pdf"), False, 0)):
            self.harvest._record(self.harvest.ledger.get("10.1/a"), outcome, later)
            self.assertEqual(self.harvest.ledger.get("10.1/a").misses, misses)

    def test_a_paper_under_way_as_a_source_a_key_or_a_size_changes_is_asked_again_with_it(self):
        """Another paper starts and follows the change while this one, asked without it, has not ended."""
        for change in ("source", "key", "size"):
            with self.subTest(change):
                self.setUp()
                path = self.keys_file(CORE_API_KEY="old")
                self.job.fetch.sources[:] = ["openalex", "core"]
                for name in ("a", "b"):
                    self.paper(name)

                def on_paper(name, number):
                    if number != 1:
                        return
                    if change == "key":
                        save_env({"CORE_API_KEY": "new"}, path)
                        self.harvest.follow_keys()
                    else:
                        self.ways_during(1, **({"sources": ["openalex", "core", "crossref"]} if change == "source"
                                               else {"max_pdf_mb": 100}))(name, number)
                    self.harvest.follow_decisions()  # as the other paper does
                error = "larger than 60 MB" if change == "size" else "none"
                asked, _ = self.download(on_paper, lambda one, which: Outcome(one.key, CLOSED, error=error))
                self.assertEqual(asked.count(asked[0]), 2)  # asked again, once
                self.assertEqual(len(asked), 3)  # the other started with it: asked once
                self.assertEqual(self.status(asked[0]), CLOSED)

    def test_a_publishers_key_brings_back_its_papers_only(self):
        path = self.keys_file()
        self.job.fetch.sources[:] = ["openalex", "wiley"]
        self.harvest.ledger.set_note("downloads asked with", '{"sources": ["openalex"], "mb": 60, "lost": {}}')
        self.paper("theirs", CLOSED, publisher="Wiley")
        self.paper("other", CLOSED, publisher="Springer")
        self.assertEqual(self.download(lambda *asked: None)[0], [])
        save_env({"WILEY_TDM_TOKEN": "token"}, path)
        self.assertEqual(self.download(lambda *asked: None)[0], ["theirs"])

    def test_a_source_off_for_a_time_is_asked_only_what_was_given_up_on_meanwhile(self):
        ledger = self.harvest.ledger
        self.job.fetch.sources[:] = ["openalex", "crossref"]
        self.harvest.reopen_gained()
        for name in ("before", "meanwhile"):
            self.paper(name, CLOSED)
        self.job.fetch.sources[:] = ["openalex"]
        self.harvest.reopen_gained()
        with ledger._db:
            ledger._db.execute("UPDATE candidates SET updated = '2020-01-01T00:00:00+00:00' WHERE key = '10.1/before'")
        self.job.fetch.sources[:] = ["openalex", "crossref"]
        self.assertEqual(self.harvest.reopen_gained(), 1)
        self.assertEqual((self.status("before"), self.status("meanwhile")), (CLOSED, APPROVED))

    def test_a_larger_pdf_allowed_tries_again_those_that_were_too_large(self):
        self.paper("large", CLOSED, error="openalex: larger than 60 MB")
        self.paper("none", CLOSED, error="no legal copy found")
        self.job.fetch.max_pdf_mb = 100
        self.assertEqual(self.download(lambda *asked: None)[0], ["large"])

    def test_the_papers_that_join_a_download_count_in_the_most_asked_for(self):
        for name in ("a", "b"):
            self.paper(name)
        for name in ("r1", "r2", "r3"):
            self.paper(name, REJECTED)
        asked, _ = self.download(self.set_during(1, approve_rejected=True), limit=lambda: 3)
        self.assertEqual(len(asked), 3)


if __name__ == "__main__":
    unittest.main()
