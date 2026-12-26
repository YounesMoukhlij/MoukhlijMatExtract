# SelectingTopMaterial/cli.py
"""The command line of the selection.

    python -m SelectingTopMaterial                          every results folder of the project
    python -m SelectingTopMaterial --rank-by ionic-conductivity    by room-temperature conductivity, the highest first
    python -m SelectingTopMaterial --source WebScraping/web_output      one folder only
    python -m SelectingTopMaterial --origin experimental    measured values only
    python -m SelectingTopMaterial --policy conservative    a material is as good as its worst value
    python -m SelectingTopMaterial --by-phase               cubic and tetragonal LLZO apart
    python -m SelectingTopMaterial --top 10 --open          the first ten, and the report in the browser
    python -m SelectingTopMaterial gui                      the window

It ends with 0 when a ranking was written, 1 when there was nothing to rank or a file could not be
written, 2 when it was asked something it cannot do (an unknown option, a criteria file that is
wrong)."""

from __future__ import annotations

import argparse
import sys
import webbrowser
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from LocalExtraction.about import command_name, enter_project_home, version_text
from LocalExtraction.done import already_done, fingerprint, mark_done
from LocalExtraction.provenance import Run

from . import console, exporters, html_report, loader
from .about import NAME, PROJECT_ROOT, results_folder
from .criteria import DOMAIN_CRITERIA, POLICIES, QUANTITIES, Criteria, CriteriaError, criteria_file
from .models import COMPONENTS, NOT_REPORTED, Filters, component_key, component_word, ranking_title
from .selection import BOOTSTRAP, SEED, select_from_each

FORMATS = ("csv", "xlsx", "json", "html")
# The kinds of energy a value can be (LocalExtraction's energy_kind): --kind and the window rank one of them.
ENERGY_KINDS = ("arrhenius", "migration_barrier", "bvse", "local_hop", "vtf", "unspecified")
# What a ranking can be made by (--rank-by), as the command spells it → the quantity of the criteria.
RANK_BY = {"activation-energy": "activation_energy", "ionic-conductivity": "ionic_conductivity"}


def ranking_settings(databases: Sequence[Path], criteria: Criteria, policy: str | None, by_phase: bool,
                     filters: Filters, top: int | None, formats: Sequence[str], bootstrap: int = BOOTSTRAP) -> dict:
    """What a ranking is made of, as the command and the window both record it (its fingerprint and its run): with
    the checks a person made of the values (other checks, another ranking) and the resamplings of the rank
    intervals."""
    from Classification.link import stamp
    from LocalExtraction.verification import Verifications, of_table
    prop = of_table(criteria.q.table)
    return {"databases": [str(Path(d).resolve()) for d in databases], "criteria": repr(criteria),
            "policy": policy, "by_phase": by_phase, "filters": repr(filters), "top": top,
            "formats": sorted(formats), "bootstrap": bootstrap, "seed": SEED,
            "checked_by_hand": {Path(d).name: Verifications.of(Path(d), prop=prop).digest() for d in databases},
            "classified": stamp()}  # the families of 3 · Classification


def ranking_stamp(databases: Sequence[Path], settings: dict) -> str:
    """The fingerprint of a ranking: the databases, the settings and this code."""
    return fingerprint(databases, settings, code=[Path(__file__).resolve().parent])


def ranking_run(out_dir: Path, settings: dict, filters: Filters) -> Run:
    return Run("ranking", out_dir, settings={**settings, "include_flagged": filters.include_flagged,
                                            "min_confidence": filters.min_confidence})


def record_ranking(out_dir: Path, stamp: str, run: Run, selections, written_by: dict) -> None:
    """Says what a ranking wrote into `out_dir`: the next one with the same fingerprint is skipped, and the run is
    in run_manifest.json. Whoever writes the files — the command or the window — records them, or a ranking made
    with other settings would be taken for the one of the stamp."""
    mark_done(out_dir, "rank", stamp, [p for paths in written_by.values() for p in paths])
    _record(run, selections)


