"""Which line the Arrhenius check drew, how good it is, and whether its slope changes."""
import math
import unittest

from LocalExtraction import arrhenius


class ArrheniusLine(unittest.TestCase):
    @staticmethod
    def line(energy, temperatures, over_t=True):
        return [(t, 1e5 / (t if over_t else 1) * math.exp(-energy / (arrhenius.K_B * t))) for t in temperatures]

    def test_it_says_which_line_the_value_is_of(self):
        points = self.line(0.300, (300, 325, 350, 375, 400))
        check = arrhenius.judge(0.300, points)
        self.assertEqual((check.status, check.convention), (arrhenius.CONSISTENT, arrhenius.LN_SIGMA_T))
        self.assertGreater(check.r2, 0.9999)
        self.assertIsNone(check.bend)
        # the slope of ln(σ) of the same data is lower by about kB·T
        self.assertAlmostEqual(check.fit_sigma_T_eV - check.fit_sigma_eV, arrhenius.K_B * 347, delta=0.001)
        self.assertEqual(arrhenius.judge(0.270, points).convention, arrhenius.LN_SIGMA)
        self.assertEqual(check.against(0.270).convention, arrhenius.LN_SIGMA)

    def test_a_change_of_slope_is_told(self):
        cold, hot = self.line(0.60, (300, 320, 340)), self.line(0.25, (360, 380, 400))
        factor = cold[-1][1] * 1.5 / hot[0][1]
        check = arrhenius.judge(0.45, cold + [(t, s * factor) for t, s in hot])
        self.assertGreater(check.bend[0], check.bend[1] + 0.2)
        self.assertIn("the slope changes", check.text)

    def test_points_on_no_line_check_nothing(self):
        check = arrhenius.judge(0.30, [(300, 1e-4), (320, 5e-3), (340, 2e-5), (360, 6e-4), (380, 2e-3)])
        self.assertEqual(check.status, arrhenius.NOT_CHECKABLE)
        self.assertIn("lie on no line", check.reason)


if __name__ == "__main__":
    unittest.main()
