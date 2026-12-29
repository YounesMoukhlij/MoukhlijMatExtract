# mme/web/tests/test_retry.py
"""What an earlier run missed goes first, and a source that refuses rests (retry.py, and what feeds it)."""

import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from mme.web.averageScrap import retry
from mme.web.averageScrap.http import HttpError
from mme.web.averageScrap.ledger import (APPROVED, BACK_IN_LINE, CLOSED, DOWNLOADED, FAILED, NO, REJECTED, YES, Candidate,
                                             Ledger)
from mme.web.averageScrap.watcher import is_refusal, refusal_text
from mme.web.tests.test_web import FakeResponse, FakeSession, client_for

NOW = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)


def paper(name, status=FAILED, days=None, **more):
    """A paper last tried `days` days ago (None: never, or not known)."""
    tried = "" if days is None else (NOW - timedelta(days=days)).isoformat(timespec="seconds")
    return Candidate(key=name, status=status, decision=more.pop("decision", YES), tried_at=tried, **more)


class RestsTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.rests = retry.Rests(clock=lambda: self.now)

    def test_a_source_rests_longer_at_each_refusal_and_afresh_once_it_answered(self):
        minutes = []
        for _ in range(5):
            minutes.append(self.rests.refused("core") / 60)
            self.assertTrue(self.rests.resting("core"))
            self.now += minutes[-1] * 60
            self.assertTrue(self.rests.back("core") and not self.rests.resting("core"))
        self.assertEqual(minutes, [10, 20, 40, 60, 60])
        self.rests.answered("core")
        self.assertFalse(self.rests.back("core"))
        self.assertEqual(self.rests.refused("core") / 60, 10)

    def test_a_source_rests_for_as_long_as_the_site_says(self):
        self.rests.said("openalex", 5 * 3600)
        self.assertEqual(self.rests.refused("openalex"), 5 * 3600)
        self.assertEqual(self.rests.used_up("openalex"), 5 * 3600)
        self.rests.end("openalex")  # a round of the watcher does not end it
        self.assertTrue(self.rests.resting("openalex"))
        self.rests.said("core", 30)  # so short a limit is waited out by the request itself
        self.assertEqual((self.rests.refused("core"), self.rests.used_up("core")), (600, 0))
        self.rests.end("core")
        self.assertTrue(self.rests.back("core"))

    def test_a_source_that_is_back_with_nothing_to_ask_takes_no_turn(self):
        for name in ("core", "doaj"):
            self.rests.refused(name)
        self.now += 700
        self.assertTrue(self.rests.any_back(but="osti"))
        self.rests.keep_back(["doaj"])
        self.assertEqual((self.rests.back("core"), self.rests.back("doaj")), (False, True))
        self.assertFalse(self.rests.any_back(but="doaj"))


class LineTests(unittest.TestCase):
    def names(self, papers, waiting=(), most=None):
        return {part: [c.key for c in some] for part, some in retry.line(papers, set(waiting), most, NOW).items()}

    def test_the_missed_papers_come_before_those_never_tried(self):
        papers = [paper("new 1", APPROVED), paper("failed lately", days=1), paper("new 2", APPROVED),
                  paper("failed long ago", days=9), paper("put back", APPROVED, days=5), paper("busy site", days=0.1, misses=5)]
        self.assertEqual(self.names(papers, waiting=["busy site"]), {
            "first": ["busy site", "failed long ago", "put back", "failed lately"], "new": ["new 1", "new 2"], "after": []})

    def test_a_paper_missed_again_and_again_comes_first_again_after_longer_and_longer(self):
        for misses, days in ((0, 0), (1, 0), (2, 1), (3, 2), (4, 4), (5, 8), (6, 16), (7, 30), (50, 30)):
            self.assertTrue(retry.due(paper("a", days=days, misses=misses), NOW), misses)
            if days:
                early = paper("a", days=days - 0.1, misses=misses)
                self.assertFalse(retry.due(early, NOW), misses)
                self.assertEqual(self.names([early, paper("new", APPROVED)]), {"first": [], "new": ["new"], "after": ["a"]})
                self.assertTrue(retry.wanted(early, NOW))  # tried all the same, after the new ones

    def test_a_paper_no_source_has_a_copy_of_is_asked_again_a_month_later_after_the_new_ones(self):
        for more in ({"attempts": 1, "error": "no legal copy found: needs a manual PDF"}, {"attempts": 1, "error": "none"},
                     {"attempts": 3, "error": "no legal copy found: needs a manual PDF"}):
            self.assertFalse(retry.wanted(paper("a", CLOSED, days=29, misses=1, **more), NOW), more)
            old = paper("a", CLOSED, days=31, misses=1, **more)
            self.assertTrue(retry.wanted(old, NOW), more)
            self.assertEqual(self.names([old])["after"], ["a"], more)

    def test_a_paper_closed_after_failing_three_times_is_still_tried_again(self):
        closed = {"status": CLOSED, "attempts": 3, "misses": 3, "error": "crossref: HTTP 500"}
        self.assertFalse(retry.wanted(paper("a", days=1, **closed), NOW))
        self.assertTrue(retry.wanted(paper("a", days=2, **closed), NOW))
        self.assertEqual(self.names([paper("a", days=2, **closed)])["first"], ["a"])
        self.assertFalse(retry.wanted(paper("a", **closed), NOW))  # when it was tried is not known

    def test_a_paper_rejected_is_not_missed(self):
        self.assertFalse(retry.wanted(paper("a", REJECTED, days=9, decision=NO), NOW))
        self.assertFalse(retry.wanted(paper("a", FAILED, days=9, decision=NO), NOW))

    def test_at_most_so_many_papers_leave_half_of_the_places_to_the_new_ones(self):
        missed, new = [paper(f"m{n}", days=20 - n) for n in range(10)], [paper(f"n{n}", APPROVED) for n in range(10)]

        def taken(papers, most):
            line = retry.line(papers, set(), most, NOW)
            self.assertEqual(sum(map(len, line.values())), len(papers))  # none is lost: a higher number takes the others
            return [c.key for c in line["first"] + line["new"] + line["after"]][:most]
        self.assertEqual(taken(missed + new, 5), ["m0", "m1", "m2", "n0", "n1"])
        self.assertEqual(taken(missed + new[:1], 5), ["m0", "m1", "m2", "m3", "n0"])  # few new ones: the others are missed ones
        self.assertEqual(taken(missed, 5), [f"m{n}" for n in range(5)])
        self.assertEqual(taken(missed[:1] + new, 5), ["m0", "n0", "n1", "n2", "n3"])
        self.assertEqual(taken(missed + new, 0), [])