def _record(run: Run, selections) -> None:
    """The run, in <out>/run_manifest.json (what was ranked, with what)."""
    try:
        run.finish({component: {"materials": len(s.materials), "values_used": s.values_used,
                                "values_read": s.values_read} for component, s in selections.items()})
    except OSError as error:
        print(f"  (the run could not be recorded: {error})", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=command_name("mme-rank", NAME),
        description="Ranks the materials of the MoukhlijMatExtract database by activation energy (the lowest first, "
                    "the default) or by ionic conductivity at room temperature (the highest first, --rank-by "
                    "ionic-conductivity) and sorts them into the classes of the criteria file (Superionic, Performant, "
                    "Acceptable, Rejected) — one ranking per mobile ion (Li+, Na+, …) and per transport component (bulk, "
                    "grain boundary, total), never mixed.",
        epilog="The database is only read. Each ranking is written into a folder of its own — "
               "SelectingTopMaterial/results/Li/bulk/, Li/grain_boundary/, Li/total/, Na/bulk/, … "
               "(results_ionic_conductivity/ for a ranking by conductivity) — with summary.csv beside them. "
               f"The window: {command_name('mme-rank', NAME)} gui ({command_name('mme-rank', NAME)} gui --help "
               "for its options). "
               "MoukhlijMatExtract (MME) — Created by Younes Moukhlij.")
    parser.add_argument("--source", "-s", nargs="+", action="extend", metavar="DIR",
                        help="Results folder(s) to read, the most trusted first (default: "
                             "LocalExtraction/local_output and WebScraping/web_output, whichever exist)")
    parser.add_argument("--rank-by", choices=tuple(RANK_BY), default="activation-energy",
                        help="What the materials are ranked by: activation-energy (the lowest first, classes of "
                             "criteria.toml) or ionic-conductivity (at room temperature, the highest first, classes of "
                             "criteria_conductivity.toml). Default: activation-energy")
    parser.add_argument("--out", "-o", metavar="DIR",
                        help="Folder to write the ranking into (default: SelectingTopMaterial/results, or "
                             "SelectingTopMaterial/results_ionic_conductivity for a ranking by conductivity)")
    parser.add_argument("--criteria", metavar="FILE",
                        help="Criteria file to use instead of the one shipped (its `quantity` must be what --rank-by "
                             "asks for)")
    parser.add_argument("--domain", choices=tuple(DOMAIN_CRITERIA), default="electrolyte",
                        help="What the materials are, for a ranking by activation energy: electrolyte (criteria.toml), "
                             "cathode (criteria_cathode.toml) or anode (criteria_anode.toml), unless --criteria names "
                             "a file (default: electrolyte)")
    parser.add_argument("--policy", choices=tuple(POLICIES),
                        help="Which value stands for a material that has several: "
                             + "; ".join(f"{name} = {meaning}" for name, meaning in POLICIES.items())
                             + " (default: the one of the criteria file)")
    parser.add_argument("--by-phase", action="store_true",
                        help="Rank the phases of a composition apart (cubic / tetragonal, β / γ) when the "
                             "database names them")

    values = parser.add_argument_group("which values take part")
    values.add_argument("--all-values", action="store_true",
                        help="Rank every value in range. By default the ranking is strict: only materials that hold the "
                             "mobile ion and have 3 values or more from 2 papers or more, of one kind of energy (arrhenius, "
                             "unless --kind names another) or, for a conductivity, at a temperature the paper states")
    values.add_argument("--origin", choices=("experimental", "simulation"),
                        help="Only measured values, or only computed ones")
    values.add_argument("--attribution", choices=("this-work", "cited"),
                        help="Only the papers' own results, or only the values they cite")
    values.add_argument("--ion", type=_ion, metavar="ION",
                        help="Rank one mobile ion only: Li+, Na+, K+, Ag+, Cu+, Mg2+, Zn2+, Ca2+, Al3+, Cs+, Rb+, H+, O2-, "
                             "F- (Li or Na is enough). By default each ion is ranked on its own, into a folder of its own")
    values.add_argument("--component", metavar="NAME",
                        help="Rank one transport component only: bulk, grain_boundary (or \"grain boundary\"), "
                             "total. By default each is ranked on its own, into a folder of its own")
    values.add_argument("--kind", choices=ENERGY_KINDS,
                        help="Rank one kind of energy only (the energy_kind column): arrhenius (the slope of long-range "
                             "transport: impedance, molecular dynamics), migration_barrier (a static barrier of one hop, "
                             "NEB), bvse, local_hop (NMR relaxation), vtf. Different kinds are different quantities: "
                             "arrhenius by default, all of them with --all-values")
    values.add_argument("--family", metavar="NAME",
                        help="Only the materials of this crystal family, as 3 · Classification gives it (garnet, "
                             "NASICON, argyrodite, \"no known crystal family\", …). Run the classification first: the "
                             "extraction knows the family of some materials only")
    values.add_argument("--element", nargs="+", action="extend", metavar="SYMBOL", type=_element,
                        help="Only the materials that contain these elements (--element Na: the sodium conductors)")
    values.add_argument("--min-confidence", type=_confidence, default=0.0, metavar="0-1",
                        help="Only the values the extraction gave at least this confidence (default: all)")
    values.add_argument("--materials-project", action="store_true",
                        help="Also write materials_project.csv: each ranked material beside its Materials Project "
                             "entry (stability, band gap, space group, link). Needs MP_API_KEY (free); the ranking "
                             "itself is unchanged")
    values.add_argument("--verified-only", action="store_true",
                        help="Rank only the values a person checked (the Verify tab of windows 1 and 2): correct or "
                             "corrected. Values marked wrong never take part, with or without this option")
    values.add_argument("--stated-temperature-only", action="store_true",
                        help="Ranking by ionic conductivity: only the conductivities whose temperature the paper states "
                             "(at room temperature). It is the default; with --all-values, those quoted without a temperature take part too, taken "
                             "to be at room temperature and marked \"room temperature assumed\" (a value of a "
                             "high-temperature phase can be among them)")
    values.add_argument("--stated-composition-only", action="store_true",
                        help="Only the materials of a definite composition: leaves out the doped samples whose amount the "
                             "paper does not state (Ga-doped Li7La3Zr2O12) and the series without their x "
                             "(Li1+xAlxTi2-x(PO4)3). By default they are ranked as entries of their own, and marked")
    values.add_argument("--include-flagged", action="store_true",
                        help="Also rank the values the extraction flagged (plausibility \"check: …\"): outside "
                             "0.05–1.5 eV, or the transport of electrons or of another element than a conducting "
                             "ion. By default they are left out")

    shown = parser.add_argument_group("what is shown and written")
    shown.add_argument("--bootstrap", type=int, default=BOOTSTRAP, metavar="N",
                       help=f"Resamplings of the values behind the rank intervals (rank_95, p_top10; default {BOOTSTRAP}, "
                            "0: none)")
    shown.add_argument("--top", type=_positive, metavar="N",
                       help="Keep the first N materials that pass, in the terminal and in top_materials")
    shown.add_argument("--format", nargs="+", action="extend", choices=FORMATS, metavar="FORMAT",
                       help=f"Files to write: {', '.join(FORMATS)} (default: all of them)")
    shown.add_argument("--no-files", action="store_true", help="Show the ranking, write nothing")
    shown.add_argument("--open", action="store_true", help="Open the report in the browser once written")
    shown.add_argument("--quiet", "-q", action="store_true", help="Say nothing but what goes wrong")
    shown.add_argument("--no-color", action="store_true", help="No colours in the terminal")
    parser.add_argument("--force", "-f", action="store_true",
                        help="Rank again even when nothing has changed since the last ranking written")
    parser.add_argument("--version", action="version", version=version_text("mme-rank"))
    return parser


