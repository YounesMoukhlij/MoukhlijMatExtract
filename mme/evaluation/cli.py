# mme/evaluation/cli.py
"""mme-eval (python -m mme.evaluation): how accurate is the extraction?

    mme-eval sheet     a random sample of papers and their extracted values, in a workbook to annotate
    mme-eval score     precision, recall, F1 and accuracy (95 % intervals) and errors, from the annotations
    mme-eval agree     agreement of two annotators on the same papers (Cohen's kappa, F1)
    mme-eval reference recall against curated databases (OBELiX, Liverpool), on their own papers

Folders and files are relative to ~/MoukhlijMatExtract, like every part."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from mme.extraction.about import command_name, enter_project_home, version, version_text
from mme.extraction.provenance import Run

from .about import DEFAULT_DIR, DEFAULT_SCORES, DEFAULT_SHEET, DEFAULT_SOURCES, SEED

EPILOG = ("Typical use: mme-eval sheet → annotate Evaluation/annotation.xlsx (its Guide sheet says how) → "
          "mme-eval score. After changing the program and extracting again: mme-eval score --source "
          "LocalExtraction/local_output WebScraping/web_output, to measure the new version against the same "
          "reference. MoukhlijMatExtract (MME) — Created by Younes Moukhlij.")


def _positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def build_parser() -> argparse.ArgumentParser:
    prog = command_name("mme-eval", "mme.evaluation")
    parser = argparse.ArgumentParser(prog=prog, description="Measures how accurately MoukhlijMatExtract extracts "
                                     "activation energies, conductivities and diffusion coefficients, against "
                                     "values checked by a person.", epilog=EPILOG)
    parser.add_argument("--version", action="version", version=version_text("mme-eval"))
    commands = parser.add_subparsers(dest="command", metavar="{sheet,score,agree,benchmark,gold,reference}", required=True)

    sheet = commands.add_parser("sheet", help="Draw papers at random and write the workbook to annotate",
                                description="Draws papers at random from the databases — with and without "
                                "extracted values, so recall is measured honestly — and writes a workbook with every "
                                "value extracted from them, to mark correct / partly / wrong, and a sheet for the "
                                "values missed. The same databases and seed give the same papers. A paper listed in "
                                "papers_already_read.txt, beside the workbook (a file name or a DOI a line), is never "
                                "drawn: put there those the extraction rules were written or checked with.", epilog=EPILOG)
    sheet.add_argument("--source", "-s", nargs="+", action="extend", metavar="DIR",
                       help="Results folder(s) to draw from, the most trusted first (default: "
                            "LocalExtraction/local_output and WebScraping/web_output, whichever exist)")
    sheet.add_argument("--papers", "-n", type=_positive, default=60, metavar="N",
                       help="How many papers to draw (default: 60; 50–100 is usual for a publication)")
    sheet.add_argument("--seed", type=int, default=SEED, help="Seed of the random draw (default: %(default)s)")
    sheet.add_argument("--out", "-o", type=Path, default=DEFAULT_SHEET, metavar="FILE",
                       help="Workbook to write (default: Evaluation/annotation.xlsx)")
    replace = sheet.add_mutually_exclusive_group()
    replace.add_argument("--force", action="store_true",
                         help="Replace an existing workbook; the old one is kept as <name>.<date>.xlsx")
    replace.add_argument("--delete-old", action="store_true",
                         help="Replace an existing workbook and delete the old one (and the checks in it)")
    sheet.add_argument("--all-papers", action="store_true",
                       help="Draw from every paper. By default only the papers with a legal copy recorded (or your own "
                            "PDFs, part 1) are drawn, so the scores never rest on a copy of unknown origin")
    sheet.add_argument("--any-subject", action="store_true",
                       help="Draw from the papers of any subject. By default, in the database of a job, only the "
                            "scientific articles about batteries are drawn (by title, abstract and kind of document, "
                            "never by the values extracted)")
    sheet.add_argument("--no-download", action="store_true",
                       help="Draw only from the papers whose PDF is still on this computer. By default every paper can be "
                            "drawn, and the PDFs deleted since the extraction are downloaded again, from the legal "
                            "sources of the job, into <workbook>_pdfs/")

    score = commands.add_parser("score", help="Score the extraction against the annotated workbook",
                                description="Precision, recall, F1 and accuracy per property and overall, from "
                                "the marks (TP: marked correct; FP: partly or wrong; FN: partly or missed), with 95 % "
                                "bootstrap intervals, and the errors. A newer run (--source) or another tool "
                                "(--predictions) is scored by pairing its values with the reference values. Only the "
                                "papers marked done are scored.",
                                epilog=EPILOG)
    score.add_argument("--gold", "-g", type=Path, default=DEFAULT_SHEET, metavar="FILE",
                       help="The annotated workbook (default: Evaluation/annotation.xlsx)")
    score.add_argument("--source", "-s", nargs="+", action="extend", metavar="DIR",
                       help="Score the values now in these results folders (a newer run) instead of those the "
                            "workbook was made from")
    score.add_argument("--out", "-o", type=Path, default=DEFAULT_SCORES, metavar="DIR",
                       help="Folder of the report (default: Evaluation/scores)")
    score.add_argument("--seed", type=int, default=SEED, help="Seed of the bootstrap (default: %(default)s)")
    score.add_argument("--predictions", "-p", nargs="+", action="extend", type=Path, metavar="CSV",
                       help="Other tools' values for the same papers (ChemDataExtractor, …), each a CSV with "
                            "paper_id, property, material, value [, unit, component, origin, confidence]: scored the "
                            "same way and compared with MoukhlijMatExtract (comparison.md, paired bootstrap)")

    agree = commands.add_parser("agree", help="Agreement of two annotators who annotated copies of one workbook",
                                description="On the papers both marked done: Cohen's kappa of the verdicts, the raw "
                                "agreement, and the F1 of one reference set against the other.", epilog=EPILOG)
    agree.add_argument("first", type=Path, help="The workbook of the first annotator")
    agree.add_argument("second", type=Path, help="The workbook of the second annotator")

    benchmark = commands.add_parser(
        "benchmark", help="MoukhlijMatExtract against a keyword baseline and other tools, on the annotated papers",
        description="Scores MoukhlijMatExtract, a keyword baseline (a number with the property's unit in a sentence "
                    "naming the property, read from the same PDFs) and every other tool given (ChemDataExtractor, an "
                    "LLM prompt …, each a CSV of its values for the same papers) against the annotated workbook: "
                    "precision, recall and F1 with 95 %% intervals, per property, the paired difference with each, "
                    "and a figure. Only the papers marked done are scored.", epilog=EPILOG)
    benchmark.add_argument("--gold", "-g", type=Path, default=DEFAULT_SHEET, metavar="FILE",
                           help="The annotated workbook (default: Evaluation/annotation.xlsx)")
    benchmark.add_argument("--source", "-s", nargs="+", action="extend", metavar="DIR",
                           help="MoukhlijMatExtract's values now in these results folders (a newer run) instead of "
                                "those the workbook was made from")
    benchmark.add_argument("--tool", "-t", action="append", default=[], metavar="NAME=CSV",
                           help="Another tool's values for the same papers, e.g. ChemDataExtractor=cde.csv (columns "
                                "paper_id, property, material, value [, unit, component, origin, confidence]); "
                                "repeat for several")
    benchmark.add_argument("--no-baseline", action="store_true", help="Leave the keyword baseline out")
    benchmark.add_argument("--out", "-o", type=Path, default=DEFAULT_DIR / "benchmark", metavar="DIR",
                           help="Folder of the benchmark (default: Evaluation/benchmark)")
    benchmark.add_argument("--seed", type=int, default=SEED, help="Seed of the bootstrap (default: %(default)s)")

    gold = commands.add_parser(
        "gold", help="Package the annotated papers as a public gold-standard dataset (Zenodo-ready)",
        description="Writes the reference values of the annotated workbook, value by value (correct, partly correct "
                    "and missed), with the papers, the annotation guide, the agreement of two annotators when a "
                    "second workbook is given, a datasheet (README.md), .zenodo.json and SHA256SUMS. Sentences of "
                    "papers whose licence does not allow sharing are left out.", epilog=EPILOG)
    gold.add_argument("--gold", "-g", type=Path, default=DEFAULT_SHEET, metavar="FILE",
                      help="The annotated workbook (default: Evaluation/annotation.xlsx)")
    gold.add_argument("--second", type=Path, metavar="FILE",
                      help="A second annotator's copy of the workbook: its agreement (Cohen's kappa) goes in the set")
    gold.add_argument("--name", metavar="NAME", help="Name of the dataset folder (default: the workbook's name)")
    gold.add_argument("--out", "-o", type=Path, default=DEFAULT_DIR / "gold_standard", metavar="DIR",
                      help="Folder the dataset is written in (default: Evaluation/gold_standard)")

    from .reference import DATABASES
    reference = commands.add_parser(
        "reference", help="Recall against curated databases (OBELiX, Liverpool), on their own papers",
        description="Downloads curated databases of solid electrolytes, fetches the legal open copies of their papers "
                    "into Evaluation/reference/papers/ (apart from your databases), extracts them into "
                    "Evaluation/reference/output/, and finds each curated entry among the extracted ionic "
                    "conductivities: same composition, same value (0.1 decade; 2 %), compatible temperature. Each "
                    "step is skipped when already done; PDFs you add by hand to the papers folder are read too.",
        epilog=EPILOG)
    reference.add_argument("--db", nargs="+", choices=sorted(DATABASES), default=sorted(DATABASES),
                           help="Which databases (default: all)")
    reference.add_argument("--no-fetch", action="store_true", help="Do not look for more papers; compare what is there")
    reference.add_argument("--against", type=Path, metavar="FOLDER",
                           help="Instead: compare a results folder of yours (e.g. WebScraping/web_output_garnet) with the "
                                "curated databases, material by material, whatever the papers — how much of them it "
                                "covers, and how far its room-temperature conductivities are from theirs")
    reference.add_argument("--limit", type=_positive, metavar="N", help="Look for at most N more papers in this run")
    reference.add_argument("--refresh", action="store_true", help="Download the curated databases again")
    reference.add_argument("--workers", "-w", type=_positive, default=4, help="PDFs extracted in parallel (default: 4)")
    reference.add_argument("--predictions", nargs="+", action="extend", type=Path, metavar="CSV", default=[],
                           help="Other tools' values for the same PDFs (Evaluation/reference/papers/), scored the same "
                                "way, side by side in the report (columns paper_id, property, material, value, unit)")

    return parser


def _ask_what_of(out: Path) -> "str | None":
    """Asks in the terminal what becomes of the workbook already at `out`; None: leave everything as it is."""
    from .steps import DELETE, KEEP
    warning = f"{out} is already there — it may hold annotations."
    if not sys.stdin.isatty():
        print(warning + "\nScore it (mme-eval score), write elsewhere (--out), keep it and make a new one (--force: "
              "renamed with the date), or delete it and make a new one (--delete-old).", file=sys.stderr)
        return None
    print(warning)
    while True:
        try:
            answer = input("  [d] delete it and make a new one   [k] keep it (renamed with the date) and make a new "
                           "one   [c] cancel: ").strip().lower()
        except EOFError:
            answer = "c"
        if answer in ("d", "delete"):
            return DELETE
        if answer in ("k", "keep"):
            return KEEP
        if answer in ("c", "cancel", ""):
            print("Nothing was changed.", file=sys.stderr)
            return None


def run_sheet(args) -> int:
    from .sheet import NoPaperToDraw
    from .steps import ALREADY_READ, DELETE, KEEP, NoDatabase, make_sheet, pdfs_beside
    sources = [Path(s).expanduser() for s in args.source] if args.source else list(DEFAULT_SOURCES)
    if not any((s / "papers.csv").exists() for s in sources):
        print("There is no database to draw from: extract papers first (mme-local or mme-web).\nLooked in: "
              + ", ".join(str(s) for s in sources), file=sys.stderr)
        return 1
    out = args.out.expanduser()
    existing = DELETE if args.delete_old else KEEP if args.force else None
    if out.exists() and existing is None:
        existing = _ask_what_of(out)
        if existing is None:
            return 1
    try:
        counts = make_sheet(sources, out, args.papers, args.seed, legal_only=not args.all_papers, existing=existing,
                            download=not args.no_download, any_subject=args.any_subject, say=print)
    except (NoDatabase, NoPaperToDraw) as error:
        print(error, file=sys.stderr)
        return 1
    if counts.get("kept"):
        print(f"The old workbook is kept as {counts['kept']}")
    elif out.exists() and existing == DELETE:
        print("The old workbook was deleted.")
    print(f"Wrote {out}\n  {counts['papers']} papers drawn (seed {args.seed}), {counts['without_values']} of them "
          f"without any extracted value; {counts['values']} extracted values to check.\n"
          f"  Next: open it, read its Guide sheet, annotate, then: {command_name('mme-eval', 'mme.evaluation')} score")
    if counts.get("read_before"):
        print(f"  {counts['read_before']} paper(s) listed in {ALREADY_READ} were not drawn.")
    if counts.get("left_out"):
        print(f"  {counts['left_out']} paper(s) with no record of a legal copy were not drawn (--all-papers draws them).")
    if counts.get("off_subject"):
        print(f"  {counts['off_subject']} paper(s) that are not scientific articles about batteries were not drawn "
              "(--any-subject draws them).")
    if counts.get("deleted"):
        print(f"  {counts['deleted']} paper(s) whose PDF is no longer on this computer were not drawn.")
    if counts.get("again"):
        print(f"  {counts['again']} PDF(s) were downloaded again, into {pdfs_beside(out)}")
    if counts.get("lost"):
        print(f"  {counts['lost']} paper(s) could not be downloaded again: others drawn at random took their place (the "
              "Not found sheet lists them).")
    if counts["papers"] < args.papers:
        print(f"  (only {counts['papers']} papers to draw from)")
    return 0


def run_score(args) -> int:
    from .score import AnnotationError, evaluate
    from .steps import score_sheet
    sources = [Path(s).expanduser() for s in args.source] if args.source else None
    try:
        metrics, paths, annotation, ours, _ = score_sheet(args.gold.expanduser(), args.out.expanduser(), sources,
                                                         seed=args.seed)
    except AnnotationError as error:
        print(error, file=sys.stderr)
        return 1
    if args.predictions:
        from .score import comparison_text, paired_difference, predictions_from_csv
        systems, differences = {"MoukhlijMatExtract": metrics}, {}
        for path in args.predictions:
            try:
                theirs = predictions_from_csv(path.expanduser(), annotation)
            except AnnotationError as error:
                print(error, file=sys.stderr)
                return 1
            systems[path.stem] = evaluate(annotation, theirs, seed=args.seed)
            differences[path.stem] = paired_difference(annotation, ours, theirs, seed=args.seed)
        paths["comparison"] = args.out.expanduser() / "comparison.md"
        paths["comparison"].write_text(comparison_text(systems, differences), encoding="utf-8")
        print(f"Systems compared: {paths['comparison']}")
    for warning in annotation.warnings[:10]:
        print("warning:", warning)
    if len(annotation.warnings) > 10:
        print(f"warning: … and {len(annotation.warnings) - 10} more (see the report)")
    _print_summary(metrics)
    print(f"Report: {paths['report']}\nEvery number: {paths['metrics']}\nEvery error: {paths['errors']}")
    return 0


def _print_summary(metrics) -> None:
    from .steps import summary_rows

    def pct(x):
        return "  –  " if x is None else f"{100 * x:5.1f}"

    print(f"{metrics['papers']} papers, {metrics['gold']} reference values, {metrics['extracted']} extracted.")
    if metrics.get("marks"):
        print("  From the marks, in % (the report has the 95 % intervals):")
    else:
        print("  Paired with the reference values, in % (the report has the 95 % intervals):")
    rows = summary_rows(metrics)
    width = max([24] + [len(row[0]) for row in rows]) + 2  # the longest name sets the column
    print(f"  {'':{width}}{'precision':>10}{'recall':>9}{'F1':>8}{'accuracy':>10}")
    for name, precision, recall, f1, accuracy in rows:
        print(f"  {name:{width}}{pct(precision):>10}{pct(recall):>9}{pct(f1):>8}{pct(accuracy):>10}")


def run_benchmark(args) -> int:
    from . import benchmark
    from .score import AnnotationError
    sources = [Path(s).expanduser() for s in args.source] if args.source else None
    try:
        result = benchmark.run(args.gold.expanduser(), args.out.expanduser(), sources, args.tool,
                               with_baseline=not args.no_baseline, seed=args.seed)
    except (AnnotationError, OSError) as error:
        print(error, file=sys.stderr)
        return 1

    def pct(x):
        return "  –  " if x is None else f"{100 * x:5.1f}"

    names = list(result["systems"])
    width = max(len(n) for n in names) + 2
    print(f"Record level, all properties:\n  {'':{width}}{'precision':>10}{'recall':>9}{'F1':>8}")
    for name in names:
        s = result["systems"][name]["levels"]["record"]["all"]
        print(f"  {name:{width}}{pct(s['precision']):>10}{pct(s['recall']):>9}{pct(s['f1']):>8}")
    for note in result["notes"]:
        if note.startswith("The baseline could not"):
            print("note:", note)
    for key, path in result["paths"].items():
        print(f"{key.capitalize()}: {path}")
    return 0


def run_gold(args) -> int:
    from . import gold
    from .score import AnnotationError
    try:
        folder = gold.export(args.gold.expanduser(), args.out.expanduser(),
                             second=args.second.expanduser() if args.second else None, name=args.name)
    except (AnnotationError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Gold-standard dataset: {folder}\n  (upload the folder to Zenodo: its .zenodo.json fills the form)")
    return 0


def run_agree(args) -> int:
    from .score import AnnotationError
    from .steps import agree_sheets
    try:
        result = agree_sheets(args.first.expanduser(), args.second.expanduser())
    except AnnotationError as error:
        print(error, file=sys.stderr)
        return 1

    def show(x, pct=True):
        return "–" if x is None else (f"{100 * x:.1f} %" if pct else f"{x:.3f}")

    print(f"{result['papers']} papers done by both, {result['rows']} extracted values judged by both.")
    print(f"  Cohen's kappa of the verdicts: {show(result['kappa'], pct=False)}   (raw agreement "
          f"{show(result['raw_agreement'])})")
    from .score import FIELD_WORDS
    print("  kappa field by field: "
          + "; ".join(f"{FIELD_WORDS[f]} {show(k, pct=False)}" for f, k in result["kappa_fields"].items()))
    print(f"  F1 of one reference set against the other: value level {show(result['value_f1'])}, "
          f"record level {show(result['record_f1'])}")
    if result["confusion"]:
        print("  Verdicts (first / second): " + ", ".join(f"{k}: {v}" for k, v in sorted(result["confusion"].items())))
    return 0


def run_reference(args) -> int:
    import logging
    from mme.extraction import runcontrol
    from . import reference as ref
    from .about import DEFAULT_DIR
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    base = DEFAULT_DIR / "reference"
    papers, output = base / "papers", base / "output"
    run = Run("reference comparison", base, settings={"databases": args.db, "fetch": not args.no_fetch,
                                                     "limit": args.limit})
    tables = {}
    for name in args.db:
        try:
            ref.download(name, base / "databases", refresh=args.refresh)
        except Exception as error:
            print(f"{ref.DATABASES[name]['name']} could not be downloaded: {error}", file=sys.stderr)
            continue
        tables[name] = ref.load(name, base / "databases")
        print(f"{ref.DATABASES[name]['name']}: {len(tables[name])} entries, {tables[name]['doi'].nunique()} papers "
              f"({ref.DATABASES[name]['license']})")
    if not tables:
        return 1
    if args.against is not None:
        return _against(ref, tables, args.against.expanduser(), base, run)
    dois = sorted({d for t in tables.values() for x in t["doi"] for d in ref.dois_of(x)})
    with runcontrol.ctrl_c_stops("Evaluation") as control:  # Ctrl-C: what was fetched and extracted is kept
        if args.no_fetch:
            fetched = ref.fetch_papers([], papers)
        else:
            print(f"Looking for the open copies of {len(dois)} papers (the ones tried before are skipped) …")
            fetched = ref.fetch_papers(dois, papers, limit=args.limit, stop_event=control)
        if any(papers.glob("*.pdf")):
            print("Extracting the papers fetched (only the new ones) …")
            ref.extract(papers, output, workers=args.workers, stop_event=control)
    files = ref.doi_of_files(papers)
    results = [ref.compare(table, output, files) for table in tables.values()]
    others = {}
    for csv_path in args.predictions:
        folder = ref.tool_output(csv_path.expanduser(), output, base / "tools" / csv_path.stem)
        others[csv_path.stem] = [ref.compare(table, folder, files) for table in tables.values()]
    base.mkdir(parents=True, exist_ok=True)
    text = ref.report(results, fetched, version(), others)
    (base / "reference_report.md").write_text(text, encoding="utf-8")
    import pandas as pd
    pd.concat([r.rows for r in results], ignore_index=True).to_csv(base / "reference_comparison.csv", index=False,
                                                                   encoding="utf-8-sig")
    run.finish({r.reference: {"entries": r.entries, "entries_read": r.entries_read, "material": r.material,
                              "record": r.record_loose, "record_strict": r.record_strict} for r in results},
               files=["reference_report.md", "reference_comparison.csv"])
    for r in results:
        share = lambda n: f"{100 * n / r.entries_read:.1f} %" if r.entries_read else "–"  # noqa: E731
        print(f"  {r.reference}: {r.papers_read} of {r.papers} papers read; of their {r.entries_read} entries, material "
              f"found {share(r.material)}, material and value {share(r.record_loose)} (within 2 %: {share(r.record_strict)})")
    for tool, rows in others.items():
        for r in rows:
            share = lambda n: f"{100 * n / r.entries_read:.1f} %" if r.entries_read else "–"  # noqa: E731
            print(f"  {tool} on {r.reference}: material found {share(r.material)}, material and value "
                  f"{share(r.record_loose)} (within 2 %: {share(r.record_strict)})")
    print(f"Report: {base / 'reference_report.md'}\nEvery entry: {base / 'reference_comparison.csv'}")
    return 0


def _against(ref, tables, folder: Path, base: Path, run) -> int:
    """mme-eval reference --against FOLDER: the folder's materials against each curated database."""
    import pandas as pd
    if not (folder / "ionic_conductivity.csv").is_file():
        print(f"{folder} has no ionic_conductivity.csv: give a results folder of MoukhlijMatExtract.", file=sys.stderr)
        return 2
    same = [ref.compare(table, folder, {}) for table in tables.values()]
    tables = {name: ref.against(table, folder) for name, table in tables.items()}
    base.mkdir(parents=True, exist_ok=True)
    entries = base / f"same_papers_{folder.name}.csv"
    pd.concat([r.rows[r.rows["paper_read"]] for r in same if len(r.rows)] or [pd.DataFrame()], ignore_index=True).to_csv(
        entries, index=False, encoding="utf-8-sig")
    out = base / f"against_{folder.name}.csv"
    pd.concat(tables.values(), ignore_index=True).to_csv(out, index=False, encoding="utf-8-sig")
    summaries = {}
    for name, table in tables.items():
        s = summaries[name] = ref.against_summary(table)
        share = lambda n: f"{100 * n / s['found']:.0f} %" if s["found"] else "–"  # noqa: E731
        print(f"  {ref.DATABASES[name]['name']}: {folder.name} holds {s['found']} of its {s['curated']} room-temperature "
              f"materials; their conductivities within 0.1 decade {share(s['within_0.1'])}, 0.5 decade "
              f"{share(s['within_0.5'])}, 1 decade {share(s['within_1'])} (median {s['median_decades']} decades apart)")
    print(f"\nThe curated entries whose very paper is in {folder.name}:\n\n{ref.same_papers_text(same)}\n")
    run.finish({"against": str(folder), **summaries, "same_papers": {
        r.reference: {"papers": r.papers_read, "entries": r.entries_read, "material": r.material, "record": r.record_loose,
                      "record_strict": r.record_strict} for r in same}}, files=[out.name, entries.name])
    print(f"Every material: {out}\nEvery entry of the same papers: {entries}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    enter_project_home("eval")  # after the options are read: --help makes no folder
    return {"sheet": run_sheet, "score": run_score, "agree": run_agree,
            "benchmark": run_benchmark, "gold": run_gold, "reference": run_reference}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
