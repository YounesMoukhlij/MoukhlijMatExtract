# Classification/tests/test_materials_project.py
"""The check of the classification against Materials Project (materials_project.py), offline: structures built here
with pymatgen stand for its entries. A material is given the family of its observed structure when that matches one
family's references, and none when it is doped, has no observed entry, is of another structure type, or has observed
polymorphs of several families; the check says how that stands beside the classification, in materials_project.csv
and in columns of all_materials.csv that a new classification keeps; the answers are cached."""

import csv
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pymatgen.core import Lattice, Structure

from Classification import materials_project as mp
from Classification.classify import NO_FAMILY


def cubic(group, a, species, coords):
    return Structure.from_spacegroup(group, Lattice.cubic(a), species, coords)


def rock_salt(a, m, x):
    return cubic("Fm-3m", a, [m, x], [[0, 0, 0], [0.5, 0.5, 0.5]])


def zinc_blende(a, m, x):
    return cubic("F-43m", a, [m, x], [[0, 0, 0], [0.25, 0.25, 0.25]])


def wurtzite(a, c, m, x):
    return Structure.from_spacegroup("P6_3mc", Lattice.hexagonal(a, c), [m, x], [[1 / 3, 2 / 3, 0], [1 / 3, 2 / 3, 0.382]])


def perovskite(a, big, small):
    return cubic("Pm-3m", a, [big, small, "O"], [[0, 0, 0], [0.5, 0.5, 0.5], [0.5, 0.5, 0]])


STRUCTURES = {
    # the references
    "ref-NaCl": rock_salt(5.64, "Na", "Cl"), "ref-MgO": rock_salt(4.21, "Mg", "O"),
    "ref-ZnS": zinc_blende(5.41, "Zn", "S"), "ref-ZnO": wurtzite(3.25, 5.21, "Zn", "O"),
    "ref-SrTiO3": perovskite(3.905, "Sr", "Ti"), "ref-CaF2": cubic("Fm-3m", 5.46, ["Ca", "F"], [[0, 0, 0], [0.25] * 3]),
    # the materials
    "mp-GaAs": zinc_blende(5.65, "Ga", "As"),
    "mp-LaAlO3": perovskite(3.79, "La", "Al"), "mp-ZnSe-zb": zinc_blende(5.67, "Zn", "Se"),
    "mp-ZnSe-wz": wurtzite(4.0, 6.54, "Zn", "Se"), "mp-CsCl": cubic("Pm-3m", 4.12, ["Cs", "Cl"], [[0, 0, 0], [0.5] * 3]),
    "mp-NiO-calc": rock_salt(4.18, "Ni", "O"),
}
REFERENCES = {"rock-salt": [("NaCl", "Fm-3m"), ("MgO", "Fm-3m")], "zinc-blende": [("ZnS", "F-43m")],
              "wurtzite": [("ZnO", "P6_3mc")], "perovskite": [("SrTiO3", "Pm-3m")], "fluorite": [("CaF2", "Fm-3m")]}


def entry(mp_id, symbol, theoretical=False, above=0.0, icsd=(1234,)):
    return {"material_id": mp_id, "symmetry": {"symbol": symbol}, "theoretical": theoretical,
            "energy_above_hull": above, "database_IDs": {"icsd": [f"icsd-{i}" for i in icsd]}}


ENTRIES = {
    "NaCl": [entry("ref-NaCl", "Fm-3m")], "MgO": [entry("ref-MgO", "Fm-3m")],
    "ZnS": [entry("ref-ZnS", "F-43m")], "ZnO": [entry("ref-ZnO", "P6_3mc")], "SrTiO3": [entry("ref-SrTiO3", "Pm-3m")],
    "CaF2": [entry("ref-CaF2", "Fm-3m")],
    "GaAs": [entry("mp-GaAs", "F-43m")], "LaAlO3": [entry("mp-LaAlO3", "Pm-3m")],
    "ZnSe": [entry("mp-ZnSe-zb", "F-43m"), entry("mp-ZnSe-wz", "P6_3mc", above=0.004)],
    "CsCl": [entry("mp-CsCl", "Pm-3m")], "NiO": [entry("mp-NiO-calc", "Fm-3m", theoretical=True, icsd=())],
}


class FakeLookup:
    """Materials Project as the structures above."""
    asked = 0

    def summaries(self, formulas, progress=None):
        out = {}
        for f in formulas:
            name = mp._canonical(f)
            out[name] = [dict(e) for e in ENTRIES.get(name, [])]
        return out

    def structures(self, ids):
        return {i: STRUCTURES[i].as_dict() if i in STRUCTURES else None for i in ids}

    def save(self):
        pass


def material(name, family, key=None):
    return {"material": name, "material_key": key or name, "crystal_structure": family}


