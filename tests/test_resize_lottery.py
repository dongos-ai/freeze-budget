"""Exact checks on small, fully specified lotteries."""

from collections import Counter
from fractions import Fraction
from itertools import combinations, pairwise
import unittest

from scripts.resize_lottery import resize


class ResizeLottery(unittest.TestCase):
    def audit(self, law, width, k, gap):
        actual, residual = resize(law, width, k=k, gap=gap)
        ids = set().union(*law)
        size = len(ids) * width
        self.assertIsInstance(actual, Counter)
        self.assertEqual(sum(actual.values()), size)
        counts = Counter()
        for row, copies in actual.items():
            self.assertIs(type(copies), int)
            self.assertGreater(copies, 0)
            self.assertEqual(len(row), k)
            self.assertTrue(all(j - i >= gap for i, j in pairwise(row)))
            for i in row:
                counts[i] += copies
        self.assertEqual(counts, dict.fromkeys(ids, k * width))

        # Independent rational check. For a penalty in [0, 1], the largest
        # possible rise assigns 1 precisely where the probability increased.
        # The same maximum applies to the drop by taking the complement.
        old = {row: Fraction(w * size, sum(law.values())) for row, w in law.items()}
        self.assertEqual(residual, sum(x % 1 for x in old.values()))
        self.assertLess(residual, len(law))
        rise = sum(max(0, n - old.get(row, 0)) for row, n in actual.items())
        self.assertLessEqual(rise, residual)
        return actual, residual

    def test_four_triples_to_six_rows_and_exact_repeat(self):
        # Each original row has ideal weight 1.5. After flooring, every
        # start needs one occurrence. One offset reproduces an existing row.
        law = {(0, 1, 2): 1, (0, 4, 5): 1, (1, 3, 5): 1, (2, 3, 4): 1}
        original = law.copy()
        rows, residual = self.audit(law, 1, 3, 1)
        self.assertEqual(rows, {**law, (0, 2, 4): 1, (1, 3, 5): 2})
        self.assertEqual(residual, 2)
        self.assertEqual(self.audit(law, 2, 3, 1), (dict.fromkeys(law, 3), 0))
        self.assertEqual(law, original)

    def test_penalty_bound_can_be_tight(self):
        law = {(0, 1): 2, (2, 3): 2, (0, 3): 1, (1, 2): 1}
        rows, residual = self.audit(law, 1, 2, 1)
        # Charge only for the two chronological pairs, absent from the input.
        self.assertEqual(rows, {(0, 1): 1, (2, 3): 1, (0, 2): 1, (1, 3): 1})
        paid = rows[0, 2] + rows[1, 3]
        self.assertEqual(Fraction(paid, 4), Fraction(residual, 4))

    def test_saturated_conflict_windows_and_order_independence(self):
        # Each legal ticket intersects both {0, 1} and {5, 6} exactly once.
        law = {(0, 5): 1, (1, 6): 1, (0, 6): 2, (1, 5): 2}
        for q in range(1, 9):
            rows, residual = self.audit(law, q, 2, 4)
            rev = dict(reversed(list(law.items())))
            other, count = resize(rev, q, gap=4, k=2)
            self.assertEqual((list(rows.items()), residual), (list(other.items()), count))

    def test_large_denominators_sparse_ids_and_default_spacing(self):
        huge = 10**100
        ids = tuple(huge + 5 * i for i in range(10))
        law = dict.fromkeys(combinations(ids, 9), huge + 1)
        rows, residual = resize(law, huge)
        self.assertEqual((rows, residual), (dict.fromkeys(law, huge), 0))

        # This tiny minority weight must change the floor even at 10**100.
        law = {(0, 1): huge, (2, 3): huge, (0, 3): 1, (1, 2): 1}
        rows, residual = self.audit(law, 1, 2, 1)
        self.assertEqual((rows[0, 1], rows[2, 3], residual), (1, 1, 2))

    def test_all_uniform_pairs_on_four_ids_with_small_weights(self):
        # Opposite edges carry equal weight in every regular four-vertex law.
        pairs = list(combinations(range(4), 2))
        for a in range(4):
            for b in range(4):
                for c in range(4):
                    weights = (a, b, c, c, b, a)
                    law = {row: n for row, n in zip(pairs, weights, strict=True) if n}
                    if law:
                        for width in (1, 2, 5):
                            self.audit(law, width, 2, 1)

    def test_invalid_inputs(self):
        for law in (
            {},
            [((0, 5), 1)],
            {"05": 1},
            {(0,): 1},
            {(False, 5): 1},
            {(0, 5.0): 1},
            {(-5, 0): 1},
            {(5, 0): 1},
            {(5, 5): 1},
            {(0, 4): 1},
            {(0, 5): 1, (1, 6): 2},
            {(0, 5): 1, (0, 6): 1},
        ):
            with self.subTest(law=law), self.assertRaises(ValueError):
                resize(law, 1, k=2)
        for bad in (True, False, 0, -1, 1.0, Fraction(1, 2), "1"):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    resize({(0, 5): bad}, 1, k=2)
                for key in ("width", "gap", "k"):
                    args = {"width": 1, "k": 2, "gap": 5, **{key: bad}}
                    with self.assertRaises(ValueError):
                        resize({(0, 5): 1}, **args)


if __name__ == "__main__":
    unittest.main()
