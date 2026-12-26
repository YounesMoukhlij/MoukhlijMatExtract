# mme/web/tests/test_ratelimit.py
"""The pace shared by every part of the program and every copy of it running (ratelimit.py): Semantic Scholar allows
1 request per second, cumulative across all its endpoints. Two requests to it, from two clients, from Fetch DOIs or
from two processes, are at least one interval apart; a retry waits its turn too; a stale moment is not waited for; a
main folder that cannot be written leaves each process its own spacing. Offline."""

import multiprocessing
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mme.web.averageScrap import ratelimit
from mme.web.averageScrap.http import PoliteClient
from mme.web.Fetch_DOIs import get_dois as gd
from mme.web.tests.test_web import FakeResponse, FakeSession

S2 = "api.semanticscholar.org"
S2_URL = f"https://{S2}/graph/v1/paper/search"


def _ask(home, interval, count, queue):
    """One process of the program asking a host `count` times; the moment each request was given (its slot). The slot,
    not the clock read after the sleep: a process woken late by a busy computer reads a later time, and the gap to the
    next request looks shorter than the pace that was kept."""
    for _ in range(count):
        read = []

        def clock():
            read.append(time.time())
            return read[-1]
        wait = ratelimit.reserve("test.example", interval, Path(home), now=clock)
        queue.put(read[-1] + wait)  # the moment taken: max(now, the next free one)
        time.sleep(wait)


class Home(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        patch = mock.patch.object(ratelimit, "_home", return_value=self.home)
        patch.start()
        self.addCleanup(patch.stop)


class ReserveTests(Home):
    def test_each_request_takes_the_moment_one_interval_after_the_one_before(self):
        clock = mock.Mock(return_value=1000.0)
        waits = [ratelimit.reserve(S2, 1.1, now=clock) for _ in range(3)]
        self.assertEqual([round(w, 6) for w in waits], [0.0, 1.1, 2.2])
        clock.return_value = 1010.0  # long after: at once
        self.assertEqual(ratelimit.reserve(S2, 1.1, now=clock), 0.0)
        self.assertTrue((self.home / ratelimit.FOLDER / S2).is_file())

    def test_a_moment_far_ahead_is_stale(self):
        (self.home / ratelimit.FOLDER).mkdir()
        (self.home / ratelimit.FOLDER / S2).write_text(f"{time.time() + 10_000}", encoding="utf-8")
        self.assertEqual(ratelimit.reserve(S2, 1.1), 0.0)
        self.assertEqual(ratelimit.pending("api.openalex.org"), 0.0)  # a host not shared: nothing recorded

    def test_a_main_folder_that_cannot_be_written_leaves_the_own_spacing(self):
        (self.home / ratelimit.FOLDER).write_text("a file where the folder should be", encoding="utf-8")
        self.assertEqual(ratelimit.reserve(S2, 1.1), 0.0)

    def test_two_processes_together_ask_no_faster_than_the_interval(self):
        interval, count = 0.2, 4
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        workers = [context.Process(target=_ask, args=(str(self.home), interval, count, queue)) for _ in range(2)]
        for worker in workers:
            worker.start()
        sent = sorted(queue.get(timeout=60) for _ in range(2 * count))
        for worker in workers:
            worker.join(30)
        gaps = [b - a for a, b in zip(sent, sent[1:])]
        self.assertGreaterEqual(min(gaps), interval - 0.001, gaps)  # the file keeps the moments to the microsecond


class ClientTests(Home):
    def test_two_clients_share_semantic_scholars_second(self):
        slept = []
        clients = [PoliteClient(session=FakeSession([(S2, FakeResponse(200, json_data={"data": []}))]),
                                sleep=slept.append) for _ in range(2)]
        clients[0].get_json(S2_URL)
        self.assertEqual(slept, [])
        clients[1].get_json(f"https://{S2}/graph/v1/paper/batch")  # another endpoint, another client
        self.assertAlmostEqual(slept[-1], 1.1, delta=0.2)
        self.assertGreater(clients[0].wait_for(S2), 1.0)  # the download sees the shared turn before it asks

    def test_wiley_never_gets_more_than_60_requests_in_10_minutes(self):
        """Two windows downloading a long list of Wiley papers: whatever the 10 minutes looked at."""
        host, sent, now = "api.wiley.com", [], 1000.0
        for _ in range(200):
            wait = ratelimit.reserve(host, ratelimit.shared_interval(host), now=lambda: now)
            now += wait
            sent.append(now)
        busiest = max(sum(start <= t <= start + 600 for t in sent) for start in sent)
        self.assertLessEqual(busiest, 60)
        self.assertGreater(busiest, 55)  # nor much slower than allowed

    def test_two_clients_share_wileys_pace(self):
        slept = []
        clients = [PoliteClient(session=FakeSession([("api.wiley.com", FakeResponse(200, b"%PDF"))]), sleep=slept.append)
                   for _ in range(2)]
        for client in clients:
            client.get("https://api.wiley.com/onlinelibrary/tdm/v1/articles/10.1002%2Fa")
        self.assertAlmostEqual(slept[-1], 10.5, delta=0.5)

    def test_another_host_is_not_held_by_it(self):
        slept = []
        client = PoliteClient(session=FakeSession([("", FakeResponse(200, json_data={}))]), sleep=slept.append)
        client.get_json(S2_URL)
        client.get_json("https://api.openalex.org/works")
        self.assertEqual(slept, [])
        self.assertFalse((self.home / ratelimit.FOLDER / "api.openalex.org").exists())


class FetchDoisTests(Home):
    def test_fetch_dois_waits_its_turn_retries_included(self):
        slept = []
        ok = mock.Mock(status_code=200)
        answers = [mock.Mock(status_code=503, headers={}), ok]
        with mock.patch.object(gd.SESSION, "get", side_effect=lambda *a, **k: answers.pop(0)), \
                mock.patch.object(gd.runcontrol, "sleep", side_effect=slept.append), \
                mock.patch.object(ratelimit, "reserve", wraps=ratelimit.reserve) as reserve:
            ratelimit.reserve(S2, 1.1)  # a request just sent by the download
            self.assertIs(gd.get(S2_URL), ok)
        self.assertEqual(reserve.call_count, 3)  # the download's, then Fetch DOIs' first try and its retry
        self.assertAlmostEqual(slept[0], 1.1, delta=0.2)  # its first try waited for the download's second
        with mock.patch.object(gd.SESSION, "get", return_value=ok), \
                mock.patch.object(gd.runcontrol, "sleep") as other_sleep:
            gd.get("https://api.openalex.org/works")
        other_sleep.assert_not_called()  # another host: no shared turn

if __name__ == "__main__":
    unittest.main()
