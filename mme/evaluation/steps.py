# mme/evaluation/steps.py
"""The steps of an evaluation — make the workbook to annotate, score the annotated workbook, compare two annotators
— as `mme-eval sheet` / `score` / `agree` and the Evaluate window of parts 1 and 2 run them, so the terminal and
the windows give the same numbers."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from mme.extraction.about import PROJECT_HOME, version
from mme.extraction.provenance import Run
from mme.extraction.safefile import text_of

from .about import SEED

# The log of an earlier downloader: a paper it records as coming from a shadow library is not drawn.
EARLIER_LOG = PROJECT_HOME / "WebScraping" / "papers" / "scrape_log.csv"


class NoDatabase(ValueError):
    """None of the results folders holds a database."""


def keep_old(path: Path) -> Path:
    """Moves a workbook out of the way, as <name>.<date-time>.xlsx next to it (it may hold annotations)."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    kept = path.with_name(f"{path.stem}.{stamp}{path.suffix}")
    shutil.move(str(path), kept)
    return kept


KEEP, DELETE = "keep", "delete"  # what becomes of a workbook already there: kept under a dated name, or deleted
# Beside the workbooks: the papers the extraction rules were written or checked with, a file name or a DOI a line.
ALREADY_READ = "papers_already_read.txt"


def papers_already_read(folder: Path) -> List[str]:
    """The papers of papers_already_read.txt: measured on them, the extraction would look better than it is."""
    path = Path(folder) / ALREADY_READ
    return text_of(path).splitlines() if path.is_file() else []


class WorkbookExists(FileExistsError):
    """The workbook is already there (it may hold checks) and nothing was said about it: keep it or delete it."""


def pdfs_beside(workbook: Path) -> Path:
    """Where the PDFs downloaded again for a workbook go: <its name>_pdfs, beside it."""
    return Path(workbook).with_name(Path(workbook).stem + "_pdfs")


def _job_of(folder: Path, job_database: Optional[Path]):
    """The job of a results folder (or that of `job_database`, for a folder copied from it); None for your own PDFs."""
    from mme.web.averageScrap import source_pdfs
    return source_pdfs.job_of(folder, PROJECT_HOME) or (
        source_pdfs.job_of(job_database, PROJECT_HOME) if job_database is not None else None)


def _battery_articles(job_database: Optional[Path]):
    """What gives the scientific articles about batteries of a results folder (subject.py); None for a folder of no
    job: your own PDFs, chosen by you."""
    def of(folder: Path, papers: List[Dict[str, str]]) -> Optional[Set[str]]:
        from .subject import battery_articles
        job = _job_of(folder, job_database)
        return None if job is None else battery_articles(papers, PROJECT_HOME / job.fetch.folder / "ledger.sqlite")
    return of


def _getter_for(out: Path, job_database: Optional[Path], say: Optional[Callable[[str], None]]):
    """What downloads the deleted PDFs of a results folder again, from the legal sources of its job (or of the job of
    `job_database`, for a folder copied from that one); None for a folder of no job: your own PDFs, part 1."""
    def of(folder: Path):
        from mme.web.averageScrap import source_pdfs
        job = _job_of(folder, job_database)
        if job is None:
            return None
        from mme.web.averageScrap.job import load_env
        load_env()  # the publishers' keys
        fetch = source_pdfs.downloads(job, out)

        def progress(done: int, of_all: int) -> None:
            if say is not None:
                say(f"Downloading the deleted PDFs again: {done} of {of_all}")

        def get(papers: List[str]) -> Dict[str, Dict[str, str]]:
            progress(0, len(papers))
            lines = source_pdfs.collect({paper: {} for paper in papers}, folder, PROJECT_HOME / job.fetch.folder, out, fetch,
                                        source_pdfs.AT_ONCE, progress)
            return {line["paper_id"]: {**line, "path": str((out / line["file"]).resolve()) if line["file"] else ""}
                    for line in lines}
        return get
    return of


