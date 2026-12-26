# mme/classification/tests/test_families.py
"""The crystal families of the solid electrolytes, the cathodes and the anodes of solid-state batteries: named from
what the papers state, settled by a composition that leaves no doubt (mme.extraction.chemistry.structure_family) or by
a composition type (classify.prototype), checked against measured structures; a series of compositions by its end
members (Li3+xGexP1-xO4: Li3PO4 and Li4GeO4); a doped composition by its charge-balanced parent (Ce0.8Gd0.2O1.9:
CeO2, not the reduced Ce11O20)."""

import json
import unittest
from unittest import mock

from pymatgen.core import Composition

from mme.classification import materials_project as mp
from mme.classification.classify import FAMILY_USES, KNOWN_FAMILIES, NO_FAMILY, Material, classify_the_rest, prototype, structure_labels
from mme.classification.tests.test_materials_project import ENTRIES, REFERENCES, STRUCTURES, FakeLookup, entry, rock_salt
from mme.extraction.chemistry import ChemistryEngine


def amounts(formula):
    return {e.symbol: float(v) for e, v in Composition(formula).items()}


class FamilyTests(unittest.TestCase):
    def test_every_family_says_what_it_is_a_material_of(self):
        self.assertEqual(set(FAMILY_USES), set(KNOWN_FAMILIES))
        electrolytes = {f for f, uses in FAMILY_USES.items() if "electrolyte" in uses}
        self.assertTrue({"garnet", "NASICON", "LGPS-type", "Li3MX6-type", "beta-alumina", "Na3PS4-type"} <= electrolytes)
        self.assertIn("cathode", FAMILY_USES["Prussian blue analogue"])
        self.assertEqual(FAMILY_USES["Wadsley-Roth"], ("anode",))
        for name in KNOWN_FAMILIES:  # each is a reference family of the check, or a state
            self.assertTrue(name in mp.REFERENCES or name in ("amorphous", "glass-ceramic", "Prussian blue analogue",
                                                                "diamond"), name)

    def test_what_papers_call_them(self):
        for label, family in (("LGPS", "LGPS-type"), ("Li3InCl6-type", "Li3MX6-type"), ("β″-alumina", "beta-alumina"),
                              ("Na3PS4-type", "Na3PS4-type"), ("K2NiF4-type", "Ruddlesden-Popper"),
                              ("Ruddlesden–Popper", "Ruddlesden-Popper"), ("Prussian white", "Prussian blue analogue"),
                              ("Chevrel phase", "Chevrel"), ("Wadsley-Roth", "Wadsley-Roth"), ("anatase", "anatase"),
                              ("disordered rock-salt", "rock-salt"), ("Li-rich layered", "layered")):
            with self.subTest(label=label):
                self.assertEqual(structure_labels(label).types, (family,))

    def test_the_compositions_that_leave_no_doubt(self):
        for formula, family in (("NaAl11O17", "beta-alumina"), ("Na1.67Mg0.67Al10.33O17", "beta-alumina"),
                                ("La9.33Si6O26", "apatite"), ("Ca5(PO4)3F", "apatite"), ("La2Zr2O7", "pyrochlore"),
                                ("Gd2Ti2O7", "pyrochlore"), ("Ce0.8Gd0.2O1.9", "fluorite"), ("Zr0.85Y0.15O1.93", "fluorite"),
                                ("Er0.2Bi0.8O1.5", "fluorite"), ("TiNb2O7", "Wadsley-Roth"), ("Ti2Nb10O29", "Wadsley-Roth"),
                                ("Na3PS4", "Na3PS4-type"), ("Na2.88Sb0.88W0.12S4", "Na3PS4-type"), ("Mo6S8", "Chevrel"),
                                ("Cu2Mo6S8", "Chevrel"), ("LaF3", "tysonite"), ("Ce0.95Ca0.05F2.95", "tysonite"),
                                ("Ba0.75Sb0.25F2", "fluorite"), ("Na2MnFe(CN)6", "Prussian blue analogue"),
                                ("Li10GeP2S12", "LGPS-type"), ("Li7La3Zr2O12", "garnet"), ("LiCoO2", "layered")):
            with self.subTest(formula=formula):
                self.assertEqual(ChemistryEngine.structure_family(amounts(formula)), family)
        # ... and those that leave it open: other polymorphs, other structures of the same formula.
        for formula in ("La2Ti2O7", "Y2Zr2O7", "Bi4V2O11", "Nb2O5", "Na10SnP2S12", "Na11Sn2PS12", "MoS2", "PbSnF4",
                        "Li2CN2", "ZrO2", "Bi2O3", "Li3YCl6"):
            with self.subTest(formula=formula):
                self.assertIsNone(ChemistryEngine.structure_family(amounts(formula)))

    def test_a_lithium_halide_takes_its_family_from_its_composition_type(self):
        for formula in ("Li3YCl6", "Li3InCl6", "Li2ZrCl6", "Li3InCl4.8F1.2", "Li2.5Y0.5Zr0.5Cl6"):
            with self.subTest(formula=formula):
                self.assertEqual(prototype(amounts(formula)), "Li3MX6-type")
        self.assertEqual(prototype({"Cl": 6.0, "Li": "3-x", "Y": "1-x", "Zr": "x"}), "Li3MX6-type")  # at x = 0.25
        for formula in ("LiAlCl4", "Li2MgCl4", "Na3YCl6", "LiTaCl6", "Li3AlF6"):
            with self.subTest(formula=formula):
                self.assertIsNone(prototype(amounts(formula)))

    def test_a_perovskite_oxide_takes_its_family_from_its_composition_type(self):
        for formula in ("Li0.34La0.55TiO3", "La0.56TiO3", "La0.55TiO2.94", "Na0.25La0.25NbO3", "Li0.25La0.25NbO3",
                        "Na0.32La0.48ZrO2.9", "NaSrLaZr3O9", "Sr0.4375Li0.375Ta0.75Sn0.25O3", "Ba0.98Li0.02TiO2.99",
                        "BaSc0.7Sn0.3O3", "K0.5Na0.5NbO3", "K0.25Sr0.75SnO2.875", "Sr0.25Ca0.45La0.2TiO3", "SrTiO3"):
            with self.subTest(formula=formula):
                self.assertEqual(prototype(amounts(formula)), "perovskite")
        for series in ({"Li": "3x", "La": "0.6667-x", "Ti": 1.0, "O": 3.0},             # LLTO
                       {"Li": "0.33+x", "La": 0.56, "Ti": "1-x", "Ga": "x", "O": 3.0},
                       {"Sr": 0.4375, "Li": 0.375, "Nb": 0.75, "Sn": 0.25, "O": "3-δ"}):
            with self.subTest(series=series):
                self.assertEqual(prototype(series), "perovskite")
        # A columbite, tungsten bronzes, layered titanates and niobates, a pyrochlore, LiNbO3 and Li2TiO3 of their own
        # types, a fergusonite, a series read past its last member, a formula whose charges do not balance.
        for formula in ("CaNb2O6", "Ba0.5Sr0.5Nb2O6", "Ba6Nb9InO30", "Li2La2Ti3O10", "Sr3Li4Nb6O20", "SrLiNb2O6F",
                        "LiNbO3", "Li2TiO3", "LaNbO4", "Li1.5La0.1667TiO3", "Li0.66La0.56TiO3", "Sr0.1Ta0.1Ti0.9O3",
                        "La2Ti2O7", "Li7La3Zr2O12", "Li0.6La3Zr2Ga2O12", "ZrO2", "Na2ZrO3"):
            with self.subTest(formula=formula):
                self.assertNotEqual(prototype(amounts(formula)), "perovskite")
        self.assertIsNone(prototype({"Li": "open", "La": "open", "Ti": "open", "O": "open"}))

    def test_what_the_papers_state_comes_before_the_perovskite_composition(self):
        film = Material("BaSrTiO", amounts("Ba0.5Sr0.5TiO3"))
        film.add("web_output", "p1", "Ba0.5Sr0.5TiO3", "amorphous")
        film.classify()
        self.assertEqual(film.structure_type, "amorphous")

    def test_a_perovskite_by_its_composition_gives_its_family_to_no_other(self):
        found = [Material(f, amounts(f)) for f in ("Li0.34La0.55TiO3", "La0.56TiO3", "Li2La2Ti3O10", "YTiNbO6")]
        for m in found:
            m.add("web_output", "p1", m.key, "NONE")
            m.classify()
        found[0].structure_type_basis = "inferred: the family of its composition type (AMX2 oxide)"
        classify_the_rest(found)
        self.assertEqual([m.structure_type for m in found], ["perovskite", "perovskite", NO_FAMILY, NO_FAMILY])


