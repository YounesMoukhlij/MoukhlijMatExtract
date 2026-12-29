# mme/extraction/parser.py

import datetime
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

import pdfplumber

from .config import SchemaConfig
from .normalizer import mend_cell_decimal_comma, normalize_scientific_text, repair_hyphenation
from .ocr import run_ocr
from .pdflib import pymupdf as fitz
from .tables import caption_tables
from . import pagereader, runcontrol

# "Fig. 3", "Figure S5", "TABLE II" — arabic, supplementary (S-prefixed) or roman numbering. A
# label that runs straight into a lowercase word ("Fig. 3 shows ...", "Figure 3d,e highlight ...",
# "Table 2 lists ...", "Fig. 2~c! that ..." — the old APS fonts print "(c)" as "~c!") is a
# sentence referring to the figure, not its caption; a lone panel letter ("Fig. 6 a ...") is fine.
_CAPTION_REF_REGEX = re.compile(
    r'^((?i:Fig(?:ure)?|Table))\.?\s*((?i:S?\d+|[IVX]+(?![\w-])))(?!~?[a-z]?!?(?:\s?[,&–-]\s?[a-z])*\s+[a-z]{2,})')
_REFERENCE_START_REGEX = re.compile(r'^\[?\d{1,3}\]?\.?\s+\S')
_DOI_REGEX = re.compile(r'\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+')
_YEAR_CONTEXT_REGEX = re.compile(r'(?:©|Received|Published|Accepted|Copyright)[^\d]{0,20}(\d{4})', re.IGNORECASE)
_YEAR_REGEX = re.compile(r'\b(19|20)\d{2}\b')
_EQUATION_NUMBERED_REGEX = re.compile(r'=.*\(\s*\d+\s*\)\s*$')
_PROSE_STARTERS = ('the ', 'this ', 'in ', 'for ', 'we ', 'it ', 'these', 'when ', 'if ',
                    'a ', 'an ', 'as ', 'to ', 'that ')

# Generous, non-maintained sanity ceiling for extracted publication years.
_MAX_PLAUSIBLE_YEAR = datetime.date.today().year + 1


def repair_blocks(blocks: List[Dict[str, Any]]) -> None:
    """Puts back together, in every text of a document, the words its line breaks split ("activa-
    tion energy" -> "activation energy"): see normalizer.repair_hyphenation, which needs the whole
    document to tell a printer's hyphen from an author's."""
    holders = [(b, "text") for b in blocks if b.get("type") in ("Text", "Caption")]
    holders += [(b, "caption") for b in blocks if b.get("type") == "Table" and b.get("caption", "NONE") != "NONE"]
    texts = [normalize_scientific_text(block[key]) for block, key in holders]
    for (block, key), text in zip(holders, repair_hyphenation(texts)):
        block[key] = text


# The header of a column naming each row's material: "Material", "Samples", "Nominal composition",
# "Chemical formula", "Electrolyte", "Compound" …
_MATERIAL_HEADER = re.compile(r"^\s*(?:nominal\s+|chemical\s+|sample\s+)?(?:materials?|samples?|compositions?|compounds?|electrolytes?|formulae?|formulas|systems?|phases?|names?)\b", re.IGNORECASE)


_TABLE_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_LONG_WORD = re.compile(r"[A-Za-z]{4,}")


class DamagedPDF(ValueError):
    """The file cannot be read as a PDF: damaged, cut short, or not a PDF at all (a web page saved as .pdf)."""


# The number before a section's title ("2.", "3.1", "IV.", "A.", "■"), and the same alone on its line.
_SECTION_NUMBER = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2})*[.):|]?\s*|[IVX]{1,5}[.):]?\s+|[A-H][.)]\s+|[■▪●◼▌]\s*)(?=[A-Z])")
_NUMBER_ALONE = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2})*\.?|[IVX]{1,5}\.|[A-H]\.)$")
# Words of a sentence, which the title of a section does not have.
_SENTENCE = re.compile(r"(?i)\b(?:is|are|was|were|be|been|has|have|had|can|could|may|might|will|would|should|shows?|showed|shown"
                       r"|indicat\w*|suggest\w*|reveal\w*|demonstrat\w*|confirm\w*|obtain\w*|provid\w*|that|which|we|our|this|these"
                       r"|those|it|its|from|by|with|as|than|also|using|used|based|such|between|under|at|but|not|if)\b")


