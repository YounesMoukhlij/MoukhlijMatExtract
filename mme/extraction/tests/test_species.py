"""The ion a value is of, when its sentence does not say, and what is no solid ion conductor at all."""
import pytest

from mme.extraction.scope import material_scope
from mme.extraction.species import mobile_species, plausibility


def ion(formula, sentence="It has an activation energy of 0.3 eV.", main_ion=None):
    return mobile_species("Activation_Energy", sentence, formula, main_ion, 5 if main_ion else 0)[0]


@pytest.mark.parametrize("formula, sentence, main_ion, expected", [
    # The paper writes Al3+ more often than Li+: it is the dopant all the same.
    ("Li1.3Ti1.7Al0.3(PO4)3", "It reaches 0.3 eV.", "Al3+", "Li+"),
    ("Li2.1Mg0.05Zr0.95Cl6", "Doping with Mg2+ gives an activation energy of 0.3 eV.", "Li+", "Li+"),
    ("Na3.2Ca0.1Hf1.9Si2PO12", "The Ca2+-doped NASICON showed an activation energy of 0.3 eV.", None, "Na+"),
    # ... unless it is said to move.
    ("Na3Zr2Si2PO12", "The barrier of Ca2+ migration is 0.98 eV.", "Na+", "Ca2+"),
    ("Li7La3Zr2O12", "The activation energy for the diffusion of Al3+ is 1.2 eV.", "Li+", "Al3+"),
    # Without a cation of one charge, a divalent one is a carrier.
    ("Mg0.5Zr2(PO4)3", "It reaches 0.3 eV.", "Mg2+", "Mg2+"),
])
def test_a_dopant_is_not_the_carrier(formula, sentence, main_ion, expected):
    assert ion(formula, sentence, main_ion) == expected


@pytest.mark.parametrize("formula, expected", [
    ("LaF3", "F-"), ("BaSnF4", "F-"), ("Ca0.05Ce0.95F2.95", "F-"), ("K0.04Pb0.96F1.96", "F-"), ("Li-doped LaF3", "F-"),
    ("Li3AlF6", "Li+"), ("LiYF4", "Li+"), ("Na3Li3Al2F12", "Li+"),
    ("Li0.05Ce0.712Gd0.178Cu0.01Bi0.05O1.801", "O2-"), ("Ca0.1Ce0.9O1.9", "O2-"), ("Sr0.1La0.9Mg0.2Ga0.8O2.85", "O2-"),
    ("Li7La3Zr2O12", "Li+"), ("Li0.17La0.61TiO3", "Li+"), ("MgZr4(PO4)6", "Mg2+"), ("NaAl11O17", "Na+"),
])
def test_the_ion_a_composition_tells(formula, expected):
    assert ion(formula) == expected


def test_a_fluoride_in_a_paper_on_lithium():
    assert ion("BaSnF4", main_ion="Li+") == "F-"
    assert ion("PbF2", "The barrier of Li+ on PbF2 is 0.3 eV.") == "Li+"


@pytest.mark.parametrize("formula", ["HF", "CF3", "BCF4", "SN2", "NH4Br", "H2S", "H2SO4", "C2H4O"])
def test_what_holds_no_metal_is_flagged(formula):
    assert "no metal" in material_scope(formula)
    assert "no metal" in material_scope("IO", '{"I": 1.0, "O": 1.0}')


@pytest.mark.parametrize("formula", ["HF", "LiF", "LiPF6", "LiCoO2", "H2O"])
def test_the_flag_reads_as_a_sentence(formula):
    """"check: it is a formula with no metal …", not "check: it is it holds …": the note follows "it is"."""
    note = material_scope(formula)
    assert note.split()[0] in ("a", "an")
    assert plausibility("Activation_Energy", 0.3, "Li+", material_note=note).startswith(f"check: it is {note}")


@pytest.mark.parametrize("formula", ["BN", "C3N4", "P2S5", "BPO4", "NH4H2PO4", "Li6PS5Cl", "LiBH4", "Li2B12H12", "SiO2"])
def test_a_solid_without_a_metal_is_not(formula):
    assert "no metal" not in material_scope(formula)
