"""Independent exact checks of the October common-law certificate."""

from fractions import Fraction
from math import nextafter
import unittest

import verify_common as vc


class CommonLottery(unittest.TestCase):
    def setUp(self):
        # One high start, three negative companions. The best companions
        # exchange ranks at weight 3/5 on A. The equalizing mix is 2/5.
        unit = vc.SCALE // 16
        self.a = {0: 8 * unit, 5: -5 * unit, 10: -3 * unit, 15: -unit}
        self.b = {0: 8 * unit, 5: -unit, 10: -4 * unit, 15: -2 * unit}
        left = vc.price([[2, 0, 5], [2, 10, 15]], self.a, self.b, k=2)
        right = vc.price([[2, 0, 10], [2, 5, 15]], self.a, self.b, k=2)
        self.laws = dict(left=left, right=right, original=left, cents=right)

    def test_distinct_dual_and_primal_weights(self):
        w, mix = Fraction(3, 5), Fraction(2, 5)
        minima, common, value = vc.certify(self.a, self.b, 1, w, mix, self.laws, k=2)
        self.assertEqual(minima, (Fraction(3, 64), Fraction(4, 64)))
        self.assertEqual(value, Fraction(3, 160))
        self.assertEqual(common, tuple(x + value for x in minima))
        for wrong_w, wrong_mix in (
            (mix, w), (w, w), (w + Fraction(1, 10**80), mix), (w, mix - Fraction(1, 10**80))
        ):
            with self.subTest(weight=wrong_w, mix=wrong_mix), self.assertRaises(ValueError):
                vc.certify(self.a, self.b, 1, wrong_w, wrong_mix, self.laws, k=2)
        bad = dict(self.laws, original=self.laws["right"])
        with self.assertRaisesRegex(ValueError, "minima"):
            vc.certify(self.a, self.b, 1, w, mix, bad, k=2)

    def test_lottery_marginals_and_spacing(self):
        for rows in (
            [[1, 0, 5], [1, 10, 15]],  # underweight
            [[2, 0, 5], [2, 5, 15]],  # same total, wrong marginals
            [[2, 5, 0], [2, 10, 15]],
            [[2, 0, 0], [2, 10, 15]],
            [[2, 0, 20], [2, 10, 15]],
            [[2, False, 5], [2, 10, 15]],
            [[True, 0, 5], [1, 0, 5], [2, 10, 15]],
            [[0, 0, 5], [2, 0, 5], [2, 10, 15]],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                vc.price(rows, self.a, self.b, k=2)
        with self.assertRaisesRegex(ValueError, "gap"):
            vc.price([[2, 0, 5], [2, 10, 15]], self.a, self.b, k=2, gap=6)

    def test_averaging_uses_the_strict_decimal_threshold(self):
        # The nearest binary64 representation of 1/10000 is slightly larger.
        def ticks(value):
            return {i: vc._charge(value) for i in self.a}

        rows = [[2, 0, 5], [2, 10, 15]]
        a, b = vc.price(rows, ticks(1e-4), ticks(nextafter(1e-4, 0)), k=2)
        self.assertEqual(a.breaches, 4)
        self.assertEqual(a.overrun, Fraction(1e-4) - Fraction(1, 10000))
        self.assertEqual(b, (0, 0))
        zero = {0: 7, 5: -7, 10: -2, 15: 2}
        self.assertEqual(vc.price(rows, zero, zero, k=2)[0], (0, 0))

    def test_canonical_probabilities(self):
        for value in ("0", "1", "7/13"):
            self.assertEqual(vc.probability(value), Fraction(value))
        for bad in (0, True, 0.5, "1/0", "01", "3/2", "−1", "2/4", "0/1", "0.5", "1e-10"):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                vc.probability(bad)

    def test_archived_minimax_solution(self):
        result = vc.verify()
        self.assertEqual((result["changed_starts"], result["replacements"]), (295, 8))
        self.assertEqual(result["weight"], Fraction(17886026253, 38944686977))
        self.assertEqual(result["mix"], Fraction(77196848893, 311557495816))
        self.assertGreater(result["value"], 0)
        self.assertEqual(result["minimum_frequency"], Fraction(9, 3270))
        for cost, own in zip(result["common"], result["minima"], strict=True):
            self.assertEqual(cost - own, result["value"])
        self.assertEqual(result["prices"]["original"][1]["breaches"], 2007)
        self.assertEqual(result["prices"]["cents"][0]["breaches"], 2016)
