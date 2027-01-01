"""Compounds named in words (names.py) and liquid electrolytes (liquids.py)."""
import csv

import pytest

from mme.extraction import liquids, names
from mme.extraction.bystanders import no_formula
from mme.extraction.chemistry import Abbreviations, ChemistryEngine
from mme.extraction.exporter import StrictExporter
from mme.extraction.resample import Resampler
from mme.extraction.scope import ANODE, CATHODE, ELECTROLYTE, material_scope


def formulas(text, abbreviations=None):
    return [m["formula"] for m in ChemistryEngine.find_materials(text, abbreviations)]


def given(sentence, prop):
    """What the values of a property are tied to in a sentence read alone."""
    return {value: tuple(sorted(named)) for (name, value), named in Resampler()._sentence(sentence)[1].items() if name == prop}


@pytest.mark.parametrize("name", sorted(names.COMPOUNDS))
def test_every_name_of_the_table_is_read_as_its_own_formula(name):
    text = f"The {name} sample." if not name.startswith("metallic") else f"The diffusion of lithium in {name} is fast."
    found = [n for n in names.find(text)]
    assert [n.formula for n in found] == [names.COMPOUNDS[name]]
    assert ChemistryEngine.find_materials(names.COMPOUNDS[name] + " powder") or len(names.COMPOUNDS[name]) <= 2


@pytest.mark.parametrize("text, formula", [
    ("The lithium lanthanum zirconate pellet", "Li7La3Zr2O12"),
    ("Lithium-iron-phosphate cathodes", "LiFePO4"),
    ("lithium aluminium titanium phosphate", "Li1.3Ti1.7Al0.3(PO4)3"),
    ("lithium phosphorous oxynitride films", "Li2.9PN0.46O3.3"),
    ("a lithium sulphide cathode", "Li2S"),
    ("Na-β″-Al2O3 tubes", "NaAl5O8"),
    ("sodium beta-alumina tubes", "NaAl11O17"),
    ("tantalum-doped lithium lanthanum zirconate", "Ta-doped Li7La3Zr2O12"),
    ("lithium lanthanum zirconium tantalum oxide", "Li6.4La3Zr1.4Ta0.6O12"),
])
def test_a_name_in_any_spelling(text, formula):
    assert formulas(text) == [formula]


@pytest.mark.parametrize("text", [
    "lithium argyrodites", "lithium thiophosphate glasses", "lithium thiophosphates", "sodium sulfide superionic conductors",
    "lithium nickel manganese cobalt oxide", "Prussian blue analogues", "indium tin oxide", "lithium metal oxides",
    "lithium niobate-coated particles", "lithium iron phosphate fluoride", "silicon carbide", "made from inexpensive sodium carbonate",
])
def test_a_class_a_precursor_or_a_longer_name_has_no_formula(text):
    assert formulas(text) == []


@pytest.mark.parametrize("text, expected", [
    ("lithium titanate (Li4Ti5O12)", ["Li4Ti5O12"]),
    ("Li4Ti5O12 (lithium titanate)", ["Li4Ti5O12"]),
    ("Li3Ta3O4Cl10, a solid-state lithium tantalum oxychloride", ["Li3Ta3Cl10O4"]),
    ("Ta-doped lithium lanthanum zirconate garnet, Li6.4La3Zr1.4Ta0.6O12", ["Li6.4La3Zr1.4Ta0.6O12"]),
])
def test_the_formula_beside_a_name_is_the_one_kept(text, expected):
    assert formulas(text) == expected


def test_the_paper_says_what_its_names_stand_for():
    paper = Abbreviations.from_texts(["Lithium scandium phosphate (Li3Sc2(PO4)3) and lithium lanthanum zirconate (Li6.25Al0.25La3Zr2O12) were sintered."])
    assert formulas("The lithium scandium phosphate pellet", paper) == ["Li3Sc2(PO4)3"]
    assert formulas("The lithium lanthanum zirconate pellet", paper) == ["Li6.25La3Zr2Al0.25O12"]
    assert formulas("The lithium scandium phosphate pellet") == []


def test_a_label_told_by_a_formula_is_not_told_by_a_name():
    paper = Abbreviations.from_texts(["lithium lanthanum zirconate (LLZ-T6)", "Li6.4La3Zr1.4Ta0.6O12 (LLZ-T6)"])
    assert formulas("The LLZ-T6 pellet", paper) == ["Li6.4La3Zr1.4Ta0.6O12"]


@pytest.mark.parametrize("sentence, prop, expected", [
    ("The lithium lanthanum zirconate pellet exhibits an ionic conductivity of 0.5 mS/cm.", "Ionic_Conductivity", {"0.0005 S/cm": ("Li7La3Zr2O12",)}),
    ("The Li+ diffusion coefficient in graphite is 1.0 × 10−10 cm2/s.", "Diffusion_Coefficient", {"1e-10 cm**2/s": ("C",)}),
    ("The 2 M ZnSO4 electrolyte shows an ionic conductivity of 54 mS/cm.", "Ionic_Conductivity", {"0.054 S/cm": ("NONE",)}),
    ("An AlCl3/1-ethyl- 3-methylimidazolium chloride ([EMIM]Cl) mixture with an ionic conductivity of 10 mS/cm is used.", "Ionic_Conductivity",
     {"0.01 S/cm": ("NONE",)}),
    ("Li7La3Zr2O12 has an ionic conductivity of 0.5 mS/cm, lower than that of liquid electrolytes (10 mS/cm).", "Ionic_Conductivity",
     {"0.0005 S/cm": ("Li7La3Zr2O12",), "0.01 S/cm": ("NONE",)}),
    ("Na2B11H13 has an ionic conductivity of 1 mS/cm at 100 °C, close to that of liquids and the solid-state electrolyte Na-β-Al2O3.",
     "Ionic_Conductivity", {"0.001 S/cm": ("Na2B11H13",)}),
])
def test_what_a_value_is_tied_to(sentence, prop, expected):
    assert given(sentence, prop) == expected


