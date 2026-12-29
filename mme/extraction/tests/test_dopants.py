"""A value of a doped sample is not stored under the parent compound. The sentences are those of real papers."""
import unittest

from mme.extraction.chemistry import ChemistryEngine, doping
from mme.extraction.dopants import is_undoped, named_before
from mme.extraction.extractor import ExtractorEngine

LLZO, NZSP, NONE = "Li7La3Zr2O12", "Na3Zr2Si2PO12", "NONE"


def extract(sentence):
    block = {"type": "Text", "text": sentence, "page": 1, "section": "Results"}
    return ExtractorEngine.extract_all([block])


def materials(sentence, prop="Ionic_Conductivity"):
    """The material of each value of a paragraph, in its order."""
    return [f.material_formula for f in extract(sentence)["ELECTROCHEMICAL"][prop]]


class Case(unittest.TestCase):
    def sigma(self, sentence, *expected):
        self.assertEqual(materials(sentence), list(expected), sentence)

    def energy(self, sentence, *expected):
        self.assertEqual(materials(sentence, "Activation_Energy"), list(expected), sentence)


class InTheName(Case):
    """The dopant is written before the compound."""

    def test_an_element_by_its_symbol_its_charge_or_its_name(self):
        self.sigma("Ta5+-doped LLZO reaches an ionic conductivity of 1 mS cm−1.", f"Ta-doped {LLZO}")
        self.sigma("Similarly, tantalum-doped LLZO showed an ionic conductivity of 10−3 S cm−1.", f"Ta-doped {LLZO}")
        self.sigma("For instance, tungsten (W) doping in Na3SbS4 has been shown to induce a phase transition, resulting in an "
                   "enhanced ionic conductivity of 3.2 × 10−2 S cm−1", "W-doped Na3SbS4")

    def test_words_between_the_dopant_and_the_name(self):
        self.sigma("For example, the Ca2+-doped cubic Na3PS4 exhibits a maximum conductivity of ~1 mS cm–1 at 25 °C.",
                   "Ca-doped Na3PS4")
        self.sigma("They synthesized Al and Mg co-doped garnet-type LLZO electrolytes via a sol-gel route, achieving an ionic "
                   "conductivity of 4.7 × 10−4 S cm−1.", f"Al-Mg-doped {LLZO}")

    def test_several_dopants_in_one_sample(self):
        self.sigma("The Nb─Gd─In tri-doped LLZO materials show a very good ionic conductivity of 1 mS cm−1 at RT.",
                   f"Nb-Gd-In-doped {LLZO}")
        self.sigma("BiGa-LLZO shows an ionic conductivity of 0.1 mS/cm.", f"Bi-Ga-doped {LLZO}")

    def test_a_compound_put_in(self):
        self.sigma("The study found that 1.5 wt% MoO3-doped LATP achieved the highest ionic conductivity of 3.62×10−4 S/cm, "
                   "a 13-fold improvement over pristine LATP (2.81×10−5 S/cm).",
                   "MoO3-doped Li1.3Ti1.7Al0.3(PO4)3", "Li1.3Ti1.7Al0.3(PO4)3")
        self.assertEqual(doping("NbCl5-doped Li6PS5I")[0], ("Cl", "Nb"))

    def test_the_undoped_compound_keeps_its_name(self):
        self.sigma("The ionic conductivity of undoped LLZO is 7.34 × 10−6 S cm−1.", LLZO)
        self.assertTrue(is_undoped("compared with the pristine "))
        self.assertFalse(is_undoped("compared with the Al-doped "))

    def test_what_is_no_dopant(self):
        for before in ("In doped ", "A group V doped ", "non-Al3+ doped "):
            self.assertIsNone(named_before(before), before)
        self.sigma("The Cl-doped silicon-based superionic conductor (Li9.54Si1.74P1.44S11.7Cl0.3) has an ionic conductivity of "
                   "25 mS cm−1.", "Li9.54Si1.74P1.44S11.7Cl0.3")


