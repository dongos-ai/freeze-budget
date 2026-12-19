import itertools
import unittest
import dataclasses
import numpy as np

from src.slots import reference, solve, verify


class SlotTests(unittest.TestCase):
    def test_against_enumeration_with_holes_and_ties(self):
        rng = np.random.default_rng(144)
        for n in range(1, 15):
            for _ in range(40):
                weights = rng.integers(-4, 5, n)
                mask = rng.random(n) > 0.17
                gap = int(rng.integers(1, min(6, n + 2)))
                k = int(rng.integers(0, min(n, 5) + 1))
                scores = [
                    sum(int(weights[i]) for i in c)
                    for c in itertools.combinations(np.flatnonzero(mask), k)
                    if all(b - a >= gap for a, b in zip(c, c[1:]))
                ]
                ref = reference(weights, mask, gap, k)
                if not scores:
                    self.assertIsNone(ref)
                    with self.assertRaises(ValueError):
                        solve(weights, mask, gap, k)
                    continue
                plan = solve(weights, mask, gap, k)
                self.assertEqual(max(scores), ref)
                self.assertEqual(plan.value, ref)
                self.assertEqual(solve(weights, mask, gap, k, slow=True), ref)
                self.assertTrue(verify(weights, mask, gap, k, plan))

    def test_tie_reconstruction(self):
        for k in range(21):
            w = np.zeros(100, dtype=int)
            mask = np.ones(100, dtype=bool)
            plan = solve(w, mask, 5, k)
            self.assertTrue(verify(w, mask, 5, k, plan))

    def test_non_greedy_and_tampering(self):
        w = np.array([5, 9, 5, 0])
        ok = np.ones(4, dtype=bool)
        p = solve(w, ok, 2, 2)
        self.assertEqual(p.value, 10)
        self.assertFalse(verify(w, ok, 2, 2, dataclasses.replace(p, value=11)))
        self.assertFalse(verify(w, ok, 2, 2, dataclasses.replace(p, relaxed=11)))
        self.assertFalse(verify(w, ok, 2, 2, dataclasses.replace(p, starts=[1, 2])))

    def test_invalid_args(self):
        for w, m, g, k in [
            ([], [], 1, 1),
            ([1], [1], 1, 1),
            ([1], [True], 1, -1),
            ([2**41], [True], 1, 1),
            ([2.1], [True], 1, 1),
            ([1], [True], 0, 1),
        ]:
            with self.assertRaises(ValueError):
                solve(w, m, g, k)

    def test_forced_negative_marginal(self):
        w = np.array([-100, 100, -100])
        ok = np.ones(3, dtype=bool)
        plan = solve(w, ok, 2, 2)
        self.assertEqual(plan.value, -200)
        self.assertEqual(plan.penalty, -300)
        self.assertTrue(verify(w, ok, 2, 2, plan))
