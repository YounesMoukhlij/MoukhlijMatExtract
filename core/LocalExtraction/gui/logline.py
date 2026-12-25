# LocalExtraction/gui/logline.py
"""The lines of the log, made readable: what the engine and the panels write, said in a few plain words, with what
matters less (the source, the pages, the advice) apart, and the lines that repeat themselves joined into one. No
widget here: `read` takes a message and gives the `Line` the log shows (widgets.LogPane). A message it does not know
is shown as it is, only tidied. The full messages stay behind the "Copy the log" button."""

import os
import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

# What a line is; its sign and its colour follow (widgets.LogPane).
STEP, HEAD, DONE, INFO, MINOR, WARNING, ERROR = "step", "head", "done", "info", "minor", "warning", "error"

# The libraries that read the PDFs warn of each small defect of a file (a font without its size, a colour that is no
# number) and go on with a default: said once, counted.
PDF_LIBRARIES = ("pdfminer", "pdfplumber", "pymupdf", "fitz")
PDF_DEFECT = "PDF DEFECT"  # the level those are given

_LONG = 70  # a message longer than this is cut in two: what happened, then the rest


@dataclass(frozen=True)
class Line:
    """`key`: lines of the same key are one line of the log. With `join`, it stays where it is and says all their
    `item`s; without, the new one takes the place of the earlier one, at the end of the log."""
    kind: str
    text: str
    detail: str = ""
    key: str = ""
    item: str = ""
    join: Optional[Callable[[Sequence[str]], Tuple[str, str]]] = None


def number(n: int) -> str:
    return f"{n:,}"


def _int(text: str) -> int:
    return int(text.replace(",", ""))


def _some(n: int, one: str, many: str = "") -> str:
    return f"{number(n)} {one if n == 1 else many or one + 's'}"


def pages(items: Sequence[str]) -> str:
    """“page 5”, “pages 2, 17–21”."""
    known = sorted({int(p) for p in items})
    runs: List[List[int]] = []
    for page in known:
        if runs and page == runs[-1][1] + 1:
            runs[-1][1] = page
        else:
            runs.append([page, page])
    said = ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in runs)
    return f"page{'s' if len(known) > 1 else ''} {said}"


# ----------------------------------------------------------------------
# The messages known, each with what it becomes
# ----------------------------------------------------------------------
def _ocr(m: "re.Match") -> Line:
    name = os.path.basename(m["file"])
    return Line(INFO, "", key=f"ocr:{m['file']}", item=m["page"],
                join=lambda items: ("Read as an image (OCR)", f"{name} · {pages(items)}"))


def _saved(m: "re.Match") -> Line:
    return Line(DONE, f"{_some(_int(m['n']), 'paper')} saved in the database so far", key="saved")


_FETCHED = {"downloaded": (DONE, "Downloaded"), "failed": (WARNING, "Not downloaded"),
            "closed": (MINOR, "No legal copy"), "waiting": (MINOR, "Put off")}


def _fetched(m: "re.Match") -> Line:
    kind, said = _FETCHED.get(m["status"], (INFO, m["status"].capitalize()))
    why = m["why"].strip().removeprefix("no legal copy found: ")
    detail = " · ".join(part for part in (why, f"{number(_int(m['done']))} of {number(_int(m['all']))}") if part)
    return Line(kind, f"{said}  {m['paper']}", detail)


def _unread(m: "re.Match") -> Line:
    name, why = m["file"], (m.groupdict().get("why") or "").strip()

    def joined(items: Sequence[str]) -> Tuple[str, str]:
        reasons = list(dict.fromkeys(item for item in items if item))
        return f"Could not be read  {name}", " · ".join(reasons)
    return Line(ERROR, "", key=f"unread:{name}", item=why, join=joined)


def _found(m: "re.Match") -> Line:
    query = m["query"][1:-1]
    return Line(INFO, "", key=f"query:{query}",
                item=f"{m['source']}: {number(_int(m['new']))} new of {number(_int(m['found']))}{m['more'].rstrip('.')}",
                join=lambda items: (query, " · ".join(items)))


