"""The materials a sentence names beside a value that is not theirs. The sentences are those of real papers."""
import unittest

from mme.extraction.bystanders import is_table_text
from mme.extraction.extractor import ExtractorEngine


def values(sentence, prop="Ionic_Conductivity"):
    """[(the value, its material)] of a paragraph."""
    block = {"type": "Text", "text": sentence, "page": 1, "section": "Results"}
    found = ExtractorEngine.extract_all([block])["ELECTROCHEMICAL"][prop]
    return [(float(f.normalized_value.split()[0]), f.material_formula) for f in found]


class NotTheirs(unittest.TestCase):
    def check(self, sentence, *expected, prop="Ionic_Conductivity"):
        self.assertEqual(values(sentence, prop), list(expected), sentence)

    def test_a_composite_with_a_polymer(self):
        self.check("Yang et al. showed that LLZO nanowires in PAN/LiClO4 composite polymer electrolytes reached "
                   "1.31 × 10−4 S cm−1 at 20 °C.", (1.31e-4, "NONE"))
        self.check("A hybrid solid electrolyte based on NASICON and PVDF reached an ionic conductivity of 0.2 mS/cm.",
                   (2e-4, "NONE"))
        self.check("The LLZO pellet has an ionic conductivity of 0.3 mS/cm at 25 °C.", (3e-4, "Li7La3Zr2O12"))

    def test_the_ceramic_a_polymer_is_compared_with(self):
        self.check("The conductivity of Li7La3Zr2O12 is 0.3 mS/cm, whereas PEO-based electrolytes stay below it.",
                   (3e-4, "Li7La3Zr2O12"))

    def test_a_class_of_materials(self):
        self.check("Oxides demonstrate ionic conductivity up to 10−3 S cm−1, but they are incompatible with cathode "
                   "materials (e.g., Na3V2(PO4)3).", (1e-3, "NONE"))
        self.check("The garnet Li7La3Zr2O12 shows an ionic conductivity of 0.3 mS/cm.", (3e-4, "Li7La3Zr2O12"))

    def test_the_examples_of_a_class(self):
        self.check("Plenty of halide SSEs with high ionic conductivity up to 10−2 S cm−1 have been developed, such as "
                   "Li3YCl6, Li3InCl6 and Li2ZrCl6.", (1e-2, "NONE"))

    def test_the_other_side_of_a_comparison(self):
        self.check("The ionic conductivity achieved in Li3OCl was still far inferior to that from the LGPS family "
                   "(0.85 vs. 10 mS/cm).", (8.5e-4, "Li3ClO"), (1e-2, "NONE"))

    def test_two_methods_on_one_material_are_not_two_things(self):
        found = values("In the case of Li6PS5Cl, the AIMD simulation generated an activation energy bigger than that of "
                       "the CI-NEB result (0.52 vs. 0.45 eV).", "Activation_Energy")
        self.assertIn((0.45, "Li6PS5Cl"), found)

    def test_the_sample_once_changed(self):
        self.check("Introducing a small amount of doping in Li2Ta2SiO8 creates new pathways and lowers the activation "
                   "barriers from 0.562 eV to 0.352 eV.", (0.562, "Li2Ta2SiO8"), (0.352, "NONE"), prop="Activation_Energy")

    def test_a_sample_annealed_is_the_same_compound(self):
        self.check("The conductivity of a ball-milled Na2ZrCl6 sample dropped from 1.8 × 10−5 S cm−1 to 6.9 × 10−8 S cm−1 "
                   "after a 12 h annealing step.", (1.8e-5, "Na2ZrCl6"), (6.9e-8, "Na2ZrCl6"))

    def test_these_glasses_are_the_one_just_named(self):
        self.check("Li2O-B2O3-P2O5 has also been studied, even though these glasses present an ionic conductivity of "
                   "10−7 S cm−1.", (1e-7, "Li2O-B2O3-P2O5"))

    def test_the_salt_of_a_solution(self):
        self.check("LiPF6 in carbonate solvents reaches an ionic conductivity of 12 mS/cm.", (1.2e-2, "NONE"))

    def test_the_parts_of_a_solid_solution(self):
        self.check("An improvement of the ionic conductivity up to 10−5 S/cm was found in solid solutions of Li4SiO4 and "
                   "Li5GaSi2O8.", (1e-5, "NONE"))

    def test_the_elements_of_a_sample_are_no_compound(self):
        self.check("The CZr–Hf–Sc–Nb sample exhibited an ionic conductivity of 2.7 × 10−4 S/cm.", (2.7e-4, "NONE"))

    def test_a_label_that_is_no_formula_has_its_own_value(self):
        self.check("The migration energy in LATP is 0.25 eV, in LATPY0.1 is 0.27 eV and in XLTP is 0.36 eV.",
                   (0.25, "Li1.3Ti1.7Al0.3(PO4)3"), (0.27, "NONE"), (0.36, "NONE"), prop="Activation_Energy")

    def test_a_vacancy_is_no_compound(self):
        self.check("For VCr, an S vacancy leaves the migration barrier at 0.38 eV.", (0.38, "NONE"),
                   prop="Activation_Energy")

    def test_the_mass_of_a_capacity(self):
        self.check("Bilayers exhibit an ionic conductivity of 0.5 mS cm−1 and capacities of 160.1 mAh g−1 LFP.",
                   (5e-4, "NONE"))

    def test_the_next_sentence(self):
        self.check("Impedance reveals an activation energy of 0.34 eV up to 150 C. Unlike garnets, it shows no trace of "
                   "Li2CO3 at all.", (0.34, "NONE"), prop="Activation_Energy")

    def test_numbers_that_are_no_result(self):
        self.check("The MAEs in activation energies are 15 meV for Li7La3Zr2O12.", prop="Activation_Energy")
        self.check("The model underestimates the migration barriers of Li7La3Zr2O12 by approximately 0.24 and 0.17 eV.",
                   prop="Activation_Energy")
        self.check("For Li7La3Zr2O12 the conductivity follows an Arrhenius law with a pre-exponential factor of 3.5 S/cm.")

    def test_two_materials_paired_with_their_values_keep_them(self):
        self.check("Whereas Na3PS4 and Na3PSe4 exhibit conductivity values of 0.46 × 10−3 and 0.10 × 10−3 S cm−1, "
                   "respectively, at RT.", (4.6e-4, "Na3PS4"), (1e-4, "Na3PSe4"))

    def test_what_gives_its_name_to_a_structure(self):
        self.check("The ionic conductivity is 4.8 × 10−9 S cm−1, which is higher than in monoclinic samples with "
                   "β-Fe2(SO4)3 structure.", (4.8e-9, "NONE"))

    def test_the_values_it_is_above(self):
        self.check("The ionic conductivity of the mixture increases and reaches 1.5×10−5 S cm−1 at 25 °C, above the "
                   "values of Na2ZnCl4.", (1.5e-5, "NONE"))

    def test_half_a_molecule_in_the_formula(self):
        self.check("Neutral molecules can be added, such as in LiBH4⋅1/2NH3, with a high ionic conductivity of "
                   "7 × 10−4 S cm−1 at 40 °C.", (7e-4, "NONE"))

    def test_a_formula_with_its_errors(self):
        self.check("Amorphous films with an activation energy of 0.58 eV have a chemical composition of "
                   "Li1.58±0.4Ge0.45P0.55O3.27±0.5.", (0.58, "NONE"), prop="Activation_Energy")

    def test_a_material_with_its_own_value(self):
        self.check("The barriers grow (the pristine one, Ea = 0.21 eV; Li6.25PS4O1.25Cl0.75, Ea = 0.27 eV).",
                   (0.21, "NONE"), (0.27, "Li6.25PS4Cl0.75O1.25"), prop="Activation_Energy")

    def test_a_list_of_which_one_name_is_read(self):
        self.check("The activation energies are 0.38 eV, 0.42 eV, and 0.28 eV for KB11H14, K-7-CB10H13, and "
                   "K-7,8-C2B9H12, respectively.", (0.38, "KB11H14"), (0.42, "NONE"), (0.28, "NONE"),
                   prop="Activation_Energy")


class TableText(unittest.TestCase):
    def test_cells_run_into_the_text(self):
        self.assertTrue(is_table_text("Material Ea c-Na3HS 298 0.01 Na2(BH4)(NH2) 42 590 0.003 Na7P3O11 43 535 0.003 "
                                      "Na6SbS5Cl 44 0.022 NASICON 45 302 0.1"))

    def test_a_sentence_with_many_values_is_a_sentence(self):
        self.assertFalse(is_table_text(
            "The values are reported for tetragonal LLZO, which range from 3.1 · 10−7 S · cm−1 (0.67 eV)31 and "
            "1.2 · 10−6 S · cm−1 (0.55 eV)32 to 2.3 · 10−5 S · cm−1 (0.41 eV)"))


if __name__ == "__main__":
    unittest.main()
