"""Literal distributions on legal schedules and independent integer decisions."""

from itertools import combinations
import unittest

import numpy as np
from scipy.optimize import linprog

from src.reserve import STEPS, score
from src.tilt import bounds, schedules, prefix_risks, protect_tilt
from verify_tilt import charges, indices, worst, replay, B


class CappedLaw(unittest.TestCase):
    def test_heap_prices_every_prefix_against_sort(self):
        rng = np.random.default_rng(124)
        for d in (
            np.zeros(73),
            np.repeat(-1.0, 85),
            rng.normal(size=613),
            rng.integers(-2, 3, size=501) / 11,
        ):
            result = prefix_risks(d)
            oracle = [bounds(d[:j], [(11, 10)])[0] for j in range(1, len(d) + 1)]
            np.testing.assert_allclose(result, oracle, rtol=1e-12, atol=1e-15)

    def test_attaining_law_against_explicit_schedule_lp(self):
        rng = np.random.default_rng(11)
        for n, k, gap, p, q in [
            (7, 2, 2, 11, 10),
            (15, 3, 3, 5, 4),
            (21, 2, 5, 2, 1),
            (23, 2, 5, 1, 1),
        ]:
            a = np.array([row for row in combinations(range(n), k) if np.min(np.diff(row)) >= gap])
            incidence = np.eye(n)[a].sum(axis=1)
            for d in (rng.normal(size=n), np.arange(n) % 3):
                result = linprog(
                    -d[a].mean(axis=1),
                    A_ub=incidence.T,
                    b_ub=np.full(n, p * k / (q * n)),
                    A_eq=np.ones((1, len(a))),
                    b_eq=[1],
                    method="highs",
                )
                self.assertTrue(result.success)
                actual = schedules(d, k, gap, p, q)
                self.assertTrue(np.all(np.diff(actual, axis=1) >= gap))
                np.testing.assert_allclose(-result.fun, d[actual].mean(), atol=1e-11)
                self.assertAlmostEqual(bounds(d, [(p, q)])[0], -result.fun)

    def test_full_session_inclusion_is_exact(self):
        risk = np.sin(np.arange(3597) * 0.9)
        got = schedules(risk)
        self.assertEqual(got.shape, (1090, 9))
        counts = np.bincount(got.ravel(), minlength=3597)
        self.assertTrue(np.all(counts[np.argsort(risk)[:327]] == 0))
        self.assertEqual(int(np.sum(counts == 3)), 3270)
        self.assertAlmostEqual(risk[got].mean(), np.sort(risk)[327:].mean())

    def test_impossible_marginals_and_bad_requests(self):
        with self.assertRaisesRegex(ValueError, "spacing"):
            schedules([9.0, 8.0, 7.0, 6.0, 0.0, 0.0], count=2, gap=3, p=2, q=1)
        for seq in ([np.nan], [], [[1, 2]]):
            with self.assertRaises(ValueError):
                bounds(seq)
        with self.assertRaises(ValueError):
            bounds([1, 2], [(9, 10)])
        with self.assertRaises(ValueError):
            schedules([1, 2], count=True)

    def test_uncapped_credit_can_break_after_appending_zero(self):
        # One large negative charge and ten smaller positive charges are not enough
        # to show the hazard when the negative charge is already entirely excluded.
        # With ten charges, the lowest carries 1/100 of the mass. At eleven it vanishes.
        raw = np.array([0.00012] * 9 + [-0.003])
        self.assertLess(bounds(raw, [(11, 10)])[0], 0.000099)
        self.assertGreater(bounds(np.r_[raw, 0.0], [(11, 10)])[0], 0.000099)


class DelayedTilt(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(20261001)
        self.a = rng.dirichlet([2, 5, 2], size=(91, 4))
        self.b = rng.dirichlet([4, 3, 1], size=(91, 4))
        self.y = rng.integers(0, 3, 94, dtype=np.int32)

    def check(self, a, b, y, shared, all_cuts=False):
        answer = protect_tilt(a, b, y, shared)
        cert = dict(
            base=answer.base.tolist(),
            target=answer.target.tolist(),
            labels=y.tolist(),
            levels=answer.steps.tolist(),
        )
        n = len(a)
        cuts = range(n) if all_cuts else indices(n)
        proof, _ = replay(cert, points=cuts, shared=shared)
        np.testing.assert_allclose(
            answer.accounts[list(cuts)], np.array(proof)[:, 1:], rtol=1e-12, atol=1e-15
        )
        realized = prefix_risks(score(answer.forecast, y) - score(a, y))
        self.assertLessEqual(realized.max(), 0.0001)
        return answer, cert

    def test_direct_every_completion_chosen_and_next(self):
        for shared in (True, False):
            self.check(self.a, self.b, self.y, shared, True)
            # Nonmonotone improvement, ties and repetitive labels.
            a = np.tile([0.25, 0.5, 0.25], (91, 4, 1))
            b = np.tile([0.9, 0.05, 0.05], (91, 4, 1))
            self.check(a, b, np.zeros_like(self.y), shared)
            out, _ = self.check(a, a, self.y, shared)
            self.assertTrue(np.all(out.steps == STEPS))

    def test_long_moving_order_and_causality(self):
        a = np.tile(self.a, (10, 1, 1))
        b = np.tile(self.b, (10, 1, 1))
        y = np.resize(self.y, len(a) + 3)
        out, _ = self.check(a, b, y, True)
        for i in (0, 2, 4, 5, 10, 11, 70, 209, 617, 909):
            changed = y.copy()
            changed[max(0, i - 1) :] = (changed[max(0, i - 1) :] + 1) % 3
            alt = protect_tilt(a, b, changed)
            np.testing.assert_array_equal(alt.steps[: i + 1], out.steps[: i + 1])
            np.testing.assert_array_equal(alt.accounts[: i + 1], out.accounts[: i + 1])

    def test_verify_integer_cut_and_mutation(self):
        out, cert = self.check(self.a, self.b, self.y, True)
        j = next(j for j, x in enumerate(out.steps) if x < STEPS)
        cert["levels"][j] += 1
        with self.assertRaisesRegex(ValueError, "unaffordable"):
            replay(cert, [j])
        zeros = [[0, 0, 0]] * 4
        with self.assertRaises(ValueError):
            worst(0, [], zeros, [0])
        # Exhaust all 16,385 levels for one start. Each age is individually adversarial.
        a, b = cert["base"][0], cert["target"][0]
        maximum = max(k for k in range(STEPS + 1) if sum(map(max, charges(a, b, k))) <= B)
        self.assertEqual(out.steps[0], maximum)

    def test_invalid_streams(self):
        for y in (self.y[:-1], self.y.astype(float), np.full_like(self.y, 3)):
            with self.assertRaises(ValueError):
                protect_tilt(self.a, self.b, y)
        with self.assertRaises(ValueError):
            protect_tilt(self.a, self.b, self.y, 1)
