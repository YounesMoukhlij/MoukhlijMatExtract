# LocalExtraction/jats.py
"""An article's full text as its publisher's XML (JATS, the format of PubMed Central and Europe PMC), read into the
same blocks as a PDF (parser.py), so that the extraction does not know the difference.

What a PDF loses, the XML states: which digits are a superscript (10⁻⁴, cm⁻¹) and which a citation, the rows and
columns of a table, where a paragraph and a caption begin, in which section."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, Iterator, List, Optional, Tuple

from .normalizer import normalize_scientific_text
from .parser import DocumentParser, repair_blocks

_NUMBER = re.compile(r"(?i)\b(?:fig(?:ure)?|table|scheme)\.?\s*(S?\d+|[IVX]+\b)")
_MINUS = re.compile(r"^\s*[-‐‑–—−]\s*(?=[\dx])")
# What is not the text of the article, or is read elsewhere (tables, captions).
_SKIPPED = {"table-wrap", "fig", "fig-group", "table-wrap-group", "disp-formula", "disp-formula-group", "graphic",
            "inline-graphic", "media", "supplementary-material", "tex-math", "object-id", "label", "fn"}
_SECTION_TYPES = {"intro": "introduction", "methods": "methods", "materials|methods": "methods", "results": "results",
                  "discussion": "discussion", "results|discussion": "results and discussion", "conclusions": "conclusions"}


class NotAnArticle(ValueError):
    """The XML holds no full text: only the abstract, an error message, or another kind of document."""


def _article(root: ET.Element) -> Optional[ET.Element]:
    return root if _tag(root) == "article" else next((n for n in root.iter() if _tag(n) == "article"), None)


def _full(body: Optional[ET.Element]) -> bool:
    return body is not None and len("".join(body.itertext()).split()) >= 300


def holds_full_text(data: bytes) -> bool:
    """Whether this is an article with its text (not only its abstract, an error page, a file cut short)."""
    try:
        return _full(_find(_article(ET.fromstring(data)), "body"))
    except ET.ParseError:
        return False


def _tag(node: ET.Element) -> str:
    return node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else ""


def _find(node: Optional[ET.Element], path: str) -> Optional[ET.Element]:
    return node.find(path) if node is not None else None


def _math(node: ET.Element) -> str:
    """MathML on one line, as a page prints it: 10⁻⁴ → "10−4", a fraction → "a/b"."""
    tag, parts = _tag(node), [_math(child) for child in node]
    if tag in ("annotation", "annotation-xml"):
        return ""
    if tag == "mfrac" and len(parts) == 2:
        return "/".join(part if len(part) < 2 or part.isalnum() else f"({part})" for part in parts)
    if tag == "msup" and len(parts) == 2:
        return parts[0] + _raised(parts[1], parts[0])
    if tag == "msqrt":
        return f"√({''.join(parts)})"
    if tag == "mspace":
        return " "
    return ((node.text or "").strip() + "".join(parts)) if tag != "mtext" else (node.text or "")


def _raised(text: str, before: str) -> str:
    """A superscript on the line: its hyphen is a minus ("10-4" would be read as ten to four), and a power of ten
    keeps its mark ("10^4", not 104)."""
    text = _MINUS.sub("−", text)
    return "^" + text if re.search(r"(?<![\d.])10\s?$", before) and re.fullmatch(r"\s*\+?\d+\s*", text) else text


def _cited(number: str, before: List[str]) -> str:
    """A citation set as a superscript, on the line: " [12]". Inside brackets the text prints itself, the number alone."""
    number = " ".join(number.split()).strip(" []")
    return number if "".join(before[-2:]).rstrip().endswith(("[", ",", "–")) and "[" in "".join(before) else f" [{number}]"


def text_of(node: Optional[ET.Element], skip=_SKIPPED) -> str:
    """The text of an element on one line."""
    if node is None:
        return ""
    out = [node.text or ""]
    for child in node:
        tag = _tag(child)
        if tag == "sup":
            raised = "".join(child.itertext()) if any(_tag(n) == "xref" for n in child.iter()) else text_of(child, skip)
            cites = any(_tag(n) == "xref" and n.get("ref-type") == "bibr" for n in child.iter())
            out.append(_cited(raised, out) if cites else _raised(raised, "".join(out[-2:])))
        elif tag == "math":
            out.append(_math(child))
        elif tag == "alternatives":  # the same thing in several forms: the one that can be read
            math = next((c for c in child if _tag(c) == "math"), None)
            out.append(_math(math) if math is not None else "")
        elif tag == "break":
            out.append(" ")
        elif tag == "xref" and child.get("ref-type") == "bibr" and any(_tag(c) == "sup" for c in child):
            out.append(_cited("".join(child.itertext()), out))
        elif tag not in skip and tag:
            out.append(text_of(child, skip))
        out.append(child.tail or "")
    return re.sub(r"\s+", " ", "".join(out))


def _span(cell: ET.Element, name: str) -> int:
    try:
        return min(max(int(cell.get(name, 1)), 1), 100)
    except ValueError:
        return 1


def _grid(rows: List[ET.Element]) -> List[List[str]]:
    """The cells of a table, a merged cell repeated in every row and column it covers."""
    grid: List[List[str]] = []
    held: Dict[int, Tuple[int, str]] = {}  # column → (rows still covered, text)
    for row in rows:
        line: List[str] = []

        def covered() -> None:
            while len(line) in held:
                left, text = held.pop(len(line))
                if left > 1:
                    held[len(line)] = (left - 1, text)
                line.append(text)
        for cell in row:
            if _tag(cell) not in ("td", "th"):
                continue
            covered()
            text, down = text_of(cell, _SKIPPED - {"label"}).strip(), _span(cell, "rowspan")
            for _ in range(_span(cell, "colspan")):
                if down > 1:
                    held[len(line)] = (down - 1, text)
                line.append(text)
        covered()
        grid.append(line)
    return grid


_SLASHED_UNIT = re.compile(r"\s*/\s*([^/()\[\]]+)$")


def _title(cells: List[str]) -> str:
    """The title of a column from the lines of the header, top to bottom. The quantity comes first, then what groups it:
    "Electrochemical properties" over "Ea (eV)" is the column "Ea (eV) Electrochemical properties" (the extraction looks
    for the quantity at the start). A line that only completes the one above stays after it: "σ" over "S/cm"."""
    from .extractor import ExtractorEngine
    cells = list(dict.fromkeys(filter(None, cells)))
    named = ExtractorEngine._match_header_property(cells[-1]) if len(cells) > 1 else None
    if not named:
        return " ".join(cells)
    groups = [c for c in cells[:-1] if ExtractorEngine._match_header_property(c) in (None, named)]
    return " ".join([_SLASHED_UNIT.sub(r" (\1)", cells[-1]), *groups]) if groups else cells[-1]


def _table(node: ET.Element) -> List[List[str]]:
    """A header line, then the rows. A header of several lines is one: "σ" over "S/cm" → "σ S/cm"."""
    head = [r for part in node if _tag(part) == "thead" for r in part if _tag(r) == "tr"]
    body = [r for part in node if _tag(part) in ("tbody", "tfoot") for r in part if _tag(r) == "tr"]
    body = body or [r for r in node if _tag(r) == "tr"]
    if not head:
        head, body = body[:1], body[1:]
    lines, rows = _grid(head), _grid(body)
    width = max((len(line) for line in [*lines, *rows]), default=0)
    header = [_title([line[i] for line in lines if i < len(line)]) for i in range(width)]
    return [header, *(row + [""] * (width - len(row)) for row in rows)] if width else []


class ArticleParser(DocumentParser):
    """The same answer as DocumentParser.parse(), from the XML."""

    def parse(self) -> Tuple[Dict[str, str], List[Dict[str, Any]], List[str]]:
        try:
            root = ET.parse(self.filepath).getroot()
        except ET.ParseError as error:
            raise NotAnArticle(f"it is not readable XML ({error})") from None
        article = _article(root)
        body = _find(article, "body")
        if not _full(body):
            raise NotAnArticle("it holds no full text")
        meta = _find(article, "front/article-meta")
        self._blocks: List[Dict[str, Any]] = []
        self._tables = 0
        for abstract in (meta.findall("abstract") if meta is not None else []):
            if abstract.get("abstract-type") in (None, "", "abstract"):
                self.current_section = "Abstract"
                self._walk(abstract)
        self.current_section = "Introduction"
        self._walk(body)
        self.current_section = "Results"
        for part in (_find(article, "floats-group"),):
            if part is not None:
                self._walk(part)
        repair_blocks(self._blocks)
        references = [text_of(ref, set()).strip() for ref in article.iter("ref")]
        return self._metadata(article, meta), self._blocks, [r for r in references if r]

    def _walk(self, node: ET.Element) -> None:
        for child in node:
            tag = _tag(child)
            if tag == "sec":
                before = self.current_section
                named = self._detect_section(text_of(child.find("title")).strip()) or \
                    self._detect_section(_SECTION_TYPES.get(child.get("sec-type", ""), ""))
                self.current_section = named or before
                self._walk(child)
                self.current_section = before
            elif tag in ("fig", "table-wrap"):
                self._float(child, "Table" if tag == "table-wrap" else "Figure")
            elif tag == "disp-formula":
                self._add(text_of(child, _SKIPPED - {"disp-formula"}), "EquationCandidate")
            elif tag == "p":
                self._add(text_of(child), "Text")
                for inner in self._inside(child):  # a table or an equation set inside the paragraph
                    self._walk_one(inner)
            elif tag not in ("title", "label", "ref-list", "supplementary-material"):
                self._walk(child)

    def _walk_one(self, node: ET.Element) -> None:
        holder = ET.Element("holder")
        holder.append(node)
        self._walk(holder)

    @staticmethod
    def _inside(node: ET.Element) -> Iterator[ET.Element]:
        for child in node:
            if _tag(child) in ("fig", "table-wrap", "disp-formula"):
                yield child
            else:
                yield from ArticleParser._inside(child)

    def _add(self, text: str, kind: str) -> Dict[str, Any]:
        block = self._create_block(normalize_scientific_text(text), "NONE", kind)
        if block["text"]:
            self._blocks.append(block)
        return block

    def _float(self, node: ET.Element, kind: str) -> None:
        label = text_of(node.find("label")).strip()
        number = _NUMBER.search(label)
        caption = self._add(f"{label} {text_of(node.find('caption')).strip()}", "Caption")
        caption["ref_kind"] = kind
        caption["ref_number"] = number.group(1).upper() if number else ""
        for table in (n for n in node.iter() if _tag(n) == "table"):
            self._tables += 1
            block = self._build_table_block(_table(table), "NONE", self._tables, [caption])
            if block:
                block["table_number"] = caption["ref_number"] or str(self._tables)
                self._blocks.append(block)

    def _metadata(self, article: ET.Element, meta: Optional[ET.Element]) -> Dict[str, str]:
        ids = {n.get("pub-id-type"): (n.text or "").strip() for n in (meta.findall("article-id") if meta is not None else [])}
        names = [" ".join(filter(None, (text_of(n.find("given-names")).strip(), text_of(n.find("surname")).strip())))
                 for group in (meta.findall("contrib-group") if meta is not None else [])
                 for contributor in group.findall("contrib") if contributor.get("contrib-type", "author") == "author"
                 for n in contributor.findall("name")]
        years = [y for y in ((n.text or "").strip() for n in (meta.iterfind("pub-date/year") if meta is not None else []))
                 if re.fullmatch(r"(19|20)\d\d", y)]
        found = {"title": text_of(_find(meta, "title-group/article-title")).strip(), "authors": "; ".join(names),
                 "journal": text_of(_find(article, "front/journal-meta/journal-title-group/journal-title")).strip(),
                 "creation_date": "", "doi": ids.get("doi", ""), "publication_year": min(years, default="")}
        return {key: value or "NONE" for key, value in found.items()}