class SeriesTests(unittest.TestCase):
    def test_the_end_members_of_a_series(self):
        variable, ends = mp.series_ends(json.dumps({"Li": "3+x", "Ge": "x", "P": "1-x", "O": 4.0}))
        self.assertEqual((variable, ends), ("x", [(0.0, {"Li": 3.0, "P": 1.0, "O": 4.0}),
                                                  (1.0, {"Li": 4.0, "Ge": 1.0, "O": 4.0})]))
        _, ends = mp.series_ends(json.dumps({"Cl": 6.0, "Li": "3-x", "Y": "1-x", "Zr": "x"}))
        self.assertEqual([e for _, e in ends], [{"Cl": 6.0, "Li": 3.0, "Y": 1.0}, {"Cl": 6.0, "Li": 2.0, "Zr": 1.0}])
        for none in ({"Li": "2+x", "Cl": 6.0, "Zr": 1.0},  # one end only
                     {"Li": "1-x", "Na": "x", "Cl": "1-y", "Br": "y"},  # two variables
                     {"Li": "open", "S": "open"}, {"Li": 1.0, "Cl": 1.0}):
            with self.subTest(none=none):
                self.assertIsNone(mp.series_ends(json.dumps(none)))

    @mock.patch.object(mp, "REFERENCES", REFERENCES)
    def test_a_series_is_of_the_family_both_its_end_members_are_of(self):
        structures = {"mp-CaO": rock_salt(4.81, "Ca", "O")}
        with mock.patch.dict(ENTRIES, {"CaO": [entry("mp-CaO", "Fm-3m")]}), mock.patch.dict(STRUCTURES, structures):
            rows = {row["material"]: row for row in mp.check([
                {"material": "Mg1-xCaxO", "material_key": "s1", "crystal_structure": NO_FAMILY,
                 "composition": json.dumps({"Mg": "1-x", "Ca": "x", "O": 1.0})},
                {"material": "Zn1-xMgxO", "material_key": "s2", "crystal_structure": NO_FAMILY,
                 "composition": json.dumps({"Zn": "1-x", "Mg": "x", "O": 1.0})}], FakeLookup())}
        both = rows["Mg1-xCaxO"]
        self.assertEqual((both["mp_family"], both["mp_check"]), ("rock-salt", mp.MP_ONLY))
        self.assertEqual(both["parent"], "MgO (x = 0) and CaO (x = 1)")
        self.assertEqual(both["mp_id"], "ref-MgO; mp-CaO")
        split = rows["Zn1-xMgxO"]  # wurtzite ZnO, rock-salt MgO
        self.assertEqual((split["mp_family"], split["mp_check"]), ("", mp.SERIES_SPLIT))
        self.assertIn("wurtzite (ZnO)", split["rivals"])

    def test_a_series_with_an_end_member_of_no_family_has_none(self):
        found = mp.Verdict(family="rock-salt")
        self.assertIsNone(mp.series_verdict("x", [(0.0, found, "MgO"), (1.0, mp.Verdict(why=mp.NO_ENTRY), "NiO")]))


