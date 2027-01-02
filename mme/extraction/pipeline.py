# mme/extraction/pipeline.py

import concurrent.futures
import hashlib
import html
import logging
import os
import re
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Set

import pandas as pd

from . import filestatus, folderlock, fulltext, livesettings, metadata, readers, runcontrol, safefile, waiting
from .duplicates import is_a_copy
from .exporter import CATEGORY_FIELDS, StrictExporter, read_table
from .extractor import require_language_model
from .models import ExtractedField, PaperData
from .provenance import Run
from .totals import pdfs_in

# Papers are saved in batches of this many, so a crash or a Ctrl-C part-way through a long run loses at most one
# batch instead of everything: beside the database first, merged into it when enough of them wait (waiting.py).
BATCH_SIZE = 50
MAX_WORKERS = 32  # the most PDFs read at once the window allows (its “PDFs read at once”)
_META_KEYS = ("title", "authors", "journal", "doi", "publication_year")
_MISSING = (None, "", "NONE")
# A file named after its DOI, as the web part saves them: 10.1002_aenm.201570133.pdf
_DOI_NAME = re.compile(r"^(10\.\d{4,9})_(\S+)$")


def doi_of_name(filepath: str) -> str:
    """The DOI a file name gives ("10.1002_inf2.12487.pdf" → "10.1002/inf2.12487"), or "". Only a
    candidate: it is kept when the work it names has its title printed on the first page."""
    found = _DOI_NAME.match(os.path.splitext(os.path.basename(filepath))[0])
    return f"{found.group(1)}/{found.group(2)}" if found else ""


def own_doi(filepath: str, printed: str, first_page: Optional[str] = None) -> str:
    """The DOI of the paper itself when neither OpenAlex nor Crossref confirmed one, "" when it is not known. A DOI read in
    the text can be a cited paper's: the last page of an article is its reference list. The name the web part gave the
    file is the paper's own DOI, so it comes first — the printed one, when it is the same, for its exact signs (the name
    has "_" for "(" and "/"). Without such a name, only a DOI of the first page is taken (`first_page`: its text)."""
    printed = "" if printed in _MISSING or not printed.startswith("10.") else printed
    named = doi_of_name(filepath)
    if named:
        if re.sub(r"[^a-z0-9]", "", named.casefold()) == re.sub(r"[^a-z0-9]", "", printed.casefold()):
            return printed
        exact = "_" not in named or re.match(r"10\.1007/978-[\d-]+_\d", named)  # "_" stands for a sign the name lost
        return named if exact else ""
    return printed if first_page is None or printed in first_page else ""


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class ArticlesByDoi:
    """The articles of a database by their DOI, to tell a second file of one of them: the German and the international
    edition of Angewandte Chemie, an article saved under its title and under its DOI. The first file read keeps the
    values; the second is recorded in papers.csv with `same_paper_as`, and gives none — counted twice, one measurement
    would be two that agree."""

    def __init__(self, rows: Iterable[Dict[str, str]] = ()):
        self._known: Dict[str, List[Dict[str, str]]] = {}
        for row in rows:
            self.add(row)

    @staticmethod
    def _names_one_article(doi: str, title: str, journal: str) -> bool:
        """Not the DOI of a book (its ISBN: every chapter has it), nor a front matter titled like its journal."""
        return doi.startswith("10.") and "/978-" not in doi and not _same_title(title, journal)

    def add(self, row: Dict[str, str]) -> None:
        if is_a_copy(row):
            return
        doi = (row.get("doi") or "").strip().lower()
        if self._names_one_article(doi, row.get("title", ""), row.get("journal", "")):
            self._known.setdefault(doi, []).append({k: str(row.get(k) or "") for k in ("paper_id", "title", "n_materials")})

    def original_of(self, row: Dict[str, str]) -> str:
        """The paper id of the article this paper is another file of; "" when there is none. A file in which no
        material was read (a first page alone, say) is no original for one that has some."""
        for known in self._known.get((row.get("doi") or "").strip().lower(), []):
            if known["paper_id"] != row.get("paper_id") and _same_title(known["title"], row.get("title", "")) \
                    and (known["n_materials"] not in ("", "0") or str(row.get("n_materials", "0")) in ("", "0")):
                return known["paper_id"]
        return ""


