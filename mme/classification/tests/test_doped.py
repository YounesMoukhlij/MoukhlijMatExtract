"""A sample named after its parent ("Ga-doped Li7La3Zr2O12") is not its parent, for every part of the program."""
import json
import unittest

from mme.classification.classify import Material, type_from_composition
from mme.extraction.identity import composition, material_key
from mme.ranking import loader

LLZO = {"Li": 7.0, "La": 3.0, "Zr": 2.0, "O": 12.0}


class Doped(unittest.TestCase):
    def test_a_doped_sample_has_a_key_of_its_own(self):
        parent = material_key(LLZO, "Li7La3Zr2O12")
        gallium, both = material_key(LLZO, "Ga-doped Li7La3Zr2O12"), material_key(LLZO, "Ta-Al-doped Li7La3Zr2O12")
        self.assertEqual(len({parent, gallium, both}), 3)
        self.assertEqual(both, material_key(LLZO, "Al-Ta-doped Li7La3Zr2O12"))  # in whatever order they are named

    def test_the_classes_and_the_ranking_tell_the_same_materials_apart(self):
        text = json.dumps(LLZO)
        for name in ("Li7La3Zr2O12", "Ga-doped Li7La3Zr2O12", "12.5% Zr-doped LiTaSiO5"):
            self.assertEqual(material_key(composition(text), name), loader.material_key(name, text)[0])

    def test_it_keeps_the_class_of_its_parent(self):
        doped = Material(material_key(LLZO, "Ga-doped Li7La3Zr2O12"), dict(LLZO))
        doped.add("db", "A.pdf", "Ga-doped Li7La3Zr2O12", "NONE")
        doped.classify()
        self.assertEqual((doped.structure_type, doped.family), (type_from_composition(LLZO)[0], "oxide"))


if __name__ == "__main__":
    unittest.main()
