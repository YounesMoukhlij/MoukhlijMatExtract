# mme/classification/tests/test_classification.py
"""Tests of the classification, on small made-up databases in a temporary folder: which class each
material gets and why, and the databases written for each class. The project's own databases are
never read or written.

    python -m pytest mme/classification
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from mme.classification import cli
from mme.classification.about import UNCLASSIFIED
from mme.classification.classify import Material, chemical_family, structure_labels, type_from_composition
from mme.classification.database import classify, read, write
from mme.extraction.identity import material_key

MATERIAL_COLUMNS = ["paper_id", "material_id", "raw_formula", "normalized_formula", "elements", "structure",
                    "structure_basis"]
ENERGY_COLUMNS = ["paper_id", "material_formula", "activation_energy_eV", "composition", "structure", "material_id",
                  "sentence"]
PROPERTY_COLUMNS = ["paper_id", "material_id", "material_formula", "property_name", "normalized_value", "unit"]

COMPOSITIONS = {
    "Li7La3Zr2O12": {"La": 3.0, "Li": 7.0, "O": 12.0, "Zr": 2.0},
    "Li6PS5Cl": {"Cl": 1.0, "Li": 6.0, "P": 1.0, "S": 5.0},
    "Li1+xTi2-xAlx(PO4)3": {"Al": "x", "Li": "1+x", "O": 12.0, "P": 3.0, "Ti": "2-x"},
    "MgSc2Se4": {"Mg": 1.0, "Sc": 2.0, "Se": 4.0},
    "Li3YCl6": {"Cl": 6.0, "Li": 3.0, "Y": 1.0},
    "LiAlCl4": {"Al": 1.0, "Cl": 4.0, "Li": 1.0},
    "Li3OCl": {"Cl": 1.0, "Li": 3.0, "O": 1.0},
    "Li3P": {"Li": 3.0, "P": 1.0},
    "LiBH4": {"B": 1.0, "H": 4.0, "Li": 1.0},
}
NO_FAMILY = "no known crystal family"


def write_table(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def make_database(folder: Path, materials: list[tuple[str, str, str]], energies: list[tuple[str, str, float]]) -> Path:
    """materials: (paper, formula, structure); energies: (paper, formula, Ea)."""
    folder.mkdir(parents=True)
    ids = {}
    rows = []
    for paper, formula, structure in materials:
        ids[(paper, formula)] = f"MAT_{len(ids) + 1}"
        rows.append({"paper_id": paper, "material_id": ids[(paper, formula)], "raw_formula": formula,
                     "normalized_formula": formula, "elements": json.dumps(COMPOSITIONS.get(formula, {})),
                     "structure": structure, "structure_basis": "stated" if structure != "NONE" else "not stated"})
    write_table(folder / "materials.csv", MATERIAL_COLUMNS, rows)
    write_table(folder / "activation_energy.csv", ENERGY_COLUMNS, [
        {"paper_id": paper, "material_formula": formula, "activation_energy_eV": energy, "material_id": ids[(paper, formula)],
         "composition": json.dumps(COMPOSITIONS.get(formula, {})), "structure": "NONE",
         "sentence": f"{formula} has an activation energy of {energy} eV."} for paper, formula, energy in energies])
    write_table(folder / "properties.csv", PROPERTY_COLUMNS, [
        {"paper_id": paper, "material_id": ids[(paper, formula)], "material_formula": formula,
         "property_name": "Activation_Energy", "normalized_value": f"{energy} eV", "unit": "eV"}
        for paper, formula, energy in energies])
    papers = sorted({paper for paper, _, _ in materials})
    write_table(folder / "papers.csv", ["paper_id", "title", "doi"],
                [{"paper_id": paper, "title": f"Title of {paper}", "doi": "NONE"} for paper in papers])
    return folder


def checksum(folder: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}


class LabelTests(unittest.TestCase):
    def test_the_kinds_of_a_structure_cell(self):
        labels = structure_labels("β-phase | glass | cubic | garnet | Ia-3d")
        self.assertEqual((labels.types, labels.systems, labels.polymorphs, labels.space_groups, labels.states),
                         (("garnet",), ("cubic",), ("β-phase",), ("Ia-3d",), ("amorphous",)))
        # a type named after a compound is a family where papers name one so (LGPS, Li3YCl6-type, K2NiF4-type) ...
        self.assertEqual((structure_labels("tetragonal | LGPS").types, structure_labels("tetragonal | LGPS").prototypes),
                         (("LGPS-type",), ()))
        self.assertEqual(structure_labels("P2-type").types, ("layered",))  # the stacking of a layered oxide
        self.assertEqual(structure_labels("Li3YCl6-type").types, ("Li3MX6-type",))
        self.assertEqual(structure_labels("K2NiF4-type").types, ("Ruddlesden-Popper",))
        self.assertEqual(structure_labels("β''-alumina").types, ("beta-alumina",))
        # ... and is kept apart when it is none of them
        self.assertEqual(structure_labels("UCl3-type").prototypes, ("UCl3-type",))
        self.assertEqual(structure_labels("chloride"), structure_labels("NONE"))  # the kind of compound is no structure

    def test_the_type_a_composition_settles(self):
        self.assertEqual(type_from_composition(COMPOSITIONS["Li7La3Zr2O12"]), ("garnet", "known for this composition"))
        self.assertEqual(type_from_composition(COMPOSITIONS["Li1+xTi2-xAlx(PO4)3"])[0], "NASICON")
        # a halide may be made amorphous: its composition type names its family only after what papers state
        self.assertEqual(type_from_composition(COMPOSITIONS["Li3YCl6"]), (None, ""))

    def test_the_family_of_a_composition(self):
        families = {formula: chemical_family(amounts, formula)[0] for formula, amounts in COMPOSITIONS.items()}
        self.assertEqual(families, {"Li7La3Zr2O12": "oxide", "Li6PS5Cl": "sulfide", "Li1+xTi2-xAlx(PO4)3": "oxide",
                                    "MgSc2Se4": "selenide", "Li3YCl6": "halide", "LiAlCl4": "halide", "Li3OCl": "oxyhalide",
                                    "Li3P": "phosphide", "LiBH4": "hydride"})
        self.assertEqual(chemical_family(COMPOSITIONS["Li6PS5Cl"], "Li6PS5Cl")[1], "thiophosphate")

    def test_one_composition_is_one_material(self):
        self.assertEqual(material_key({"Li": 1.3, "Al": 0.3, "Ti": 1.7}, "a"), material_key({"Ti": 1.7, "Li": 1.3, "Al": 0.3}, "b"))


class ClassifyTests(unittest.TestCase):
    def material(self, formula: str, structures: list[str]) -> Material:
        material = Material(material_key(COMPOSITIONS[formula], formula), COMPOSITIONS[formula])
        for index, structure in enumerate(structures):
            material.add("web_output", f"P{index}.pdf", formula, structure)
        material.classify()
        return material

    def test_the_composition_comes_first_and_what_the_papers_say_is_kept(self):
        garnet = self.material("Li7La3Zr2O12", ["cubic | garnet", "perovskite"])
        self.assertEqual(garnet.structure_type, "garnet")
        self.assertEqual(garnet.structure_type_basis, "known for this composition; the papers also state perovskite")
        self.assertEqual(garnet.row([0.31], [])["crystal_systems"], "cubic")

    def test_a_stated_type_classifies_when_enough_papers_state_it(self):
        spinel = self.material("MgSc2Se4", ["spinel", "NONE", "NONE"])
        self.assertEqual((spinel.structure_type, spinel.structure_type_basis),
                         ("spinel", "stated by 1 of the 3 paper(s) of this material"))

    def test_a_glassy_sample_in_one_paper_does_not_make_a_glass(self):
        self.assertEqual(self.material("Li3YCl6", ["glass", "amorphous", "NONE"]).structure_type, "amorphous")
        # One glass-ceramic sample among three papers is taken only for want of anything else — and says so.
        halide = self.material("LiAlCl4", ["glass-ceramic", "NONE", "NONE"])
        self.assertEqual((halide.structure_type, halide.structure_type_basis),
                         ("glass-ceramic", "stated by only 1 of the 3 paper(s) of this material"))
        # A crystal as many papers describe is something else.
        self.assertEqual(self.material("LiAlCl4", ["glass-ceramic", "orthorhombic", "NONE"]).structure_type, UNCLASSIFIED)

    def few(self, name: str, amounts: dict, structures: list[str]) -> Material:
        COMPOSITIONS[name] = amounts
        self.addCleanup(COMPOSITIONS.pop, name, None)
        return self.material(name, structures)

    def test_what_hardly_any_paper_states_is_no_class(self):
        from mme.classification.classify import classify_the_rest
        zirconia = self.few("ZrO2", {"O": 2.0, "Zr": 1.0}, ["amorphous"] * 2 + ["monoclinic"] * 19 + ["NONE"] * 51)
        hydride = self.few("LiBH4", {"B": 1.0, "H": 4.0, "Li": 1.0}, ["layered"] * 2 + ["NONE"] * 81)
        sulfide = self.few("MoS2", {"Mo": 1.0, "S": 2.0}, ["layered"] * 10 + ["NONE"] * 55)
        classify_the_rest([zirconia, hydride, sulfide])
        self.assertEqual((zirconia.structure_type, hydride.structure_type), (NO_FAMILY, NO_FAMILY))
        self.assertIn("stated by enough of its papers", hydride.structure_type_basis)
        self.assertIn("too few of its papers state a structure (layered by 2 of 83)", hydride.structure_type_basis)
        self.assertEqual(zirconia.nature()[0], "crystalline")
        self.assertEqual((sulfide.structure_type, sulfide.structure_type_basis),
                         ("layered", "stated by only 10 of the 65 paper(s) of this material"))

    def test_the_share_that_is_enough(self):
        name, amounts = "MoS2", {"Mo": 1.0, "S": 2.0}
        self.assertEqual(self.few(name, amounts, ["layered"] + ["NONE"] * 9).structure_type, UNCLASSIFIED)  # a tenth
        self.assertEqual(self.few(name, amounts, ["layered"] + ["NONE"] * 8).structure_type, "layered")
        self.assertEqual(self.few(name, amounts, ["glass"] + ["NONE"] * 4).structure_type, UNCLASSIFIED)    # a fifth
        self.assertEqual(self.few(name, amounts, ["glass"] + ["NONE"] * 3).structure_type, "amorphous")
        # More glasses than crystals, and the other way round.
        self.assertEqual(self.few(name, amounts, ["glass"] * 3 + ["cubic"] * 2 + ["NONE"] * 5).structure_type, "amorphous")
        self.assertEqual(self.few(name, amounts, ["glass"] * 3 + ["cubic"] * 3 + ["NONE"] * 4).structure_type, UNCLASSIFIED)

    def test_no_analogue_against_a_measured_structure(self):
        from mme.classification.classify import classify_the_rest
        known = self.few("Nb14W3O44", {"Nb": 14.0, "O": 44.0, "W": 3.0}, ["Wadsley-Roth"])
        states = ["amorphous"] * 3 + ["monoclinic"] * 4 + ["NONE"] * 5
        for observed, expected in (("observed structure: of none of the families in Materials Project", NO_FAMILY),
                                   ("", "Wadsley-Roth")):
            oxide = self.few("WO3", {"O": 3.0, "W": 1.0}, states)
            oxide.observed = observed
            classify_the_rest([known, oxide])
            self.assertEqual(oxide.structure_type, expected)

    def test_only_known_crystal_families_are_classes(self):
        from mme.classification.classify import KNOWN_FAMILIES, classify_the_rest
        extra = {"Li3PS4": {"Li": 3.0, "P": 1.0, "S": 4.0}, "Li10GeP2S12": {"Ge": 1.0, "Li": 10.0, "P": 2.0, "S": 12.0}}
        COMPOSITIONS.update(extra)
        for name in extra:
            self.addCleanup(COMPOSITIONS.pop, name)
        # A lithium thiophosphate A3MX4 is a thio-LISICON by its composition type ...
        thio = self.material("Li3PS4", ["NONE"])
        self.assertEqual((thio.structure_type, thio.structure_type_basis),
                         ("thio-LISICON", "inferred: the family of its composition type (A3MX4 sulfide)"))
        # ... Li10GeP2S12, of the formula of one, is LGPS-type, a family of its own, by its composition ...
        COMPOSITIONS["LaCl3"] = {"Cl": 3.0, "La": 1.0}
        self.addCleanup(COMPOSITIONS.pop, "LaCl3")
        lgps = self.material("Li10GeP2S12", ["tetragonal | P42/nmc"])
        trigonal = self.material("Li3YCl6", ["trigonal | P-3m1 | Li3YCl6-type"])
        hexagonal = self.material("LaCl3", ["hexagonal | UCl3-type"])
        classify_the_rest([thio, lgps, trigonal, hexagonal])
        self.assertEqual((lgps.structure_type, lgps.structure_type_basis), ("LGPS-type", "known for this composition"))
        self.assertEqual((trigonal.structure_type, trigonal.structure_type_basis),
                         ("Li3MX6-type", "stated by 1 of the 1 paper(s) of this material"))
        # ... and a type named after a compound that is none of the families is no class: no known family.
        self.assertEqual(hexagonal.structure_type, NO_FAMILY)
        self.assertIn("a type named after a compound is given for it: UCl3-type", hexagonal.structure_type_basis)
        self.assertEqual(lgps.row([], [])["composition_type"], "A10M3X12 sulfide")
        self.assertNotIn("UCl3-type", KNOWN_FAMILIES)
        for family in ("rock-salt", "LGPS-type", "Li3MX6-type", "beta-alumina", "Prussian blue analogue", "Wadsley-Roth"):
            self.assertIn(family, KNOWN_FAMILIES)

    def test_a_type_few_papers_state_is_taken_and_says_so(self):
        selenide = self.material("MgSc2Se4", ["spinel", "NONE", "NONE", "NONE"])
        self.assertEqual((selenide.structure_type, selenide.structure_type_basis),
                         ("spinel", "stated by only 1 of the 4 paper(s) of this material"))
        self.assertEqual(selenide.family, "selenide")

    def test_what_nothing_settles_takes_its_analogues_family_or_none(self):
        from mme.classification.classify import classify_the_rest
        extra = {"MgSc1.9Y0.1Se4": {"Mg": 1.0, "Sc": 1.9, "Se": 4.0, "Y": 0.1}, "Li2CO3": {"C": 1.0, "Li": 2.0, "O": 3.0},
                 "ZrO2": {"O": 2.0, "Zr": 1.0}, "NaZr2(PO4)3": {"Na": 1.0, "O": 12.0, "P": 3.0, "Zr": 2.0}}
        COMPOSITIONS.update(extra)
        for name in extra:
            self.addCleanup(COMPOSITIONS.pop, name)
        known = [self.material("MgSc2Se4", ["spinel", "spinel", "NONE"]), self.material("NaZr2(PO4)3", ["NONE"])]
        doped, alone, oxide = (self.material(name, ["NONE"]) for name in ("MgSc1.9Y0.1Se4", "Li2CO3", "ZrO2"))
        classify_the_rest([*known, doped, alone, oxide])
        # A doped variant of a material of a known family takes its family ...
        self.assertEqual(doped.structure_type, "spinel")
        self.assertTrue(doped.structure_type_basis.startswith("inferred: the type of its analogues"), doped.structure_type_basis)
        # ... ZrO2 shares the cation of a zirconium phosphate, not its PO4 framework: of no known family.
        self.assertEqual(known[1].structure_type, "NASICON")
        self.assertEqual(oxide.structure_type, NO_FAMILY)
        self.assertEqual((alone.structure_type, alone.family), (NO_FAMILY, "oxide"))
        self.assertTrue(alone.structure_type_basis.startswith("none of the known crystal families"))
        self.assertIn("its composition type is A2MX3 oxide", alone.structure_type_basis)

    def test_an_analogue_has_the_large_and_small_cations_of_the_other(self):
        """DyGaO3 (a perovskite, one large and one small cation per three O) shares its ions and its composition type
        (M2X3) with the garnet Gd3Ga5O12 (three large, five small per twelve O): it is no analogue of it. A dopant on
        either kind of site still is (Li6.25Al0.25La3Zr2O12 of Li7La3Zr2O12)."""
        from mme.classification.classify import analogous, classify_the_rest, site_contents
        extra = {"DyGaO3": {"Dy": 1.0, "Ga": 1.0, "O": 3.0}, "Gd3Ga5O12": {"Gd": 3.0, "Ga": 5.0, "O": 12.0},
                 "Yb3Ga5O12": {"Yb": 3.0, "Ga": 5.0, "O": 12.0},
                 "Li6.25Al0.25La3Zr2O12": {"Li": 6.25, "Al": 0.25, "La": 3.0, "Zr": 2.0, "O": 12.0}}
        COMPOSITIONS.update(extra)
        for name in extra:
            self.addCleanup(COMPOSITIONS.pop, name)
        self.assertEqual(tuple(round(v, 3) for v in site_contents(extra["DyGaO3"])), (0.333, 0.333))
        self.assertEqual(tuple(round(v, 3) for v in site_contents(extra["Gd3Ga5O12"])), (0.25, 0.417))
        garnets = [self.material(name, ["garnet", "garnet"]) for name in ("Gd3Ga5O12", "Yb3Ga5O12", "Li7La3Zr2O12")]
        perovskite, doped = self.material("DyGaO3", ["NONE"]), self.material("Li6.25Al0.25La3Zr2O12", ["NONE"])
        self.assertFalse(analogous(perovskite, garnets[0]))
        self.assertTrue(analogous(doped, garnets[2]))
        classify_the_rest([*garnets, perovskite, doped])
        self.assertEqual(perovskite.structure_type, NO_FAMILY)  # before: "garnet", the type of its analogues

    def test_a_state_is_not_handed_on_to_an_analogue(self):
        from mme.classification.classify import classify_the_rest
        COMPOSITIONS["LiAl0.9Ga0.1Cl4"] = {"Al": 0.9, "Cl": 4.0, "Ga": 0.1, "Li": 1.0}
        self.addCleanup(COMPOSITIONS.pop, "LiAl0.9Ga0.1Cl4")
        glassy = self.material("LiAlCl4", ["glass", "amorphous"])
        doped = self.material("LiAl0.9Ga0.1Cl4", ["NONE"])
        classify_the_rest([glassy, doped])
        self.assertEqual((glassy.structure_type, doped.structure_type), ("amorphous", NO_FAMILY))

    def test_sodium_phases_and_halide_layers(self):
        COMPOSITIONS["Na3SbS4"] = {"Na": 3.0, "S": 4.0, "Sb": 1.0}
        self.addCleanup(COMPOSITIONS.pop, "Na3SbS4")
        self.assertNotEqual(self.material("Na3SbS4", ["NONE"]).structure_type, "thio-LISICON")  # a sodium phase
        # "layered" said of a Li3MX6 halide is the stacking of its anions, not the family of the layered oxides.
        self.assertNotEqual(self.material("Li3YCl6", ["layered | trigonal"]).structure_type, "layered")

    def test_elements_and_open_mixtures_have_their_own_classes(self):
        from mme.classification.classify import classify_the_rest
        COMPOSITIONS["Na"] = {"Na": 1.0}
        COMPOSITIONS["xLi2S-(100-x)SiS2"] = {"Li": "open", "S": "open", "Si": "open"}
        self.addCleanup(COMPOSITIONS.pop, "Na")
        self.addCleanup(COMPOSITIONS.pop, "xLi2S-(100-x)SiS2")
        sodium, mixture = self.material("Na", ["NONE"]), self.material("xLi2S-(100-x)SiS2", ["NONE"])
        classify_the_rest([sodium, mixture])
        self.assertEqual((sodium.structure_type, mixture.structure_type), (NO_FAMILY, NO_FAMILY))
        self.assertIn("an element", sodium.structure_type_basis)
        self.assertIn("a sulfide mixture whose shares are open", mixture.structure_type_basis)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.local = make_database(self.tmp / "local_output",
                                   [("A.pdf", "Li7La3Zr2O12", "cubic | garnet"), ("A.pdf", "Li6PS5Cl", "NONE")],
                                   [("A.pdf", "Li7La3Zr2O12", 0.32), ("A.pdf", "Li6PS5Cl", 0.21)])
        self.web = make_database(self.tmp / "web_output",
                                 [("10.1_b.pdf", "Li7La3Zr2O12", "NONE"), ("10.1_b.pdf", "LiAlCl4", "NONE"),
                                  ("10.1_b.pdf", "Li1+xTi2-xAlx(PO4)3", "NONE")],
                                 [("10.1_b.pdf", "Li7La3Zr2O12", 0.45), ("10.1_b.pdf", "LiAlCl4", 0.28),
                                  ("10.1_b.pdf", "Li1+xTi2-xAlx(PO4)3", 0.35)])
        self.before = {name: checksum(folder) for name, folder in (("local", self.local), ("web", self.web))}
        self.out = self.tmp / "classes"
        self.results = self.out / "by_property"
        self.summaries = write(classify([read(self.local), read(self.web)]), self.out)

    def read_csv(self, *parts: str) -> list[dict]:
        with self.out.joinpath(*parts).open(encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))

    def test_one_database_per_class_on_each_axis(self):
        # LiAlCl4, of which nothing is stated, is of no known crystal family: no folder of that axis holds it.
        self.assertEqual(sorted(p.name for p in (self.results / "crystal_structure").iterdir() if p.is_dir()),
                         ["NASICON", "argyrodite", "garnet"])
        self.assertEqual(sorted(p.name for p in (self.results / "structure_families").iterdir() if p.is_dir()),
                         ["halide", "oxide", "sulfide"])
        for axis in ("crystal_structure", "structure_families"):
            self.assertTrue((self.results / axis / "summary.csv").is_file())
            self.assertTrue((self.results / axis / f"{axis}.xlsx").is_file())
        garnet = self.results / "crystal_structure" / "garnet" / "all_values"
        self.assertEqual(sorted(p.name for p in garnet.iterdir()),
                         ["activation_energy.csv", "diffusion_coefficient.csv", "electronic_conductivity.csv",
                          "ionic_conductivity.csv", "materials.csv", "papers.csv", "properties.csv"])
        everything = self.read_csv("all_materials.csv")
        self.assertFalse(any("unclassified" in str(v) for row in everything for v in row.values()))
        halide = next(row for row in everything if row["material"] == "LiAlCl4")
        self.assertEqual((halide["crystal_structure"], halide["composition_type"], halide["structure_family"]),
                         (NO_FAMILY, "AMX4 halide", "halide"))  # and in structure_families/halide/

    def test_everything_is_in_one_folder_and_those_of_earlier_versions_go(self):
        from mme.classification.branches import write_all
        for axis in ("crystal_structure", "structure_families"):  # as earlier versions wrote them
            (self.out / axis / "garnet").mkdir(parents=True)
            (self.out / axis / "summary.csv").write_text("x", encoding="utf-8")
        classified = classify([read(self.local), read(self.web)])

        def fails(results):
            raise OSError("disk full")
        with self.assertRaises(OSError):  # a failed run leaves everything as it was
            write(classified, self.out, fails)
        self.assertTrue((self.out / "crystal_structure" / "summary.csv").is_file())
        self.assertTrue((self.results / "crystal_structure" / "garnet" / "all_values" / "materials.csv").is_file())
        write(classified, self.out, lambda results: write_all(results, self.tmp))
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["all_materials.csv", "by_property", "material_links.csv"])
        garnet = self.results / "crystal_structure" / "garnet"
        self.assertTrue((garnet / "all_values" / "materials.csv").is_file())
        self.assertTrue((self.results / "tree.csv").is_file())

    def test_a_folder_of_the_same_name_that_it_did_not_write_is_kept(self):
        mine = self.out / "crystal_structure" / "notes.txt"
        mine.parent.mkdir()
        mine.write_text("mine", encoding="utf-8")
        write(classify([read(self.local)]), self.out)
        self.assertTrue(mine.is_file())

    def test_a_material_of_both_databases_is_one_material_with_all_its_values(self):
        materials = self.read_csv("by_property", "crystal_structure", "garnet", "all_values", "materials.csv")
        self.assertEqual([(m["material"], m["n_papers"], m["databases"], m["Ea_min_eV"], m["Ea_max_eV"]) for m in materials],
                         [("Li7La3Zr2O12", "2", "local_output | web_output", "0.32", "0.45")])
        energies = self.read_csv("by_property", "crystal_structure", "garnet", "all_values", "activation_energy.csv")
        self.assertEqual(sorted((e["database"], e["activation_energy_eV"], e["crystal_structure"], e["structure_family"])
                                for e in energies),
                         [("local_output", "0.32", "garnet", "oxide"), ("web_output", "0.45", "garnet", "oxide")])
        self.assertEqual({p["paper_id"] for p in self.read_csv("by_property", "crystal_structure", "garnet", "all_values", "papers.csv")},
                         {"A.pdf", "10.1_b.pdf"})

    def test_every_value_is_in_one_class_of_each_axis(self):
        counted = {axis: sum(int(row["n_activation_energies"]) for row in self.read_csv("by_property", axis, "summary.csv"))
                   for axis in ("crystal_structure", "structure_families")}
        # every value in one family of compounds; in a crystal family, those of a material of one (not LiAlCl4's)
        self.assertEqual(counted, {"crystal_structure": 4, "structure_families": 5})
        everything = self.read_csv("all_materials.csv")
        self.assertEqual(len(everything), 4)
        self.assertEqual({m["material"]: m["crystal_structure_basis"] for m in everything}["Li1+xTi2-xAlx(PO4)3"],
                         "known for this composition series (taken at x = 0.25)")

    def test_the_databases_it_reads_are_left_as_they_were(self):
        self.assertEqual(self.before, {"local": checksum(self.local), "web": checksum(self.web)})

    def test_a_class_with_no_material_left_does_not_linger(self):
        shutil.rmtree(self.web)
        write(classify([read(self.local)]), self.out)
        self.assertEqual(sorted(p.name for p in (self.results / "crystal_structure").iterdir() if p.is_dir()),
                         ["argyrodite", "garnet"])

    def test_the_command(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["--source", str(self.local), str(self.tmp / "nothing"), "--out", str(self.out)]), 0)
        self.assertIn("2 materials classified", out.getvalue())
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["--source", str(self.tmp / "nothing"), "--out", str(self.out)]), 1)
            self.assertEqual(cli.main(["--source", str(self.local), "--out", str(self.local)]), 2)

    def test_the_same_databases_are_not_classified_twice(self):
        arguments = ["--source", str(self.local), "--out", str(self.out)]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(arguments), 0)
        again = io.StringIO()
        with redirect_stdout(again), redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(arguments), 0)
        self.assertIn("Already classified", again.getvalue())
        forced = io.StringIO()
        with redirect_stdout(forced), redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main([*arguments, "--force"]), 0)
        self.assertIn("materials classified", forced.getvalue())
        # A change in a database: classified again.
        materials = self.local / "materials.csv"
        materials.write_text(materials.read_text(encoding="utf-8-sig") + "\n", encoding="utf-8")
        changed = io.StringIO()
        with redirect_stdout(changed), redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(arguments), 0)
        self.assertNotIn("Already classified", changed.getvalue())


if __name__ == "__main__":
    unittest.main()