class ChargeBalanceTests(unittest.TestCase):
    def test_a_dopant_of_another_charge_leaves_vacancies_its_parent_has_not(self):
        doped = mp.fractional("Ce0.8Gd0.2O1.9")
        system, merged = mp.hosts(doped)[0]
        self.assertEqual(system, "Ce-O")
        entries = [{"formula_pretty": "CeO2", "theoretical": False}, {"formula_pretty": "Ce11O20", "theoretical": False}]
        self.assertEqual(mp.nearest(merged, entries), "Ce11O20")  # by its composition alone: the reduced oxide
        self.assertEqual(mp.nearest(merged, entries, doped), "CeO2")  # balanced: Gd³⁺ in CeO2
        balanced = mp.balanced(doped, merged)
        self.assertAlmostEqual(balanced[0]["O"], 2.0)
        # the lithium vacancies of a Ta-doped garnet are made up by lithium
        llzto = mp.fractional("Li6.4La3Zr1.4Ta0.6O12")
        self.assertIn({"Li": 7.0, "La": 3.0, "Zr": 2.0, "O": 12.0},
                      [{k: round(v, 6) for k, v in b.items()} for b in mp.balanced(llzto, mp.hosts(llzto)[0][1])])
        self.assertEqual(mp.balanced({"Mg": 1.0, "O": 1.0}, {"Mg": 1.0, "O": 1.0}), [])  # nothing merged
        halide = mp.fractional("Li3InCl5.8F0.2")  # an anion merged into another: not balanced
        self.assertEqual(mp.balanced(halide, mp.hosts(halide)[0][1]), [])


if __name__ == "__main__":
    unittest.main()
