# mme/extraction/pagereader.py
"""The objects of a PDF page (letters, lines, rectangles, curves) for pdfplumber's table finder, read faster.

pdfplumber reads a page with pdfminer, which takes the page's drawing instructions apart word by word, in about ten steps a
word. A drawn figure can be hundreds of thousands of words like “102.4 311.7 l”, and reading them took a third of the time of
an extraction. Here an instruction made of plain numbers and an operator is taken in one step; everything else (text, names,
lists, inline images) goes through pdfminer's own reading, from the place reached. What an instruction does is pdfminer's in
both cases, so the objects are the same.

    prepare(page)       # a pdfplumber page: its objects are read here; page.find_tables() … then use them

It leans on the inside of pdfminer: `usable()` reads a small made-up page both ways, once, and a version of pdfminer it does
not suit is used as it is."""

import logging
import re
from functools import lru_cache
from types import SimpleNamespace
from typing import Any, Callable, List, Sequence, Tuple

from pdfminer.converter import PDFPageAggregator
from pdfminer.pdfinterp import PDFContentParser, PDFPageInterpreter, PDFResourceManager
from pdfminer.pdftypes import PDFStream, stream_value
from pdfminer.psexceptions import PSEOF
from pdfminer.psparser import PSKeyword, keyword_name

# The operators that take numbers only, or nothing.
_OPERATORS = ("re", "m", "l", "c", "v", "y", "h", "S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n", "W", "W*", "q", "Q",
              "cm", "w", "J", "j", "M", "i", "g", "G", "rg", "RG", "k", "K", "BT", "ET", "Td", "TD", "Tm", "T*", "Tc", "Tw",
              "Tz", "TL", "Tr", "Ts")
# Numbers and an operator, whole: what ends the operator is in sight too, the text may be cut anywhere. (No operator takes
# more than six numbers. No way back inside them, “}+” and “(?>”: a row of numbers without an operator would be tried in
# every way there is.)
_INSTRUCTION = re.compile(rb"\s*((?>[-+]?(?:\d{1,15}(?:\.\d{0,15})?|\.\d{1,15})\s+){0,8}+)(" + "|".join(
    re.escape(name) for name in sorted(_OPERATORS, key=len, reverse=True)).encode() + rb")(?=[#/%\[\]()<>{}\s])")


class _Parser(PDFContentParser):
    """pdfminer's reading of a page's instructions, which gives those of plain numbers to `run` on its way."""
    BUFSIZ = 1 << 16

    def __init__(self, streams: Sequence[object], interpreter: "_Interpreter"):
        self._interpreter = interpreter
        self._known = {name.encode(): (function, function.__code__.co_argcount - 1) for name, function in (
            (name, getattr(interpreter, "do_" + name.replace("*", "_a"), None)) for name in _OPERATORS) if function}
        super().__init__(streams)

    def nextobject(self):
        # Between two instructions only: nothing read and not handed over, no list or string begun.
        if not (self.results or self.context or self.curstack or self._tokens) and self._parse1 == self._parse_main:
            self._run()
        return super().nextobject()

    def _run(self) -> None:
        interpreter, known, match = self._interpreter, self._known, _INSTRUCTION.match
        text, at = self.buf, self.charpos
        while found := match(text, at):
            at = found.end()
            words, name = found.groups()
            numbers: List[Any] = [float(word) if b"." in word else int(word) for word in words.split()]
            if name == b"l" and len(numbers) == 2:  # most of a figure: these two, as do_l and do_m do them
                interpreter.curpath.append(("l", float(numbers[0]), float(numbers[1])))
            elif name == b"m" and len(numbers) == 2:
                interpreter.curpath.append(("m", float(numbers[0]), float(numbers[1])))
            elif name in known:
                function, count = known[name]
                if len(numbers) != count:  # what is over or missing stands before, on the interpreter's stack
                    for number in numbers:
                        interpreter.push(number)
                    numbers = interpreter.pop(count)
                if len(numbers) == count:
                    function(*numbers)
            else:  # an operator this pdfminer has no use for
                for number in numbers:
                    interpreter.push(number)
        self.charpos = at


