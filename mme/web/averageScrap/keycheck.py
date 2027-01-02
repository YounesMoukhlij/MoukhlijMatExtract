# mme/web/averageScrap/keycheck.py
"""Are the API keys still good? Checked each time the Web scraping or the Classification window opens, and at the
start of mme-web and mme-dois: one small request per key that is set, all at once, a few seconds in all. A key the service refuses (HTTP 401 or 403) is
not active yet, has expired, been revoked or is mistyped: it is said, with where a new one is had. Nothing else is said aloud: a service
that does not answer, or answers with an error of its own, is "not checked", not a bad key.

`python -m mme.web --check` is the long check of everything; this one only asks "is each key still accepted?".
MME_SKIP_KEY_CHECK=1 turns it off (no network, a key with a daily allowance kept whole)."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence

import requests

from mme.web.averageScrap import ratelimit
from mme.web.averageScrap.job import ENV_SETTINGS, KEY_SIGNUP

TIMEOUT = 10.0  # seconds a service has to answer; one that does not is "not checked"
WORKS, REFUSED, LIMITED, NOT_CHECKED, CANNOT = "works", "refused", "limited", "not checked", "cannot be checked"


class Probe(NamedTuple):
    label: str
    method: str
    url: str
    # (key) -> (params, headers, json body)
    ask: Callable[[str], tuple]


def _get(params=None, headers=None):
    return lambda key: (params(key) if params else None, headers(key) if headers else None, None)


# One request per key, the smallest that needs the key: a service that refuses it answers 401 or 403 (each checked
# with a made-up key on 2026-12-24).
PROBES: Dict[str, Probe] = {
    "OPENALEX_API_KEY": Probe("OpenAlex", "GET", "https://api.openalex.org/works",
                              _get(lambda k: {"per-page": 1, "select": "id", "api_key": k})),
    "SEMANTIC_SCHOLAR_API_KEY": Probe("Semantic Scholar", "GET",
                                      "https://api.semanticscholar.org/graph/v1/paper/DOI:10.1038/nature12373",
                                      _get(lambda k: {"fields": "title"}, lambda k: {"x-api-key": k})),
    "CORE_API_KEY": Probe("CORE", "GET", "https://api.core.ac.uk/v3/search/works",
                          _get(lambda k: {"q": "battery", "limit": 1}, lambda k: {"Authorization": f"Bearer {k}"})),
    "ELSEVIER_API_KEY": Probe("Elsevier", "GET", "https://api.elsevier.com/content/serial/title",
                              _get(lambda k: {"issn": "0167-2738"},
                                   lambda k: {"X-ELS-APIKey": k, "Accept": "application/json"})),
    "SPRINGER_NATURE_API_KEY": Probe("Springer Nature (Meta API)", "GET", "https://api.springernature.com/meta/v2/json",
                                     _get(lambda k: {"q": "battery", "p": 1, "api_key": k})),
    "SPRINGER_NATURE_OA_KEY": Probe("Springer Nature (Open Access API)", "GET",
                                    "https://api.springernature.com/openaccess/json",
                                    _get(lambda k: {"q": "battery", "p": 1, "api_key": k})),
    "ADS_API_TOKEN": Probe("NASA ADS", "GET", "https://api.adsabs.harvard.edu/v1/search/query",
                           _get(lambda k: {"q": "battery", "rows": 1, "fl": "id"},
                                lambda k: {"Authorization": f"Bearer {k}"})),
    "IEEE_API_KEY": Probe("IEEE Xplore", "GET", "https://ieeexploreapi.ieee.org/api/v1/search/articles",
                          _get(lambda k: {"querytext": "battery", "max_records": 1, "apikey": k})),
    # The free trial allows 50 requests a day: this check takes one of them at each start.
    "WOS_API_KEY": Probe("Web of Science", "GET", "https://api.clarivate.com/apis/wos-starter/v1/documents",
                         _get(lambda k: {"q": "TS=battery", "limit": 1}, lambda k: {"X-ApiKey": k})),
    "LENS_API_TOKEN": Probe("The Lens", "POST", "https://api.lens.org/scholarly/search",
                            lambda k: (None, {"Authorization": f"Bearer {k}"}, {"query": "battery", "size": 1})),
    "DIMENSIONS_API_KEY": Probe("Dimensions", "POST", "https://app.dimensions.ai/api/auth",
                                lambda k: (None, None, {"key": k})),
    "MP_API_KEY": Probe("Materials Project", "GET", "https://api.materialsproject.org/materials/summary/",
                        _get(lambda k: {"_limit": 1, "_fields": "material_id"}, lambda k: {"X-API-KEY": k})),
}
# Keys no small request can judge: Wiley hands its open-access papers to any token, a closed one depends on the
# subscription of the network; the others are a licence, a login or an address, not a key with a test of its own.
UNCHECKABLE = {"WILEY_TDM_TOKEN": "Wiley", "MPDS_API_KEY": "MPDS", "ICSD_LOGIN": "ICSD"}


class KeyStatus(NamedTuple):
    name: str     # the .env variable
    label: str    # the service
    state: str    # WORKS, REFUSED, LIMITED, NOT_CHECKED or CANNOT
    detail: str   # what came back ("HTTP 401", "no answer in 10 s", ...)


# A key that goes with another setting, sent along as the program sends it: Elsevier's key bound to an institution is
# "invalid" without its institutional token (seen 2026-12-24), so it is checked with the token when one is set.
PARTNERS = {"ELSEVIER_API_KEY": ("ELSEVIER_INSTTOKEN", "X-ELS-Insttoken")}


def _ask(name: str, key: str, session: requests.Session, timeout: float,
         environ: Optional[Dict[str, str]] = None) -> KeyStatus:
    probe = PROBES[name]
    params, headers, body = probe.ask(key)
    partner = PARTNERS.get(name)
    if partner and ((environ or {}).get(partner[0]) or "").strip():
        headers = {**(headers or {}), partner[1]: environ[partner[0]].strip()}
        probe = probe._replace(label=f"{probe.label} (with {partner[0]})")
    host = requests.utils.urlparse(probe.url).netloc
    try:
        ratelimit.wait_turn(host, time.sleep)  # Semantic Scholar: its one request a second, across the program
        response = session.request(probe.method, probe.url, params=params, headers=headers, json=body,
                                   timeout=timeout)  # a redirect followed: its answer is what counts
        response.close()
    except requests.Timeout:
        return KeyStatus(name, probe.label, NOT_CHECKED, f"no answer in {timeout:g} s")
    except requests.RequestException as error:
        return KeyStatus(name, probe.label, NOT_CHECKED, f"not reached ({type(error).__name__})")
    code = response.status_code
    if code in (401, 403):
        return KeyStatus(name, probe.label, REFUSED, f"HTTP {code}")
    if code == 429:
        return KeyStatus(name, probe.label, LIMITED, "HTTP 429: accepted, but no more requests allowed for now")
    if 200 <= code < 400:
        return KeyStatus(name, probe.label, WORKS, f"HTTP {code}")
    return KeyStatus(name, probe.label, NOT_CHECKED, f"HTTP {code} (the service's own error)")


def check(environ: Optional[Dict[str, str]] = None, session: Optional[requests.Session] = None,
          timeout: float = TIMEOUT, names: Optional[Sequence[str]] = None) -> List[KeyStatus]:
    """The state of every key that is set, in the order of the API keys window (`names`: of these alone). Keys not set
    are not listed."""
    environ = os.environ if environ is None else environ
    names = [name for name, _, _ in ENV_SETTINGS
             if (environ.get(name) or "").strip() and (names is None or name in names)]
    session = session or requests.Session()
    session.headers.setdefault("User-Agent", "MoukhlijMatExtract key check")
    results: Dict[str, KeyStatus] = {}
    for name in names:
        if name in UNCHECKABLE:
            results[name] = KeyStatus(name, UNCHECKABLE[name], CANNOT, "no small request can judge it")
    asked = [name for name in names if name in PROBES]
    if asked:
        with ThreadPoolExecutor(max_workers=len(asked)) as pool:
            for status in pool.map(lambda n: _ask(n, environ[n].strip(), session, timeout, environ), asked):
                results[status.name] = status
    return [results[name] for name in names if name in results]


def disabled(environ: Optional[Dict[str, str]] = None) -> bool:
    value = ((os.environ if environ is None else environ).get("MME_SKIP_KEY_CHECK") or "").strip().lower()
    return value not in ("", "0", "no", "false")


def refused(results: List[KeyStatus]) -> List[KeyStatus]:
    return [status for status in results if status.state == REFUSED]


# What a refusal may mean. The services do not say which: IEEE answers "Developer Inactive" to a made-up key too (seen
# 2027-01-02), so a key it has yet to activate looks like a mistyped one.
WHY_REFUSED = ("a new key may not be active yet (IEEE reviews each request, on US working days); otherwise it has expired, "
               "been revoked or is mistyped")


def advice(status: KeyStatus) -> str:
    """What to do about a refused key, in one line."""
    where = KEY_SIGNUP.get(status.name, "")
    return (f"{status.label}: the key {status.name} was refused ({status.detail}) — {WHY_REFUSED}. "
            + (f"A new one: {where}. " if where else "")
            + "Put it in the API keys window (or ~/MoukhlijMatExtract/.env).")


def summary(results: List[KeyStatus]) -> List[str]:
    """The lines a command prints at its start: each refused key, or one line saying they were checked."""
    bad = refused(results)
    if bad:
        return [f"API key refused — {advice(status)}" for status in bad]
    works = sum(status.state == WORKS for status in results)
    limited = [status.label for status in results if status.state == LIMITED]
    unchecked = [status.label for status in results if status.state == NOT_CHECKED]
    line = f"API keys checked: {works} accepted"
    if limited:
        line += f"; at their limit for now: {', '.join(limited)}"
    if unchecked:
        line += f"; not checked (no answer): {', '.join(unchecked)}"
    return [line + "."] if results else []


def print_at_start(write: Callable[[str], None] = print) -> List[KeyStatus]:
    """For a command: checks the keys of the environment and prints what it found. Never raises."""
    if disabled():
        return []
    try:
        results = check()
    except Exception as error:  # the check must never stop the program
        write(f"API keys: not checked ({type(error).__name__}: {error})")
        return []
    for line in summary(results):
        write(line)
    return results
