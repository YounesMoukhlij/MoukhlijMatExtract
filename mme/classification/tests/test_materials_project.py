# mme/classification/tests/test_materials_project.py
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

from mme.classification import materials_project as mp
from mme.classification.classify import NO_FAMILY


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

    def __init__(self):
        self.cache = {}

    def summaries(self, formulas, progress=None):
        out = {}
        for f in formulas:
            name = mp._canonical(f)
            out[name] = [dict(e) for e in ENTRIES.get(name, [])]
        return out

    def structures(self, ids):
        return {i: STRUCTURES[i].as_dict() if i in STRUCTURES else None for i in ids}

    def systems(self, systems, progress=None):
        from pymatgen.core import Composition
        out = {system: [] for system in systems}
        for formula, entries in ENTRIES.items():
            system = "-".join(sorted(e.symbol for e in Composition(formula)))
            if system in out:
                out[system] += [dict(e, formula_pretty=formula) for e in entries]
        return out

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


class ParentTests(unittest.TestCase):
    """A doped or non-stoichiometric composition: the compound its dopants are set aside from."""

    def test_the_dopants_go_to_the_main_element_of_their_site(self):
        llzto = mp.fractional("Li6.4La3Zr1.4Ta0.6O12")
        self.assertEqual(llzto["Ta"], 0.6)
        system, merged = mp.hosts(llzto)[0]
        self.assertEqual(system, "La-Li-O-Zr")
        self.assertAlmostEqual(merged["Zr"], 2.0)
        latp = mp.hosts(mp.fractional("Li1.3Al0.3Ti1.7(PO4)3"))[0]
        self.assertEqual(latp[0], "Li-O-P-Ti")
        mixed = [system for system, _ in mp.hosts(mp.fractional("Li3Er0.6Y0.4Cl6"))]
        self.assertEqual(mixed, ["Cl-Er-Li-Y", "Cl-Er-Li"])  # two main cations, then the larger alone
        self.assertIsNone(mp.fractional("Li7-xLa3Zr2O12"))
        # Mistakes found on real data: anions and mobile ions are never brought down to one; hydrogen, no parent.
        self.assertEqual([s for s, _ in mp.hosts(mp.fractional("Li3ClO"))], ["Cl-Li-O"])
        self.assertEqual([s for s, _ in mp.hosts(mp.fractional("Li6Br4O"))], ["Br-Li-O"])
        self.assertEqual([s for s, _ in mp.hosts(mp.fractional("CsLi3Cl4"))], ["Cl-Cs-Li"])
        self.assertEqual(mp.hosts(mp.fractional("Na3HS")), [])
        self.assertEqual(mp.hosts(mp.fractional("K0.01Li1.98H0.99ClO0.99")), [])
        self.assertEqual(mp.hosts(mp.fractional("K0.02Li1.98ClO"))[0][0], "Cl-Li-O")  # K: a dopant of the Li sites
        self.assertIsNone(mp.nearest(mp.fractional("La2Ga3O7.5"), [{"formula_pretty": "LaGaO3", "theoretical": False}]))

    def test_the_nearest_observed_compound_is_the_parent(self):
        entries = [{"formula_pretty": "Li7La3Zr2O12", "theoretical": False, "energy_above_hull": 0.0},
                   {"formula_pretty": "Li2ZrO3", "theoretical": False},
                   {"formula_pretty": "Li6La3Zr2O12", "theoretical": True}]  # computed only: no parent
        merged = mp.hosts(mp.fractional("Li6.4La3Zr1.4Ta0.6O12"))[0][1]
        self.assertEqual(mp.nearest(merged, entries), "Li7La3Zr2O12")
        far = mp.fractional("Li2La3Zr2O12")  # far less lithium than any compound: none
        self.assertIsNone(mp.nearest(far, entries))

    @mock.patch.object(mp, "REFERENCES", REFERENCES)
    def test_a_doped_material_takes_the_family_of_its_parent(self):
        rows = {row["material"]: row for row in mp.check(
            [material("Mg0.95Ni0.05O", NO_FAMILY), material("Sr0.9La0.1TiO3", "perovskite")], FakeLookup())}
        self.assertEqual((rows["Mg0.95Ni0.05O"]["mp_family"], rows["Mg0.95Ni0.05O"]["parent"]), ("rock-salt", "MgO"))
        self.assertEqual(rows["Mg0.95Ni0.05O"]["mp_check"], mp.MP_ONLY)
        self.assertEqual(rows["Mg0.95Ni0.05O"]["source"], mp.MP_SOURCE)
        self.assertEqual(rows["Sr0.9La0.1TiO3"]["mp_check"], mp.AGREES)