class LimitTests(unittest.TestCase):
    URL = "https://api.example.org/works"

    def asked(self, *answers):
        session = FakeSession([("api.example.org", list(answers))])
        with self.assertRaises(HttpError) as raised:
            client_for(session).get_json(self.URL)
        return raised.exception, len(session.calls)

    def test_a_limit_used_up_for_hours_is_not_asked_again_at_once(self):
        error, times = self.asked(FakeResponse(429, headers={"Retry-After": "7200"}))
        self.assertEqual((error.status, error.rest, times), (429, 7200, 1))
        error, times = self.asked(FakeResponse(429, headers={"X-RateLimit-Reset": "8000", "X-RateLimit-Remaining-USD": "0"}))
        self.assertEqual((error.rest, times), (8000, 1))
        self.assertTrue(is_refusal(error))

    def test_a_short_limit_is_waited_out_by_the_request(self):
        session = FakeSession([("api.example.org", [FakeResponse(429, headers={"Retry-After": "20"}),
                                                    FakeResponse(200, json_data={"ok": 1})])])
        self.assertEqual(client_for(session).get_json(self.URL), {"ok": 1})
        # The reset of a daily budget that is not used up is no limit either.
        error, times = self.asked(FakeResponse(429, headers={"X-RateLimit-Reset": "8000", "X-RateLimit-Remaining": "900"}))
        self.assertEqual((error.rest, times), (0, 4))

    def test_a_403_that_says_the_limit_is_used_up_is_no_wrong_key(self):
        for answer in (FakeResponse(403, "<h1>Developer Over Rate</h1>"), FakeResponse(403, "<h1>Developer Over Qps</h1>"),
                       FakeResponse(403, '{"message": "Daily quota exceeded"}'),
                       FakeResponse(403, "", headers={"X-Error-Detail-Header": "Account Over Rate Limit"})):
            error, _ = self.asked(answer)
            self.assertTrue(error.over_limit and is_refusal(error), answer.text)
            self.assertEqual(refusal_text(error), "its limit is used up (HTTP 403)")
        for text in ("Forbidden", '{"message":"You cannot consume this service"}', "<h1>Developer Inactive</h1>"):
            error, _ = self.asked(FakeResponse(403, text))
            self.assertFalse(error.over_limit or is_refusal(error), text)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.path = os.path.join(self.folder, "ledger.sqlite")

    def test_a_ledger_of_an_earlier_version_says_when_its_missed_papers_were_tried(self):
        ledger = Ledger(self.path)
        for name, status, attempts in (("failed", FAILED, 2), ("closed", CLOSED, 3), ("new", APPROVED, 0), ("had", DOWNLOADED, 1)):
            ledger.add(Candidate(key=name, status=status, decision=YES, attempts=attempts))
        ledger.close()
        db = sqlite3.connect(self.path)
        with db:
            db.execute("UPDATE candidates SET updated = '2026-12-21T10:00:00+00:00'")
            for column in ("tried_at", "misses"):
                db.execute(f"ALTER TABLE candidates DROP COLUMN {column}")
        db.close()
        for _ in range(2):  # opened again: made once, and kept
            ledger = Ledger(self.path)
            self.assertEqual({c.key: (c.tried_at[:10], c.misses) for c in ledger.listed(FAILED, CLOSED, APPROVED, DOWNLOADED)},
                             {"failed": ("2026-12-21", 0), "closed": ("2026-12-21", 3), "new": ("", 0), "had": ("", 0)})
            ledger.close()

    def test_a_source_found_again_does_not_undo_the_tries(self):
        ledger = Ledger(self.path)
        self.addCleanup(ledger.close)
        ledger.add(Candidate(key="a", title="A", status=FAILED, decision=YES, tried_at="2026-12-21T10:00:00+00:00", misses=4))
        ledger.add(Candidate(key="a", title="A", abstract="more"))
        self.assertEqual((ledger.get("a").tried_at[:10], ledger.get("a").misses), ("2026-12-21", 4))
        ledger.update("a", **BACK_IN_LINE)  # put back in line: its tries counted afresh, still before the new ones
        self.assertEqual((ledger.get("a").status, ledger.get("a").misses), (APPROVED, 0))
        self.assertTrue(retry.missed(ledger.get("a")))

    def test_whether_a_source_ever_answered(self):
        ledger = Ledger(self.path)
        self.addCleanup(ledger.close)
        ledger.mark_searched("ieee|garnet|None|True", 200)
        self.assertEqual([ledger.answered_before(name) for name in ("ieee", "iee", "scopus")], [True, False, False])


if __name__ == "__main__":
    unittest.main()