def _family(name: str | None) -> str:
    """--family as 3 · Classification writes it: "nasicon" is NASICON, "lgps" LGPS-type."""
    if not name:
        return ""
    from Classification.classify import KNOWN_FAMILIES, NO_FAMILY, structure_labels
    for family in (*KNOWN_FAMILIES, NO_FAMILY):
        if family.lower() == name.strip().lower():
            return family
    types = structure_labels(name).types
    return types[0] if types else name.strip()


def _main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["gui"]:
        from LocalExtraction.about import require_tk
        require_tk("mme-rank gui")
        from .gui import main as gui_main  # Tk is loaded only when the window is asked for
        return gui_main(argv[1:])
    args = build_parser().parse_args(argv)
    enter_project_home("rank")  # after the options are read: --help makes no folder
    _keep_printing(sys.stdout, sys.stderr)

    wanted = RANK_BY[args.rank_by]
    try:
        criteria = Criteria.load(args.criteria or criteria_file(wanted, args.domain))
    except CriteriaError as error:
        return _fail(str(error), code=2)
    if criteria.quantity != wanted:
        return _fail(f"{criteria.source} ranks by {criteria.q.name}, not by {QUANTITIES[wanted].name} (--rank-by "
                     f"{args.rank_by}): name a criteria file of {QUANTITIES[wanted].name}, or leave --criteria out.",
                     code=2)
    q = criteria.q
    if not q.higher_is_better and args.stated_temperature_only:
        return _fail("--stated-temperature-only is for a ranking by ionic conductivity (--rank-by ionic-conductivity).",
                     code=2)
    if q.higher_is_better and args.kind:
        return _fail("--kind is for activation energies (the kind of energy): leave it out of a ranking by ionic "
                     "conductivity.", code=2)

    databases = [source_folder(name) for name in args.source] if args.source else loader.discover(PROJECT_ROOT, q)
    if not databases:
        return _fail(f"no results folder with {q.table} in {PROJECT_ROOT} "
                     f"(looked for {', '.join(name + '/' for name in loader.KNOWN_DATABASES)}).\n"
                     f"Run the extraction first (python -m LocalExtraction or python -m WebScraping), or name a folder with --source.")
    out_dir = Path(args.out).expanduser() if args.out else results_folder(q.key)
    if not args.no_files and loader.is_database(out_dir):
        return _fail(f"{out_dir} is a database of MoukhlijMatExtract: the ranking is not written into a folder it "
                     f"reads. Choose another --out.", code=2)

    filters = Filters(min_confidence=args.min_confidence, origin=args.origin or "",
                      attribution=(args.attribution or "").replace("-", " "), component=args.component or "",
                      kind=args.kind or "", elements=tuple(dict.fromkeys(args.element or ())), include_flagged=args.include_flagged,
                      verified_only=args.verified_only, stated_temperature=args.stated_temperature_only,
                      mobile_ion=args.ion or "", crystal_family=_family(args.family),
                      stated_composition=args.stated_composition_only)
    if not args.all_values:
        filters = filters.strict(q, electrode=args.domain != "electrolyte")
    # The families of 3 · Classification: said when there are none, or when a database changed after them.
    from Classification.link import OK, Link
    classes = Link()
    level, said = classes.status(databases)
    # The same databases, criteria, options and code as the ranking already in --out: already done.
    settings = ranking_settings(databases, criteria, args.policy, args.by_phase, filters, args.top,
                                args.format or FORMATS, args.bootstrap)
    stamp = ranking_stamp(databases, settings)
    when = None if args.force or args.no_files else already_done(out_dir, "rank", stamp)
    if when:
        if not args.quiet:
            print(f"\n  Already ranked: nothing has changed since the last ranking ({when}) — skipped.\n"
                  f"  The ranking is in {_shown(out_dir)} (add --force to rank again).")
        report = next(iter(sorted(out_dir.glob("*/*/report.html"))), None)
        if args.open and report is not None:
            webbrowser.open(report.resolve().as_uri())
        return 0

    run = ranking_run(out_dir, settings, filters)
    selections = select_from_each(databases, criteria, root=PROJECT_ROOT, policy=args.policy,
                                  by_phase=args.by_phase, filters=filters, bootstrap=args.bootstrap,
                                  classes=classes if classes.available else None)
    ranked = any(s.materials for s in selections.values())
    if ranked and level != OK and not args.quiet:  # a word of advice, not an error: the ranking is made
        print(f"\n  ⚠ {said}")

    written_by: dict[str, list[Path]] = {}
    if ranked and not args.no_files:
        try:
            written_by = write_rankings(selections, out_dir, args.format or FORMATS, args.top)
        except OSError as error:
            return _fail(str(error))
        record_ranking(out_dir, stamp, run, selections, written_by)
        if args.materials_project:  # beside the ranking, not part of it: its fingerprint is unchanged
            from WebScraping.averageScrap.job import load_env
            from . import materials_project
            load_env()  # MP_API_KEY, from ~/MoukhlijMatExtract/.env
            found = materials_project.link(selections, out_dir)
            if found is not None:
                print(f"\n  Materials Project entries: {_shown(found)}")

    if not args.quiet or not ranked:
        stream = sys.stdout if ranked else sys.stderr
        colour = console.use_colour(stream, False if args.no_color else None)
        for key, selection in selections.items():
            stream.write(f"\n{'═' * 3} {ranking_title(selection)[0].upper() + ranking_title(selection)[1:]} {'═' * 40}\n")
            if selection.materials:
                stream.write(console.render(
                    selection, top=args.top, written=written_by.get(key, []),
                    out_dir=_shown(out_dir / key), colour=colour, width=console.terminal_width(stream)))
            else:
                plain = Filters(component=selection.component, mobile_ion=selection.mobile_ion).describe()
                stream.write(f"  No {component_word(selection.component)} {q.name} of {selection.mobile_ion} in the "
                             "databases" + ("" if selection.filters.describe() == plain
                                            else f" with these filters ({selection.filters.describe()})") + ".\n")
        if written_by.get("summary"):
            stream.write(f"\n  The ions and components side by side: {_shown(out_dir)}summary.csv\n")
    if not ranked:
        first = next(iter(selections.values()))
        others = replace(first.filters, component="", mobile_ion="").describe()
        for report in first.databases:  # what each folder gave, and why nothing when nothing
            print(f"  Read {report.path}: {loader.describe(report)}", file=sys.stderr)
        print(f"\n{NAME}: none of the {first.values_read} values read passes the filters ({others})."
              if first.values_read else f"\n{NAME}: no {q.name} to rank in these folders.", file=sys.stderr)
        if first.values_read and not args.all_values:
            print("  The ranking is strict by default: add --all-values to rank materials with fewer values too.",
                  file=sys.stderr)
        return 1

    written = [p for paths in written_by.values() for p in paths]
    report = next((path for path in written if path.suffix == ".html"), None)
    if args.open and report:
        webbrowser.open(report.resolve().as_uri())
    elif args.open:
        print("  --open: no report was written (html is not among the formats asked for).", file=sys.stderr)
    return 0