def _dois(m: "re.Match") -> Line:
    def joined(items: Sequence[str]) -> Tuple[str, str]:
        got = [item.split("\t") for item in items]
        return (_some(sum(int(new) for _, new, _ in got), "new DOI"),
                " · ".join(f"{name}: {number(int(new))} of {number(int(all_))}" for name, new, all_ in got))
    return Line(INFO, "", key="dois", item=f"{m['source']}\t{_int(m['new'])}\t{_int(m['found'])}", join=joined)


def _keyword(m: "re.Match") -> Line:
    return Line(HEAD, m["keyword"].strip(),
                (f"{number(int(m['searched']))} of {number(int(m['searches']))} searches done" if m["searched"] else
                 f"{m['extra'] or ''}search {number(int(m['done']))} of {number(int(m['all']))}")
                + f" · {m['so_far']} new DOIs so far")


def _still(m: "re.Match") -> Line:
    return Line(MINOR, "Still asking the slower sites", f"{m['names']} · {number(int(m['searched']))} of "
                f"{number(int(m['searches']))} searches done", key="still asking")


def _waiting(m: "re.Match") -> Line:
    return Line(INFO, "Keywords done, waiting for the slower sites",
                f"{number(int(m['done']))} of {number(int(m['all']))} searches · left: {m['left']} · {m['so_far']} new DOIs "
                "so far", key="slower sites")


def _counted(key: str, one: str, many: str, rest: str) -> Callable[["re.Match"], Line]:
    """Lines that differ only by a name, and may be thousands: one line that counts them."""
    return lambda m: Line(MINOR, "", key=key, join=lambda items: (f"{_some(len(items), one, many)} {rest}", ""))


_QUOTED = r"(?P<query>'[^']*'|\"[^\"]*\")"
_KNOWN = [(re.compile(pattern, re.S), rule) for pattern, rule in (
    (r"Low text density on page (?P<page>\d+) of (?P<file>.+)\. Triggering OCR\.*$", _ocr),
    (r"Saved (?P<n>[\d,]+) paper\(s\) to the database so far\.$", _saved),
    (r"\[(?P<done>\d+)/(?P<all>\d+)\] (?P<status>[\w ]+): (?P<paper>\S+)(?P<why>.*)$", _fetched),
    (r"\[FAILED\] (?P<file>.+)$", _unread),
    (r"Failed (?P<file>.+?\.pdf): (?P<why>.*)$", _unread),
    (r"No data extracted from (?P<file>.+) \((?P<why>[^()]*(?:\([^()]*\))?[^()]*)\)\.$", _unread),
    (r"(?P<source>[^:]+): " + _QUOTED + r" -> (?P<found>[\d,]+) found, (?P<new>[\d,]+) new(?P<more>.*)$", _found),
    (r"[^:]+: (?:'[^']*'|\"[^\"]*\") already searched on ", _counted("searched", "search", "searches", "done before, skipped")),
    (r"Already extracted: ", _counted("extracted", "PDF", "PDFs", "already in the database, skipped")),
    (r"Already fetched: ", _counted("fetched", "paper", "papers", "already downloaded, skipped")),
    (r"[^:]+: already fetched on .* — skipped$", _counted("asked", "source", "sources", "asked this before, skipped")),
    (r"=== \[(?P<extra>extra )?(?P<done>\d+)/(?P<all>\d+)\] (?P<keyword>.*?)\s*"
     r"\((?:searches done: (?P<searched>\d+) of (?P<searches>\d+); keyword \d+ of \d+; )?"
     r"new DOIs so far: (?P<so_far>[^)]*)\)$",
     _keyword),
    (r"still asking (?P<names>.*?)\s*\(searches done: (?P<searched>\d+) of (?P<searches>\d+); .*\)$", _still),
    (r"Waiting for the slower sources to end their searches: (?P<done>\d+) of (?P<all>\d+) done, left: (?P<left>.*?)"
     r"\s*\(new DOIs so far: (?P<so_far>[^)]*)\)$", _waiting),
    (r"(?P<source>[^:·]+): (?P<found>\d+) DOIs \((?P<new>\d+) new[^)]*\)$", _dois),
)]

