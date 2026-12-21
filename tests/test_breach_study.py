"""Small exact frequency witnesses, including adjacent incompatible lows."""

from itertools import combinations, pairwise
import random
from unittest import TestCase

from scripts.breach_study import GAP, K, inspect, occupancy, pack, systematic, unavoidable


class TestFrequencySearch(TestCase):
    def test_all_anchors_match_exhaustion(self):
        rng = random.Random(589)
        support = (0, 1, 5, 10, 12, 17, 23, 29, 34, 39, 44, 50, 56)
        legal = [
            row for row in combinations(support, K) if all(b - a >= GAP for a, b in pairwise(row))
        ]
        self.assertEqual({i for r in legal for i in r}, set(support))
        for _ in range(45):
            ticks = [rng.randrange(-10, 16) for _ in range(57)]
            ranked = sorted(support, key=lambda i: (-ticks[i], i))
            free = {i for r in legal if sum(ticks[j] for j in r) <= 0 for i in r}
            self.assertEqual(unavoidable(ticks, ranked), set(support) - free)

    def test_forced_by_separation_and_exact_equality(self):
        support = [0, 1, *range(10, 60, 5)]
        ticks = [0] * 60
        ticks[0] = ticks[1] = -5
        top = support[-1]
        ticks[top] = 10
        ranked = sorted(support, key=lambda i: (-ticks[i], i))
        self.assertEqual(unavoidable(ticks, ranked), {top})
        ticks[top] = 5
        self.assertEqual(unavoidable(ticks, ranked), set())

    def test_capacity_constraint_and_ticket_coverage(self):
        for size in [K, K + 1, 2 * K, 2 * K + 1, 3 * K + 2, 4 * K + 8]:
            high = {0, 4} if size >= 2 * K else {4}
            chosen = pack(high, list(range(100)), size)
            self.assertTrue(high <= chosen)
            self.assertLessEqual(occupancy(chosen), size // K)
            totals = inspect(systematic(sorted(chosen)), chosen, [1] * 100)
            self.assertEqual(totals.breaches, size)
        self.assertIsNone(pack({1, 5}, range(100), 2 * K - 1))
        self.assertEqual(occupancy({1, 6}), 1)
        self.assertEqual(occupancy(set()), 0)
        self.assertEqual(pack(set(), [0], 0), set())