@pytest.mark.parametrize("sentence, value, liquid", [
    ("1 M LiPF6 in EC/DMC exhibits an ionic conductivity of 10.7 mS/cm.", "10.7 mS/cm", "1 M LiPF6 in EC/DMC"),
    ("The conductivity of 1.0 mol L−1 LiTFSI in DOL/DME (1:1 v/v) is 12 mS/cm.", "12 mS/cm", "1.0 mol L−1 LiTFSI in DOL/DME (1:1 v/v)"),
    ("An ionic conductivity of 9.3 mS cm−1 for the [EMIM][TFSI] ionic liquid was reported.", "9.3 mS cm−1", "[EMIM][TFSI]"),
    # a word cut at the end of a line, and two salts
    ("An AlCl3/1-ethyl- 3-methylimidazolium chloride ([EMIM]Cl) mixture with an ionic conductivity of 10 mS/cm is used.", "10 mS/cm",
     "AlCl3/1-ethyl- 3-methylimidazolium chloride ([EMIM]Cl)"),
    ("The mixture of 32 m KAc and 8 m LiAc has an ionic conductivity of 5.3 mS/cm.", "5.3 mS/cm", "32 m KAc and 8 m LiAc"),
    ("The 6 M KOH solution reaches 0.6 S/cm.", "0.6 S/cm", "6 M KOH solution"),
    ("Water-in-salt electrolytes such as 21 m LiTFSI have a conductivity of 8 mS/cm.", "8 mS/cm", "21 m LiTFSI"),
    ("Lithium hexafluorophosphate in ethylene carbonate has 11 mS/cm.", "11 mS/cm", "Lithium hexafluorophosphate in ethylene carbonate"),
    ("The conductivity of organic liquid electrolytes is 10 mS/cm.", "10 mS/cm", "organic liquid electrolytes"),
    # a polymer, another sample, two liquids at once, what is only compared with: no name rather than a wrong one
    ("The PEO-LiTFSI electrolyte reaches 1.1 mS/cm.", "1.1 mS/cm", ""),
    ("The sample SN5 soaked in 1 M LiPF6 in EC/DMC has 1.1 mS/cm.", "1.1 mS/cm", ""),
    ("1 M LiPF6 in EC and 1 M LiClO4 in PC have 2.9 and 1.9 mS/cm, respectively.", "1.9 mS/cm", ""),
    ("Compared with liquid electrolytes, the sample SN5 has 1.1 mS/cm.", "1.1 mS/cm", ""),
])
def test_the_name_of_a_liquid_electrolyte(sentence, value, liquid):
    assert no_formula(sentence, value) == (f"no formula: {liquid}" if liquid else "no formula")


@pytest.mark.parametrize("sentence, number", [
    ("The diffusion coefficient of Na+ in FeS2 in the ether-based electrolyte is 2.66 × 10−8 cm2 s−1.", "2.66"),
    ("The 3D LATP without liquid electrolyte exhibits an ionic conductivity of 0.385 mS/cm.", "0.385"),
    ("It surpasses liquid electrolytes (12 mS/cm in lithium germanium thiophosphate Li10GeP2S12).", "12"),
])
def test_an_electrode_or_a_solid_keeps_its_value(sentence, number):
    at = sentence.index(number)
    assert not liquids.subject(sentence, (at, at + len(number)), ChemistryEngine.find_materials(sentence))


def test_electrodes_and_salts_named_in_words_are_no_solid_electrolytes():
    unknown = {name for name in [*names.CATHODES, *names.ANODES, *names.SALTS] if not material_scope(
        names.COMPOUNDS[name], ChemistryEngine.find_materials(f"diffusion in {name}")[0]["elements"], "", None, ELECTROLYTE)}
    # BiF3 conducts F−, and TiO2 is a filler: a value is never tied to it (chemistry.INERT)
    assert unknown <= {"bismuth fluoride", "copper fluoride", "titanium dioxide", "zinc manganate", "zinc manganese oxide"}
    assert not material_scope("LiFePO4", None, "", None, CATHODE)
    assert not material_scope("Li4Ti5O12", None, "", None, ANODE)


def test_an_older_database_gets_the_names_too(tmp_path):
    path = tmp_path / "unassigned_values.csv"
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(["paper_id", "title", "category", "property_name", "raw_value", "sentence"])
        out.writerow(["a.pdf", "A", "TRANSPORT", "Ionic_Conductivity", "10 mS/cm", "1 M LiPF6 in EC/DMC has 10 mS/cm."])
        out.writerow(["a.pdf", "A", "TRANSPORT", "Ionic_Conductivity", "2 mS/cm", "The sample SN5 has 2 mS/cm."])
    assert StrictExporter.name_no_formula(str(tmp_path))
    with open(path, encoding="utf-8-sig", newline="") as f:
        assert [row["material_formula"] for row in csv.DictReader(f)] == ["no formula: 1 M LiPF6 in EC/DMC", "no formula"]