class FormulaTests(unittest.TestCase):
    def test_only_whole_number_compounds_are_looked_up(self):
        self.assertEqual(mp.whole_formula("Li12P2S10Cl2"), "Li6PS5Cl")
        self.assertEqual(mp.whole_formula("Li7La3Zr2O12"), "Li7La3Zr2O12")
        for doped_or_not_a_formula in ("Li6.4La3Zr1.4Ta0.6O12", "Li", "LLZO", "xLi2S-(100-x)P2S5", "", "Li3xLa0.67-xTiO3"):
            self.assertIsNone(mp.whole_formula(doped_or_not_a_formula), doped_or_not_a_formula)


@mock.patch.object(mp, "REFERENCES", REFERENCES)
class CheckTests(unittest.TestCase):
    def rows(self, materials):
        return {row["material"]: row for row in mp.check(materials, FakeLookup())}

    def test_each_material_stands_beside_its_classification(self):
        rows = self.rows([material("MgO", "rock-salt"), material("GaAs", NO_FAMILY), material("LaAlO3", "garnet"),
                          material("ZnSe", NO_FAMILY), material("Li6.4La3Zr1.4Ta0.6O12", "garnet"),
                          material("NiO", "rock-salt"), material("CsCl", NO_FAMILY), material("CaF2x", "fluorite")])
        said = {name: (row["mp_family"], row["mp_check"]) for name, row in rows.items()}
        self.assertEqual(said["MgO"], ("rock-salt", mp.AGREES))
        self.assertEqual(said["GaAs"], ("zinc-blende", mp.MP_ONLY))
        self.assertEqual(said["LaAlO3"], ("perovskite", mp.DIFFERS))  # an arrangement, not a chemistry: like SrTiO3
        self.assertEqual(said["ZnSe"], ("", mp.AMBIGUOUS))  # zinc blende and wurtzite, 0.004 eV apart
        self.assertIn("wurtzite", rows["ZnSe"]["rivals"])
        self.assertEqual(said["Li6.4La3Zr1.4Ta0.6O12"], ("", mp.NOT_LOOKED_UP))
        self.assertEqual(said["NiO"], ("", mp.NO_ENTRY))  # a computed structure alone is no evidence
        self.assertEqual(said["CsCl"], ("", mp.OTHER_TYPE))
        mgo = rows["MgO"]
        self.assertEqual((mgo["mp_id"], mgo["mp_like"], mgo["icsd_ids"]), ("ref-MgO", "MgO", "icsd-1234"))
        self.assertTrue(mgo["mp_url"].endswith("/ref-MgO"))
        self.assertEqual(rows["GaAs"]["mp_like"], "ZnS")

    def test_a_polymorph_far_above_the_most_stable_one_is_no_rival(self):
        with mock.patch.dict(ENTRIES, {"ZnSe": [entry("mp-ZnSe-zb", "F-43m"),
                                                entry("mp-ZnSe-wz", "P6_3mc", above=0.2)]}):
            row = self.rows([material("ZnSe", NO_FAMILY)])["ZnSe"]
        self.assertEqual((row["mp_family"], row["rivals"]), ("zinc-blende", ""))

    def test_what_the_papers_state_of_no_crystal_structure(self):
        row = self.rows([material("MgO", "amorphous")])["MgO"]
        self.assertEqual(row["mp_check"], mp.STATED_STATE)