class _Interpreter(PDFPageInterpreter):
    """pdfminer's interpreter, its `execute` with the parser above. (A drawing within the page is read by one of the same
    class: PDFPageInterpreter.dup.)"""

    def execute(self, streams: Sequence[object]) -> None:
        self.stream_ids.clear()
        mine = []
        for stream in map(stream_value, streams):
            # As pdfminer does: a drawing that draws itself is not followed, nor is one without a number of its own.
            if stream.objid is not None and stream.objid not in self.parent_stream_ids:
                mine.append(stream)
                self.stream_ids.add(stream.objid)
        try:
            parser = _Parser(mine, self)
        except PSEOF:  # an empty page
            return
        while True:
            try:
                _, item = parser.nextobject()
            except PSEOF:
                return
            if not isinstance(item, PSKeyword):
                self.push(item)
                continue
            name = keyword_name(item).replace("*", "_a").replace('"', "_w").replace("'", "_q")
            function = getattr(self, f"do_{name}", None)
            if function is None:
                continue
            count = function.__code__.co_argcount - 1
            operands = self.pop(count) if count else []
            if len(operands) == count:
                function(*operands)


def prepare(page: Any) -> None:
    """Reads the objects of a pdfplumber page, where pdfplumber looks for them. A page this reader fails on is left to
    pdfminer's own reading (which says what is wrong with it, if it fails too)."""
    if hasattr(page, "_layout") or not usable():
        return
    try:
        from pdfplumber.page import PDFPageAggregatorWithMarkedContent
        device = PDFPageAggregatorWithMarkedContent(page.pdf.rsrcmgr, pageno=page.page_number, laparams=page.pdf.laparams)
        _Interpreter(page.pdf.rsrcmgr, device).process_page(page.page_obj)
        page._layout = device.get_result()
    except Exception as error:
        logging.debug(f"Page {getattr(page, 'page_number', '?')} is read the ordinary way: {type(error).__name__}: {error}")


_SAMPLE = b"""q 1 0 0 1 10.5 -20 cm 0.5 w 0 0 1 RG .25 g [3 2] 0 d 10 10 m 20. +10 l -.5 30 l h S 5 5 100 50 re f*
% a remark 1 2 m
/P <</MCID 3>> BDC 1 2 3 4 5 6 c 7 1 m 1 2 3 4 5 6 c 9 9 l B 0 0 m 4 4 l n EMC 1 2 3 m 8 8 l s Q 7 m 6 6 l S
0 0 0 1 k 1 1 m 2\t2\r\nl 3 3 3 3 v 4 4 4 4 y b* (a \\) 1 1 m) pop 1 1 m 12 1 l S W n 3 J 2 j 1 0 0 rg 1-2 3 m 5 5 l S 0 0 9 9 re S"""


def _read(kind: Callable, sample: bytes) -> List[Tuple]:
    manager = PDFResourceManager()
    device = PDFPageAggregator(manager)
    streams = []
    for number, part in enumerate((sample, sample[:200], sample[200:]), 1):
        streams.append(PDFStream({}, part))
        streams[-1].set_objid(number, 0)
    page = SimpleNamespace(mediabox=(0, 0, 500, 700), rotate=0, resources={}, contents=streams, pageid=1)
    kind(manager, device).process_page(page)
    return [(type(item).__name__, repr(vars(item))) for item in device.get_result()]


@lru_cache(maxsize=1)
def usable() -> bool:
    """Whether this reader and pdfminer's own give the same objects, on a made-up page with an instruction of each kind."""
    try:
        objects = _read(_Interpreter, _SAMPLE)
        return bool(objects) and objects == _read(PDFPageInterpreter, _SAMPLE)
    except Exception as error:
        logging.debug(f"Pages are read the ordinary way: {type(error).__name__}: {error}")
        return False
