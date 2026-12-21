"""Small integer lotteries with a sharp, nonintegral lower price."""

from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import combinations
import unittest

from scripts.resolution_check import audit


# With three high starts (+2) and three low (-1), a ticket is safe iff
# it holds at most one high. There are 9q high occurrences on 6q tickets.
# Every breach can absorb two extra highs, so at least ceil(3q/2) breach.
HIGH = (0, 5, 10)
LOW = (15, 20, 25)
TICKS = {i: 2 if i in HIGH else -1 for i in HIGH + LOW}
BASE = Counter({HIGH: 1, (0, 5, 15): 1, (0, 15, 20): 1, (5, 15, 25): 1, (10, 20, 25): 2})
DOUBLE = [[3, *HIGH]] + [[1, h, a, b] for h in HIGH for a, b in combinations(LOW, 2)]
PRICE = Fraction(3, 2)


def entry(q=2, count=3, parts=None):
    return dict(q=q, breaches=count, parts=parts or [], rows=[] if parts else deepcopy(DOUBLE))


def check(entries, *, base=BASE, lower=PRICE, ticks=TICKS):
    return audit(ticks, base, lower, entries, len(entries) + 1, m=6, k=3, gap=5)


class ResolutionCheck(unittest.TestCase):
    def test_new_resolution_beats_repetition_and_gaps_are_retained(self):
        self.assertEqual(check([]), [2])
        self.assertEqual(check([entry(2, 4, [1, 1])]), [2, 4])
        ledger = [
            entry(),
            entry(3, 5, [1, 2]),
            entry(4, 7, [1, 1, 2]),  # Nonoptimal but feasible. The floor is six.
            entry(5, 8, [2, 3]),
            entry(6, 9, [2, 2, 2]),
        ]
        self.assertEqual(check(ledger), [2, 3, 5, 7, 8, 9])
        ledger[2] = entry(4, 6, [2, 2])
        self.assertEqual(check(ledger), [2, 3, 5, 6, 8, 9])

    def test_strict_sign_and_ceil_are_exact_at_sub_float_differences(self):
        # All nine safe rows in DOUBLE sum to exactly zero. Move one tick
        # so that (0,20,25) breaches while the original count stays fixed.
        ticks = {i: x << 150 for i, x in TICKS.items()}
        self.assertEqual(check([entry()], ticks=ticks), [2, 3])
        ticks[0] += 1
        ticks[15] -= 1
        self.assertEqual(check([entry(count=4)], ticks=ticks), [2, 4])
        with self.assertRaises(ValueError):
            check([entry()], ticks=ticks)
        with self.assertRaises(ValueError):
            check([entry()], lower=PRICE + Fraction(1, 2**150))
        with self.assertRaises(ValueError):
            check([], lower=Fraction(1))

    def test_reject_legal_table_worse_than_original_repeated(self):
        # All nine two-high tickets breach. Total mass and degrees still match.
        rows = [[1, a, b, z] for a, b in combinations(HIGH, 2) for z in LOW] + [[3, *LOW]]
        with self.assertRaisesRegex(ValueError, "price bounds"):
            check([dict(entry(), rows=rows, breaches=9)])

    def test_bad_base_or_support(self):
        for ticket, mass in (
            ((0, 10, 5), 1),
            ((0, 5, 5), 1),
            ((0, 5, 11), 1),
            ((False, 5, 10), 1),
            (HIGH, True),
            (HIGH, 1.0),
            (HIGH, -1),
            (HIGH, 2),
        ):
            base = BASE.copy()
            del base[HIGH]
            base[ticket] = mass
            with self.subTest(ticket=ticket, mass=mass), self.assertRaises(ValueError):
                check([], base=base)
        for ticks in ({}, {**TICKS, 0: 2.0}, {**TICKS, 5: True}):
            with self.assertRaises(ValueError):
                check([], ticks=ticks)
        with self.assertRaises(ValueError):
            audit(TICKS, BASE, PRICE, [], maximum=1)

    def test_reject_bad_weights_support_marginals_and_canonical_order(self):
        for value in (0, -1, True, 3.0):
            with self.subTest(weight=value), self.assertRaises(ValueError):
                check([dict(entry(), rows=[[value, *HIGH], *DOUBLE[1:]])])
        for rows in (
            [[1, *HIGH], [2, *HIGH], *DOUBLE[1:]],  # Same law, duplicate row.
            DOUBLE[::-1],
            [[3, 0, 10, 5], *DOUBLE[1:]],
            [[3, 0, 0, 10], *DOUBLE[1:]],
            [[3, 0, 5, 11], *DOUBLE[1:]],
            [[3, 0, 5], *DOUBLE[1:]],
            [[3, False, 5, 10], *DOUBLE[1:]],
            [DOUBLE[0], [2, *DOUBLE[1][1:]], *DOUBLE[3:]],  # Same mass and breach count.
        ):
            with self.subTest(first=rows[0]), self.assertRaises(ValueError):
                check([dict(entry(), rows=rows)])

    def test_no_circular_or_ambiguous_receipts(self):
        for patch in (
            {"q": 2.0},
            {"q": 3},
            {"breaches": True},
            {"breaches": 4},
            {"parts": [1, 1]},
            {"parts": None},
            {"rows": []},
            {"extra": 0},
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                check([dict(entry(), **patch)])
        for parts in ([3], [1, 1], [0, 1, 2], [2, 1], [True, 2], [-1, 2, 2]):
            with self.subTest(parts=parts), self.assertRaises(ValueError):
                check([entry(), entry(3, 5, parts)])
        with self.assertRaises(ValueError):
            check([entry(), entry(3, 6, [1, 2])])
        with self.assertRaises(ValueError):
            audit(TICKS, BASE, PRICE, [], maximum=2, m=6, k=3)
