"""Small incidence programs with analytic optima and explicit legal completions."""

from collections import Counter
from fractions import Fraction
from itertools import pairwise
import unittest

import numpy as np
from scipy.sparse import csr_matrix

from scripts import reweight_study as study


def face(free):
    """At t=1, the free needs are 9, the fixed need 7 and each discount 2."""
    hot = [5 * j for j in range(free)]
    fixed, edge = 50, 55
    cold = list(range(60, 100, 5))
    x = {**dict.fromkeys(hot, 17), fixed: 15, edge: -1, **dict.fromkeys(cold, -3)}
    rows = [(a, *cold) for a in [*hot, fixed]]
    # A fixed-anchor row can replace exactly one cold ID with the edge.
    rows.extend((fixed, edge, *(j for j in cold if j != omitted)) for omitted in cold)
    return x, [*hot, fixed], cold, edge, rows


class ReweightStudy(unittest.TestCase):
    def test_maximum_free_fill_follows_from_the_cold_marginals(self):
        for free in (1, 9):
            x, anchors, cold, edge, rows = face(free)
            # If each free anchor gets u, each cold ID requires omitting
            # that ID from free*u fixed mass. All eight omissions share
            # one unit of fixed mass, so u <= 1/(8*free). This attains it.
            fill = Fraction(1, 8 * free)
            expected = [fill] * free + [0] + [Fraction(1, 8)] * 8
            slack = [-sum(x[i] for i in row) for row in rows]
            best = sum(w * cost for w, cost in zip(expected, slack, strict=True))
            self.assertEqual(best, 9 - 9 * free * fill)
            with self.subTest(free=free):
                weights = study.mass(x, rows, anchors, cold, edge, free, 9)
                np.testing.assert_allclose(weights, list(map(float, expected)), rtol=0, atol=1e-8)
                self.assertAlmostEqual(float(weights @ slack), float(best), places=6)

    def test_legal_quartets_require_an_exact_final_sign_and_cross_spacing(self):
        # Both pairings look exactly tight in binary64. Moving the anchor
        # by one raw integer tick changes feasibility without changing need.
        huge = 2**60
        ids = np.asarray([[0, 5, 10, 15], [20, 25, 30, 35]], dtype=np.int32)

        def propose(anchor, tick, existing=()):
            cost = dict.fromkeys(range(0, 40, 5), -huge)
            cost[anchor] = tick
            return list(
                study.additions(
                    anchor,
                    tick / (8 * huge),
                    cost,
                    ids,
                    np.asarray([0.5, 0.5]),
                    np.random.default_rng(0),
                    10,
                    2,
                    set(existing),
                )
            )

        expected = [(40, *range(0, 40, 5))]
        self.assertEqual(propose(40, 8 * huge), expected)
        self.assertEqual(propose(40, 8 * huge + 1), [])
        self.assertEqual(propose(39, 8 * huge), [])
        self.assertEqual(propose(40, 8 * huge, expected), [])

    def test_quartet_sort_preserves_ties_and_original_positions(self):
        class Draws:
            def integers(self, *args, **kwargs):
                return np.asarray(
                    [[1, 2, 3, 4], [4, 3, 0, 2], [1, 1, 3, 4], [0, 1, 2, 3]],
                    dtype=np.int32,
                )

        # IDs 4 and 5 conflict, even though their ranks differ. The first
        # two rows tie by total discount. Only those two survive.
        pool = [4, 5, 10, 15, 20]
        ids, weights = study.quartets(pool, [1.0] * 5, 4, Draws())
        self.assertEqual(ids.tolist(), [[5, 10, 15, 20], [4, 10, 15, 20]])
        self.assertEqual(weights.tolist(), [4.0, 4.0])

    def test_flooring_boundary_mass_can_raise_the_required_scale(self):
        x, _, _, edge, rows = face(1)
        # Nine more expensive starts only appear in the residual.
        x.update(dict.fromkeys(range(100, 145, 5), 100))
        middle = [*range(150, 195, 5), edge]
        x.update(dict.fromkeys(middle[:-1], 0))
        ranked = sorted(x, key=lambda i: (-x[i], i))
        weights = [1 / 8, 0] + [1 / 8] * 8
        for den, scale in ((8, 8), (10, 11)):
            # At D=10 the eight edge rows weigh 11 each. The middle adds
            # 9 more edge copies, giving 97 > 90 and forcing scale 11.
            data = study.finish(x, ranked, middle, rows, weights, den=den)
            self.assertEqual(data["scale"], scale)
            copies = [ids for w, *ids in data["rows"] for _ in range(w)]
            self.assertEqual(len(copies), len(x) * scale)
            counts = Counter(i for row in copies for i in row)
            self.assertEqual(dict(counts), dict.fromkeys(x, 9 * scale))
            self.assertTrue(all(len(row) == 9 for row in copies))
            self.assertTrue(all(b - a >= 5 for row in copies for a, b in pairwise(row)))
            bad = sum(sum(x[i] for i in row) > 0 for row in copies)
            self.assertEqual(data["b"], str(Fraction(bad, scale)))
            if den == 8:
                self.assertEqual(data["b"], "79/8")

    def test_residual_tickets_can_be_safe_and_middle_fallback_can_be_unsafe(self):
        ids = list(range(0, 90, 5))
        safe = study.finish(dict.fromkeys(ids, 0), ids, ids[:9], [], [], den=2)
        self.assertEqual(safe["b"], "0")
        self.assertEqual(sum(row[0] for row in safe["rows"]), 36)
        # The remainder heuristic falls back to systematic tickets when
        # there are too few cheap starts. All those rows breach here.
        cost = dict.fromkeys(ids, 1)
        cost[ids[9]] = -1
        with self.assertRaisesRegex(ValueError, "unsafe middle"):
            study.finish(cost, ids, ids[:10], [], [], den=2)

    def test_refinement_can_correct_roundoff_or_leave_a_singular_basis_alone(self):
        target = np.array([1.0, 2.0])
        noisy = np.array([1.0001, 1.9999])
        corrected = study.refine(csr_matrix(np.eye(2)), target, noisy)
        np.testing.assert_array_equal(corrected, target)
        singular = csr_matrix([[1.0, 1.0], [1.0, 1.0]])
        original = np.array([0.5, 0.5])
        np.testing.assert_array_equal(study.refine(singular, np.ones(2), original), original)
