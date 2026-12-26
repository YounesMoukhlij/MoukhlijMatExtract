# mme/web/averageScrap/openalex_files.py
"""OpenAlex's own copies of the open-access papers. OpenAlex keeps the PDF of some seventy million of them and serves
them to programs (https://help.openalex.org/access/fulltext/), also those whose publisher's site turns programs away.

A file costs 0.01 $ of the 1 $ a day every free key is given (OPENALEX_API_KEY): about a hundred files a day, less what
the searches of that day used. Only that free budget is spent, never credit bought on top of it: what is left is asked
of OpenAlex before each file (asking is free, and so is looking a paper up by its DOI)."""

import logging
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import requests

from mme.web.averageScrap.http import HttpError, PoliteClient

RATE_LIMIT = "https://api.openalex.org/rate-limit"
FILES = "https://content.openalex.org/works/{work}.pdf"
# How the papers it holds but could not give today are filed (Resolver.refused).
SERVICE = "OpenAlex's PDFs"
HELD_MARK = "OpenAlex holds its PDF, but today's free files are used up"
FILE_COST, LIST_COST = 0.01, 0.0001  # $, when OpenAlex does not say
# A file offered this recently may not be counted by OpenAlex yet: it is counted here.
_UNCOUNTED_SECONDS = 30.0
_ASK_AGAIN = 10 * 60.0  # after an answer that could not be read


def key() -> str:
    return os.environ.get("OPENALEX_API_KEY", "").strip()


class FreeBudget:
    """What is left today of the free budget of the key, shared by the download's threads."""

    def __init__(self, client: PoliteClient, api_key: str, clock: Callable[[], float] = time.monotonic):
        self.client, self.api_key, self._clock = client, api_key, clock
        self._lock = threading.Lock()
        self._offered: List[float] = []  # when the latest files were offered
        self._closed_until = 0.0

    def _left(self) -> Optional[Dict[str, Any]]:
        try:
            answer = self.client.get_json(RATE_LIMIT, params={"api_key": self.api_key})
            limits = answer["rate_limit"]
            return {"free": float(limits["daily_remaining_usd"]), "resets": float(limits.get("resets_in_seconds") or 0),
                    "file": float((limits.get("endpoint_costs_usd") or {}).get("content") or FILE_COST)}
        except (HttpError, requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as error:
            logging.info(f"What is left of OpenAlex's free files today could not be read ({type(error).__name__}).")
            return None

    def take(self) -> bool:
        """Whether one more file may be asked for today, on the free budget alone."""
        with self._lock:
            now = self._clock()
            if now < self._closed_until:
                return False
            left = self._left()
            if left is None:  # not known: no file is asked for, which could be charged
                self._closed_until = now + _ASK_AGAIN
                return False
            self._offered = [at for at in self._offered if now - at < _UNCOUNTED_SECONDS]
            if left["free"] + 1e-9 >= left["file"] * (len(self._offered) + 1):
                self._offered.append(now)
                return True
            if not self._offered:
                self._closed_until = now + max(60.0, left["resets"])
                logging.info("OpenAlex's free files of today are used up (about 100 a day, less what its searches used): "
                             f"free again in {left['resets'] / 3600:.1f} h. The papers only it holds are tried again by "
                             "the next downloads.")
            return False

    def covers(self, cost: float) -> bool:
        """Whether today's free budget covers `cost` $."""
        left = self._left()
        return left is not None and left["free"] + 1e-9 >= cost