def _row_of(paper: PaperData) -> Dict[str, str]:
    """What ArticlesByDoi needs of a paper just read, as papers.csv would have it."""
    said = {key: paper.metadata[key].normalized_value for key in ("title", "doi", "journal") if paper.metadata.get(key)}
    return {**said, "title": html.unescape(said.get("title", "")), "paper_id": paper.pid, "n_materials": str(len(paper.materials))}


def _same_title(a: str, b: str) -> bool:
    fold = lambda text: re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()
    return len(fold(a)) >= 20 and fold(a) == fold(b)


@dataclass
class _Work:
    """One PDF to extract: its name, where it is, and the id its paper gets in the database."""
    filename: str
    path: str
    paper_id: str
    # Papers of the database already under this file name: the paper id and how it is known
    # (title, DOI). A different file under a known name is either one of them again (the same DOI or
    # title) or another paper.
    namesakes: List[Dict[str, str]] = field(default_factory=list)
    xml: str = ""  # the publisher's XML to read the text from (fulltext.py); "" for the PDF alone


class NaLiXPipeline:
    def __init__(self, input_dir: str, output_dir: str,
                 provenance: Optional[Callable[[str], Dict[str, str]]] = None,
                 properties: Optional[Iterable[str]] = None,
                 origin: str = "local", lookup: bool = False, domain: str = "electrolyte"):
        """`provenance` (optional) gives, for a file name, what is known about it besides its text:
        the metadata a source reported (better than a guess from the PDF) and where it came from.
        `properties` (optional) limits the output to the wished properties. `origin` is recorded for every paper.
        `lookup` completes each paper's title, authors, journal, DOI, year and license from OpenAlex
        (metadata.py) — off by default so that nothing goes on the network unless asked. `domain`
        ("electrolyte", "cathode", "anode") is what the database is about (scope.py): keep one output
        folder per domain."""
        self.input_dir = input_dir
        self.output_dir = output_dir
        self.provenance = provenance
        self.properties = set(properties) if properties else None
        self.origin = origin
        self.lookup = lookup
        self.domain = domain
        # What was found for each paper, kept next to the database so that a rebuild (or a run
        # while OpenAlex is down) keeps what an earlier run found.
        self.cache = metadata.Cache(os.path.join(output_dir, metadata.CACHE_NAME)) if lookup else None
        self.skipped = 0  # PDFs found already extracted by the last plan()
        # What came of each PDF of a run (filestatus.py: extraction_status.csv), and why a PDF gave no paper.
        self.status: Optional[filestatus.ExtractionStatus] = None
        self.errors: Dict[str, BaseException] = {}
        self._readers: Optional[readers.Readers] = None  # the programs that read the PDFs of a run (readers.py)

    def set_options(self, properties: Optional[Iterable[str]] = None) -> None:
        """The wished properties changed during the step: the PDFs read from now on follow
        them (those read already keep what they gave). The domain is not changed during a step: one database holds
        one domain."""
        self.properties = set(properties) if properties else None

    def known_papers(self) -> pd.DataFrame:
        """The papers the database already has (papers.csv). Raises UnreadableTable when it cannot be
        read: taking every PDF for new then would add every paper a second time."""
        path = os.path.join(self.output_dir, "papers.csv")
        return read_table(path) if os.path.exists(path) else pd.DataFrame()

    def get_processed_files(self) -> Set[str]:
        """The file names already in the database."""
        known = self.known_papers()
        return set(known["filename"]) if "filename" in known.columns else set()

    def plan(self, known: pd.DataFrame, rebuilt_from: Optional[List[str]] = None) -> List[_Work]:
        """What to extract: the PDFs of the input folder the database does not hold yet — and, while
        a rebuild is under way, the papers of the archived database whose PDF is elsewhere on this
        computer (where papers.csv says it was read). A PDF is known by its name and its content:
          - a name the database has, with the same file (checksum): done already;
          - a name the database has, with another file: extracted; it replaces that paper if it turns
            out to be the same paper (the same DOI or title), else it is a paper of its own;
          - the same file as a paper already there, under another name (a copy): skipped.
        A PDF the computer does not let be read now (open in another program, in a cloud folder and not downloaded) is
        tried with the others, which says so; one whose name the database has is taken to be that paper."""
        rows = known.to_dict("records") if len(known) else []
        by_name: Dict[str, List[Dict[str, str]]] = {}
        by_content: Dict[str, str] = {}
        for row in rows:
            by_name.setdefault(row.get("filename", ""), []).append(row)
            sha = row.get("file_sha256", "")
            if re.fullmatch(r"[0-9a-f]{64}", sha or ""):
                by_content[sha] = row.get("paper_id") or row.get("filename", "")
        # While a rebuild is under way, a file keeps the id its paper had before it (known by its content),
        # and a name that belonged to another paper is not taken from it.
        archived = self._archived_papers(rebuilt_from or [])
        id_before = {row["file_sha256"]: row.get("paper_id") or row.get("filename", "") for row in archived
                     if re.fullmatch(r"[0-9a-f]{64}", row.get("file_sha256", "") or "")}
        sha_before = {paper_id: sha for sha, paper_id in id_before.items()}
        work: List[_Work] = []
        self.skipped = 0  # PDFs of the folder already extracted: each one is said and passed over
        pdfs = sorted(pdfs_in(self.input_dir))
        checked = fulltext.checked_by_hand(self.output_dir)
        xmls = fulltext.to_read(self.input_dir, rows, checked, archived)
        for filename in pdfs:
            path = os.path.join(self.input_dir, filename)
            namesakes = by_name.get(filename, [])
            xml = xmls.pop(filename, "")
            if namesakes and not xml and not any(re.fullmatch(r"[0-9a-f]{64}", n.get("file_sha256", "") or "") for n in namesakes):
                self._already(filename)  # recorded before checksums were: taken to be this file
                continue
            try:
                sha = file_sha256(path)
            except OSError as error:
                if namesakes:
                    self._already(filename, f"the file cannot be opened now: {error.strerror or error}")
                else:
                    work.append(_Work(filename, path, filename, xml=xml))
                continue
            if xml and namesakes:  # read from its PDF before: read again from its XML, under the same id
                same = next((n for n in namesakes if n.get("file_sha256") == sha), None)
                by_content.setdefault(sha, filename)
                work.append(_Work(filename, path, (same or {}).get("paper_id") or f"{filename}#{sha[:8]}",
                                  [] if same else namesakes, xml))
                continue
            if sha in by_content:
                why = "" if namesakes or by_content[sha] == filename else f"{filestatus.SAME_FILE}{by_content[sha]}"
                self._already(filename, why)
                if why and self.status is not None:
                    self.status.copy(filename, path, why)
                continue
            by_content[sha] = filename
            own = f"{filename}#{sha[:8]}"
            paper_id = own if namesakes else id_before.get(sha) or (own if sha_before.get(filename, sha) != sha else filename)
            work.append(_Work(filename, path, paper_id, namesakes, xml or fulltext.usable(path, namesakes, checked)))
        for filename, xml in xmls.items():  # an XML whose PDF is not there (deleted once extracted, or never had)
            namesakes, mark = by_name.get(filename, []), fulltext.article_xml(xml)
            # In a rebuild, a paper read from this very XML before keeps its id.
            before = next((r.get("paper_id") for r in archived if r.get("filename") == filename
                           and fulltext.was_read(mark, [r.get("extracted_with", "")])), "")
            paper_id = f"{filename}#{mark}" if namesakes else before or filename
            work.append(_Work(filename, os.path.join(self.input_dir, filename), paper_id, namesakes, xml))
        planned = {w.paper_id for w in work} | {w.filename for w in work}
        for row in archived:
            path = self._recorded_path(row)
            paper_id = row.get("paper_id") or row.get("filename", "")
            if paper_id in planned or paper_id in {r.get("paper_id") for r in rows} or not path:
                continue
            try:
                sha = file_sha256(path)
            except OSError:  # not to be read now: its values are carried over
                continue
            recorded = row.get("file_sha256", "")
            if sha in by_content or (re.fullmatch(r"[0-9a-f]{64}", recorded or "") and recorded != sha):
                continue  # being extracted already, or another file now sits where it was: carried over
            by_content[sha] = paper_id
            planned.add(paper_id)
            work.append(_Work(row.get("filename") or os.path.basename(path), path, paper_id,
                              xml=fulltext.usable(path, [row], checked)))
        return work

    def _already(self, filename: str, why: str = "") -> None:
        self.skipped += 1
        logging.info(f"Already extracted: {filename}{f' ({why})' if why else ''} — skipped.")

    @staticmethod
    def _archived_papers(archives: List[str]) -> List[Dict[str, str]]:
        """The papers of archived databases, the newest archive's record of a paper first."""
        seen, rows = set(), []
        for archive in reversed(archives):
            path = os.path.join(archive, "papers.csv")
            if not os.path.exists(path):
                continue
            for row in read_table(path).to_dict("records"):
                paper_id = row.get("paper_id") or row.get("filename", "")
                if paper_id and paper_id not in seen:
                    seen.add(paper_id)
                    rows.append(row)
        return rows

    def _recorded_path(self, row: Dict[str, str]) -> str:
        """Where the PDF of an archived paper is now: the input folder, or the place papers.csv says
        it was read from on this computer; "" when it is in neither."""
        here = os.path.join(self.input_dir, row.get("filename", ""))
        if row.get("filename") and os.path.isfile(here):
            return here
        url = row.get("source_url", "")
        if url.startswith("file:"):
            from .fileurls import path_from_url  # right on Windows too, and for the links of older versions
            path = path_from_url(url)
            return path if path and os.path.isfile(path) else ""
        return ""

    @staticmethod
    def _identity(work: _Work, paper: PaperData) -> str:
        """The paper id of a PDF whose file name the database already had: that paper's, when the PDF
        is the same paper (its DOI or its title), else an id of its own."""
        doi = paper.metadata.get("doi").normalized_value if paper.metadata.get("doi") else ""
        title = paper.metadata.get("title").normalized_value if paper.metadata.get("title") else ""
        stem = os.path.splitext(work.filename)[0]
        for namesake in work.namesakes:
            if doi.startswith("10.") and doi.lower() == (namesake.get("doi") or "").lower():
                return namesake.get("paper_id") or work.filename
            if title != stem and _same_title(title, namesake.get("title", "")):
                return namesake.get("paper_id") or work.filename
        return work.paper_id

    def _restrict(self, paper: PaperData) -> None:
        """Keeps the wished data only: the chosen properties. A value without a material is one of them (NO_FORMULA)."""
        for name in CATEGORY_FIELDS:
            kept = {}
            for prop, candidates in (getattr(paper, name, {}) or {}).items():
                if self.properties is not None and prop not in self.properties:
                    candidates = []
                kept[prop] = candidates
            setattr(paper, name, kept)
        if self.properties is not None:
            paper.relations = [r for r in paper.relations if r.property_name in self.properties]
            for material in paper.materials:
                material.properties = [p for p in material.properties if p.property_name in self.properties]
            paper.materials = [m for m in paper.materials if m.properties]

    def process_document(self, filename: str, path: Optional[str] = None, xml: str = "") -> Optional[PaperData]:
        """The paper of a PDF (or of its publisher's XML), None when it cannot be read. Read in a program of its own
        when the run started some (readers.py), here otherwise."""
        try:
            if self._readers is None:
                return self._document(readers.Here(), filename, path, xml)
            with self._readers.reader() as reader:
                return self._document(reader, filename, path, xml)
        except Exception as e:
            logging.error(f"Failed {filename}: {str(e)}")
            self.errors[filename] = e  # read by the run: damaged file, or another failure (extraction_status.csv)
            return None

    def _document(self, reader: "readers.Here | readers.Reader", filename: str, path: Optional[str], xml: str) -> PaperData:
        filepath = path or os.path.join(self.input_dir, filename)
        pdf = filepath if not xml or os.path.isfile(filepath) else None
        if pdf and not xml:
            with open(pdf, "rb") as file:  # one the computer does not let be read is not damaged: said as it is
                file.read(1)
        reading = reader.open(pdf, xml)
        filepath = pdf or xml
        raw_meta, references, read_from = reading.raw_meta, reading.references, reading.read_from

        extra = self.provenance(filename) if self.provenance else {}
        # What a source reported about the paper beats what can be guessed from its first page.
        for key in ("title", "authors", "journal", "publication_year"):
            if extra.get(key):
                raw_meta[key] = extra[key]
        if extra:
            # The DOI above all: the first DOI printed in a preprint is usually one of its references,
            # so for a paper the source knows, the guess is dropped when the source reported no DOI.
            raw_meta["doi"] = extra.get("doi") or "NONE"

        # The first page as read, and its title as the parser read it from the page's largest type
        # (the reading order can move a line of a title elsewhere on the page).
        first_page = reading.first_page + "\n" + raw_meta.get("title", "")
        extra = self._complete(filepath, raw_meta, dict(extra), first_page, own=read_from.startswith(fulltext.READ))
        if read_from:
            extra["read_from"] = read_from

        # Format Metadata into ExtractedFields
        metadata_fields = {
            k: ExtractedField(v, v, 1.0, "1", "Metadata", v, "Metadata") if v != "NONE" else ExtractedField.empty()
            for k, v in raw_meta.items()
        }

        title = raw_meta.get("title", "NONE")
        ranked = reader.extract("" if title == "NONE" else title)

        paper = PaperData(
            filename=filename,
            metadata=metadata_fields,
            materials=ranked["materials"],
            electrochemical=ranked["ELECTROCHEMICAL"],
            thermodynamic=ranked["THERMODYNAMIC"],
            mechanical=ranked["MECHANICAL"],
            structural=ranked["STRUCTURAL"],
            electronic=ranked["ELECTRONIC"],
            thermal=ranked["THERMAL"],
            spectroscopy=ranked["SPECTROSCOPY"],
            dft=ranked["DFT"],
            aimd=ranked["AIMD"],
            ml=ranked["ML"],
            synthesis=ranked["SYNTHESIS"],
            characterization=ranked["CHARACTERIZATION"],
            battery_perf={},
            interfaces={},
            relations=ranked["relations"],
            workflow=ranked["workflow"],
            figures=ranked["figures"],
            tables=ranked["tables"],
            equations=ranked["equations"],
            references=references,
            origin=self.origin,
            provenance=extra,
        )
        if self.properties is not None:
            self._restrict(paper)
        return paper

    def _complete(self, filepath: str, raw_meta: Dict[str, str], extra: Dict[str, str], first_page: str,
                  own: bool = False) -> Dict[str, str]:
        """Fills what the paper's description lacks: from OpenAlex (when `lookup`), then — for a
        PDF of this computer — from the file itself. Returns the provenance to record; `raw_meta`
        is completed in place and given a `basis`. `own`: the publisher's XML gave the DOI, so it is the paper's own."""
        from_source = bool(extra)
        with open(filepath, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        complete = all(raw_meta.get(key) not in _MISSING for key in _META_KEYS) and extra.get("license") \
            and extra.get("openalex_id")
        found, unreachable = None, False
        if self.lookup and not complete:
            found = self.cache.get(digest) if self.cache is not None else None
            if found is None:
                doi = raw_meta.get("doi", "")
                named = "" if from_source or own else doi_of_name(filepath)  # before one printed: that can be a cited paper's
                found, unreachable = metadata.find(named or doi, raw_meta.get("title", ""), first_page,
                                                   trusted_doi=from_source and bool(extra.get("doi")))
                if found and named and found.get("doi", "").casefold() == named.casefold():
                    found["basis"] += " — the DOI its file name gives"
                if found and self.cache is not None:
                    self.cache.put(digest, found)
        if found:
            for key in _META_KEYS:
                # A source's own report stands; for a PDF of this computer, the matched work replaces the guess.
                if found[key] and (not from_source or raw_meta.get(key) in _MISSING):
                    raw_meta[key] = found[key]
            for key in ("license", "openalex_id"):
                if found[key] and not extra.get(key):
                    extra[key] = found[key]
        elif not from_source and not own:
            raw_meta["doi"] = own_doi(filepath, raw_meta.get("doi", ""), first_page) or "NONE"
        not_asked = "OpenAlex was not asked" if not self.lookup else (
            "OpenAlex could not be reached when it was read" if unreachable else "no OpenAlex work matches it")
        if from_source:
            raw_meta["basis"] = f"the source it was fetched from ({extra.get('source_service', 'web')})" + (
                f"; completed from {found['basis']}" if found else "")
        else:
            raw_meta["basis"] = found["basis"] if found else f"the PDF itself ({not_asked})"
        for key, missing in (("title", os.path.splitext(os.path.basename(filepath))[0]),
                             ("authors", "not printed in the PDF's metadata"), ("journal", "not printed in the PDF's metadata"),
                             ("doi", "no DOI reported by the source" if from_source else "no DOI printed in the paper"),
                             ("publication_year", "not printed in the paper")):
            if raw_meta.get(key) in _MISSING:
                raw_meta[key] = missing

        if not from_source:
            stat = os.stat(filepath)
            extra.setdefault("source_service", "a file of this computer")
            from .fileurls import file_url  # file:///C:/… on Windows, not file://C:\…
            extra.setdefault("source_url", file_url(filepath))
            extra.setdefault("retrieved_at", datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec="seconds"))
            extra.setdefault("file_sha256", digest)
        extra.setdefault("license", "not stated (a copy on this computer)" if not from_source else "not stated by the source")
        extra.setdefault("openalex_id", "not found in OpenAlex" if self.lookup and not unreachable else f"not looked up ({not_asked})")
        return extra

    def execute(self, max_workers: "int | Callable[[], int]" = 4, stop_event: Optional[threading.Event] = None,
                progress_callback: Optional[Callable[[str, Optional[PaperData]], None]] = None,
                batch_size: int = BATCH_SIZE) -> int:
        """See _execute. The computer is kept from going to sleep while it runs (runcontrol.stay_awake), and the results
        folder is held: another extraction into it, from any window or command, waits for this one (folderlock.py)."""
        began = False
        safefile.try_writing(self.output_dir)  # before hours of reading that could not be saved
        with runcontrol.stay_awake("MoukhlijMatExtract is extracting papers"):
            try:
                with folderlock.hold(self.output_dir, check=lambda: runcontrol.check(stop_event)):
                    began = True
                    return self._execute(max_workers, stop_event, progress_callback, batch_size)
            except runcontrol.StepStopped:
                if began:
                    raise
                logging.info("Stopped while it waited for the other extraction: nothing was read.")
                return 0

    def _execute(self, max_workers: "int | Callable[[], int]" = 4, stop_event: Optional[threading.Event] = None,
                 progress_callback: Optional[Callable[[str, Optional[PaperData]], None]] = None,
                 batch_size: int = BATCH_SIZE) -> int:
        """Runs extraction over every not-yet-processed PDF and exports the results; returns how
        many papers were added to the database.

        `stop_event` (optional): when set between files, cancels every PDF still queued and
        stops after the ones already running finish — lets a caller (e.g. the GUI) request an
        early stop without losing in-flight work.
        `progress_callback` (optional): called once per PDF as soon as it finishes, as
        `callback(filename, paper_or_none)` — `None` on failure — so a caller can show live
        per-paper feedback instead of waiting for the whole batch to end.
        `batch_size`: papers are saved to the database every this many, not only at the end.
        `max_workers`: how many PDFs are read at once — a number, or a function read again as each PDF starts (the
        window's “PDFs read at once”, changed during the step: fewer or more PDFs are read from then on). The
        properties are read for each PDF too (set_options, during the step).
        """
        workers_now = max_workers if callable(max_workers) else (lambda: max_workers)
        require_language_model()
        # 1. What the database holds, and what is left to extract (a rebuild under way included)
        run = Run("extraction", Path(self.output_dir), with_model=True, settings={
            "input": os.path.abspath(self.input_dir), "output": os.path.abspath(self.output_dir),
            "workers": workers_now(), "origin": self.origin, "metadata_lookup": self.lookup,
            "properties": sorted(self.properties) if self.properties else "all",
            "domain": self.domain})
        found = StrictExporter.merge_waiting(self.output_dir)
        if found:
            logging.info(f"{found} paper(s) read by a run that was cut short were merged into the database.")
        known = self.known_papers()
        rebuilt_from = StrictExporter.pending_rebuilds(self.output_dir)
        status = self.status = filestatus.ExtractionStatus(self.output_dir, self.input_dir, self.properties)
        self.errors = {}
        work = self.plan(known, rebuilt_from)
        articles = ArticlesByDoi(known.to_dict("records") if work else ())

        if not work:
            self._save_status(status)
            if found and not rebuilt_from:
                self._workbook()
            if rebuilt_from:
                self._bring_back(rebuilt_from)
            elif not pdfs_in(self.input_dir) and not any(f.lower().endswith(".xml") for f in os.listdir(self.input_dir)):
                logging.info(f"No PDFs found in {self.input_dir}. Add some and re-run.")
            else:
                logging.info(f"All {self.skipped} PDF(s) in the folder are already extracted — nothing to do. "
                             "The database is up to date.")
            return 0
        new_pdfs = work

        if self.skipped:
            logging.info(f"{self.skipped} PDF(s) already extracted were skipped.")
        logging.info(f"Starting extraction for {len(new_pdfs)} new papers...")

        exporter = StrictExporter(self.output_dir, domain=self.domain)
        pending: List[PaperData] = []
        stored = len(known)
        added = 0
        kept = 0  # the papers of this run on the disk beside the database, not merged into it yet
        stopped = False

        def save(merge: bool = False) -> None:
            nonlocal pending, added, kept
            if pending:
                exporter.add_waiting(pending)
                kept += len(pending)
                pending = []
            merge = kept > 0 and (merge or waiting.due(kept, stored + added, batch_size))
            if merge:
                exporter.merge_waiting(self.output_dir)  # the workbook is built once, at the end
                added, kept = added + kept, 0
                logging.info(f"Saved {added} paper(s) to the database so far.")
            if self.cache is not None:
                self.cache.save()
            self._save_status(status, quiet=True, known=merge)

        # 3. Process only the new files, each in a reader of its own when there are several (readers.py), else in the
        # threads below (spaCy/pint/pymatgen are safe to share read-only across them).
        # Submitted (rather than mapped) so a stop request can cancel PDFs that haven't started yet.
        # As many threads as could be asked for; the throttle lets `max_workers` of them read at once, read again as
        # each PDF starts.
        check = lambda: runcontrol.check(stop_event)
        at_once = workers_now
        if readers.wanted(len(new_pdfs), MAX_WORKERS if callable(max_workers) else workers_now()):
            most_readers = readers.most()
            at_once = lambda: min(workers_now(), most_readers)
            self._readers = readers.Readers(at_once, check)
            if workers_now() > most_readers:
                logging.info(f"{most_readers} PDFs are read at once: as many as this computer has the cores and the "
                             "memory for.")
        throttle = livesettings.Throttle(at_once, wait=check)
        most = MAX_WORKERS if callable(max_workers) else max(1, int(max_workers))
        with self._reading(), concurrent.futures.ThreadPoolExecutor(max_workers=most) as executor:
            # Each PDF waits for its turn while the step is paused (Pause in the window)
            futures = {executor.submit(runcontrol.task(stop_event, livesettings.wrap(throttle, self.process_document),
                                                       w.filename, w.path, *([w.xml] if w.xml else []))): w
                       for w in new_pdfs}
            try:
                for future in concurrent.futures.as_completed(futures):
                    # Taken out of the dict: a finished future holds its paper, and the dict lasts the whole run (it
                    # held every paper of the run in memory). as_completed works on a copy; the rest are those still to
                    # cancel.
                    item = futures.pop(future)
                    filename = item.filename
                    try:
                        r = future.result()
                    except runcontrol.StepStopped:  # stopped in the middle of this PDF: read again next run
                        for pending_future in futures:
                            pending_future.cancel()
                        logging.info(f"Stop requested — the PDFs being read were left off (read again next run); "
                                     f"{added + kept + len(pending)}/{len(new_pdfs)} finished.")
                        stopped = True
                        break
                    if r:
                        r.paper_id = self._identity(item, r) if item.namesakes else item.paper_id
                        if item.namesakes and r.paper_id != item.paper_id:
                            logging.info(f"{filename} is a new copy of a paper already in the database: its rows replace the earlier ones.")
                        elif item.namesakes:
                            logging.info(f"{filename}: the database already has another paper of that name; this one is {r.paper_id}.")
                        row = _row_of(r)
                        original = articles.original_of(row)
                        if original:
                            r = PaperData(filename=r.filename, metadata=r.metadata, origin=r.origin, paper_id=r.pid,
                                          provenance={**r.provenance, "same_paper_as": original})
                            status.copy(filename, item.path, f"{filestatus.SAME_ARTICLE}{original} (the same DOI and title)")
                            logging.info(f"{filename} is another file of an article already in the database "
                                         f"({original}): its values are not counted twice.")
                        else:
                            articles.add(row)
                            status.extracted(filename, item.path, r)
                        pending.append(r)
                    else:
                        result = status.failed(filename, item.path, self.errors.pop(filename, None))
                        logging.warning(f"No data extracted from {filename} ({'the file cannot be read' if result == filestatus.DAMAGED else 'parse/extraction failed'}).")
                    if progress_callback is not None:
                        try:
                            progress_callback(filename, r)
                        except Exception as e:
                            logging.warning(f"progress_callback raised for {filename}: {e}")
                    if len(pending) >= batch_size:
                        save()
                    if stop_event is not None and stop_event.is_set():
                        for pending_future in futures:
                            pending_future.cancel()
                        logging.info(f"Stop requested — cancelled remaining queued PDFs "
                                     f"({added + kept + len(pending)}/{len(new_pdfs)} finished).")
                        stopped = True
                        break
            except BaseException:
                # A save that failed (a full disk, a table that cannot be read) or any other error: the PDFs still
                # queued are dropped at once. Left queued, the pool read every one of them — hours on a large
                # folder — before the error was said, and none of their work was saved.
                for queued in futures:
                    queued.cancel()
                if self._readers is not None:
                    self._readers.close()  # those being read too
                raise

        # 4. Export what is left (appended to the database), the papers of a rebuild whose PDF is gone,
        # then the workbook
        save(merge=True)
        if rebuilt_from and not stopped:
            added += self._bring_back(rebuilt_from, excel=False)
        if added or found:
            self._workbook()
        if added:
            logging.info(f"Successfully added {added} new papers to the database.")
        self._save_status(status)
        try:  # what this run did, with what — appended to <output>/run_manifest.json
            run.finish({"pdfs_new": len(new_pdfs), "already_extracted": self.skipped, "papers_added": added},
                       status="stopped" if stopped else "finished")
        except OSError as error:
            logging.warning(f"The run could not be recorded in {self.output_dir}: {error}")
        return added

    @contextmanager
    def _reading(self) -> Iterator[None]:
        """The readers of the run end with it."""
        try:
            yield
        finally:
            if self._readers is not None:
                self._readers.close()
                self._readers = None

    def _workbook(self) -> None:
        try:  # the workbook is a copy of the CSV files: failing to build it must not undo the rest of the run
            StrictExporter(self.output_dir, domain=self.domain).export_excel()
        except Exception as error:
            logging.warning(f"database.xlsx could not be built ({type(error).__name__}: {error}); the CSV files "
                            "and database.json hold every paper.")

    def _save_status(self, status: "filestatus.ExtractionStatus", quiet: bool = False, known: bool = True) -> None:
        """Writes extraction_status.csv (what came of every PDF); a file that cannot be written is said, not fatal.
        `known`: False when the database has not changed since the last time (papers.csv is not read again)."""
        try:
            status.save(self.known_papers() if known else None)
        except Exception as error:
            logging.warning(f"The extraction status could not be written to {filestatus.path_of(self.output_dir)}: {error}")
            return
        if quiet:
            return
        if self.origin == "web":  # what was downloaded damaged is of no use: the next download gets it again
            try:
                if filestatus.delete_damaged(self.output_dir, self.input_dir)["deleted"]:
                    status.save()  # they are no longer in the folder
            except Exception as error:
                logging.warning(f"The damaged PDFs could not be deleted: {error}")
        counts = status.counts()
        if counts:
            logging.info("Every PDF's result: " + ", ".join(f"{counts[r]} {r}" for r in filestatus.ORDER if counts.get(r))
                         + f" — in {filestatus.path_of(self.output_dir)}.")
        if counts.get(filestatus.DAMAGED):
            logging.warning(f"{counts[filestatus.DAMAGED]} PDF(s) are damaged (listed first in "
                            f"{filestatus.STATUS_NAME}): put a good copy in their place, or delete them (“Delete the "
                            "extracted PDFs…” offers them).")

    def _bring_back(self, archives: List[str], excel: bool = True) -> int:
        """The end of a rebuild: the papers of the archived databases that are still not in the new one
        (their PDF is no longer at hand, so they could not be extracted again) are carried over from
        the archive as they were. Returns how many."""
        exporter = StrictExporter(self.output_dir, domain=self.domain)
        brought = 0
        for archive in reversed(archives):  # the newest archive's rows of a paper
            known = self.known_papers()
            have = set(known["paper_id"]) if "paper_id" in known.columns else set()
            missing = {row.get("paper_id") or row.get("filename", "") for row in self._archived_papers([archive])} - have
            if missing:
                count = exporter.carry_over(archive, missing)
                brought += count
                logging.info(f"Rebuild: {count} paper(s) whose PDF is no longer at hand were carried over from "
                             f"{os.path.basename(archive)} as they were (a column this version adds says "
                             f"\"not recorded\").")
        StrictExporter.rebuild_done(self.output_dir)
        if brought and excel:
            exporter.export_excel()
        return brought
