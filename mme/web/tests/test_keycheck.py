# mme/web/tests/test_keycheck.py
"""The check of the API keys at the program's start, offline: what each answer of a service means, what is said."""

import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import requests

from mme.web.averageScrap import keycheck


class Answer:
    def __init__(self, status):
        self.status_code = status

    def close(self):
        pass


class Session:
    """Answers each service by the host of its URL: a status, or an exception to raise."""

    def __init__(self, by_host):
        self.by_host, self.headers, self.asked = by_host, {}, []

    def request(self, method, url, params=None, headers=None, json=None, timeout=None):
        host = requests.utils.urlparse(url).netloc
        self.asked.append((host, params, headers, json))
        answer = self.by_host[host]
        if isinstance(answer, Exception):
            raise answer
        return Answer(answer)


def states(results):
    return {status.name: status.state for status in results}


class KeyCheckTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(keycheck.ratelimit, "wait_turn", lambda host, sleep: 0.0)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_each_answer_means_what_it_says(self):
        environ = {"OPENALEX_API_KEY": "a", "CORE_API_KEY": "b", "ELSEVIER_API_KEY": "c", "IEEE_API_KEY": "d",
                   "SEMANTIC_SCHOLAR_API_KEY": "e", "ADS_API_TOKEN": "f", "LENS_API_TOKEN": "g"}
        session = Session({"api.openalex.org": 200, "api.core.ac.uk": 401, "api.elsevier.com": 403,
                           "ieeexploreapi.ieee.org": 502, "api.semanticscholar.org": 429,
                           "api.adsabs.harvard.edu": requests.Timeout(), "api.lens.org": requests.ConnectionError()})
        results = keycheck.check(environ, session)
        self.assertEqual(states(results), {
            "OPENALEX_API_KEY": "works", "CORE_API_KEY": "refused", "ELSEVIER_API_KEY": "refused",
            "IEEE_API_KEY": "not checked", "SEMANTIC_SCHOLAR_API_KEY": "limited", "ADS_API_TOKEN": "not checked",
            "LENS_API_TOKEN": "not checked"})
        self.assertEqual([s.name for s in keycheck.refused(results)], ["ELSEVIER_API_KEY", "CORE_API_KEY"])

    def test_each_key_is_sent_where_its_service_reads_it(self):
        environ = {"CORE_API_KEY": "core-k", "OPENALEX_API_KEY": "oa-k", "DIMENSIONS_API_KEY": "dim-k"}
        session = Session({"api.core.ac.uk": 200, "api.openalex.org": 200, "app.dimensions.ai": 200})
        keycheck.check(environ, session)
        asked = {host: (params, headers, body) for host, params, headers, body in session.asked}
        self.assertEqual(asked["api.core.ac.uk"][1], {"Authorization": "Bearer core-k"})
        self.assertEqual(asked["api.openalex.org"][0]["api_key"], "oa-k")
        self.assertEqual(asked["app.dimensions.ai"][2], {"key": "dim-k"})

    def test_elsevier_s_key_is_checked_with_its_institutional_token(self):
        session = Session({"api.elsevier.com": 200})
        (status,) = keycheck.check({"ELSEVIER_API_KEY": "k", "ELSEVIER_INSTTOKEN": "t"}, session)
        self.assertEqual(session.asked[0][2], {"X-ELS-APIKey": "k", "Accept": "application/json", "X-ELS-Insttoken": "t"})
        self.assertEqual((status.state, status.label), ("works", "Elsevier (with ELSEVIER_INSTTOKEN)"))
        session = Session({"api.elsevier.com": 200})
        keycheck.check({"ELSEVIER_API_KEY": "k"}, session)
        self.assertNotIn("X-ELS-Insttoken", session.asked[0][2])

    def test_keys_not_set_are_not_asked_and_some_cannot_be_judged(self):
        session = Session({})
        results = keycheck.check({"OPENALEX_API_KEY": " ", "WILEY_TDM_TOKEN": "w", "MME_EMAIL": "x@y.z"}, session)
        self.assertEqual(session.asked, [])  # an empty key, a token no request can judge, an e-mail: nothing asked
        self.assertEqual(states(results), {"WILEY_TDM_TOKEN": "cannot be checked"})

    def test_a_refused_key_is_said_with_where_a_new_one_is_had(self):
        refused = keycheck.KeyStatus("CORE_API_KEY", "CORE", keycheck.REFUSED, "HTTP 401")
        (line,) = keycheck.summary([refused, keycheck.KeyStatus("OPENALEX_API_KEY", "OpenAlex", keycheck.WORKS, "")])
        self.assertIn("CORE_API_KEY was refused (HTTP 401)", line)
        self.assertIn("a new key may not be active yet", line)
        self.assertIn("https://core.ac.uk/services/api", line)

    def test_when_every_key_works_one_line_says_so(self):
        results = [keycheck.KeyStatus("OPENALEX_API_KEY", "OpenAlex", keycheck.WORKS, ""),
                   keycheck.KeyStatus("ADS_API_TOKEN", "NASA ADS", keycheck.NOT_CHECKED, "no answer"),
                   keycheck.KeyStatus("SEMANTIC_SCHOLAR_API_KEY", "Semantic Scholar", keycheck.LIMITED, "")]
        self.assertEqual(keycheck.summary(results), [
            "API keys checked: 1 accepted; at their limit for now: Semantic Scholar; not checked (no answer): NASA ADS."])
        self.assertEqual(keycheck.summary([]), [])

    def test_it_can_be_turned_off_and_never_stops_the_program(self):
        self.assertTrue(keycheck.disabled({"MME_SKIP_KEY_CHECK": "1"}))
        self.assertFalse(keycheck.disabled({"MME_SKIP_KEY_CHECK": "0"}))
        self.assertFalse(keycheck.disabled({}))
        with mock.patch.dict("os.environ", {"MME_SKIP_KEY_CHECK": "1"}), \
                mock.patch.object(keycheck, "check", side_effect=AssertionError("asked")):
            self.assertEqual(keycheck.print_at_start(), [])
        out = io.StringIO()
        with mock.patch.dict("os.environ", {"MME_SKIP_KEY_CHECK": ""}), \
                mock.patch.object(keycheck, "check", side_effect=RuntimeError("broken")), redirect_stdout(out):
            self.assertEqual(keycheck.print_at_start(), [])
        self.assertIn("not checked (RuntimeError: broken)", out.getvalue())

    def test_every_key_with_a_probe_is_a_setting_of_the_window(self):
        from mme.web.averageScrap.job import ENV_SETTINGS, KEY_SIGNUP
        settings = {name for name, _, _ in ENV_SETTINGS}
        for name in (*keycheck.PROBES, *keycheck.UNCHECKABLE):
            self.assertIn(name, settings)
        for name in keycheck.PROBES:
            self.assertIn(name, KEY_SIGNUP)


if __name__ == "__main__":
    unittest.main()
