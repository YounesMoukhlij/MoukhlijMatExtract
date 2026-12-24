# LocalExtraction/gui/summary.py
"""What the window says about a paper once it has been read: a few readable lines, not a table."""

from typing import Iterable, List, Union

from ..models import ExtractedField, PaperData
from . import logline

# (category attribute on PaperData, property name) highlighted for every processed paper —
# activation energy plus the other properties most commonly asked about across categories.
_HIGHLIGHT_PROPERTIES = [
    ("electrochemical", "Activation_Energy"),
    ("electrochemical", "Ionic_Conductivity"),
    ("electrochemical", "Diffusion_Coefficient"),
    ("electrochemical", "Capacity"),
    ("electrochemical", "Voltage"),
    ("electronic", "Band_Gap"),
    ("thermodynamic", "Formation_Energy"),
    ("mechanical", "Bulk_Modulus"),
    ("structural", "Density"),
]


def describe_context(field: ExtractedField) -> str:
    """What a value was obtained for, under which conditions, and where in the paper it sits:
    "Li6PS5Cl, cubic | argyrodite, 298.1 K, experimental — Table 2, p.5"."""
    known = [v for v in (field.material_formula, field.structure, field.temperature, field.pressure)
             if v != "NONE"]
    if field.data_origin not in ("NONE", "unspecified"):
        known.append(field.data_origin)
    where = field.source_label if field.source_label != "NONE" else field.source_type
    return f"{', '.join(known)} — {where}, p.{field.source_page}" if known else f"{where}, p.{field.source_page}"


def summarize_paper(paper: PaperData) -> str:
    """One readable block per processed paper: materials found plus every headline property
    that was actually extracted (activation energy, conductivity, band gap, ...)."""
    lines: List[str] = []

    title = paper.metadata.get("title")
    if title and not title.is_empty():
        lines.append(f"    Title: {title.normalized_value}")

    top_materials = [m.normalized_formula for m in paper.materials[:5]]
    lines.append(f"    Materials ({len(paper.materials)}): "
                 f"{', '.join(top_materials) if top_materials else 'none found'}")

    found_any_property = False
    for cat_field, prop in _HIGHLIGHT_PROPERTIES:
        candidates = (getattr(paper, cat_field, {}) or {}).get(prop, [])
        if candidates:
            found_any_property = True
            best = next((c for c in candidates if c.material_formula != "NONE"), candidates[0])
            component = f" [{best.transport_component}]" if best.transport_component not in ("NONE", "unspecified") else ""
            more = f" (+{len(candidates) - 1} more)" if len(candidates) > 1 else ""
            lines.append(f"    {prop}: {best.normalized_value}{component}{more} (confidence {best.confidence:.2f})")
            lines.append(f"        {describe_context(best)}")
    if not found_any_property:
        lines.append("    No headline properties (activation energy, conductivity, ...) matched.")

    lines.append(f"    Relations: {len(paper.relations)} | Tables: {len(paper.tables)} | "
                 f"Figures: {len(paper.figures)} | Equations: {len(paper.equations)}")
    return "\n".join(lines)


def paper_line(filename: str, paper: PaperData) -> logline.Line:
    """The same in one line of the log: the file, its first materials, and the best value of each property found."""
    formulas = [m.normalized_formula for m in paper.materials[:3]]
    more = len(paper.materials) - len(formulas)
    said = [", ".join(formulas) + (f" +{more}" if more else "") if formulas else "no material found"]
    for cat_field, prop in _HIGHLIGHT_PROPERTIES:
        candidates = (getattr(paper, cat_field, {}) or {}).get(prop, [])
        if candidates:
            best = next((c for c in candidates if c.material_formula != "NONE"), candidates[0])
            others = f" (+{len(candidates) - 1})" if len(candidates) > 1 else ""
            said.append(f"{prop.replace('_', ' ').lower()} {best.normalized_value}{others}")
    return logline.Line(logline.DONE, filename, " · ".join(said))


class Tally:
    """What `final_summary` says about the papers of a run, counted as each one is read. The papers themselves are
    not kept: a window that kept every paper of a long run held all of them in memory until the run ended (several
    gigabytes for some thousands of PDFs). Used where a list of the papers was: `append` one, `len` and truth."""

    def __init__(self, papers: Iterable[PaperData] = ()) -> None:
        self.papers = self.materials = self.relations = self.with_activation_energy = self.energy_values = 0
        for paper in papers:
            self.append(paper)

    def append(self, paper: PaperData) -> None:
        energies = paper.electrochemical.get("Activation_Energy")
        self.papers += 1
        self.materials += len(paper.materials)
        self.relations += len(paper.relations)
        self.with_activation_energy += 1 if energies else 0
        self.energy_values += len(energies or [])

    def __len__(self) -> int:
        return self.papers


def final_summary(papers: Union[Tally, Iterable[PaperData]]) -> str:
    tally = papers if isinstance(papers, Tally) else Tally(papers)
    if not tally:
        return "No papers were successfully processed."

    lines = [
        "",
        "==================== Summary ====================",
        f"Papers processed:              {tally.papers}",
        f"Materials found (total):       {tally.materials}",
        f"Property relations found:      {tally.relations}",
        f"Papers with Activation Energy: {tally.with_activation_energy} ({tally.energy_values} values)",
        "===================================================",
    ]
    return "\n".join(lines)


def final_line(papers: Tally) -> logline.Line:
    """The summary in one line of the log."""
    if not papers:
        return logline.Line(logline.WARNING, "No paper could be read")
    n = logline.number
    return logline.Line(logline.DONE, f"Finished: {n(papers.papers)} paper{'' if papers.papers == 1 else 's'} read",
                        f"{n(papers.materials)} materials · {n(papers.relations)} property relations · activation energy "
                        f"in {n(papers.with_activation_energy)} of them ({n(papers.energy_values)} values)")