@mock.patch.object(mp, "REFERENCES", REFERENCES)
class RunTests(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.out, True)
        self.write_classification({"MgO": "rock-salt", "GaAs": NO_FAMILY, "LaAlO3": "garnet"})

    def write_classification(self, families):
        with open(self.out / "all_materials.csv", "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["material", "crystal_structure", "crystal_structure_basis",
                                                   "structure_family", "material_key"])
            writer.writeheader()
            for name, family in families.items():
                writer.writerow({"material": name, "crystal_structure": family, "crystal_structure_basis": "b",
                                 "structure_family": "oxide", "material_key": name})

    def read(self, name="all_materials.csv"):
        with open(self.out / name, encoding="utf-8-sig", newline="") as f:
            return {row["material"]: row for row in csv.DictReader(f)}

    def test_its_columns_go_beside_the_family_and_stay_after_a_new_classification(self):
        with mock.patch.object(mp, "Lookup", lambda *args: FakeLookup()):
            counts = mp.run(self.out, client=object(), key="k")
        self.assertEqual(counts, {mp.AGREES: 1, mp.MP_ONLY: 1, mp.DIFFERS: 1})
        every = self.read()
        header = list(next(iter(every.values())))
        self.assertEqual(header[header.index("crystal_structure") + 1:][:5], list(mp.ADDED_COLUMNS))
        self.assertEqual(every["LaAlO3"]["crystal_structure"], "garnet")  # the classification's family is kept
        self.assertEqual((every["LaAlO3"]["mp_family"], every["LaAlO3"]["mp_check"]), ("perovskite", mp.DIFFERS))
        self.assertEqual(self.read(mp.FILE)["GaAs"]["mp_family"], "zinc-blende")
        # Classified again (all_materials.csv written anew, without the columns), LaAlO3 now a perovskite, and a
        # material that is new: the columns come back, the check said for the family the classification gives now.
        self.write_classification({"MgO": "rock-salt", "GaAs": NO_FAMILY, "LaAlO3": "perovskite", "CaO": "rock-salt"})
        self.assertEqual(mp.merge(self.out), 3)
        every = self.read()
        self.assertEqual(every["LaAlO3"]["mp_check"], mp.AGREES)
        self.assertEqual(every["CaO"]["mp_check"], mp.NOT_ASKED)

    def test_the_checks_done_before_are_read_as_the_classification_stands_now(self):
        self.assertIsNone(mp.history(self.out).when)  # never checked: every material is new
        self.assertEqual((mp.history(self.out).total, mp.history(self.out).new), (3, 3))
        with mock.patch.object(mp, "Lookup", lambda *args: FakeLookup()):
            mp.run(self.out, client=object(), key="k")
        found = mp.history(self.out)
        self.assertIsNotNone(found.when)
        self.assertEqual((len(found.rows), found.new, found.gone, found.with_family), (3, 0, 0, 3))
        # Classified again: LaAlO3 now a perovskite, CaO new, GaAs gone.
        self.write_classification({"MgO": "rock-salt", "LaAlO3": "perovskite", "CaO": "rock-salt"})
        mp.merge(self.out)
        found = mp.history(self.out)
        self.assertEqual((len(found.rows), found.new, found.gone), (2, 1, 1))
        self.assertEqual(found.counts, {mp.AGREES: 2})
        self.assertEqual({r["material"]: r["crystal_structure"] for r in found.rows}["LaAlO3"], "perovskite")

    def test_without_a_key_nothing_is_asked(self):
        with mock.patch.dict("os.environ", {mp.KEY: ""}), self.assertLogs(level="WARNING"):
            self.assertIsNone(mp.run(self.out, client=object()))
        self.assertFalse((self.out / mp.FILE).exists())


class CacheTests(unittest.TestCase):
    def test_what_was_asked_is_not_asked_again(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        client = mock.Mock()
        client.get_json.return_value = {"data": [dict(entry("mp-1", "Fm-3m"), formula_pretty="MgO")]}
        lookup = mp.Lookup(client, "k", folder / mp.CACHE)
        self.assertEqual([e["material_id"] for e in lookup.summaries(["MgO", "CaO"])["MgO"]], ["mp-1"])
        self.assertEqual(client.get_json.call_count, 1)  # the two formulas in one request
        self.assertEqual(client.get_json.call_args.kwargs["headers"], {"X-API-KEY": "k"})
        lookup.save()
        again = mp.Lookup(client, "k", folder / mp.CACHE)
        self.assertEqual(again.summaries(["MgO", "CaO"])["CaO"], [])
        self.assertEqual(client.get_json.call_count, 1)

    def test_a_check_stopped_half_way_keeps_what_it_was_told(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        client = mock.Mock()
        answers = [{"data": []}] * mp.SAVE_EVERY + [RuntimeError("the window was closed")]
        client.get_json.side_effect = answers
        lookup = mp.Lookup(client, "k", folder / mp.CACHE)
        formulas = [f"Li{n}O" for n in range(1, mp.BATCH_FORMULAS * (mp.SAVE_EVERY + 1) + 1)]
        with self.assertRaises(RuntimeError):
            lookup.summaries(formulas)
        again = mp.Lookup(client, "k", folder / mp.CACHE)
        self.assertEqual(len(again.cache["summaries"]), mp.BATCH_FORMULAS * mp.SAVE_EVERY)


class ClassifiedAgainTests(unittest.TestCase):
    """The check is saved in the classification folder: a new classification (the window's, which writes the class
    folders anew) keeps materials_project.csv and the cache, and puts the columns back into all_materials.csv."""

    @mock.patch.object(mp, "REFERENCES", REFERENCES)
    def test_a_new_classification_keeps_the_check(self):
        from Classification.gui import run
        from Classification.tests.test_window import make_database
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        database, out = make_database(tmp / "web_output"), tmp / "classes"
        self.assertFalse(run([database], out).error)
        with mock.patch.object(mp, "Lookup", lambda *args: FakeLookup()):
            counts = mp.run(out, client=object(), key="k")
        self.assertEqual(sum(counts.values()), 2)
        (out / mp.CACHE).write_bytes(b"kept")  # stands for what Materials Project said
        self.assertFalse(run([database], out).error)  # classified again
        self.assertEqual((out / mp.CACHE).read_bytes(), b"kept")
        with open(out / "all_materials.csv", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertTrue(all(row["mp_check"] == mp.NO_ENTRY for row in rows), rows)
        self.assertEqual(len(mp.history(out).rows), 2)
        self.assertEqual(mp.history(out).new, 0)


if __name__ == "__main__":
    unittest.main()