class DocumentParser:
    """
    Intelligently parses scientific PDFs.
    Extracts text, identifies structural sections, isolates tables/captions/equations,
    and falls back to font-size analysis if metadata is missing.
    """

    # Flattened synonym -> canonical section lookup, longest synonym first so e.g. "results and
    # discussion" matches before the bare "results" prefix would.
    _SECTION_LOOKUP: List[Tuple[str, str]] = sorted(
        ((syn, canon) for canon, syns in SchemaConfig.SECTION_SYNONYMS.items() for syn in syns),
        key=lambda pair: len(pair[0]), reverse=True,
    )

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.current_section = "Metadata/Header"
        self._in_references = False
        self._reference_lines: List[str] = []
        self._pages = 0
        self._without_table: Set[int] = set()  # the pages that cannot hold a table (_can_hold_a_table)

    def parse(self) -> Tuple[Dict[str, str], List[Dict[str, Any]], List[str]]:
        """Returns structured metadata, a list of contextual blocks, and split reference entries."""
        try:
            doc = fitz.open(self.filepath)
        except Exception:  # not a PDF at all (an HTML page saved as .pdf, a file cut short at its start)
            raise DamagedPDF("it does not open as a PDF — the file is damaged or is not a PDF; download it "
                             "again") from None
        if not doc.is_pdf:  # PyMuPDF also opens a web page or a text file saved under .pdf, as a document of its own
            doc.close()
            raise DamagedPDF("it is not a PDF (a web page or another file saved under .pdf) — download it again")
        if doc.page_count == 0:
            # A download that stopped part-way: kept out of the database (it would enter it empty).
            raise DamagedPDF("no page of it can be read — the file is damaged or incomplete; download it again")

        metadata = self._extract_advanced_metadata(doc)

        blocks: List[Dict[str, Any]] = []
        first_page_text, last_page_text = "", ""
        self._pages = doc.page_count

        for page_num, page in enumerate(doc, start=1):
            runcontrol.check()  # page by page: Pause holds the reading here, Stop ends it
            text = self._extract_reading_order_text(page)
            if not self._can_hold_a_table(page):
                self._without_table.add(page_num)

            # Trigger OCR if the page appears to be a scanned image
            if len(text.strip()) < 50:
                logging.info(f"Low text density on page {page_num} of {self.filepath}. Triggering OCR...")
                ocr_text = run_ocr(page)
                text = ocr_text if ocr_text != "NONE" else text

            if page_num == 1:
                first_page_text = text
            last_page_text = text

            blocks.extend(self._process_page_text(text, page_num))

        doc.close()

        metadata["doi"] = self._extract_doi(metadata, first_page_text, last_page_text)
        metadata["publication_year"] = self._extract_year(metadata, first_page_text, last_page_text)

        # Dedicated Table Extraction via pdfplumber (needs the Caption blocks above for numbering).
        blocks.extend(self._extract_tables(blocks))
        self._mark_table_text(blocks)
        repair_blocks(blocks)

        references = self._split_references(self._reference_lines)

        return metadata, blocks, references

    # ------------------------------------------------------------------
    # Reading order / multi-column layout (schema section 20: robust to multi-column layouts)
    # ------------------------------------------------------------------
    def _extract_reading_order_text(self, page: "fitz.Page") -> str:
        """
        Reconstructs a plausible reading order for single- and two-column academic layouts by
        bucketing text blocks into left/right halves via x-position and sorting each bucket
        top-to-bottom, instead of trusting fitz's raw block order (which can interleave columns).
        """
        try:
            raw_blocks = page.get_text("blocks")
        except Exception:
            return page.get_text("text")

        midpoint = page.rect.width / 2
        text_blocks = [b for b in raw_blocks if len(b) >= 7 and b[6] == 0 and b[4].strip()]
        text_blocks.sort(key=lambda b: (0 if b[0] < midpoint else 1, round(b[1], 1)))

        # Blank line between layout blocks: _process_page_text relies on it to tell where a
        # figure/table caption starts and ends.
        return "\n\n".join(b[4].strip() for b in text_blocks)

    # ------------------------------------------------------------------
    # Page text -> typed blocks
    # ------------------------------------------------------------------
    def _process_page_text(self, text: str, page_num: int) -> List[Dict[str, Any]]:
        """
        Processes text line-by-line using a state machine to track the current section and
        group lines into paragraphs, figure/table captions, equation candidates, and (inside
        the References section) individual reference entries.
        """
        text = normalize_scientific_text(text)
        page_blocks = []
        lines = text.split('\n')
        current_paragraph = ""
        # A blank line separates layout blocks (PyMuPDF blocks, OCR paragraphs). A caption is
        # always a block of its own, so it runs from its "Fig. N"/"Table N" line to the block's end.
        at_block_start = True
        open_caption: Optional[Dict[str, Any]] = None
        numbered = False  # the line before is the number of a section, alone: "2.5", then "Discussion"

        for line in lines:
            clean_line = line.strip()
            if not clean_line:
                at_block_start, open_caption = True, None
                continue
            starts_block, at_block_start = at_block_start, False

            if open_caption is not None:
                open_caption["text"] += " " + clean_line
                continue

            # A. Section Header Detection (checked first so a "References" header itself
            # doesn't get swallowed as a reference entry or body text).
            number_before, numbered = numbered, bool(_NUMBER_ALONE.match(clean_line))
            if len(clean_line) < 60:
                matched_section, rest = self._section_of_line(clean_line, starts_block, number_before)
                if matched_section:
                    if current_paragraph:
                        page_blocks.append(self._create_block(current_paragraph, page_num, "Text"))
                        current_paragraph = ""
                    self.current_section = matched_section
                    self._in_references = (matched_section == "References")
                    if rest and not self._in_references:  # "Abstract: We show that …": the text begins on the title's line
                        current_paragraph = rest
                    continue

            # B. Inside the References section: accumulate raw lines for later splitting.
            if self._in_references:
                self._reference_lines.append(clean_line)
                continue

            # C. Figure and Table Caption Detection. Only at the start of a block: a body line that
            # merely begins with "Fig. 2 shows ..." mid-paragraph is a reference, not a caption.
            caption_match = _CAPTION_REF_REGEX.match(clean_line) if starts_block else None
            if caption_match:
                if current_paragraph:
                    page_blocks.append(self._create_block(current_paragraph, page_num, "Text"))
                    current_paragraph = ""
                ref_kind = "Table" if caption_match.group(1).lower().startswith("table") else "Figure"
                block = self._create_block(clean_line, page_num, "Caption")
                block["ref_kind"] = ref_kind
                block["ref_number"] = caption_match.group(2).upper()
                page_blocks.append(block)
                open_caption = block
                continue

            # D. Equation candidate: short, symbol-dense, not ordinary prose.
            if self._looks_like_equation(clean_line):
                if current_paragraph:
                    page_blocks.append(self._create_block(current_paragraph, page_num, "Text"))
                    current_paragraph = ""
                page_blocks.append(self._create_block(clean_line, page_num, "EquationCandidate"))
                continue

            # E. Accumulate standard text lines into a continuous paragraph
            current_paragraph += " " + clean_line

        if current_paragraph:
            page_blocks.append(self._create_block(current_paragraph, page_num, "Text"))

        return page_blocks

    @staticmethod
    def _looks_like_equation(line: str) -> bool:
        if '=' not in line or len(line) > 80:
            return False
        if line.lower().startswith(_PROSE_STARTERS):
            return False
        if _EQUATION_NUMBERED_REGEX.search(line):
            return True
        words = line.split()
        if not words:
            return False
        long_words = sum(1 for w in words if len(w) > 3 and w.isalpha())
        return long_words <= 1 and len(words) <= 12

    def _create_block(self, text: str, page_num: int, block_type: str) -> Dict[str, Any]:
        """Helper to standardize block dictionaries."""
        return {
            "text": text.strip(),
            "page": page_num,
            "section": self.current_section,
            "type": block_type,
        }

    def _section_of_line(self, line: str, starts_block: bool, numbered: bool = False) -> Tuple[str, str]:
        """(the section a line of a page is the title of, the text that follows the title on that line); ("", "") for a
        line of text. A line that only begins with the word of a title is text: "results show that …", "Methods 2 and 3
        (with …", "Theory Comput. 13, 1989 (2017)" in a list of references. Taken for a title, the line was dropped, with
        the value it could hold, what followed was put in the wrong section, and a false "References" hid a page."""
        number = _SECTION_NUMBER.match(line)
        title = line[number.end():] if number else line
        numbered = numbered or bool(number)
        for synonym, canonical in self._SECTION_LOOKUP:
            if not title.lower().startswith(synonym):
                continue
            after = title[len(synonym):]
            if after[:1].isalnum() or after[:1] in ("-", "‐", "–"):  # "abstraction", "theory-based"
                return "", ""
            rest = after.strip()
            words = rest.strip(" .:;—–-|")
            if not (title[0].isupper() or (starts_block and not words and not rest)):
                return "", ""  # "… in the / results": the end of a sentence
            if not words:  # the title alone; mid-block, "Methods." ends a sentence
                return (canonical, "") if starts_block or numbered or not rest.startswith(".") else ("", "")
            if not (starts_block or numbered):
                return "", ""
            if rest[0] in ":—–|" or (rest[0] == "." and canonical != "Methods"):  # "Method. Phys. Rev. B": a reference
                return canonical, words
            if len(words.split()) > 7 or rest[-1] in ".,;(" or _SENTENCE.search(words) or \
                    re.search(r"[\d=\[]", words) or words.count("(") != words.count(")") or "/" in words:
                return "", ""
            return canonical, ""  # "Conclusion and outlook", "Data Availability Statement", "Appendix A"
        return "", ""

    def _detect_section(self, line: str) -> str:
        """The section a title names, resolving synonyms (§12). For a text known to be a title (an XML's, jats.py); a line
        of a page is read by _section_of_line."""
        lower_line = line.lower()
        clean_line = re.sub(r'^([ivx\d]+\.?)+\s*', '', lower_line).strip()
        for synonym, canonical in self._SECTION_LOOKUP:
            if clean_line.startswith(synonym):
                return canonical
        return ""

    # ------------------------------------------------------------------
    # References (schema section 1: references extraction)
    # ------------------------------------------------------------------
    @staticmethod
    def _split_references(lines: List[str]) -> List[str]:
        entries: List[str] = []
        current = ""
        for line in lines:
            if _REFERENCE_START_REGEX.match(line):
                if current:
                    entries.append(current.strip())
                current = line
            else:
                current += " " + line
        if current:
            entries.append(current.strip())
        return entries

    # ------------------------------------------------------------------
    # Metadata: title/authors/journal (existing) + DOI/publication year (schema section 1)
    # ------------------------------------------------------------------
    def _extract_advanced_metadata(self, doc: "fitz.Document") -> Dict[str, str]:
        """
        Extracts metadata natively, falling back to font-size analysis on the first page
        to locate the Title if the embedded PDF metadata is missing or corrupted.
        """
        meta = doc.metadata
        title = meta.get("title", "") or ""
        authors = meta.get("author", "") or ""
        journal = meta.get("subject", "") or ""

        if self._not_a_title(title):
            try:
                found = self._largest_text(doc[0])
                if found:
                    title = found
            except Exception as e:
                logging.debug(f"Font-size title extraction failed: {e}")

        return {
            "title": title.strip() if title and title.strip() else "NONE",
            "authors": authors.strip() if authors and authors.strip() else "NONE",
            "journal": journal.strip() if journal and journal.strip() else "NONE",
            "creation_date": meta.get("creationDate", "NONE") or "NONE",
        }

    @staticmethod
    def _not_a_title(title: str) -> bool:
        """Whether the title a PDF embeds is none: empty, a typesetter's file name
        ("SpringerNature_NatCommun_77363_AIP 1..9", "manuscript.docx"), an arXiv stamp, or a few
        words only."""
        text = (title or "").strip()
        return (len(text.split()) < 4 or "untitled" in text.lower() or text.count("_") >= 2
                or bool(re.search(r"\.(?:docx?|tex|dvi|indd|pdf)\b|\b\d+\.\.\d+\b|^arXiv:|Microsoft Word", text)))

    @staticmethod
    def _largest_text(page: "fitz.Page") -> str:
        """The title as the first page prints it: the run of lines set in its largest type, joined —
        a title broken over two or three lines is one title."""
        spans = []
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                text = " ".join(span["text"].strip() for span in line["spans"] if span["text"].strip())
                if text:
                    spans.append((max(span["size"] for span in line["spans"]), text))
        sized = [size for size, text in spans if len(text) > 5]
        if not sized:
            return ""
        largest = max(sized)
        run: List[str] = []
        for size, text in spans:
            if abs(size - largest) <= 0.6:
                run.append(text)
            elif run:
                break  # the title is one run of lines in that size
        return re.sub(r"\s+", " ", " ".join(run)).strip()

    @staticmethod
    def _extract_doi(metadata: Dict[str, str], first_page_text: str, last_page_text: str) -> str:
        for source in (first_page_text, last_page_text, metadata.get("title", ""), metadata.get("journal", "")):
            m = _DOI_REGEX.search(source or "")
            if m:
                return m.group().rstrip('.,;)')
        return "NONE"

    @staticmethod
    def _extract_year(metadata: Dict[str, str], first_page_text: str, last_page_text: str) -> str:
        for source in (first_page_text, last_page_text):
            m = _YEAR_CONTEXT_REGEX.search(source or "")
            if m and 1950 <= int(m.group(1)) <= _MAX_PLAUSIBLE_YEAR:
                return m.group(1)
        for source in (first_page_text, last_page_text):
            for m in _YEAR_REGEX.finditer(source or ""):
                year = int(m.group())
                if 1950 <= year <= _MAX_PLAUSIBLE_YEAR:
                    return str(year)
        m = re.search(r'(19|20)\d{2}', metadata.get("creation_date", "") or "")
        if m and 1950 <= int(m.group()) <= _MAX_PLAUSIBLE_YEAR:
            return m.group()
        return "NONE"

    # ------------------------------------------------------------------
    # Tables: structure-preserving (schema section 8), not flattened to joined strings.
    # ------------------------------------------------------------------
    @staticmethod
    def _can_hold_a_table(page: "fitz.Page") -> bool:
        """A table is found by its ruling lines, or under its “Table N” caption: a page with nothing drawn on it and
        without that word has none. Reading tables takes most of the time of an extraction, and this is half the pages."""
        if "table" in "".join(page.get_text().split()).lower():  # “T able”, as some PDFs space it, too
            return True
        return any("text" not in kind and "image" not in kind for kind, *_ in page.get_bboxlog())

    def _extract_tables(self, existing_blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        captions_by_page: Dict[int, List[Dict[str, Any]]] = {}
        for b in existing_blocks:
            if b["type"] == "Caption" and b.get("ref_kind") == "Table":
                captions_by_page.setdefault(b["page"], []).append(b)

        blocks = []
        try:
            with pdfplumber.open(self.filepath) as pdf:
                without = self._without_table if len(pdf.pages) == self._pages else set()  # the two readers count alike
                for page_idx, page in enumerate(pdf.pages, 1):
                    runcontrol.check()
                    if page_idx in without:
                        continue
                    pagereader.prepare(page)
                    ruled = page.find_tables()
                    for t_idx, found in enumerate(ruled, 1):
                        block = self._build_table_block(found.extract(), page_idx, t_idx, captions_by_page.get(page_idx, []))
                        if block:
                            blocks.append(block)
                    # The tables printed without ruling lines (most journals'), found under their caption.
                    captions = {c.get("ref_number"): c for c in captions_by_page.get(page_idx, [])}
                    try:
                        unruled = caption_tables(page, skip=[t.bbox for t in ruled])
                    except Exception as e:  # a page the reader cannot take: its ruled tables are kept
                        logging.debug(f"Unruled tables of page {page_idx} of {self.filepath}: {e}")
                        unruled = []
                    for number, table in unruled:
                        caption = captions.get(number.upper())
                        block = self._build_table_block(table, page_idx, 0, [caption] if caption else [])
                        if block:
                            block["table_number"] = number.upper()
                            blocks.append(block)
                    page.close()  # its lines and letters leave the memory: a drawn figure can have 400,000 of them
        except Exception as e:
            logging.warning(f"Table extraction failed for {self.filepath} via pdfplumber: {e}")

        return blocks

    @staticmethod
    def _mark_table_text(blocks: List[Dict[str, Any]]) -> None:
        """The text of a table also comes out of the page as lines of text, its cells run together ("Li6PS5Cl
        1.2 × 10−3 0.31 Li6PS5Br …"): read as sentences, it puts values with the wrong material. A text block of
        a page whose numbers are mostly those of a table read on that page is that table's text: it is marked
        "TableText", and its values come from the table only."""
        numbers_by_page: Dict[int, set] = {}
        for b in blocks:
            if b["type"] == "Table":
                cells = " ".join(str(v) for row in b.get("rows", []) for v in row.values())
                numbers_by_page.setdefault(b["page"], set()).update(_TABLE_NUMBER.findall(cells))
        for b in blocks:
            table_numbers = numbers_by_page.get(b["page"])
            if b["type"] != "Text" or not table_numbers:
                continue
            numbers = _TABLE_NUMBER.findall(b["text"])
            words = _LONG_WORD.findall(b["text"])
            if len(numbers) >= 6 and len(words) < 2 * len(numbers) and \
                    sum(1 for n in numbers if n in table_numbers) >= 0.7 * len(numbers):
                b["type"] = "TableText"

    @staticmethod
    def _build_table_block(table: List[List[Any]], page_idx: int, t_idx: int,
                            page_captions: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not table or not table[0]:
            return None

        # Forward-fill None/blank header cells (merged-cell spans) before cleaning.
        headers: List[str] = []
        last = "Column"
        for cell in table[0]:
            val = normalize_scientific_text(str(cell).replace('\n', ' ').strip()) if cell is not None else ""
            if val:
                last = val
            headers.append(last or "Column")
        # De-duplicate repeated header names (e.g. a merged multi-column header) with a suffix.
        seen: Dict[str, int] = {}
        dedup_headers = []
        for h in headers:
            seen[h] = seen.get(h, 0) + 1
            dedup_headers.append(h if seen[h] == 1 else f"{h}_{seen[h]}")
        headers = dedup_headers

        rows: List[Dict[str, str]] = []
        raw_lines = [" | ".join(headers)]
        for raw_row in table[1:]:
            # A cell of one number with a decimal comma ("1,62" under "σ à RT (mS/cm)") is read with a point.
            cleaned = [mend_cell_decimal_comma(normalize_scientific_text(str(c).replace('\n', ' ').strip()))
                       if c is not None else "" for c in raw_row]
            if not any(cleaned):
                continue
            row_dict = {(headers[i] if i < len(headers) else f"Column_{i}"): cleaned[i]
                        for i in range(len(cleaned))}
            rows.append(row_dict)
            raw_lines.append(" | ".join(cleaned))

        caption_text, table_number = "NONE", str(t_idx)
        if page_captions:
            match = next((c for c in page_captions if c.get("ref_number") == str(t_idx)), page_captions[0])
            caption_text = match["text"]
            table_number = match.get("ref_number", table_number)

        material_column = next((h for h in headers if _MATERIAL_HEADER.match(h)), "NONE")

        return {
            "text": "\n".join(raw_lines),
            "page": page_idx,
            "section": "Results",  # Tables inherently bias toward Results
            "type": "Table",
            "table_number": table_number,
            "caption": caption_text,
            "headers": headers,
            "rows": rows,
            "material_column": material_column,
        }