class AfterTheName(Case):
    def test_doped_with(self):
        self.sigma("Dai reported that the total ionic conductivity of LATP doped with 3 wt% LiBF4 reached 8.5 × 10−4 S cm−1.",
                   "LiBF4-doped Li1.3Ti1.7Al0.3(PO4)3")
        self.sigma("The ionic conductivity of co-doped Na3Zr2Si2PO12 with Sc3+ and Yb3+ was measured to be 1.51 × 10−3 S cm−1.",
                   f"Sc-Yb-doped {NZSP}")

    def test_amounts_between_the_dopants(self):
        self.energy("The lowest activation energy was 0.23 eV for the tri-doped LLZO with 0.1 mol Rb, 0.2 mol Ga, and 0.6 mol Nb.",
                    f"Rb-Ga-Nb-doped {LLZO}")

    def test_a_swap_puts_in_what_comes_second(self):
        self.sigma("Recently, Li et al. reported that substitution of Zr by Y in the LiZr2(PO4)3 can further enhance the Li+ "
                   "conductivity up to 1.4 × 10−4 S cm−1.", "Y-doped LiZr2(PO4)3")
        self.sigma("Xie et al. found that substitution of 5% of Ca2+ for Zr4+ in the LiZr2(PO4)3 resulted in a Li+ conductivity of "
                   "1.2 × 10−4 S cm−1.", "Ca-doped LiZr2(PO4)3")


class AsWhatWasDone(Case):
    def test_through_doping(self):
        self.sigma("In this work, the lithium-ion conductivity of LLZO at room temperature is improved to 1.46 mS/cm through "
                   "Ga-doping, and the origin of high lithium-ion conductivity is expounded.", f"Ga-doped {LLZO}")
        self.sigma("Wang et al. doped Cu in NZSP and achieve the high ionic conductivity of 1.42 × 10−3 S cm−1.", f"Cu-doped {NZSP}")
        self.sigma("The doping of Nb in LLZO ceramics not only shortens the holding time, but also improves the ionic conductivity "
                   "(up to 10−4 S cm−1), which is higher than that of the pure LLZO ceramics (1.09 × 10−6 S cm−1).",
                   f"Nb-doped {LLZO}", LLZO)

    def test_a_change_starts_from_the_parent(self):
        self.sigma("Moreover, Zr doping could increase the ionic conductivity of polycrystalline LiCoO2 from 4.8 × 10−8 S cm−1 to "
                   "5.7 × 10−8 S cm−1.", "LiCoO2", "Zr-doped LiCoO2")
        self.energy("Substituting Ce in Ce0.9Pr0.1O2-δ with lanthanum decreases the activation energy of conductivity from "
                    "EA ≈ 1 eV to EA ≈ 0.75 eV.", "Ce0.9Pr0.1O2-δ", "La-doped Ce0.9Pr0.1O2-δ")

    def test_a_doping_that_does_not_say_with_what_leaves_no_material(self):
        self.sigma("The ionic conductivity of codoped LLZO is 8.24 × 10−4 S cm−1.", NONE)
        self.sigma("When suitably doped, Li7La3Zr2O12 achieves an ionic conductivity of 10−3 S cm−1.", NONE)
        self.sigma("Al- or Ta-doped LLZO shows an ionic conductivity of 1 mS/cm.", NONE)


