# mme/extraction/totals.py
"""What the “📋 Summary…” button shows (gui/totals.py): how many papers stand where, counted from the very records the
Tracking window reads (tracking.py), so that both always agree. Nothing here writes. Each part has its own summary:

  1 · Local extraction   the extraction: the PDFs of the folder — extracted, no data, damaged, failed, copies, not
                         read yet; then the values in the database;
  2 · Web scraping       the downloads (mme/web/averageScrap/totals.py) — downloaded, damaged, to download by
                         hand, missed, waiting, still to download — then the extraction of what was downloaded, then
                         the values in the database.

The values: how many of each property the database holds (activation energy, ionic conductivity, electronic
conductivity, diffusion coefficient), from how many papers and materials, their median, and how many need a check.

The items of a section never overlap: they add up to its total."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Set, Tuple

from . import filestatus

# The tones of gui/tracking.py (its colours), named here without Tk.
GOOD, BAD, WARN, WAIT, INFO, MUTED = "good", "bad", "warn", "wait", "info", "muted"


@dataclass
class Item:
    """One count of a section: how many, of what, and what it means (or what to do)."""
    label: str
    count: int
    tone: str
    note: str = ""
    colour: str = ""  # a hue of mme/extraction/charts.py (HUES), "grey" or "#rrggbb": its slice of the donut


@dataclass
class Section:
    """A part of the summary: its title, its total (what the items add up to) and its items."""
    title: str
    total_label: str
    items: List[Item] = field(default_factory=list)
    note: str = ""
    donut: bool = False  # drawn as a ring too, each item a slice of its share (gui/totals.py)

    @property
    def total(self) -> int:
        return sum(item.count for item in self.items)

    def count(self, label: str) -> int:
        """The count of the item of that label (0 when the section has none)."""
        return next((item.count for item in self.items if item.label == label), 0)


Summary = Tuple[str, Callable[[], List[Section]]]  # (what is summed up, the sections — read on a working thread)

# The four properties of the database: (label, table in the results folder, column of the number, its unit).
PROPERTIES = (("Activation energy", "activation_energy.csv", "activation_energy_eV", "eV"),
              ("Ionic conductivity", "ionic_conductivity.csv", "ionic_conductivity_S_cm", "S/cm"),
              ("Electronic conductivity", "electronic_conductivity.csv", "electronic_conductivity_S_cm", "S/cm"),
              ("Diffusion coefficient", "diffusion_coefficient.csv", "diffusion_coefficient_cm2_s", "cm²/s"))

# The labels of the extraction section (also asked by the tests and the web part).
EXTRACTED, NO_DATA, DAMAGED, FAILED, COPIES, NOT_READ = ("Extracted", "No data", "Damaged files", "Failed", "Copies",
                                                         "Not read yet")


def pdfs_in(folder: str) -> Set[str]:
    """The PDFs of a folder, as the extraction lists them: its own files, not those of its subfolders, nor a folder whose
    name ends in .pdf."""
    try:
        with os.scandir(folder) as entries:
            return {entry.name for entry in entries if entry.name.lower().endswith(".pdf") and entry.is_file()}
    except OSError:
        return set()


def percent(count: int, total: int) -> str:
    """“42 %” of the total (“” for an empty total); a count above none never shows as 0 %."""
    if not total:
        return ""
    share = 100 * count / total
    return f"{share:.0f} %" if share >= 1 or not count else "<1 %"


def extraction_section(rows: Iterable[Dict[str, str]], input_dir: str, damaged_todo: str = "") -> Section:
    """The extraction of a folder: what came of every PDF (extraction_status.csv, `rows`) and the PDFs not read yet.
    A PDF extracted (or read with no data) and deleted since still counts: its values are in the database. A damaged,
    failed or copied PDF no longer in the folder does not: there is nothing left to do about it."""
    here = pdfs_in(input_dir)
    count: Dict[str, int] = {}
    deleted, values, known = 0, 0, set()
    for row in rows:
        name, result = row.get("file", ""), row.get("result", "")
        known.add(name)
        present = name in here or os.path.isfile(row.get("path") or "")
        if result in (filestatus.EXTRACTED, filestatus.NO_DATA):
            count[result] = count.get(result, 0) + 1
            if result == filestatus.EXTRACTED:
                deleted += not present
                values += int(row["values"]) if str(row.get("values", "")).isdigit() else 0
        elif present:
            count[result] = count.get(result, 0) + 1
    not_read = len(here - known)
    extracted = count.get(filestatus.EXTRACTED, 0)
    found = f"{values:,} value(s) in the database" if values else "their values are in the database"
    gone = f"; {deleted:,} of them with the PDF deleted since (the values stay)" if deleted else ""
    return Section("Extraction", "PDFs in all", [
        Item(EXTRACTED, extracted, GOOD, f"Read, with values: {found}{gone}."),
        Item(NO_DATA, count.get(filestatus.NO_DATA, 0), WARN,
             "Read in full, but none of the values looked for is in their text or tables."),
        Item(DAMAGED, count.get(filestatus.DAMAGED, 0), BAD,
             damaged_todo or "The file cannot be read: put a good copy in its place, then extract again."),
        Item(FAILED, count.get(filestatus.FAILED, 0), BAD,
             "Could not be read for another reason: the next extraction tries them again."),
        Item(COPIES, count.get(filestatus.COPY, 0), MUTED,
             "The same file as another PDF of the folder, read once: the copy can be deleted."),
        Item(NOT_READ, not_read, INFO, "In the folder, not extracted yet: the next extraction reads them."),
    ], f"The PDFs of {input_dir}.")


def values_section(output_dir: str) -> Section:
    """The values of the database in `output_dir`, one item per property: how many, from how many papers and
    materials, their median (over the values in a plausible range, when any is) and how many need a check."""
    import statistics
    from .stats import number, rows
    items = []
    for label, name, column, unit in PROPERTIES:
        table = rows(os.path.join(output_dir, name))
        if not table:
            items.append(Item(label, 0, GOOD, "None in the database yet."))
            continue
        papers = len({row.get("paper_id") for row in table if row.get("paper_id")})
        materials = len({row.get("material_formula") for row in table
                         if row.get("material_formula") not in (None, "", "NONE")})
        numbers = [(v, str(row.get("plausibility", "")).startswith("in range"))
                   for row in table for v in [number(row.get(column))] if v is not None]
        chosen = [v for v, plausible in numbers if plausible] or [v for v, _ in numbers]
        check = sum(1 for row in table if str(row.get("needs_check", "")).startswith("yes"))
        said = [f"From {papers:,} paper(s), {materials:,} material(s)"]
        if chosen:
            said.append(f"median {statistics.median(chosen):.3g} {unit}")
        if check:
            said.append(f"{check:,} to check by hand (needs_check)")
        items.append(Item(label, len(table), GOOD, " · ".join(said) + "."))
    return Section("Values in the database", "values in all", items,
                   f"The four value tables of {output_dir}.")


def local_sections(input_dir: str, output_dir: str) -> List[Section]:
    """The summary of 1 · Local extraction: the extraction of its folder, then the values of its database."""
    return [extraction_section(filestatus.read(output_dir), input_dir), values_section(output_dir)]


def as_text(part: str, sections: List[Section]) -> str:
    """The summary in plain text (“Copy the summary”), one line per count."""
    lines = [f"Summary — {part}"]
    for section in sections:
        lines += ["", f"{section.title}: {section.total:,} {section.total_label}"]
        width = max((len(item.label) for item in section.items), default=0)
        for item in section.items:
            share = percent(item.count, section.total)
            lines.append(f"  {item.label:<{width}}  {item.count:>7,}  {share:>5}")
    return "\n".join(lines)
