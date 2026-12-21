"""Independent fixed-anchor searches using tagged companion occurrences."""

from collections import Counter
from fractions import Fraction
from itertools import chain, combinations
from random import Random
import unittest

from scripts.triple_trade import fill, finish, repartition


def legal(row):
    return len(row) == 9 and all(abs(i - j) >= 5 for i, j in combinations(row, 2))


def load(cost, row):
    return sum(cost[i] for i in row)


def pair_threshold(cost, a, b, pool):
    """Minimum feasible limit among all 12,870 assignments, including ties."""
    best = None
    for positions in combinations(range(16), 8):
        left = (a, *(pool[i] for i in positions))
        if not legal(left):
            continue
        right = (b, *(x for i, x in enumerate(pool) if i not in positions))
        if legal(right):
            peak = max(load(cost, left), load(cost, right))
            best = peak if best is None else min(best, peak)
    return best


def triple_threshold(cost, rows):
    """Tripled IDs must occur once per row. Enumerate the remaining assignments."""
    pool = list(chain.from_iterable(row[1:] for row in rows))
    pinned = {i for i, n in Counter(pool).items() if n == 3}
    pool = [i for i in pool if i not in pinned]
    slots = 8 - len(pinned)
    if not 0 <= slots <= 2:
        raise ValueError("tiny oracle requires at least six tripled IDs")
    best = None
    for first in combinations(range(len(pool)), slots):
        unused = [i for i in range(len(pool)) if i not in first]
        for second in combinations(unused, slots):
            third = [i for i in unused if i not in second]
            candidate = [
                (row[0], *pinned, *(pool[i] for i in indices))
                for row, indices in zip(rows, (first, second, third), strict=True)
            ]
            if all(map(legal, candidate)):
                peak = max(load(cost, row) for row in candidate)
                best = peak if best is None else min(best, peak)
    return best


class FixedAnchors(unittest.TestCase):
    def check(self, cost, anchors, pool, result, limit=0):
        self.assertIsNotNone(result)
        self.assertEqual(tuple(row[0] for row in result), tuple(anchors))
        self.assertEqual(Counter(x for row in result for x in row[1:]), Counter(pool))
        for row in result:
            self.assertTrue(legal(row))
            self.assertLessEqual(load(cost, row), limit)

    def test_triangle_and_incompatible_pinned_colors(self):
        # First a triangle at 0,1,2. Then 0,1,5 is a path whose endpoints
        # would have to share a color, despite being distinct anchors.
        for b, near in ((1, 2), (5, 1)):
            pool = (near, *range(20, 170, 10))
            cost = dict.fromkeys((0, b, *pool), -1)
            self.assertIsNone(fill(cost, 0, b, pool))

    def test_anchor_forces_an_entire_alternating_chain(self):
        # Each adjacent gap is 1 or 4. Every second gap is exactly 5.
        pool = tuple(reversed([x for i in range(5, 45, 5) for x in (i, i + 1)]))
        cost = {i: 1 if i % 5 == 0 else -1 for i in (0, 1, *pool)}
        self.assertIsNone(fill(cost, 0, 1, pool, 8))
        result = fill(cost, 0, 1, pool, 9)
        self.check(cost, (0, 1), pool, result, 9)
        self.assertEqual(sorted(result[0]), list(range(0, 45, 5)))

    def test_pair_threshold_against_tagged_enumeration(self):
        rng = Random(991)
        for trial in range(8):
            left = rng.sample(range(0, 180, 10), 9)
            right = [i + rng.randrange(3) for i in rng.sample(range(0, 180, 10), 9)]
            if trial == 0:
                right = left.copy()
            elif trial == 1:
                left, right = list(range(0, 90, 10)), list(range(90, 180, 10))
            a, b = left[0], right[0]
            pool = left[1:] + right[1:]
            rng.shuffle(pool)
            base = (2**91, -(2**93), 0)[trial % 3]
            cost = {i: base + rng.randrange(-15, 16) for i in sorted(set(left + right))}
            expected = pair_threshold(cost, a, b, pool)
            with self.subTest(trial=trial):
                self.assertIsNotNone(expected)
                self.assertIsNone(fill(cost, a, b, pool, expected - 1))
                self.check(cost, (a, b), pool, fill(cost, a, b, pool, expected), expected)

    def test_unbounded_triple_search_finds_the_exact_threshold(self):
        shared = tuple(range(200, 260, 10))
        rng = Random(23)
        for free in (
            ((100, 0, 10), (110, 20, 30), (120, 40, 50)),
            ((100, 0, 10), (110, 0, 20), (120, 20, 100)),
            ((100, 0, 10), (101, 1, 11), (102, 2, 12)),
            ((100, 0, 10), (100, 0, 10), (100, 0, 10)),
        ):
            rows = [(*r, *shared) for r in free]
            anchors = [r[0] for r in rows]
            pool = [x for r in rows for x in r[1:]]
            cost = {i: 2**88 + rng.randrange(-30, 31) for i in sorted(set(anchors + pool))}
            expected = triple_threshold(cost, rows)
            with self.subTest(free=free):
                self.assertIsNotNone(expected)
                self.assertIsNone(repartition(cost, rows, expected - 1, budget=None))
                result = repartition(cost, rows, expected, budget=None)
                self.check(cost, anchors, pool, result, expected)

    def test_only_a_three_way_rotation_can_make_every_row_safe(self):
        shared = tuple(range(40, 110, 10))
        cost = dict.fromkeys(shared, 0) | {0: 0, 10: -9, 20: -6, 110: 9, 120: 6, 130: 0}
        # The row owing 9 needs the -9, whose donor in turn needs the -6.
        # Put the most expensive anchor last to test restoration of row order.
        rows = [(120, 10, *shared), (130, 20, *shared), (110, 0, *shared)]
        self.assertEqual([load(cost, row) for row in rows], [-3, -6, 9])
        for donor in rows[:2]:
            self.assertIsNone(fill(cost, 110, donor[0], rows[2][1:] + donor[1:]))
        self.assertIsNone(repartition(cost, rows, budget=0))
        for result in (repartition(cost, rows, budget=None), finish(cost, rows)):
            self.check(cost, (120, 130, 110), [x for r in rows for x in r[1:]], result)
            self.assertEqual([load(cost, r) for r in result], [0, 0, 0])
            self.assertIn(20, result[0])
            self.assertIn(10, result[2])
            self.assertEqual(finish(cost, result), result)
        self.assertEqual(finish(cost, []), [])

    def test_rejects_bad_sizes_spacing_budgets_and_fractional_costs(self):
        row = tuple(range(0, 90, 10))
        rows = [row, (100, *row[1:]), (110, *row[1:])]
        cost = dict.fromkeys(chain.from_iterable(rows), -1)
        pool = row[1:] * 2
        with self.assertRaises(ValueError):
            fill(cost, 0, 100, pool[:-1])
        with self.assertRaises(ValueError):
            fill(cost, -1, 100, pool)
        for bad in (
            rows[:2],
            [row[:-1], *rows[1:]],
            [(9, *row[1:]), *rows[1:]],
            [(-1, *row[1:]), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                repartition(cost, bad)
        for budget in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                repartition(cost, rows, budget=budget)
        for bad, limit in ((cost | {0: Fraction(1, 2)}, 0), (cost, 0.5)):
            with self.assertRaises((TypeError, ValueError)):
                fill(bad, 0, 100, pool, limit)
            with self.assertRaises((TypeError, ValueError)):
                repartition(bad, rows, limit)
