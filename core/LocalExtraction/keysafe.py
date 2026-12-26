# LocalExtraction/keysafe.py
"""No API key in a log, a report or an error message.

Some services take their key in the address of the request (OpenAlex, Springer Nature, The Lens), and the text of a failed
request holds that address whole: “Max retries exceeded with url: /works?search=…&api_key=…”. Errors go to the log, to
download_log.csv and to the windows, which people send to each other. So the keys are taken out of the text of an error
where it is raised."""

from __future__ import annotations

import os
import re
from typing import Any

HIDDEN = "***"
_NAMED = re.compile(r"((?:api[-_]?key|apikey|access[-_]?token|insttoken|token|wskey|password|appid|\bkey)=)[^&\s'\")>]+", re.IGNORECASE)
_SECRET = re.compile(r"_(?:KEY|TOKEN|INSTTOKEN|PASSWORD|LOGIN|APPID)$")


def hide_keys(text: Any) -> str:
    """The text without any key: those named in an address, and the value of every key set on this computer."""
    text = _NAMED.sub(rf"\1{HIDDEN}", str(text))
    for name, value in os.environ.items():
        if _SECRET.search(name) and len(value.strip()) >= 6:
            text = text.replace(value.strip(), HIDDEN)
    return text


def without_keys(error: BaseException) -> BaseException:
    """The same error, its text without any key."""
    text = str(error)
    if text != hide_keys(text):
        error.args = (hide_keys(text),)
        error.__cause__ = error.__context__ = None  # they hold the same address
    return error


def guard_requests() -> None:
    """Every web request of this program that fails says so without its keys."""
    import requests
    original = requests.Session.send
    if getattr(original, "hides_keys", False) or getattr(getattr(original, "__wrapped__", None), "hides_keys", False):
        return

    def send(self, request, **kwargs):
        try:
            return original(self, request, **kwargs)
        except requests.RequestException as error:
            raise without_keys(error)

    send.hides_keys = True  # type: ignore[attr-defined]
    requests.Session.send = send  # type: ignore[method-assign]
