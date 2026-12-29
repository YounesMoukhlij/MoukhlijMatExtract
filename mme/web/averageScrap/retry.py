# mme/web/averageScrap/retry.py
"""What an earlier run missed goes first, and a source that refuses for now is left alone for a while.

A search or a download can end without an answer: a site busy, a limit used up for the day, a step stopped. Nothing of
that is ever given up. The next run asks it before anything new, whatever the number of refusals. Two rules keep this
from costing the new papers their turn:

* `Rests`: a search source that refuses several searches in a row rests — 10 minutes, then 20, 40, 60, or for as long as
  the site says its limit is used up — while the other sources are asked. Then one search tells whether it is back. So a
  source out of its daily quota costs a request now and then, not minutes for each keyword.
* `line`: the papers the last download missed come first. One that is missed again and again (a site that turns programs
  away) comes first again only after 1, 2, 4, 8, 16, then 30 days; in between it is tried after the new papers."""

import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Container, Dict, List, Optional, Sequence

from mme.web.averageScrap.ledger import APPROVED, CLOSED, FAILED, NO, SEARCH_KEPT_DAYS, Paper

FIRST_REST, LONGEST_REST = 10 * 60.0, 60 * 60.0  # seconds a source rests after refusing: doubled at each new refusal
SHORT_LIMIT = 180.0  # a limit used up for less is waited out by the retries of a request (http.py)
LONGEST_WAIT_DAYS = 30
MAX_ATTEMPTS = 3  # a paper whose download fails this many times is closed: the hand list has it, and it is still tried again
NO_COPY = "no legal copy found"  # how the error of a paper starts when every source answered and none has a copy


class Rests:
    """The search sources that refuse for now, and when each is asked again. A source rests until then; after it, it is
    `back`: its next search is a trial, and one refusal sends it to rest again, twice as long."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._until: Dict[str, float] = {}
        self._times: Dict[str, int] = {}   # source -> rests in a row
        self._said: Dict[str, float] = {}  # source -> until when the site itself says its limit is used up

    def said(self, name: str, seconds: float) -> None:
        """The site says its limit stays used up for so long."""
        if seconds > SHORT_LIMIT:
            self._said[name] = self._clock() + seconds

    def refused(self, name: str) -> float:
        """The source goes to rest; for how many seconds."""
        self._times[name] = self._times.get(name, 0) + 1
        now = self._clock()
        self._until[name] = max(self._said.get(name, 0.0),
                                now + min(LONGEST_REST, FIRST_REST * 2 ** (self._times[name] - 1)))
        return self._until[name] - now

    def answered(self, name: str) -> None:
        for known in (self._until, self._times, self._said):
            known.pop(name, None)

    def resting(self, name: str) -> bool:
        return self._until.get(name, 0.0) > self._clock()

    def back(self, name: str) -> bool:
        """Whether its rest is over and it has not answered since: its next search is a trial."""
        return name in self._until and not self.resting(name)

    def any_back(self, but: str = "") -> bool:
        return any(name != but and self.back(name) for name in self._until)

    def keep_back(self, names: Container[str]) -> None:
        """Of the sources that are back, only `names` still have something to ask: the others are done with."""
        for name in [name for name in self._until if self.back(name) and name not in names]:
            self.answered(name)

    def used_up(self, name: str) -> float:
        """The seconds the site says its limit stays used up; 0 when it did not say."""
        return max(0.0, self._said.get(name, 0.0) - self._clock())

    def end(self, name: str) -> None:
        """Its rest ends now, except when the site said how long."""
        if name in self._until:
            self._until[name] = min(self._until[name], max(self._clock(), self._said.get(name, 0.0)))


def _answered(paper: Paper) -> bool:
    """Whether every source answered that it has no legal copy of the paper: an answer, not a miss. Copies appear later (a
    repository's embargo ends), so it is asked again too, as a keyword is, SEARCH_KEPT_DAYS later. The other closed papers
    are those that failed MAX_ATTEMPTS times."""
    return paper.status == CLOSED and (paper.error.startswith(NO_COPY) or paper.attempts < MAX_ATTEMPTS)


def _days(paper: Paper) -> int:
    """How many days after its last try a missed paper has its turn before the new ones again."""
    if _answered(paper):
        return SEARCH_KEPT_DAYS
    return 0 if paper.misses < 2 else min(LONGEST_WAIT_DAYS, 2 ** (paper.misses - 2))


def due(paper: Paper, now: Optional[datetime] = None) -> bool:
    """Whether a missed paper has waited long enough since its last try."""
    try:
        last = datetime.fromisoformat(paper.tried_at)
    except (TypeError, ValueError):
        return paper.status != CLOSED  # not known
    return (now or datetime.now(timezone.utc)) - last >= timedelta(days=_days(paper))


def missed(paper: Paper) -> bool:
    """Whether a download was tried for this paper, which has none: failed, closed, or put back in line since."""
    return paper.decision != NO and (paper.status in (FAILED, CLOSED) or (paper.status == APPROVED and bool(paper.tried_at)))


def wanted(paper: Paper, now: Optional[datetime] = None) -> bool:
    """Whether the next download tries this paper: one approved, one missed — a closed one once it is due again."""
    return paper.status == APPROVED or (missed(paper) and (paper.status == FAILED or due(paper, now)))


def line(papers: Sequence[Paper], waiting: Container[str], most: Optional[int] = None,
         now: Optional[datetime] = None) -> Dict[str, List[Paper]]:
    """The papers of a download, in the order it takes them: `first`, those missed before (the ones a busy site refused,
    `waiting`, then the longest untried); `new`, those never tried, in the order given; `after`, the missed ones tried
    lately again and again, and those without a legal copy. With at most `most` papers to take, the missed ones have
    half of the places when enough new ones wait for the other half: a site that turns programs away would otherwise
    hold every place, download after download."""
    now = now or datetime.now(timezone.utc)
    new, first, after = [], [], []
    for paper in papers:
        if not missed(paper):
            new.append(paper)
        elif paper.key in waiting or (due(paper, now) and not _answered(paper)):
            first.append(paper)
        else:
            after.append(paper)
    first.sort(key=lambda paper: (paper.key not in waiting, paper.tried_at))
    after.sort(key=lambda paper: paper.tried_at)
    if most is not None:
        places = max((most + 1) // 2, most - len(new))
        first, after = first[:places], first[places:] + after
    return {"first": first, "new": new, "after": after}
