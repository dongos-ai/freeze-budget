import contextlib
import io
import itertools
import unittest
import numpy as np

from src.policy import L, GAP, FIRST, make_tape, natural, separate, robust, VERTICES
from src.stress import interval, placements


def artificial(n=FIRST + 18):
    rng = np.random.default_rng(202)
    y = rng.integers(0, 3, n)
    bank = rng.dirichlet([1, 1, 1], (n, 5))
    rate = rng.dirichlet([1, 1, 1], n)
    load = rng.integers(0, 20, n)
    v = np.ones(n, dtype=bool)
    return make_tape("2025-01-01", None, y, rate, load, v, bank, rate), y, bank, rate


class TestPolicy(unittest.TestCase):
    def test_no_peeking_or_expert_switch(self):
        tape, y, bank, rate = artificial()
        w = np.array([[0, 0.25, 0.75], [0.4, 0.6, 0], [1, 0, 0], [0, 0, 1]])
        brute = []
        for s in range(FIRST, len(y) - L):
            loss = []
            for age in range(L):
                choices = np.array([bank[s - 1, 0], rate[s - 1], bank[s - 1, age + 1]])
                forecast = w[age] @ choices
                loss.append(np.square(forecast - np.eye(3)[y[s + age]]).sum() / 2)
            brute.append(np.mean(loss))
        np.testing.assert_allclose(tape.loss(w), brute, atol=1e-13)
        expected = -np.inf
        for a, b in itertools.combinations(range(len(brute)), 2):
            if b - a >= GAP:
                expected = max(
                    expected, (brute[a] + brute[b]) / 2 - tape.experts[[a, b]].mean(0).min()
                )
        value, grad, _, plan = separate(tape, w, k=2)
        self.assertAlmostEqual(value, expected, places=6)
        for vertex in VERTICES.values():
            bound = value + np.sum(grad * (vertex - w))
            self.assertGreaterEqual(separate(tape, vertex, k=2)[0] + 1e-7, bound)

    def test_optimizer_bounds(self):
        tapes = [artificial(3000)[0]]
        initial = natural(tapes)
        with contextlib.redirect_stdout(io.StringIO()):
            best, trace = robust(tapes, initial, tol=0.001, max_iter=100)
        np.testing.assert_allclose(best.sum(axis=1), 1)
        self.assertGreaterEqual(best.min(), 0)
        self.assertLessEqual(trace[-1]["gap"], 0.001)
        self.assertLessEqual(separate(tapes[0], best)[0], separate(tapes[0], initial)[0] + 1e-7)

    def test_legal_matched_budgets_and_trigger(self):
        tape = artificial(172800)[0]
        rand, press, _ = placements(tape)
        self.assertEqual(rand.shape, (128, 432))
        self.assertTrue((np.diff(rand, axis=1) >= 5).all())
        self.assertTrue((np.diff(press) >= 5).all())
        stop = press[30]
        tape.load[stop + 1 :] = 1000
        np.testing.assert_array_equal(press[:31], placements(tape)[1][:31])

    def test_bootstrap_unit(self):
        self.assertEqual(interval(np.full(33, 2.0))["lo"], 2)
        self.assertEqual(interval([1, 2, 3], 3)["hi"], 2)
        self.assertEqual(interval([1, 2, 3], 3)["loo_min"], 1.5)