# What a ranking of one component writes, and what earlier versions wrote at the top of the folder.
RANKING_FILES = ("top_materials.csv", "all_materials.csv", "values.csv", "selection.xlsx", "selection.json",
                 "report.html")


def write_rankings(selections: dict, out_dir: Path, formats: Sequence[str], top: int | None) -> dict[str, list[Path]]:
    """Each ranking in a folder of its own, by ion and component — results/Li/bulk/, results/Li/grain_boundary/,
    results/Li/total/, results/Na/bulk/, … — and summary.csv beside them. A ranking with nothing in it has no folder,
    and the folders of rankings not made this time are taken away (one left by an earlier ranking, or by earlier
    versions, which wrote results/bulk/ for every ion at once, or one ranking at the top of the folder). Returns the
    files by ranking key, and under "summary" the summary."""
    written: dict[str, list[Path]] = {}
    for key, selection in selections.items():
        if selection.materials:
            written[key] = write_files(selection, out_dir / key, formats, top)
    kept = {(out_dir / key).resolve() for key in written}
    for folder in _ranking_folders(out_dir):
        if folder.resolve() in kept:
            continue
        for name in RANKING_FILES:
            (folder / name).unlink(missing_ok=True)
        for empty in (folder, folder.parent):
            if empty != out_dir:
                try:
                    empty.rmdir()
                except OSError:  # something else is in it: it stays
                    pass
    for name in RANKING_FILES:
        (out_dir / name).unlink(missing_ok=True)
    written["summary"] = [exporters.write_summary(selections, out_dir)]
    return written


