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

    def test_what_a_sample_does_not_hold(self):
        self.check("The lowest activation energy (28.8 kJ mol−1) is detected for the x = 0.5 sample because of the optimum formation of "
                   "the argyrodite phase without residual LiBr.", (0.2985, "NONE"), prop="Activation_Energy")
        self.check("The activation energy of conduction (Ea) of the SCGZ with and without CuO was 74.93 kJ mol−1 and 72.34 kJ mol−1, "
                   "respectively.", (0.7766, "NONE"), (0.7498, "NONE"), prop="Activation_Energy")
        self.check("The new solid electrolytes showed a high ionic conductivity (0.3 mS cm-1 at 30 °C) and no H2S evolution in contact "
                   "with water.", (3e-4, "NONE"))

    def test_an_impurity(self):
        self.check("The LPSB solid electrolyte with minor LiBr impurity and a high ionic conductivity of 5.21 × 10−3 S cm−1 at room "
                   "temperature was obtained.", (5.21e-3, "NONE"))
        self.check("The conductivity is 0.84 mS/cm at room temperature, though it leads to impurity phases such as LiI.", (8.4e-4, "NONE"))
        # ... unless the value is said of it.
        self.check("The decrease can be attributed to LiNbO3 precipitates at the grain boundaries, which have a low Li-ion conductivity "
                   "of 10−11 S/cm.", (1e-11, "LiNbO3"))

    def test_what_a_compound_resembles(self):
        self.check("Drawing inspiration from the lithium-based ionic conductor Li10GeP2S12, a new sodium-based analogue, Na11Sn2PS12, has "
                   "been synthesized with a theoretical activation energy of 0.25 eV.", (0.25, "Na11Sn2PS12"), prop="Activation_Energy")
        self.check("Although it is isostructural with Li3InCl6 (1.49 × 10−3 S cm−1), the thermal treatment lowers it.",
                   (1.49e-3, "Li3InCl6"))

    def test_the_compound_in_whose_structure_an_ion_moves(self):
        self.check("In the Na2ZrCl6 structure, the most efficient channel has a migration barrier of 0.497 eV.", (0.497, "Na2ZrCl6"),
                   prop="Activation_Energy")

    def test_the_second_number_of_a_pair_is_of_what_it_is_compared_with(self):
        self.check("The Li2.65S0.35P0.65 phase also shows much higher ionic conductivity than the Li2.67S0.33P0.67 phase (0.78 vs "
                   "0.11 mS cm−1).", (7.8e-4, "Li2.65P0.65S0.35"), (1.1e-4, "Li2.67P0.67S0.33"))
        self.check("The conductivity of LAZTP is much higher than LATP (1.69 × 10−3 S cm−1 vs. 4.02 × 10−4 S cm−1).",
                   (1.69e-3, "NONE"), (4.02e-4, "Li1.3Ti1.7Al0.3(PO4)3"))
        self.check("The disordered model closely matches the measured ionic conductivity of the ball-milled NaTaCl6 sample "
                   "(2.5 mS cm−1 vs. 3.3 mS cm−1).", (2.5e-3, "NaTaCl6"), (3.3e-3, "NaTaCl6"))

    def test_the_label_of_the_other_value(self):
        self.check("The activation energy of NZLSP SSEs is 0.30 eV, lower than that of NZSP SSEs (0.36 eV).", (0.30, "NONE"),
                   (0.36, "Na3Zr2Si2PO12"), prop="Activation_Energy")
        self.check("The proton migration energy is notably lower than the pristine BSCF (Hopping: 0.52 eV), similar to that of CeO2 "
                   "(Hopping: 0.22 eV).", (0.52, "NONE"), (0.22, "CeO2"), prop="Activation_Energy")

    def test_polymers_named_as_a_class(self):
        self.check("Compared with sulfide, halide and polymer SSEs, the cubic garnet Li7La3Zr2O12 has a high ionic conductivity of "
                   "0.5 mS cm−1.", (5e-4, "Li7La3Zr2O12"))
        self.check("Sulfides, particularly Li10GeP2S12, have an ionic conductivity of 12 mS/cm, which surpasses that of oxide, halide, "
                   "and polymer-based electrolytes.", (0.012, "Li10GeP2S12"))
        self.check("The LLZTO ceramic has an ionic conductivity of 1.6 mS cm−1 at 25 °C. To replace it, the PPC and LLZTO were mixed.",
                   (1.6e-3, "Li6.4La3Zr1.4Ta0.6O12"))

    def test_a_halide_solid_electrolyte_is_no_hybrid_one(self):
        self.check("A Li2In1/3Sc1/3Cl4 HSE has a very high conductivity of 2 mS cm−1.", (2e-3, "Li2Sc0.3333In0.3333Cl4"))
        self.check("The HSE with Li6PS5Cl particles has a conductivity of 2 mS cm−1.", (2e-3, "NONE"))

    def test_the_solution_of_a_salt(self):
        self.check("V2O5 is faster in NaClO4/PC than in LiClO4/PC, due to the higher ionic conductivity of NaClO4/PC (8 mS cm−1).",
                   (8e-3, "NONE"))
        self.check("The conductivity of 1 M NaClO4 EC:PC (8 mS cm−1) is lower compared to the conductivity of 1 M Na2SO4 (92 mS cm−1).",
                   (8e-3, "NONE"), (9.2e-2, "Na2SO4"))

    def test_the_crucible_is_not_the_sample(self):
        self.check("The samples reached 0.65 mS cm−1, whereas those sintered in Al2O3 and ZrO2 crucibles formed other phases.",
                   (6.5e-4, "NONE"))

    def test_each_number_with_its_own_material(self):
        self.check("The local activation energies range between 0.21 (for tetragonal Na3PS4) to 0.15 eV (for cubic Na3PSe4).",
                   (0.15, "Na3PSe4"), prop="Activation_Energy")
        self.check("The conductivity goes from 0.46 mS cm−1 (for Li2ZrCl6) to 3.01 mS cm−1 (for Li1.3ZrN0.4Cl4.1).",
                   (4.6e-4, "Li2ZrCl6"), (3.01e-3, "Li1.3ZrN0.4Cl4.1"))

    def test_a_dopant_hung_on_the_formula(self):
        self.check("The optimized Na3Zr2Si2PO12-0.15Ga electrolyte exhibits a Na+ conductivity of 1.65 mS cm−1.",
                   (1.65e-3, "Ga-doped Na3Zr2Si2PO12"))
        self.check("The Na3Zr2Si2PO12-10 pellet has a conductivity of 1.65 mS cm−1.", (1.65e-3, "Na3Zr2Si2PO12"))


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