class TheParentsOwnValue(Case):
    """A value of the undoped compound, in a sentence that speaks of doping too."""

    def test_named_right_beside_the_value(self):
        self.sigma("Sb doping increased the sodium-ion conductivity (NZSbSP: 1.81 mS cm−1, NZSP: 1.0 mS cm−1).", NONE, NZSP)
        self.sigma("The ionic conductivity of MoO3 is only 0.015 S cm−1, verifying the improved conductivity after doping MoO3 "
                   "with V.", "MoO3")

    def test_before_and_after(self):
        self.energy("An increase in activation energy was reported for Li6.75La3Zr1.75Ta0.25O12 (Ea = 0.22 eV) when doped with Al "
                    "(Ea = 0.30 eV) and Ga (Ea = 0.27 eV).", "Li6.75La3Zr1.75Ta0.25O12", NONE, "Ga-doped Li6.75La3Zr1.75Ta0.25O12")

    def test_what_it_was_before_the_doping(self):
        self.energy("As we can see, thanks to K+ doping, the migration energy barrier (Em) of Na+ in K+ doped Na3V2(PO4)2F3 was reduced "
                    "from 0.85 eV to 0.75 eV.", "Na3V2P2O8F3", "K-doped Na3V2P2O8F3")
        found = materials("Our results indicate that Y doping slightly decreases oxygen conductivity from BaZr0.2Co0.4Fe0.4O3 to BCFZY0.1 "
                          "with values of 337 mS/cm and 203 mS/cm at 500 °C, respectively.")
        self.assertEqual(found[0], "BaZr0.2Fe0.4Co0.4O3")
        self.assertNotEqual(found[1], "BaZr0.2Fe0.4Co0.4O3")

    def test_said_of_the_compound_a_doping_is_tried_on(self):
        self.sigma("For instance, we test the effectiveness of an aliovalent doping strategy on Li2Ta2SiO8, whose lowest-energy structure "
                   "with a novel framework exhibits low ionic conductivity (0.0004 mS cm−1) at 300 K.", "Li2Ta2SiO8")
        self.sigma("LLZO exhibits two phases with strikingly different ionic conductivities: a cubic phase (c-LLZO) that is adopted at high "
                   "temperature (> 600 K) or stabilized by doping with σ ≈10−4 S cm−1, and a tetragonal (t-LLZO) phase with σ ≈10−6 S cm−1 "
                   "that is favoured in the pure system at ambient temperature.", NONE, LLZO)

    def test_what_it_has_of_itself(self):
        self.sigma("Using multiheteroatom doping, Pu et al. enhanced their electrochemical performance (the inherent "
                   "conductivity is only 10−9 S cm−1 for LTO).", "Li4Ti5O12")

    def test_an_author_is_no_dopant(self):
        self.sigma("In 2022, Li introduced LLZO into Nafion, obtaining a conductivity of 0.2 mS cm−1.", LLZO)

    def test_in_brackets_after_another_thing(self):
        self.sigma("BASE (TiO2-doped) 300 mS cm−1, BASE + YSZ 160 mS cm−1.", "Y0.148Zr0.852O1.926", "Y0.148Zr0.852O1.926")
        self.sigma("LLZO (Ta-doped) reaches 0.8 mS cm−1.", f"Ta-doped {LLZO}")

    def test_another_sentence_run_on_by_a_citation(self):
        self.sigma("Research turns to doped solid alternatives, particularly Li7La3Zr2O12 (LLZO) with garnet-type structure.1−3 "
                   "LLZO solid-state systems hold promise, with a high Li-ion conductivity of up to 1 mS cm−1.", LLZO)

    def test_units_and_groups_are_no_dopants(self):
        self.sigma("Inaguma et al. developed Li0.33La0.56TiO3 by means of aliovalent substitution of both metal ions, thus "
                   "reporting high bulk Li-ion conductivities of 10-3 S cm-1.", "Li0.33La0.56TiO3")
        self.sigma("Substituting cold-pressed Li6PS5Cl with 80 ◦C sintered Li6PS5Cl gave the higher ionic conductivity of the "
                   "sintered pellet (0.96 mS cm−1).", "Li6PS5Cl")

    def test_a_substituted_compound_written_out_is_itself(self):
        self.sigma("The haloanion substitution makes the ionic conductivity of Li3Y(Br3Cl3) reach up to 7.2 mS cm−1.", "Li3YBr3Cl3")
        self.sigma("The Ge substitution (Li6.6P0.4Ge0.6S5I) enables an extremely high ionic conductivity of 18.4 mS cm−1.",
                   "Li6.6Ge0.6P0.4S5I")


class ItsOwnFormula(Case):
    """The composition of the doped sample, when the sentence writes it."""

    def test_in_brackets_or_right_after_the_name(self):
        self.sigma("A mechanochemical synthesis of Fe3+-substituted Li2ZrCl6 (Li2.25Zr0.75Fe0.25Cl6) provides a better ionic "
                   "conductivity of 0.98 mS cm−1.", "Li2.25Zr0.75Fe0.25Cl6")
        self.sigma("In contrast, scandium-substituted NASICON Na3.4Sc0.4Zr1.6(SiO4)2(PO4) exhibits an ionic conductivity of up to "
                   "4 × 10−3 S cm−1.", "Na3.4Zr1.6Sc0.4Si2PO12")
        self.sigma("This led to a co-doped LLZO composition (viz., Li6.2Al0.2Mg0.1La3Zr2O12), which exhibits a Li-ion "
                   "conductivity of 5 × 10−4 S/cm.", "Li6.2La3Mg0.1Zr2Al0.2O12")