class OthersTests(unittest.TestCase):
    """The other databases through OPTIMADE (COD): asked for what Materials Project leaves without a family."""

    def entry(self, mp_id, structure, occupancy=None):
        """An OPTIMADE entry of a structure; `occupancy`: element → (other element, its share) on its sites."""
        species, names = {}, []
        for site in structure:
            symbol = site.specie.symbol
            if occupancy and symbol in occupancy:
                other, share = occupancy[symbol]
                species[symbol] = {"name": symbol, "chemical_symbols": [symbol, other],
                                   "concentration": [1 - share, share]}
            else:
                species[symbol] = {"name": symbol, "chemical_symbols": [symbol], "concentration": [1.0]}
            names.append(symbol)
        return {"id": mp_id, "attributes": {
            "lattice_vectors": structure.lattice.matrix.tolist(),
            "cartesian_site_positions": [site.coords.tolist() for site in structure],
            "species_at_sites": names, "species": list(species.values()),
            "chemical_formula_reduced": structure.composition.reduced_formula}}

    @mock.patch.object(mp, "REFERENCES", REFERENCES)
    def test_cod_gives_the_family_of_a_doped_composition_materials_project_has_no_entry_for(self):
        from mme.classification import optimade
        doped = self.entry("1000001", rock_salt(4.8, "Ca", "O"), {"Ca": ("Sr", 0.1)})  # Ca0.9Sr0.1O, its sites shared
        client = mock.Mock()
        client.get_json.return_value = {"data": [doped], "links": {"next": None}}
        cache = {}
        others = optimade.Others(client, cache)
        self.assertEqual({k: round(v, 6) for k, v in optimade.composition_of(doped).items()},
                         {"Ca": 3.6, "Sr": 0.4, "O": 4.0})
        # Neither Ca0.9Sr0.1O nor its parent CaO is in Materials Project (FakeLookup): COD is asked.
        rows = {row["material"]: row for row in mp.check([material("Ca0.9Sr0.1O", NO_FAMILY)], FakeLookup(),
                                                         others=others)}
        row = rows["Ca0.9Sr0.1O"]
        self.assertEqual((row["mp_family"], row["source"], row["mp_id"]), ("rock-salt", "COD", "1000001"))
        self.assertTrue(row["mp_url"].endswith("/1000001.html"))
        asked = client.get_json.call_args
        self.assertIn('elements HAS ALL "Ca","O","Sr" AND nelements=3', asked.kwargs["params"]["filter"])
        again = optimade.Others(client, cache)  # what was asked is kept
        again.identify({"k": {"Ca": 0.9, "Sr": 0.1, "O": 1.0}}, mp.Families(mp.reference_structures(FakeLookup())))
        self.assertEqual(client.get_json.call_count, 1)

    def test_a_database_that_does_not_answer_is_left_for_the_check(self):
        from mme.classification import optimade
        client = mock.Mock()
        client.get_json.side_effect = TimeoutError("no answer")
        others = optimade.Others(client, {})
        with self.assertLogs(level="WARNING"):
            self.assertEqual(others.entries("COD", "Mg-O"), [])
        self.assertEqual(others.entries("COD", "Ca-O"), [])
        self.assertEqual(client.get_json.call_count, 1)  # not asked again in this check
        self.assertIn("COD", others.down)


