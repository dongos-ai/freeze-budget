"""Finite lotteries, convex bounds, and the lower witness for the held tape."""

import itertools
from collections import Counter
from fractions import Fraction
from pathlib import Path
import unittest

import numpy as np

from scripts.joint_certificate import K, M, bounds, certificate, inspect, signed_ticks
from scripts.dependence_study import evaluate
from src.coupling import construct, price, start_tail

TILT = Path(__file__).resolve().parents[1] / "results" / "tilt"


class Distributions(unittest.TestCase):
    def test_same_marginals_different_tails(self):
        losses = np.array([1, 1, 1, 1, -1, -1, -1, -1], dtype=float)
        ids, paired, split = construct(losses, 8, count=2, gap=2, threshold=0)
        for rows in (paired, split):
            self.assertEqual(Counter(rows.ravel()), Counter({i: 2 for i in ids}))
            self.assertTrue((np.diff(rows, axis=1) >= 2).all())
        a = price(losses, paired, threshold=0)
        b = price(losses, split, threshold=0)
        self.assertEqual((a.mean, a.incidence, b.mean, b.incidence), (0, 0, 0, 0.5))
        self.assertEqual((a.excess, b.excess), (0, 0.5))

    def test_recognizes_infeasible_and_degenerate_split(self):
        x = [1, 0, 0, 0, 0, 0]
        _, _, split = construct(x, 6, count=2, gap=2)
        self.assertIsNone(split)
        _, a, b = construct([1] * 6, 6, count=2, gap=2)
        np.testing.assert_array_equal(a, b)
        for x in ([0, 1], [0, 1, float("nan")], [0, 1, 2]):
            with self.assertRaises(ValueError):
                construct(x, 3, count=2, gap=2)
        with self.assertRaises(ValueError):
            construct([1] * 6, 4, count=2, gap=3)
        ids, _, _ = construct([0, 1, 1, 1, 1, 0, 1], 4, count=2, gap=2)
        self.assertEqual(ids.tolist(), [1, 2, 3, 4])

    def test_rare_exact_tie_and_tiny_positive(self):
        x = [1, 2.0**-55, -1, 0]
        r = price(x, [[0, 1, 2], [0, 2, 3]], threshold=0)
        self.assertEqual(r.incidence, 0.5)
        self.assertEqual(r.excess, 2.0**-55 / 6)

    def test_stored_limit_is_strictly_above_the_decimal_cutoff(self):
        nearest = 0.0001
        lower = float(np.nextafter(nearest, -np.inf))
        residual = Fraction(nearest) - Fraction(1, 10_000)
        self.assertGreater(residual, 0)
        self.assertLess(Fraction(lower), Fraction(1, 10_000))
        path = np.repeat([nearest, lower], 45)
        ids, _, split = construct(path, 90)
        self.assertTrue((split[:45] < 45).all())
        self.assertTrue((split[45:] >= 45).all())
        risk = price(path, split, threshold=0.0001)
        self.assertEqual((risk.incidence, risk.excess), (0.5, float(residual / 2)))
        row = evaluate(path, len(ids), nearest)
        self.assertEqual(
            (row["above"], row["upper"], row["separated"]), (45, risk.excess, risk.excess)
        )

    def test_schedule_means_round_to_same_float_on_opposite_sides(self):
        hi = 0.0001
        lo = float(np.nextafter(hi, -np.inf))
        values = [lo] * 3 + [hi] * 6 + [lo] * 4 + [hi] * 5
        exact = [sum(map(Fraction, values[i : i + 9])) / 9 for i in (0, 9)]
        self.assertEqual(list(map(float, exact)), [hi, hi])
        self.assertGreater(exact[0], Fraction(1, 10_000))
        self.assertLess(exact[1], Fraction(1, 10_000))
        result = price(values, np.arange(18).reshape(2, 9))
        self.assertEqual(result.incidence, 0.5)
        self.assertEqual(result.excess, float((exact[0] - Fraction(1, 10_000)) / 2))

    def test_true_decimal_tie_and_subnormal_do_not_share_a_verdict(self):
        # (1/16)/625 is exactly 1/10,000. A single subnormal moves the
        # exact mean while the displayed excess still rounds to zero.
        values = np.zeros(625 * 3)
        values[::625] = 1 / 16
        tiny = float.fromhex("0x1p-1074")
        values[626], values[1251] = tiny, -tiny
        result = price(values, np.arange(len(values)).reshape(3, 625))
        self.assertEqual((result.incidence, result.excess), (1 / 3, 0))

    def test_other_limits_are_binary64_values(self):
        hi = float(np.nextafter(0.1, np.inf))
        mask, cost = start_tail([0.1, hi], threshold=0.1)
        self.assertEqual(mask.tolist(), [False, True])
        self.assertEqual(cost, (hi - 0.1) / 2)
        self.assertEqual(price([0.1], [[0]], threshold=0.1).incidence, 0)

    def test_small_all_pair_lotteries_against_dual_bounds(self):
        # Two schedules partition four starts. Both receive equal probability.
        # Exhaust the three possible partitions on every signed four-point grid.
        for ticks in itertools.product((-4, -1, 0, 1, 5), repeat=4):
            lo, hi, _ = bounds(ticks, range(4), 2)
            for j in (1, 2, 3):
                gain = ticks[0] + ticks[j]
                value = max(gain, 0) + max(sum(ticks) - gain, 0)
                self.assertLessEqual(lo, value)
                self.assertLessEqual(value, hi)


class Deposit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        losses, cls.laws = certificate(TILT)
        cls.ticks, cls.scale = signed_ticks(losses)
        cls.support = set(np.argsort(-np.array(losses), kind="stable")[:M].tolist())

    def test_exact_attainment_on_both_sides(self):
        results = [inspect(rows, self.support, self.ticks) for rows in self.laws.values()]
        self.assertEqual([r.breaches for r in results], [99, 324, 243])
        self.assertEqual(len({r.signed for r in results}), 1)
        values = [Fraction(r.overrun, M * K * self.scale) for r in results]
        self.assertEqual(
            [round(float(v * 10**6), 6) for v in values], [16.25181, 19.060034, 23.372229]
        )
        y = sorted(self.ticks[i] for i in self.support)
        self.assertEqual(values[0], Fraction(sum(y[:88]) + sum(y[-11:]), self.scale * M))
        self.assertEqual(values[2], Fraction(sum(t for t in y if t > 0), self.scale * M))

    def test_duplicate_or_missing_start_refused(self):
        rows = self.laws["minimum"].copy()
        duplicate = (rows[0][0], *rows[0][:-1])
        for bad in (rows[:-1], [duplicate, *rows[1:]], [rows[1], *rows[1:]]):
            with self.assertRaises(ValueError):
                inspect(bad, self.support, self.ticks)