class ListsInTheSameOrder(Case):
    def test_samples_and_values(self):
        self.energy("The Li+ migration barrier of pristine LiFePO4 is 0.572 eV, which decreases to 0.209 and 0.283 eV for Cl– and "
                    "F– doped samples, respectively.", "LiFePO4", "Cl-doped LiFePO4", "F-doped LiFePO4")
        self.energy("Ge4+- and Ti4+-doped LLZO exhibited smaller bottleneck sizes than undoped LLZO but lower activation energies "
                    "of 0.28 and 0.29 eV, respectively.", f"Ge-doped {LLZO}", f"Ti-doped {LLZO}")
        self.sigma("The highest conductivities were achieved with Ga and Fe doped LLZO at 1.30 × 10−3 S cm−1 and 1.12 × 10−3 S "
                   "cm−1, respectively.", f"Ga-doped {LLZO}", f"Fe-doped {LLZO}")

    def test_as_many_dopants_as_values(self):
        self.energy("The migration energy barrier of Mn/Ti/V doped LiFePO4 is 0.39 eV, 0.28 eV and 0.17 eV respectively, while that "
                    "of LiFePO4 without doping is 0.45 eV.", "Mn-doped LiFePO4", "Ti-doped LiFePO4", "V-doped LiFePO4", "LiFePO4")

    def test_two_dopants_in_each(self):
        self.sigma("Our work is the first to report Yb/Sc and Ce/Sc co-doping in NZSP, achieving ionic conductivities of 1.6 and "
                   "2.4 mS cm−1, respectively.", f"Yb-Sc-doped {NZSP}", f"Ce-Sc-doped {NZSP}")


class InATable(unittest.TestCase):
    def table(self, caption):
        block = {"type": "Table", "table_number": "3", "caption": caption, "page": 1, "section": "Results",
                 "headers": ["No.", "σ tot (S cm-1)"], "material_column": "NONE",
                 "rows": [{"No.": "1", "σ tot (S cm-1)": "8.0 × 10-4"}, {"No.": "2", "σ tot (S cm-1)": "6.6 × 10-4"}],
                 "text": "No. σ tot (S cm-1) 1 8.0 × 10-4 2 6.6 × 10-4"}
        return [f.material_formula for f in ExtractorEngine.extract_all([block])["ELECTROCHEMICAL"].get("Ionic_Conductivity", ())]

    def test_a_caption_that_lists_several_samples_names_none_of_its_rows(self):
        self.assertEqual(self.table("Bulk ionic conductivities for Al3+-, Nb5+-, Ta5+- and W6+-substituted LLZO"), [NONE, NONE])
        self.assertEqual(self.table("Bulk ionic conductivities of W6+-substituted LLZO"), [f"W-doped {LLZO}"] * 2)


class WhatItBecomes(Case):
    def test_a_doped_sample_is_a_material_of_its_own(self):
        found = extract("The ionic conductivity of LLZO is improved to 1.46 mS/cm through Ga-doping, from 0.1 mS/cm for LLZO.")
        names = {m.normalized_formula: m for m in found["materials"]}
        self.assertIn(f"Ga-doped {LLZO}", names)
        value = found["ELECTROCHEMICAL"]["Ionic_Conductivity"][0]
        self.assertEqual(value.material_id, names[f"Ga-doped {LLZO}"].material_id)

    def test_a_doped_name_keeps_the_parents_composition(self):
        found, = ChemistryEngine.find_materials("Ga-doped garnet-type LLZO")
        self.assertEqual((found["formula"], found["parent"], found["dopants"]), (f"Ga-doped {LLZO}", LLZO, ["Ga"]))
        self.assertEqual(found["elements"], {"Li": 7, "La": 3, "Zr": 2, "O": 12})

    def test_a_dopant_the_formula_holds_already_names_the_compound_itself(self):
        found, = ChemistryEngine.find_materials("Al-doped LATP")
        self.assertEqual(found["formula"], "Li1.3Ti1.7Al0.3(PO4)3")
