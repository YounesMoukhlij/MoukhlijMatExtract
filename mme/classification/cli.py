# mme/classification/cli.py
"""The command line of the classification. Works inside ~/MoukhlijMatExtract (made with
Classification/ if missing), from wherever it is started.

    python -m mme.classification                   both databases → this folder
    python -m mme.classification --source WebScraping/web_output
    python -m mme.classification --out some/folder
    python -m mme.classification gui                the window

It reads LocalExtraction/local_output and WebScraping/web_output (whichever exist) and writes:

    by_property/crystal_structure/<type>/       NASICON, LISICON, garnet, argyrodite, ...
    by_property/structure_families/<family>/    oxide, sulfide, halide, oxyhalide, ...
        all_values/                             every value of the class: a database of its own
        <property>/<ion>/<type>/<origin>/       its clean, comparable values, one table each
    all_materials.csv                           every material with its two classes"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mme.extraction.about import command_name, enter_project_home, version_text
from mme.extraction.done import already_done, fingerprint, mark_done
from mme.extraction.provenance import Run

from .about import ALL_VALUES, CRYSTAL_STRUCTURE, DEFAULT_OUT, DEFAULT_SOURCES, NAME, PACKAGE_DIR, PROJECT_ROOT, RESULTS, STRUCTURE_FAMILIES
from .classify import COMPONENT_WORDS, NO_FAMILY
from .database import AXES, BY_COMPONENT, classify, partly_rebuilt, read, write


def classify_stamp(sources, out_dir: Path | None = None) -> str:
    """The fingerprint of a classification: the databases read, this code, and the families the Materials Project
    check of `out_dir` found (a new check that found some is classified again)."""
    settings = {"sources": [str(s.path.resolve()) for s in sources]}
    from .materials_project import identified
    found = identified(out_dir)
    if found:
        settings["observed"] = sorted(f"{key}={family}" for key, (family, _) in found.items() if family)
    return fingerprint([source.path for source in sources], settings, code=[PACKAGE_DIR])


def classify_run(sources, out_dir: Path) -> Run:
    return Run("classification", out_dir, settings={"sources": [str(s.path.resolve()) for s in sources],
                                                   "out": str(Path(out_dir).resolve())})


def record_classes(out_dir: Path, sources, run: Run, classified) -> None:
    """Says what a classification wrote into `out_dir`: the next one of the same databases is skipped, and the run is in
    run_manifest.json. Whoever writes the class folders — the command or the window — records them, or the classes of
    other databases would be taken for those of the stamp."""
    out_dir = Path(out_dir)
    mark_done(out_dir, "classify", classify_stamp(sources, out_dir),
              [out_dir / "all_materials.csv", *(out_dir / RESULTS / axis for axis, _, _ in AXES)])
    try:
        run.finish({"materials": len(classified.materials)})
    except OSError as error:
        print(f"  (the run could not be recorded: {error})", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=command_name("mme-classify", "mme.classification"),
        description="Classifies the materials of the MoukhlijMatExtract databases by crystal-structure type "
                    "(NASICON, LISICON, garnet, ...) and by structure family (oxide, sulfide, halide, ...), "
                    "and writes one database per class.",
        epilog=f"The window: {command_name('mme-classify', 'mme.classification')} gui. "
               "MoukhlijMatExtract (MME) — Created by Younes Moukhlij.")
    parser.add_argument("--version", action="version", version=version_text("mme-classify"))
    parser.add_argument("--source", "-s", nargs="+", action="extend", metavar="DIR",
                        help="Database folder(s) to read, the most trusted first (default: "
                             "LocalExtraction/local_output and WebScraping/web_output, whichever exist)")
    parser.add_argument("--out", "-o", default=str(DEFAULT_OUT), metavar="DIR",
                        help="Folder to write the classes into (default: Classification/)")
    parser.add_argument("--force", "-f", action="store_true",
                        help="Classify again even when the databases have not changed since the last run")
    parser.add_argument("--materials-project", action="store_true",
                        help="Then look up each material's experimentally observed structure: in Materials Project "
                             "(its own entry, or its parent compound's for a doped composition), else in COD through "
                             "OPTIMADE. Its family goes to the columns mp_family, mp_check … of all_materials.csv and "
                             "to materials_project.csv; a material its papers give no family is then classified "
                             "again with it (the family the papers give is kept). Needs MP_API_KEY (free).")
    return parser


def _folder(name: str) -> Path:
    path = Path(name).expanduser()
    return path if path.exists() or path.is_absolute() else PROJECT_ROOT / path


def _shown(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def _count(n: int, word: str) -> str:
    return f"{n:>4} {word}{'' if n == 1 else 's'}" + (" " if n == 1 else "")


def _main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["gui"]:  # the window: python -m mme.classification gui
        from mme.extraction.about import require_tk
        require_tk("mme-classify gui")
        from .gui import main as window
        return window(argv[1:])
    args = build_parser().parse_args(argv)
    enter_project_home("classify")  # after the options are read: --help makes no folder
    folders = [_folder(name) for name in args.source] if args.source else list(DEFAULT_SOURCES)
    out_dir = Path(args.out).expanduser()

    sources = []
    for folder in folders:
        source = read(folder)
        if source is None:
            why = "its rebuild is not finished — run that part again" if partly_rebuilt(folder) else \
                "no database here (no materials.csv)"
            print(f"  {_shown(folder)}: {why} — skipped", file=sys.stderr)
            continue
        if source.path.resolve() == out_dir.resolve():
            print(f"{NAME}: {out_dir} is a database it reads: choose another --out.", file=sys.stderr)
            return 2
        sources.append(source)
        print(f"  Read {_shown(folder)}: {len(source.tables['materials'])} material rows, "
              f"{len(source.tables['activation_energy'])} activation energies")
        if partly_rebuilt(folder):
            print(f"  Warning: {_shown(folder)} is only partly rebuilt (a run was stopped): run that part again "
                  "to classify all its papers.", file=sys.stderr)
    if not sources:
        print(f"{NAME}: no database to classify. Run the extraction first "
              "(python -m mme.extraction or python -m mme.web), or name one with --source.", file=sys.stderr)
        return 1

    # The same databases, classified by the same code into the same folder: already done.
    stamp = classify_stamp(sources, out_dir)
    when = None if args.force else already_done(out_dir, "classify", stamp)
    if when:
        print(f"\n  Already classified: the databases have not changed since the last run ({when}) — skipped.\n"
              f"  The classes are in {_shown(out_dir)}/ (add --force to classify again).")
        return _check_then_classify(out_dir, argv) if args.materials_project else 0

    run = classify_run(sources, out_dir)
    from .materials_project import identified  # the families the Materials Project check found, for what has none
    classified = classify(sources, identified(out_dir))
    from .branches import write_all  # every family ▸ property ▸ mobile ion ▸ type ▸ origin, one table each
    branches: list = []
    summaries = write(classified, out_dir, lambda results: branches.extend(write_all(results)))
    from .materials_project import merge  # the Materials Project check of an earlier run, kept beside
    merge(out_dir)
    record_classes(out_dir, sources, run, classified)
    print(f"\n  {len(classified.materials)} materials classified into {_shown(out_dir)}/")
    print(f"  {len(branches)} branches by property (family ▸ property ▸ mobile ion ▸ type ▸ origin) in {_shown(out_dir)}/{RESULTS}/\n")
    for axis, _, column in AXES:
        title = {CRYSTAL_STRUCTURE: "Crystal structure", STRUCTURE_FAMILIES: "Structure families"}[axis]
        print(f"  {title} ({RESULTS}/{axis}/<class>/, every value in {ALL_VALUES}/)")
        rows = summaries[axis].to_dict("records")
        subs = summaries[f"{axis}/{BY_COMPONENT}"]
        for row in rows:
            print(f"    {row[column]:<26} {_count(row['n_materials'], 'material')}  {row['n_activation_energies']:>4} Ea  "
                  f"{_count(row['n_papers'], 'paper')}")
            mine = subs[subs[column] == row[column]]
            ions = [ion for ion in dict.fromkeys(mine["mobile_ion"]) if ion != "no conducting ion"]
            for ion in ions:  # its sub-classes: each mobile ion, and in it bulk, grain boundary, total
                print(f"      {ion}")
                of_ion = mine[mine["mobile_ion"] == ion].to_dict("records")
                for index, sub in enumerate(of_ion):
                    branch = "└─" if index == len(of_ion) - 1 else "├─"
                    word = COMPONENT_WORDS.get(sub["component"], sub["component"])
                    lowest = (f"lowest {sub['min_eV']} eV ({sub['min_material']})" if sub["n_values"]
                              else "no activation energy")
                    print(f"        {branch} {word:<19} {_count(sub['n_materials'], 'material')}  {sub['n_values']:>4} Ea  "
                          f"{lowest}")
        if axis == CRYSTAL_STRUCTURE:
            none = sum(1 for m in classified.materials.values() if m.structure_type == NO_FAMILY)
            if none:
                print(f"    + {none} materials of no known crystal family: in all_materials.csv and in their "
                      f"structure family, with their composition type")
        print()
    print(f"  Every material with its two classes: {_shown(out_dir / 'all_materials.csv')}")
    return _check_then_classify(out_dir, argv) if args.materials_project else 0


def _check_then_classify(out_dir: Path, argv: list[str]) -> int:
    """--materials-project: the check, then — when it found families for materials the classification has none for —
    the classification again, so that they go into their classes (and so to the ranking of a class and the ML export)."""
    from .materials_project import pending
    code = _materials_project(out_dir)
    if code or not pending(out_dir):
        return code
    print("\n  Classifying again: the families found go into their classes …")
    return _main([word for word in argv if word != "--materials-project"] + ["--force"])


def _materials_project(out_dir: Path) -> int:
    """--materials-project: the check against Materials Project, and what it found."""
    import logging
    from mme.web.averageScrap.job import load_env
    from .materials_project import FILE, run as check
    load_env()  # MP_API_KEY, from ~/MoukhlijMatExtract/.env
    logging.basicConfig(level=logging.INFO, format="  %(message)s")
    print("\n  Materials Project: the family of each material's observed structure …")
    last = {"phase": ""}

    def say(phase: str, done: int, total: int) -> None:
        if phase != last["phase"] or done >= total:
            print(f"    {phase}: {done}/{total}", flush=True)
            last["phase"] = phase
    counts = check(out_dir, progress=say)
    if counts is None:
        return 1
    print(f"\n  Materials Project check ({_shown(out_dir / FILE)}):")
    for said, count in sorted(counts.items(), key=lambda item: -item[1]):
        print(f"    {count:>5}  {said}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """The command. Stopped from the terminal (Ctrl-C, kill, the terminal closed), it finishes and saves first, saying
    so in a box; a second signal quits at once. The window (`gui`) has its own Stop."""
    import sys as _sys
    from mme.extraction import runcontrol
    words = list(_sys.argv[1:] if argv is None else argv)
    if words[:1] == ["gui"]:
        return _main(argv)
    with runcontrol.finish_then_stop("Classification"):
        return _main(argv)
