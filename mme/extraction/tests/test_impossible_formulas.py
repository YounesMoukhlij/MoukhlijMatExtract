"""Formulas that count atoms no compound has, and energies that are not of ion migration by their paper's title."""
import json

import pytest

from mme.extraction import reread
from mme.extraction.chemistry import ChemistryEngine, beyond_count
from mme.extraction.extractor import ExtractorEngine
from mme.extraction.tests.test_reread import SIGMA, database, edit, set_cells, table  # noqa: F401 (a fixture)


def formulas(name):
    return [m["formula"] for m in ChemistryEngine.find_materials(f"The sample of {name} reached 0.3 eV.")]


@pytest.mark.parametrize("printed, meant", [
    ("Li7La3Zr2012", "Li7La3Zr2O12"),            # a zero for the O
    ("LiLaNbO53212", "Li5La3Nb2O12"),            # the subscripts after the letters
    ("LiLaZrO73212", "Li7La3Zr2O12"),
    ("RbSc(AsO)3243", "Rb3Sc2(AsO4)3"),
    ("Na4Fe3(PO4)2(P2O7)37", "Na4Fe3P4O15"),     # a citation
    ("LiCoO2223", "LiCoO2"), ("LiCoO223", "LiCoO2"),
])
def test_a_formula_is_restored_when_one_reading_balances(printed, meant):
    assert formulas(printed) == [meant]


@pytest.mark.parametrize("printed", ["Na(BH)(NH)42242", "NaLaCl493518", "2014CB921004", "C5CP00380F", "N1114FSI", "Li3ScCl621.00", "MgxTi2S474",
                                     "NiMnInCo4536145", "Zn(CFSO)332", "NPC1000-NaClO4", "45Li2O30P2O5–25LiCl"])
def test_a_formula_no_compound_has_is_none(printed):
    assert formulas(printed) == []


@pytest.mark.parametrize("cell", ["Mg150Cl300", "Ti648H1296", "Al16(OH)24(H2O)8(P8W48O184)", "38Na2O-15Al2O3-46SiO2", "Li45Bi21(PS4)36"])
def test_a_large_cell_is_kept(cell):
    assert len(formulas(cell)) == 1


def test_beyond_count():
    assert beyond_count({"Na": 1.0, "O": 5000.0, "P": 2.0}) and beyond_count({"C": 1000.0}) and beyond_count({"Mg": "x", "S": 474.0})
    assert not beyond_count({"Mg": 150.0, "Cl": 300.0}) and not beyond_count({"Li": 7.0, "O": 12.0}) and not beyond_count({})


def energy(title, sentence):
    found = ExtractorEngine.extract_all([{"type": "Text", "text": sentence, "page": 1, "section": "Results", "is_table": False}], title=title)
    return [v.energy_kind for v in found["ELECTROCHEMICAL"]["Activation_Energy"]]


@pytest.mark.parametrize("title, sentence, kind", [
    ("Effects of Ti-based catalysts on hydrogen desorption kinetics of nanostructured magnesium hydride",
     "The value of activation energy for the MgH2 powder was 129 kJ/mol.", "reaction"),
    ("Rotation of complex ions studied by neutron scattering", "The activation energy of Li5MoH11 was 14.7 kJ/mol.", "rotation"),
    ("A garnet-type Li5La3Nb2O12 far red-emitting phosphor", "The activation energy of Li5La3Nb2O12 is 0.43 eV.", "electron_transfer"),
    ("A garnet", "The PL intensity of Li5La3Nb2O12 decreases to 79% and the activation energy is 0.43 eV.", "electron_transfer"),
    # ... but the ions of a paper on both, or of a sentence that names them, are ions.
    ("Lithium-ion conductivity and hydrogen desorption of LiAlH4", "The activation energy of LiAlH4 was 0.71 eV.", "arrhenius"),
    ("Dehydrogenation of Li amide", "The activation energy for Li diffusion in Li2NH is 0.53 eV.", "arrhenius"),
    ("Computational study of catalytic activity in energy materials", "The minimum activation energy of Li2HfO3 is 0.66 eV.", "arrhenius"),
    ("Targeting superionic conductivity by turning on anion rotation", "The activation energy of Li3PS4 is 0.35 eV.", "arrhenius"),
])
def test_the_title_says_what_an_energy_is_of_when_its_sentence_does_not(title, sentence, kind):
    assert energy(title, sentence) == [kind]


def under(database, raw):  # noqa: F811
    """a.pdf with its material stored as an earlier version read `raw`."""
    counts = json.dumps({"La": 1.0, "Li": 1.0, "Nb": 1.0, "O": 53212.0})
    edit(database, "materials", set_cells(raw_formula=raw, normalized_formula="LiLaNbO5.321e+04", elements=counts))
    for name in ("activation_energy", "ionic_conductivity", "properties", "relations"):
        edit(database, name, set_cells(material_formula="LiLaNbO5.321e+04", composition=counts))
    whole = json.loads((database / "database.json").read_text(encoding="utf-8"))
    paper = next(p for p in whole["papers"] if p["paper_id"] == "a.pdf")
    for m in paper["materials"]:
        m.update(raw_formula=raw, normalized_formula="LiLaNbO5.321e+04", elements=json.loads(counts))
        for value in m["properties"]:  # as it keeps a value of a table without a caption
            value.update(material_formula="LiLaNbO5.321e+04", sentence="NONE")
    (database / "database.json").write_text(json.dumps(whole, indent=2), encoding="utf-8")


@pytest.mark.parametrize("raw, formula", [("LiLaNbO53212", "Li5La3Nb2O12"), ("NaLaCl493518", None)])
def test_a_stored_database_is_corrected(database, raw, formula):  # noqa: F811
    before = [r[SIGMA] for r in table(database, "ionic_conductivity") if r["paper_id"] == "a.pdf"]
    under(database, raw)
    reread.reread(database)
    copy = database / "reread"
    rows = [r for r in table(copy, "ionic_conductivity") if r["paper_id"] == "a.pdf"]
    assert [r["material_formula"] for r in rows] == ([formula] * len(before) if formula else [])
    unassigned = [r for r in table(copy, "unassigned_values") if r["paper_id"] == "a.pdf"]
    assert bool(unassigned) == (formula is None)
    assert not [r for r in table(copy, "materials") if "e+" in r["normalized_formula"]]
    paper = next(p for p in json.loads((copy / "database.json").read_text(encoding="utf-8"))["papers"] if p["paper_id"] == "a.pdf")
    assert [m["normalized_formula"] for m in paper["materials"]] == ([formula] if formula else [])
    assert "e+" not in str([v.get("material_formula") for m in paper["materials"] for v in m["properties"]])
    assert bool([v for m in paper["materials"] for v in m["properties"]]) == (formula is not None)