def _ranking_folders(out_dir: Path) -> list[Path]:
    """The folders of rankings in `out_dir`: <ion>/<component>/, and <component>/ of earlier versions — only those
    named so, holding a file of a ranking."""
    from LocalExtraction.species import ION_ORDER, ion_folder
    components = {*COMPONENTS, "surface", component_key(NOT_REPORTED)}
    places = [out_dir / c for c in components]
    places += [out_dir / ion_folder(ion) / c for ion in ION_ORDER for c in components]
    return [p for p in places if p.is_dir() and any((p / name).exists() for name in RANKING_FILES)]


def write_files(selection, out_dir: Path, formats: Sequence[str], top: int | None) -> list[Path]:
    """The files asked for, in the order they are named in the terminal."""
    written: list[Path] = []
    if "csv" in formats:
        written += exporters.write_csv(selection, out_dir, top=top)
    if "xlsx" in formats:
        try:
            written.append(exporters.write_xlsx(selection, out_dir, top=top))
        except ImportError:
            print("  selection.xlsx was not written: it needs openpyxl (pip install openpyxl).", file=sys.stderr)
    if "json" in formats:
        written.append(exporters.write_json(selection, out_dir))
    if "html" in formats:
        written.append(html_report.write_html(selection, out_dir))
    return written


