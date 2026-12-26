"""Which diffusion coefficient a sentence gives (diffusion.py), and its column in the table."""
import unittest

from LocalExtraction.diffusion import CHEMICAL, JUMP, PREFACTOR, SELF, TRACER, UNSPECIFIED, diffusion_kind
from LocalExtraction.exporter import COLUMNS


class Kinds(unittest.TestCase):
    def test_the_words_and_the_methods(self):
        for sentence, kind in (
                ("LTPS exhibits a tracer diffusion coefficient of around 1.2 × 10−11 m2/s.", TRACER),
                ("Li4OCl2 exhibits a self-diffusion coefficient at 300 K of 7.07 × 10−11 cm2 s−1.", SELF),
                ("According to the mean square displacement, the Li+ diffusion coefficient is 5.6 × 10−8 cm2 s−1.", SELF),
                ("The chemical diffusion coefficients of Li in LiFePO4 is 10–14 cm2 s–1.", CHEMICAL),
                ("The diffusion coefficient calculated from the GITT curve is 1.0 × 10−11 cm2 s−1.", CHEMICAL),
                ("The lowest DJ among the NaSICONs is 2.2 × 10−16 cm2 s−1.", JUMP),
                ("The pre-factor (D0) of LTPS is 2.94 × 10−7 m2/s.", PREFACTOR),
                ("Al has a large D0 = 4.03 × 10−5 cm2 s−1 and a low activation energy.", PREFACTOR),
                ("D0 of Li0.81CoO2 decreases to 1.8 × 10−10 cm2/s.", UNSPECIFIED),   # not said to be a prefactor
                ("PSCF exhibits a higher diffusion coefficient Do of 3.15 × 10−11 cm2 s−1.", UNSPECIFIED),  # of oxygen
                ("The diffusion coefficient of Li3N is 1 × 10−9 cm2 s−1.", UNSPECIFIED)):
            self.assertEqual(diffusion_kind(sentence)[0], kind, sentence)

    def test_each_value_takes_the_word_of_its_own_clause(self):
        text = "The tracer diffusion coefficient is 2 × 10−9 cm2/s, whereas the chemical diffusion coefficient is 5 × 10−7 cm2/s."
        self.assertEqual((diffusion_kind(text, text.index("2 ×"))[0], diffusion_kind(text, text.index("5 ×"))[0]),
                         (TRACER, CHEMICAL))
        self.assertEqual(diffusion_kind(text)[0], UNSPECIFIED)  # without the place of the number: two kinds

    def test_the_column_is_of_the_diffusion_table_only(self):
        self.assertIn("diffusion_kind", COLUMNS["diffusion_coefficient"])
        self.assertNotIn("diffusion_kind", COLUMNS["ionic_conductivity"])


if __name__ == "__main__":
    unittest.main()