def make_sheet(sources: Sequence[Path], out: Path, papers: int = 60, seed: int = SEED,
               legal_only: bool = True, existing: Optional[str] = None, download: bool = True,
               any_subject: bool = False, job_database: Optional[Path] = None,
               say: Optional[Callable[[str], None]] = None) -> Dict[str, object]:
    """Draws `papers` papers at random from the databases in `sources` and writes the workbook `out`.
    Only the papers with a legal copy recorded (or the user's own PDFs) are drawn unless `legal_only` is False.
    In the database of a job, only the scientific articles about batteries are (subject.py), unless `any_subject`.
    The papers of papers_already_read.txt, beside `out`, are not.
    The PDFs deleted since the extraction are downloaded again into <workbook>_pdfs/ (_getter_for), and `say` is told how
    far that is; without `download`, only the papers whose PDF is still here are drawn.

    A workbook already at `out` is left alone until the new one is whole: then it is kept as <name>.<date>.xlsx
    (`existing` KEEP) or deleted (DELETE); with no `existing`, WorkbookExists is raised before anything is done.
    Whatever goes wrong while drawing, the old workbook is still there, as it was. The result's "kept" is the
    old workbook's new path (None when there was none, or it was deleted)."""
    from .sheet import make
    out = Path(out)
    present = [Path(s) for s in sources if (Path(s) / "papers.csv").exists()]
    if not present:
        raise NoDatabase("There is no database to draw from: extract papers first.\nLooked in: "
                         + ", ".join(str(s) for s in sources))
    if out.exists() and existing not in (KEEP, DELETE):
        raise WorkbookExists(f"{out} is already there, and it may hold your checks.")
    out.parent.mkdir(parents=True, exist_ok=True)
    fresh = out.with_name(f".{out.stem}.new{out.suffix}")  # beside it: moved into place in one step
    try:
        counts: Dict[str, object] = dict(make(present, fresh, papers, seed, version(), legal_only=legal_only,
                                              log=EARLIER_LOG if legal_only else None,
                                              getter_for=_getter_for(pdfs_beside(out), job_database, say)
                                              if download else None,
                                              subject_of=None if any_subject else _battery_articles(job_database),
                                              already_read=papers_already_read(out.parent)))
        kept = None
        if out.exists():
            if existing == KEEP:
                kept = keep_old(out)
            else:
                out.unlink()
        fresh.replace(out)
    finally:
        fresh.unlink(missing_ok=True)
    counts["kept"] = kept
    return counts


def score_sheet(gold: Path, out: Path, sources: Optional[Sequence[Path]] = None, seed: int = SEED):
    """Scores the annotated workbook `gold` into the folder `out` (report.md, metrics.json, errors.csv).
    With `sources`, the values now in those results folders are scored (a newer extraction) instead of
    those the workbook was made from. Returns (metrics, paths, annotation, the values scored, a label of them).
    Raises score.AnnotationError for a workbook that cannot be read, or with no paper marked done."""
    from .score import AnnotationError, evaluate, extracted_from_databases, read_annotation, write_report
    annotation = read_annotation(gold)
    if not annotation.done:
        raise AnnotationError(f"No paper of {annotation.path} is marked done yet (Papers sheet, column done = yes).")
    extracted, label = None, "the values in the workbook (the run it was made from)"
    if sources:
        folders = [Path(s) for s in sources]
        missing = [str(f) for f in folders if not (f / "papers.csv").exists()]
        if missing:
            raise AnnotationError("Not a results folder: " + ", ".join(missing))
        extracted = extracted_from_databases(annotation, folders)
        label = "now in " + ", ".join(str(f) for f in folders)
    run = Run("evaluation", out, settings={"workbook": str(annotation.path.resolve()), "scored": label,
                                           "bootstrap_seed": seed})
    metrics = evaluate(annotation, extracted, seed=seed)
    about = {"software": f"MoukhlijMatExtract {version()}".strip(), "bootstrap seed": str(seed)}
    paths = write_report(out, metrics, annotation, label, about)
    marks = (metrics.get("marks") or {}).get("all") or {}
    run.finish({"papers": metrics["papers"], "reference_values": metrics["gold"], "extracted_values": metrics["extracted"],
                "precision": marks.get("precision"), "recall": marks.get("recall"), "f1": marks.get("f1"),
                "accuracy": marks.get("accuracy"),
                "record_f1": metrics["levels"]["record"]["all"]["f1"], "value_f1": metrics["levels"]["value"]["all"]["f1"]},
               files=[p.name for p in paths.values()])
    return metrics, paths, annotation, extracted if extracted is not None else annotation.extracted, label


def agree_sheets(first: Path, second: Path) -> Dict:
    """The agreement of two annotators who checked copies of one workbook (score.agreement): Cohen's kappa of the
    verdicts, the raw agreement, and the F1 of one reference set against the other. Raises score.AnnotationError for
    a workbook that cannot be read, or when no paper is marked done in both."""
    from .score import AnnotationError, agreement, read_annotation
    result = agreement(read_annotation(first), read_annotation(second))
    if not result["papers"]:
        raise AnnotationError("The two workbooks have no paper marked done by both.")
    return result


def summary_rows(metrics: Dict) -> List[Tuple[str, Optional[float], Optional[float], Optional[float], Optional[float]]]:
    """(name, precision, recall, F1, accuracy) for each property and overall, as the report's first table. From the
    annotator's marks when the scores have them; otherwise (a newer run, another tool) from pairing the values with the
    reference values, at the record level ("record": the right value for the right material) and the value level
    ("value": the right value), with no accuracy."""
    marks = metrics.get("marks")
    if marks:
        return [("all" if scope == "all" else scope.replace("_", " "), s["precision"], s["recall"], s["f1"], s["accuracy"])
                for scope, s in marks.items()]
    return [(f"{level} · {'all' if scope == 'all' else scope.replace('_', ' ')}", s["precision"], s["recall"], s["f1"], None)
            for level in ("record", "value") for scope, s in metrics["levels"][level].items()]