@mock.patch.object(mp, "REFERENCES", REFERENCES)
class RunTests(unittest.TestCase):
    def setUp(self):
        from mme.classification import optimade
        patch = mock.patch.object(optimade, "PROVIDERS", {})  # Materials Project alone (FakeLookup)
        patch.start()
        self.addCleanup(patch.stop)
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
        self.assertEqual(header[header.index("crystal_structure") + 1:][:len(mp.ADDED_COLUMNS)], list(mp.ADDED_COLUMNS))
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
    @mock.patch("mme.classification.optimade.PROVIDERS", {})
    def test_a_new_classification_keeps_the_check(self):
        from mme.classification.gui import run
        from mme.classification.tests.test_window import make_database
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

    def test_a_measured_structure_comes_before_the_perovskite_rule(self):
        """CaTiO3 is a perovskite by its formula; the structure measured for it says so better, and its variants
        (Ca0.95La0.05TiO3 …) still take their family from it."""
        from mme.classification.database import classify, read
        from mme.classification.tests.test_classification import COMPOSITIONS, make_database
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.dict(COMPOSITIONS, {"CaTiO3": {"Ca": 1, "Ti": 1, "O": 3}}):
            source = read(make_database(tmp / "web_output", [("A.pdf", "CaTiO3", "NONE")], [("A.pdf", "CaTiO3", 0.3)]))
        (alone,) = classify([source]).materials.values()
        self.assertEqual(alone.structure_type, "perovskite")
        self.assertIn("composition type", alone.structure_type_basis)
        found = {alone.key: ("perovskite", f"{mp.OBSERVED}: perovskite in Materials Project (mp-1)")}
        (measured,) = classify([source], found).materials.values()
        self.assertEqual((measured.structure_type, measured.structure_type_basis), found[alone.key])

    def test_a_measured_structure_comes_before_what_few_papers_state(self):
        from mme.classification.database import classify, read
        from mme.classification.tests.test_classification import COMPOSITIONS, make_database
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        rows = [("P0.pdf", "AlN", "garnet"), *((f"P{i}.pdf", "AlN", "NONE") for i in range(1, 6))]
        with mock.patch.dict(COMPOSITIONS, {"AlN": {"Al": 1, "N": 1}}):
            source = read(make_database(tmp / "web_output", rows, [("P0.pdf", "AlN", 0.3)]))
        (stated,) = classify([source]).materials.values()
        self.assertEqual((stated.structure_type, stated.structure_type_basis),
                         ("garnet", "stated by only 1 of the 6 paper(s) of this material"))
        found = {stated.key: ("wurtzite", f"{mp.OBSERVED}: wurtzite in Materials Project (mp-1)")}
        (measured,) = classify([source], found).materials.values()
        self.assertEqual((measured.structure_type, measured.structure_type_basis), found[stated.key])
        # So a check that finds it asks for a new classification.
        mp._write(tmp / "all_materials.csv", ("material_key", "crystal_structure", "crystal_structure_basis"),
                  [{"material_key": stated.key, "crystal_structure": "garnet",
                    "crystal_structure_basis": stated.structure_type_basis}])
        with mock.patch.object(mp, "identified", return_value=found):
            self.assertEqual(mp.pending(tmp), 1)

    @mock.patch.object(mp, "REFERENCES", REFERENCES)
    def test_the_families_found_go_into_the_classes(self):
        """A material its papers give no family: the family of its observed structure classifies it, and goes into
        the class folders (so to the ranking of a class and the ML export); the papers' family is never replaced."""
        from mme.classification.about import UNCLASSIFIED
        from mme.classification.database import classify, read
        from mme.classification.gui import run
        from mme.classification.tests.test_window import make_database
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        database, out = make_database(tmp / "web_output"), tmp / "classes"
        self.assertFalse(run([database], out).error)
        before = {m.name: m for m in classify([read(database)]).materials.values()}
        found = {before["Li6PS5Cl"].key: ("perovskite", f"{mp.OBSERVED}: perovskite in COD (1)"),
                 before["Li7La3Zr2O12"].key: ("spinel", f"{mp.OBSERVED}: spinel in COD (2)")}
        with mock.patch.object(mp, "identified", return_value=found):
            again = classify([read(database)], mp.identified(out))
        for m in again.materials.values():  # both settled by steps 1-6 (their composition): never replaced
            self.assertEqual(m.structure_type, before[m.name].structure_type)
        # A material steps 1-6 leave unsettled takes it.
        from mme.classification import database as db
        real = db.Material.classify

        def unsettled(self):
            real(self)
            if self.name == "Li7La3Zr2O12":
                self.structure_type, self.structure_type_basis = UNCLASSIFIED, ""
        with mock.patch.object(db.Material, "classify", unsettled):
            again = classify([read(database)], found)
        llzo = next(m for m in again.materials.values() if m.name == "Li7La3Zr2O12")
        self.assertEqual((llzo.structure_type, llzo.structure_type_basis[:len(mp.OBSERVED)]), ("spinel", mp.OBSERVED))


if __name__ == "__main__":
    unittest.main()
