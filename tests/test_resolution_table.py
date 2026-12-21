"""Synthetic fixed-width tables. All costs here are already threshold-centered."""

from collections import Counter
from itertools import pairwise
import unittest

from scripts.resolution_table import build


class ResolutionTable(unittest.TestCase):
    def setUp(self):
        # A hot start is safe with eight cold companions. The first nine
        # can also appear together on the same (strictly breaching) row.
        self.ids = tuple(range(0, 3270 * 5, 5))
        self.ticks = {s: 4 if j < 18 else -1 for j, s in enumerate(self.ids)}

    def audit(self, law, q, expected):
        self.assertIsInstance(law, Counter)
        self.assertEqual(sum(law.values()), 3270 * q)
        degrees = Counter()
        breached = Counter()
        for row, copies in law.items():
            self.assertIsInstance(row, tuple)
            self.assertEqual(len(row), 9)
            self.assertTrue(all(j - i >= 5 for i, j in pairwise(row)))
            self.assertIs(type(copies), int)
            self.assertGreater(copies, 0)
            for i in row:
                degrees[i] += copies
            if sum(self.ticks[i] for i in row) > 0:
                breached[row] = copies
        self.assertEqual(degrees, dict.fromkeys(self.ids, 9 * q))
        self.assertEqual(sum(breached.values()), expected)
        return breached

    def test_partial_top_nine_cannot_be_rounded_independently(self):
        # B=38, q=5 forces auxiliary n=45 and both middle layers.
        # Each of the top nine has 38 bad and 7 safe occurrences.
        for q, count in ((1, 8), (2, 15), (5, 38)):
            with self.subTest(width=q):
                law = build(self.ticks, self.ids, 18, q, count)
                self.assertEqual(self.audit(law, q, count), {self.ids[:9]: count})

    def test_integral_repetition_and_fractional_boundary_above_nine(self):
        for q, count in ((4, 36), (6, 57), (3, 31)):
            with self.subTest(width=q):
                law = build(self.ticks, list(self.ids), 18, q, count)
                self.audit(law, q, count)
        smaller = build(self.ticks, self.ids, 18, 2, 19)
        larger = build(self.ticks, self.ids, 18, 6, 57)
        self.assertEqual(larger, {row: 3 * copies for row, copies in smaller.items()})

    def test_conflicting_residual_is_a_failed_proposal(self):
        ids = (0, 4, *self.ids[2:])
        ticks = dict(zip(ids, self.ticks.values(), strict=True))
        self.assertIsNone(build(ticks, ids, 18, 5, 38))
        self.assertIsNone(build(dict.fromkeys(self.ids, 1), self.ids, 18, 5, 38))

    def test_strict_integer_threshold_and_rescoring(self):
        # In chronological offset sampling each ticket contains a single
        # entry from the most expensive group or none. Preserve unit slack
        # even at a magnitude where binary64 would lose it.
        ids = list(range(3270))
        scale = 1 << 70
        ticks = [8 * scale] + [-scale] * 3269
        law = build(ticks, ids, 0, 1, 0)
        self.assertEqual(sum(law.values()), 3270)
        self.assertTrue(all(sum(ticks[i] for i in row) <= 0 for row in law))
        ticks[0] += 1
        self.assertIsNone(build(ticks, ids, 0, 1, 0))

    def test_malformed_parameters_and_costs(self):
        for args in ((-1, 1, 1), (18, 0, 1), (18, 33, 1), (18, 1, -1), (18, 1, 8.0)):
            with self.assertRaises(ValueError):
                build(self.ticks, self.ids, *args)
        for ids in (self.ids[:-1], (0, *self.ids[:-1]), (5, 0, *self.ids[2:])):
            with self.assertRaises(ValueError):
                build(self.ticks, ids, 18, 1, 8)
        for bad in ({}, {**self.ticks, 0: 4.5}):
            with self.assertRaises(ValueError):
                build(bad, self.ids, 18, 1, 8)
