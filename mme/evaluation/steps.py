# mme/evaluation/steps.py
"""The steps of an evaluation — make the workbook to annotate, score the annotated workbook, compare two annotators
— as `mme-eval sheet` / `score` / `agree` and the Evaluate window of parts 1 and 2 run them, so the terminal and
the windows give the same numbers."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from mme.extraction.about import PROJECT_HOME, version
from mme.extraction.provenance import Run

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


class WorkbookExists(FileExistsError):
    """The workbook is already there (it may hold checks) and nothing was said about it: keep it or delete it."""


def make_sheet(sources: Sequence[Path], out: Path, papers: int = 60, seed: int = SEED,
               legal_only: bool = True, existing: Optional[str] = None) -> Dict[str, object]:
    """Draws `papers` papers at random from the databases in `sources` and writes the workbook `out`.
    Only the papers with a legal copy recorded (or the user's own PDFs) are drawn unless `legal_only` is False.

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
                                              log=EARLIER_LOG if legal_only else None))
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