_STEPS = re.compile(r"(Fetch DOIs|Search|Download of|Extraction of|Re-screen|Test again)\b")
_SUB_STEPS = re.compile(r"Search, step \d")
_ENDED = re.compile(r"(Successfully added|Download finished|Search finished|DOIs fetched|\d[\d,]* new DOIs added|Saved: |\[DONE\])")
_WENT_WRONG = re.compile(r"(This step failed|The extraction failed|The extraction did not run|Fetch DOIs could not run)")
_HALTED = re.compile(r"(Stopped|Stop requested|Search stopped|Missed searches|[^:]+: (refused|failed)\b)")


# ----------------------------------------------------------------------
# The rest, tidied
# ----------------------------------------------------------------------
_PLURAL = re.compile(r"\b(\d[\d,]*) ((?:[A-Za-z'’-]+ ){0,3}?)([A-Za-z]+)\((s|es)\)( (?:are|were|have)\b)?")
_ONE = {" are": " is", " were": " was", " have": " has"}


def _plural(m: "re.Match") -> str:
    n, between, word, ending, verb = m.groups()
    one = _int(n) == 1
    verb = verb or ""
    return f"{n} {between}{word}{'' if one else ending}{_ONE.get(verb, verb) if one else verb}"


def tidy(text: str) -> str:
    """“3 paper(s)” → “3 papers”; the main folder and the home left out of the paths; no dots at the end."""
    for folder, short in ((os.getcwd(), ""), (os.path.expanduser("~"), "~" + os.sep)):
        if len(folder) > 3:
            text = text.replace(folder.rstrip(os.sep) + os.sep, short)
    text = re.sub(r"([a-z])\((s|es)\)", r"\1\2", _PLURAL.sub(_plural, text))
    text = re.sub(r"\s+", " ", text).strip()
    if text.endswith("..."):
        return text[:-3].rstrip() + " …"
    return text[:-1] if text.endswith(".") else text


def cut(text: str) -> Tuple[str, str]:
    """A long message in two: what happened, and the rest (never cut inside brackets or quotes)."""
    for m in re.finditer(r" — |; |\. (?=[A-Z“])" if len(text) > _LONG else " — ", text):
        head, rest = text[:m.start()], text[m.end():]
        if len(head) >= 6 and head.count("(") == head.count(")") and head.count("“") == head.count("”"):
            return head, rest[:1].upper() + rest[1:]
    return text, ""


def read(message: str, level: str = "") -> Optional[Line]:
    """The line the log shows for a message (None: nothing to show, it is blank). `level`: "WARNING", "ERROR" …"""
    text = message.strip()
    if not text:
        return None
    if level == PDF_DEFECT:
        return Line(MINOR, "", key="defects", join=lambda items: (
            f"{_some(len(items), 'small defect')} in the PDFs worked around", "nothing to do"))
    for pattern, rule in _KNOWN:
        m = pattern.match(text)
        if m:
            return rule(m)
    if text.startswith("--- "):
        head, _, rest = tidy(text[4:]).partition(": ")
        kind = HEAD if _SUB_STEPS.match(head) else STEP if _STEPS.match(head) else INFO
        return Line(kind, head, rest[:1].upper() + rest[1:])
    kind = (ERROR if level in ("ERROR", "CRITICAL") or _WENT_WRONG.match(text) else
            WARNING if level == "WARNING" or _HALTED.match(text) else DONE if _ENDED.match(text) else INFO)
    if "Traceback (most recent call last)" in text:  # what failed, and the error; the whole of it with Copy
        first, *_, last = text.splitlines()
        return Line(ERROR, tidy(first), tidy(last))
    return Line(kind, *cut(tidy(text)))
