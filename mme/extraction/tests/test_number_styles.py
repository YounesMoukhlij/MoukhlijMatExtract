"""The ways papers write a number and its unit (quantities.py, normalizer.py): errors in brackets, powers with decimals,
resistivities, and the units of diffusion other than cm2/s."""
import pytest

from mme.extraction import quantities
from mme.extraction.extractor import ExtractorEngine
from mme.extraction.normalizer import DataNormalizer
from mme.extraction.tests.test_extraction import extract


def read(sentence):
    return [(q.prop, float(DataNormalizer.normalize(q.raw, q.kind).split(" ")[0])) for q in quantities.find(sentence)]


@pytest.mark.parametrize("sentence, prop, value", [
    ("The activation energy of Li3PS4 is 0.34(5) eV.", "Activation_Energy", 0.34),
    ("The activation energy of Li3PS4 is 10.89(4) kJ mol−1.", "Activation_Energy", 0.1129),
    ("Li7La3Zr2O12 has an ionic conductivity of 3.1(2) × 10−4 S cm−1.", "Ionic_Conductivity", 3.1e-4),
    ("LLZTO reaches a conductivity of 7.25 ∙10-4 S/cm at 25 °C.", "Ionic_Conductivity", 7.25e-4),
    ("The ionic conductivity of LAGP reaches 4,2∙10-4 S/cm at room temperature.", "Ionic_Conductivity", 4.2e-4),
    ("The activation energy of Li3PS4 is 0,34 eV.", "Activation_Energy", 0.34),
    ("It has a partial electronic conductivity of 5 (1) × 10−10 S cm−1.", "Electronic_Conductivity", 5e-10),
    ("The conductivity of Li3PS4 is (4.25 ± 0.15) × 10−5 S cm−1.", "Ionic_Conductivity", 4.25e-5),
    ("The conductivity of LiFePO4 amounts to 1.2(1)·10−10 S cm−1.", "Ionic_Conductivity", 1.2e-10),
    ("The ionic conductivity of Li3PS4 is 10^−3.4 S/cm.", "Ionic_Conductivity", 10 ** -3.4),
    ("The ionic conductivity of Li3PS4 is 10−3.4 S/cm.", "Ionic_Conductivity", 10 ** -3.4),
    ("Li3PS4 has an ionic conductivity of 300 nS/cm.", "Ionic_Conductivity", 3e-7),
    ("The ionic resistivity of Li3PS4 is 2.5 kΩ cm.", "Ionic_Conductivity", 4e-4),
    ("The electronic resistivity of Li3PS4 is 5 × 10^9 Ω cm.", "Electronic_Conductivity", 2e-10),
    ("The diffusion coefficient of Li3PS4 is 2 × 10−6 mm2/s.", "Diffusion_Coefficient", 2e-8),
    ("The diffusion coefficient of Li3PS4 is 5 Å2/ns.", "Diffusion_Coefficient", 5e-7),
    ("The diffusion coefficient of Li3PS4 is 5 µm2 s−1.", "Diffusion_Coefficient", 5e-8),
])
def test_a_number_and_its_unit(sentence, prop, value):
    assert read(sentence) == [(prop, pytest.approx(value, rel=1e-3))]


def test_a_list_of_powers_with_decimals():
    values = [v for _, v in read("The diffusion coefficients ranged from 10−10.54 to 10−7.21 cm2 s−1.")]
    assert values == pytest.approx([10 ** -10.54, 10 ** -7.21], rel=1e-3)


def test_a_range_in_brackets_shares_its_power():
    values = [v for _, v in read("The conductivity of these sulfides can reach (1.6−2.0) × 10−4 S/cm.")]
    assert values == pytest.approx([1.6e-4, 2.0e-4])


@pytest.mark.parametrize("sentence", [
    "Sample, relative density (%), σ (× 10−4 S cm−1), Ea (eV)",  # the factor of a column
    "The ionic conductivity (x10-7 S/cm) 1.05 0.39 2.7",
    "The conductivity is 1.2 β × 10−3 S cm−1 at room temperature.",  # the number was not read whole
    "× 10−8 S cm−1 for ω-Li9InP4 at 298 K",
    "The thermal diffusivity of Li3PS4 is 0.5 mm2/s.",
    "The diffusion coefficient follows from a viscosity of 2 mm2/s.",
    "The spot covered 5 µm2/s of the film.",
    "D (10−2 Å2 s−1) of LiAlSiO4",
    "An area resistance of 25 Ω cm2 and an ionic resistivity of 30 Ω cm2.",
    "The resistivity of the copper foil is 2 × 10−6 Ω cm.",
    "It has a high electronic resistivity (>1014 Ω cm).",  # 10^14, its superscript lost
])
def test_what_is_no_value_of_an_ion_conductor(sentence):
    assert read(sentence) == []


def test_a_dash_with_a_small_unit_is_no_power():
    assert 10 ** -3.5 / 1000 not in [pytest.approx(v) for _, v in read("Conductivities of 10–3.5 mS/cm were found.")]


def test_the_sentence_is_not_cut_after_the_error():
    field, = extract("Li7La3Zr2O12 has an ionic conductivity of 3.1(2) × 10−4 S cm−1.")["ELECTROCHEMICAL"]["Ionic_Conductivity"]
    assert field.normalized_value == "0.00031 S/cm" and "3.1(2) × 10−4" in field.source_sentence


@pytest.mark.parametrize("cell, header, prop, value", [
    ("3.1(2) × 10−4", "σ (S/cm)", "Ionic_Conductivity", "0.00031 S/cm"),
    ("3.1(2)", "σ (mS/cm)", "Ionic_Conductivity", "0.0031 S/cm"),
    ("0.34(5)", "Ea (eV)", "Activation_Energy", "0.34 eV"),
    ("5.0", "D (Å2/ns)", "Diffusion_Coefficient", "5e-07 cm**2/s"),
    ("5.6 10-8", "σ(S cm-1)", "Ionic_Conductivity", "5.6e-08 S/cm"),  # the table lost the "×"
    ("4.61 10-5 703K", "σ (S cm−1)", "Ionic_Conductivity", "4.61e-05 S/cm"),
])
def test_table_cells(cell, header, prop, value):
    field = ExtractorEngine._extract_cell_value(cell, header, "ELECTROCHEMICAL", prop, "1", "Results", {"caption": "Table 1"})
    assert field.normalized_value == value and field.raw_value == cell


def test_two_rows_in_one_cell_are_no_power_and_no_value():
    """"0.20 0.21" beside "Li3InCl6 Li3ScCl6": two rows the PDF gave as one. Neither is the value of the row."""
    assert ExtractorEngine._extract_cell_value("0.20 0.21", "Ea (eV)", "ELECTROCHEMICAL", "Activation_Energy", "1", "Results",
                                               {"caption": "Table 1"}) is None