def _ion(text: str) -> str:
    """--ion: a conducting ion in one spelling (li, Li+ → Li+)."""
    from LocalExtraction.species import ION_ORDER, conducting_ion
    ion = conducting_ion(text)
    if not ion:
        raise argparse.ArgumentTypeError(f"{text!r} is not a conducting ion: choose {', '.join(ION_ORDER)}")
    return ion


def source_folder(name: str) -> Path:
    """A folder as it was named: from where the command is run, otherwise from the project."""
    path = Path(name).expanduser()
    return path if path.exists() or path.is_absolute() else PROJECT_ROOT / path


def _shown(path: Path) -> str:
    """A folder as the terminal names it: from where the command is run, when it is under it."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve())) + "/"
    except ValueError:
        return str(path) + "/"


def _fail(message: str, code: int = 1) -> int:
    print(f"{NAME}: {message}", file=sys.stderr)
    return code


def _keep_printing(*streams) -> None:
    """A terminal that cannot show a character (≤, ◆ on an old Windows console) shows "?" in its
    place rather than stopping the program."""
    for stream in streams:
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def _positive(text: str) -> int:
    try:
        number = int(text)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of materials (1 or more)")
    return number


def _confidence(text: str) -> float:
    try:
        number = float(text.replace(",", "."))
    except ValueError:
        number = -1.0
    if not 0 <= number <= 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a confidence (between 0 and 1)")
    return number


def _element(text: str) -> str:
    symbol = text.strip().capitalize()
    if symbol not in loader._ELEMENTS:
        raise argparse.ArgumentTypeError(f"{text!r} is not the symbol of an element (Li, Na, ...)")
    return symbol


def main(argv: Sequence[str] | None = None) -> int:
    """The command. Stopped from the terminal (Ctrl-C, kill, the terminal closed), it finishes and saves first, saying
    so in a box; a second signal quits at once. The window (`gui`) has its own Stop."""
    import sys as _sys
    from LocalExtraction import runcontrol
    words = list(_sys.argv[1:] if argv is None else argv)
    if words[:1] == ["gui"]:
        return _main(argv)
    with runcontrol.finish_then_stop("Ranking"):
        return _main(argv)
