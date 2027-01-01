# mme/classification/tests/test_sources.py
"""The structure databases after Materials Project (sources.py), offline: your CIF files (one folder per database),
ICSD and MPDS with their licences (their servers stood in for), each giving the family of a composition Materials
Project leaves without one; the structure type named offline (AFLOW prototypes); and the nature of a material
(classify.Material.nature)."""

import shutil
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from pymatgen.core import Lattice, Structure
from pymatgen.io.cif import CifWriter

from mme.classification import materials_project as mp
from mme.classification import sources
from mme.classification.tests.test_materials_project import REFERENCES, FakeLookup, rock_salt


def families():
    with mock.patch.object(mp, "REFERENCES", REFERENCES):
        return mp.Families(mp.reference_structures(FakeLookup()))


def shared_rock_salt(a=4.8, host="Ca", guest="Sr", share=0.1):
    """A rock salt whose cation sites are shared: Ca0.9Sr0.1O."""
    return Structure.from_spacegroup("Fm-3m", Lattice.cubic(a), [{host: 1 - share, guest: share}, "O"],
                                     [[0, 0, 0], [0.5, 0.5, 0.5]])


class CifFolderTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_a_cif_file_of_a_licensed_database_gives_the_family_and_its_source(self):
        (self.folder / "ICSD").mkdir()
        CifWriter(shared_rock_salt()).write_file(str(self.folder / "ICSD" / "icsd_12345.cif"))
        found = sources.CifFolder({}, self.folder)
        self.assertTrue(found.ready())
        self.assertEqual(found.count(), 1)
        entries = found.entries("Ca-O-Sr")
        self.assertEqual(len(entries), 1)
        self.assertAlmostEqual(entries[0].composition["Sr"] / entries[0].composition["O"], 0.1, places=3)
        verdict = sources.Sources([found]).judge("Ca-O-Sr", {"Ca": 0.9, "Sr": 0.1, "O": 1.0}, families())
        self.assertEqual((verdict.family, verdict.source, verdict.mp_id), ("rock-salt", "ICSD (CIF file)", "icsd_12345"))
        self.assertTrue(verdict.url.startswith("file://"))

    def test_an_empty_or_missing_folder_is_not_asked(self):
        self.assertFalse(sources.CifFolder({}, self.folder / "structures").ready())
        self.assertEqual(sources.CifFolder({}, self.folder).entries("Ca-O"), [])


class MpdsTests(unittest.TestCase):
    def test_its_structures_give_the_family_and_its_prototype_names_the_type(self):
        row = {"entry": "S1234567", "phase_id": 1, "chemical_formula": "Ca0.9Sr0.1O", "sg_n": 225,
               "prototype": "NaCl,cF8,225", "cell_abc": [4.8, 4.8, 4.8, 90, 90, 90],
               "basis_noneq": [[0, 0, 0], [0, 0, 0], [0.5, 0.5, 0.5]], "els_noneq": ["Ca", "Sr", "O"],
               "occs_noneq": [0.9, 0.1, 1.0], "object_type": "S"}
        client = mock.Mock()
        client.get_json.return_value = {"error": None, "out": [row], "npages": 1, "page": 0, "count": 1}
        cache = {}
        with mock.patch.dict("os.environ", {"MPDS_API_KEY": "k"}):
            source = sources.Mpds(cache, client)
        verdict = sources.Sources([source]).judge("Ca-O-Sr", {"Ca": 0.9, "Sr": 0.1, "O": 1.0}, families())
        self.assertEqual((verdict.family, verdict.source, verdict.structure_type), ("rock-salt", "MPDS", "NaCl,cF8,225"))
        self.assertTrue(verdict.url.endswith("S1234567"))
        call = client.get_json.call_args
        self.assertEqual(call.kwargs["headers"], {"Key": "k"})
        self.assertIn('"elements": "Ca-O-Sr"', call.kwargs["params"]["q"])
        source.entries("Ca-O-Sr")  # kept: not asked again
        self.assertEqual(client.get_json.call_count, 1)

    def test_without_a_key_it_is_not_asked(self):
        with mock.patch.dict("os.environ", {"MPDS_API_KEY": ""}):
            client = mock.Mock()
            self.assertEqual(sources.Mpds({}, client).entries("Ca-O"), [])
            client.get_json.assert_not_called()


