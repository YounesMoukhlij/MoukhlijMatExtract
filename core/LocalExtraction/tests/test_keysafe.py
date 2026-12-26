"""No API key reaches the text of an error, so none reaches a log or a report."""

import os
import unittest
from unittest import mock

import requests

from LocalExtraction import runcontrol
from LocalExtraction.keysafe import HIDDEN, hide_keys, without_keys

KEY = "s3cretKey-0123456789"
ADDRESS = f"https://api.example.org/works?search=garnet&api_key={KEY}&page=2"


class KeySafe(unittest.TestCase):
    def test_a_key_named_in_an_address_is_hidden_and_the_rest_kept(self):
        for name in ("api_key", "apikey", "apiKey", "key", "token", "wskey", "access_token", "appid", "insttoken"):
            said = hide_keys(f"HTTP 500 for https://x.org/a?q=garnet&{name}={KEY}&page=2: busy")
            self.assertEqual(said, f"HTTP 500 for https://x.org/a?q=garnet&{name}={HIDDEN}&page=2: busy")

    def test_the_value_of_a_key_set_on_this_computer_is_hidden_anywhere(self):
        with mock.patch.dict(os.environ, {"WILEY_TDM_TOKEN": KEY, "BASE_ACCESS": "yes"}):
            self.assertEqual(hide_keys(f"refused: {KEY} (yes)"), f"refused: {HIDDEN} (yes)")

    def test_ordinary_text_is_not_touched(self):
        for text in ("keyword=garnet", "monkey=1", "HTTP 404 for https://doi.org/10.1/x?q=key", "tokens: 5"):
            self.assertEqual(hide_keys(text), text)

    def test_an_error_keeps_its_type_and_loses_its_key(self):
        error = without_keys(requests.ConnectionError(f"Max retries exceeded with url: {ADDRESS}"))
        self.assertIsInstance(error, requests.ConnectionError)
        self.assertNotIn(KEY, str(error))
        self.assertNotIn(KEY, repr(error))
        self.assertIn("search=garnet", str(error))

    def test_a_status_error_of_the_client_has_no_key(self):
        from WebScraping.averageScrap.http import HttpError
        error = HttpError(ADDRESS, 500, f"bad key {ADDRESS}")
        self.assertNotIn(KEY, str(error))
        self.assertEqual(error.url, ADDRESS)  # the program can still ask it again

    def test_a_connection_that_fails_says_no_key(self):
        runcontrol.install()
        with mock.patch.object(runcontrol, "online", return_value=True, create=True), requests.Session() as session:
            session.trust_env = False
            with self.assertRaises(requests.RequestException) as raised:
                session.get(f"http://127.0.0.1:9/works?api_key={KEY}", timeout=2)  # nothing listens there
        self.assertNotIn(KEY, str(raised.exception))
        self.assertIn("127.0.0.1", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
