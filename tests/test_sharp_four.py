"""Differential and exact checks for the October 4 certificate generator."""

from fractions import Fraction
import gzip
from itertools import combinations, pairwise
from math import lcm
from pathlib import Path
import random
import unittest

from scripts import sharp_four as four

ROOT = Path(__file__).resolve().parents[1] / "results"


def brute(pool, anchors):
    out = {}
    for i, (need, price) in anchors.items():
        best = None
        for row in combinations(pool, 8):
            if any(b - a < 5 for a, b in pairwise(sorted((*row, i)))):
                continue
            if sum(pool[k][0] for k in row) < need:
                continue
            value = price + sum(pool[k][1] for k in row)
            if best is None or value > best:
                best = value
        out[i] = best
    return out


class SharpFour(unittest.TestCase):
    def test_elimination_pivots_and_fractional_rhs_solution(self):
        matrix = [[0, 1, 1], [1, 1, 0], [1, 0, 1]]
        answer = four.solve(matrix, [1, 2, 6])
        self.assertEqual(answer, [Fraction(7, 2), Fraction(-3, 2), Fraction(5, 2)])
        with self.assertRaisesRegex(ValueError, "singular"):
            four.solve([[1, 1], [1, 1]], [1, 1])

    def test_exact_join_at_capacity_and_spacing_boundary(self):
        pool = {5 * k: (1, -1) for k in range(8)}
        anchors = {-5: (8, 8), 40: (9, 8), 39: (8, 9)}
        self.assertEqual(four.single_anchor(pool, anchors), {-5: 0, 40: None, 39: None})
        # There is only one possible split. Each half is legal on its own.
        del pool[20]
        pool[19] = (1, -1)
        self.assertEqual(four.single_anchor(pool, {-5: (8, 8)}), {-5: None})

    def test_all_eight_subsets_including_zero_price_fillers(self):
        rng = random.Random(194)
        for _ in range(16):
            pool = {
                i: (rng.randrange(-5, 8), -rng.randrange(10)) for i in rng.sample(range(75), 11)
            }
            pool.update({-100: (-1, 0), -94: (-2, 0)})
            anchors = {i: (rng.randrange(-5, 16), rng.randrange(40)) for i in (1, 39, 81)}
            self.assertEqual(four.single_anchor(pool, anchors), brute(pool, anchors))

    def test_bounded_before_integer_conversion(self):
        pool = {5 * k: (0, 0) for k in range(8)}
        for pair in ((2**62, 0), (0, -(2**62)), (1.0, 0), (True, 0)):
            with self.assertRaisesRegex(ValueError, "pricing range"):
                four.single_anchor(pool, {40: pair})

    def test_release_reconstructs_unweighted_basis_and_dual(self):
        doc = four.certificate(ROOT)
        self.assertEqual(doc["b"], "115502051653061281/5279462573028040")
        self.assertEqual((len(doc["prices"]), len(doc["rows"])), (103, 742))
        self.assertEqual(
            Fraction(sum(v for _, v in doc["prices"]), doc["scale"]), Fraction(doc["b"])
        )
        # An equal-ticket implementation must simultaneously represent the
        # inclusion probability and the breach probability with integer counts.
        shortest = lcm(Fraction(9, 3270).denominator, (Fraction(doc["b"]) / 3270).denominator)
        self.assertEqual(shortest, 17_263_842_613_801_690_800)
        self.assertEqual(sum(row[0] for row in doc["rows"]), shortest)
        with gzip.open(ROOT / "fractional/sharp_four.json.gz", "rb") as f:
            self.assertEqual(f.read(), four.encode(doc))