class IcsdTests(unittest.TestCase):
    def test_a_login_a_search_a_table_then_a_cif_file_only_for_the_nearest_and_a_logout(self):
        cif = str(CifWriter(shared_rock_salt()))
        session = mock.Mock()
        session.post.return_value = mock.Mock(status_code=200, headers={"ICSD-Auth-Token": "t"})
        answers = {"search/expert": "<searchResult><idnums>12345 67890</idnums></searchResult>",
                   "csv": "CollectionCode\tSumFormula\tStructureType\n12345\tCa0.9 O1 Sr0.1\tNaCl#cF8#225\n"
                          "67890\tCa3 O4 Sr1\t\n",
                   "cif/12345": cif}
        asked = []

        def get(url, params=None, headers=None, timeout=None):
            path = url.split("/ws/", 1)[1]
            asked.append((path, headers))
            return mock.Mock(status_code=200, text=answers.get(path, ""))
        client = mock.Mock(session=session, get=get)
        with mock.patch.dict("os.environ", {"ICSD_LOGIN": "me", "ICSD_PASSWORD": "secret"}):
            source = sources.Icsd({}, client)
        result = sources.Sources([source]).identify({"k": {"Ca": 0.9, "Sr": 0.1, "O": 1.0}}, families())
        verdict = result["k"]
        self.assertEqual((verdict.family, verdict.source, verdict.mp_id), ("rock-salt", "ICSD", "ICSD 12345"))
        self.assertEqual(verdict.structure_type, "NaCl cF8 225")
        self.assertEqual(session.post.call_args.kwargs["data"], {"loginid": "me", "password": "secret"})
        paths = [path for path, _ in asked]
        self.assertEqual(paths, ["search/expert", "csv", "cif/12345", "auth/logout"])  # one CIF file: the nearest
        self.assertTrue(all(headers["ICSD-Auth-Token"] == "t" for _, headers in asked))

    def test_a_refused_login_leaves_it_for_the_check(self):
        session = mock.Mock()
        session.post.return_value = mock.Mock(status_code=401, headers={})
        with mock.patch.dict("os.environ", {"ICSD_LOGIN": "me", "ICSD_PASSWORD": "wrong"}):
            source = sources.Icsd({}, mock.Mock(session=session))
        with self.assertLogs(level="WARNING"):
            self.assertEqual(source.entries("Ca-O"), [])
        self.assertIn("refused", source.down)


class NamingTests(unittest.TestCase):
    def test_a_structure_of_none_of_the_families_gets_the_name_of_its_type(self):
        cscl = Structure.from_spacegroup("Pm-3m", Lattice.cubic(4.12), ["Cs", "Cl"], [[0, 0, 0], [0.5] * 3])
        self.assertIn("B2", mp.prototype_name(cscl))
        cache = {}
        name = mp.named(cache, "mp-1", cscl)
        self.assertEqual(mp.named(cache, "mp-1", None), name)  # kept: not matched again
        self.assertEqual(mp.prototype_name(rock_salt(5.64, "Na", "Cl")).split(" (")[0], "Halite, Rock Salt")

    def test_the_matcher_is_not_one_that_pymatgen_removes(self):
        with mock.patch.object(mp, "_MATCHER", []), warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            self.assertIsNotNone(mp._matcher())

    def test_without_a_matcher_it_is_said_and_no_empty_name_is_kept(self):
        cache = {}
        with mock.patch.object(mp, "_MATCHER", []), \
                mock.patch.dict("sys.modules", {"pymatgen.analysis.prototypes": None}), \
                self.assertLogs(level="WARNING") as said:
            self.assertEqual(mp.named(cache, "mp-1", rock_salt(5.64, "Na", "Cl")), "")
            self.assertEqual(mp.named(cache, "mp-2", rock_salt(5.64, "Na", "Cl")), "")
        self.assertEqual(len(said.output), 1)  # once, not for every structure
        self.assertIn("Halite", mp.named(cache, "mp-1", rock_salt(5.64, "Na", "Cl")))  # named once it can be


class NatureTests(unittest.TestCase):
    def material(self, formula, structure="", amounts=None, observed=""):
        from mme.classification.classify import Material, composition
        from mme.classification.about import UNCLASSIFIED
        m = Material(formula, amounts if amounts is not None else {"Li": 1.0, "O": 1.0})
        m.add("db", "p.pdf", formula, structure)
        m.observed = observed
        m.classify()
        if m.structure_type == UNCLASSIFIED:
            from mme.classification.classify import classify_the_rest
            classify_the_rest([m])
        return m.nature()

    def test_what_kind_of_solid_each_material_is(self):
        self.assertEqual(self.material("Li7La3Zr2O12", "garnet")[0], "crystalline")
        self.assertEqual(self.material("Li3PS4", "amorphous")[0], "amorphous or glass")
        self.assertEqual(self.material("Li7P3S11", "glass-ceramic")[0], "glass-ceramic")
        self.assertEqual(self.material("Li3+xGexP1-xO4")[0], "solid-solution series")
        self.assertEqual(self.material("Li4SiO4-Li3PO4")[0], "mixture of compounds")
        self.assertEqual(self.material("H6PbCBr3N", amounts={"H": 6.0, "Pb": 1.0, "C": 1.0, "Br": 3.0, "N": 1.0})[0],
                         "hybrid organic-inorganic or molecular")
        crystalline = self.material("LiZz", observed="observed structure: of none of the families in COD (1)")
        self.assertEqual(crystalline, ("crystalline", "observed structure: of none of the families in COD (1)"))
        self.assertEqual(self.material("LiZz")[0], "not known")


if __name__ == "__main__":
    unittest.main()
