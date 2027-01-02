# .github/as_a_new_user.py
"""What a person has who ran `pip install` and nothing else. Run by the Python of an environment that holds the package
alone, with an empty folder as the home folder:

    <environment>/bin/python .github/as_a_new_user.py <empty folder>

- every command answers, with Tk and without it, and makes no folder;
- the example papers give their expected values, and the first extraction says what it does: the language model came by itself;
- a scanned page is read on a computer that has no Tesseract: what reads it came by itself too."""

import csv
import os
import subprocess
import sys
import sysconfig
from importlib.metadata import distribution
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "resources" / "examples"
HOME = Path(sys.argv[1]).resolve()
SCRIPTS = Path(sysconfig.get_path("scripts"))
COLUMNS = {"activation_energy": "activation_energy_eV", "ionic_conductivity": "ionic_conductivity_S_cm",
           "electronic_conductivity": "electronic_conductivity_S_cm", "diffusion_coefficient": "diffusion_coefficient_cm2_s"}


def run(*command: object) -> subprocess.CompletedProcess:
    done = subprocess.run([str(part) for part in command], cwd=HOME, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "HOME": str(HOME), "USERPROFILE": str(HOME), "PYTHONUTF8": "1",
                               "TESSERACT_CMD": str(HOME / "no-tesseract-here")})
    if done.returncode:
        sys.exit(f"{' '.join(map(str, command))[:300]}\nended with {done.returncode}:\n{done.stdout[-3000:]}\n{done.stderr[-6000:]}")
    return done


def values(papers: Path, results: Path) -> list:
    """What the extraction reads in a folder of PDFs, as resources/examples/expected_values.csv writes it."""
    said = run(SCRIPTS / "mme-local", "extract", "-i", papers, "-o", results, "--offline").stderr
    assert "Successfully added" in said, f"the extraction did not say what it did:\n{said[-2000:]}"
    found = []
    for name, column in COLUMNS.items():
        if (results / f"{name}.csv").is_file():
            with open(results / f"{name}.csv", encoding="utf-8-sig", newline="") as table:
                found += [(r["paper_id"], name, r["material_formula"], r[column], r["attribution"], r["page"]) for r in csv.DictReader(table)]
    return sorted(found)


def commands() -> None:
    of_mme = [entry for entry in distribution("MoukhlijMatExtract").entry_points if entry.group in ("console_scripts", "gui_scripts")]
    for entry in of_mme:
        said = run(SCRIPTS / entry.name, "--version").stdout.strip()
        run(SCRIPTS / entry.name, "--help")
        module, function = entry.value.split(":")
        run(sys.executable, "-c", f"import sys; sys.modules['_tkinter'] = None; sys.argv = [{entry.name!r}, '--help']\n"
                                  f"from {module} import {function} as main; sys.exit(main())")
        print(f"{entry.name:14} {said}")
    print(len(run(SCRIPTS / "mme", "commands").stdout.splitlines()), "lines: every command with its options")
    made = [path.name for path in HOME.iterdir() if not path.name.startswith(".") and path.name not in ("AppData", "Library")]
    assert len(of_mme) >= 9 and not made, (of_mme, made)  # asking for help makes no folder


def example_papers() -> None:
    with open(EXAMPLES / "expected_values.csv", encoding="utf-8-sig", newline="") as table:
        expected = sorted(tuple(row.values()) for row in csv.DictReader(table))
    found = values(EXAMPLES / "papers", HOME / "from the papers")
    assert found == expected, f"only found: {set(found) - set(expected)}\nonly expected: {set(expected) - set(found)}"
    print(len(found), "values, all as expected")


def scanned_page() -> None:
    """A page that is a picture: no text in the PDF."""
    import pymupdf
    written = ("Ionic transport in a garnet electrolyte", "", "The pellets were sintered in air for twelve hours. The ionic conductivity of",
               "Li7La3Zr2O12 is 0.42 mS/cm at 25 °C, and its activation energy is 0.35 eV.",
               "Both were measured by impedance spectroscopy, with gold electrodes.")
    with pymupdf.open() as paper, pymupdf.open() as scan:
        page = paper.new_page()
        for line, text in enumerate(written):
            page.insert_text((72, 90 + 18 * line), text, fontsize=12)
        picture = scan.new_page()
        picture.insert_image(picture.rect, pixmap=page.get_pixmap(dpi=200))
        (HOME / "scans").mkdir()
        scan.save(HOME / "scans" / "scan.pdf")
    found = values(HOME / "scans", HOME / "from the scan")
    print(*found, sep="\n")
    assert [row[1:4] for row in found] == [("activation_energy", "Li7La3Zr2O12", "0.35"), ("ionic_conductivity", "Li7La3Zr2O12", "0.00042")], \
        "the values of the scanned page were not read"


if __name__ == "__main__":
    commands()
    example_papers()
    scanned_page()
