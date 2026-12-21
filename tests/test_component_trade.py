"""Check the fixed-anchor exchange by assigning individual occurrences directly."""

from collections import Counter
from itertools import combinations
import unittest

from scripts.component_trade import trade


def legal(row):
    return len(row) == 9 and all(abs(a - b) >= 5 for a, b in combinations(row, 2))


def load(cost, row):
    return sum(cost[i] for i in row)


def brute(cost, first, second):
    """All 12,870 assignments of eight tagged companions, including the input."""
    pool = first[1:] + second[1:]
    best = abs(load(cost, first) - load(cost, second))
    for part in combinations(range(16), 8):
        left = (first[0], *(pool[i] for i in part))
        if not legal(left):
            continue
        right = (second[0], *(q for i, q in enumerate(pool) if i not in part))
        if legal(right):
            best = min(best, abs(load(cost, left) - load(cost, right)))
    return best


class FixedAnchorTrade(unittest.TestCase):
    def check_optimum(self, cost, first, second):
        gap = load(cost, first) - load(cost, second)
        optimum = brute(cost, first, second)
        move = trade(cost, first, second, gap)
        if optimum == abs(gap):
            self.assertIsNone(move)
            return None
        self.assertIsNotNone(move)
        a, b = move
        self.assertEqual((a[0], b[0]), (first[0], second[0]))
        self.assertEqual(Counter(a + b), Counter(first + second))
        self.assertTrue(legal(a) and legal(b))
        after = load(cost, a), load(cost, b)
        self.assertEqual(abs(after[0] - after[1]), optimum)
        self.assertLess(sum(x * x for x in after), sum(load(cost, r) ** 2 for r in (first, second)))
        return move

    def test_only_an_eight_for_eight_exchange_can_clear_the_debt(self):
        first, second = (100, *range(0, 40, 5)), (110, *range(1, 41, 5))
        cost = dict.fromkeys(first[1:], -1) | dict.fromkeys(second[1:], -3)
        cost.update({100: 18, 110: 6})
        a, b = self.check_optimum(cost, first, second)
        self.assertEqual((load(cost, a), load(cost, b)), (-6, -2))
        self.assertEqual(set(a[1:]), set(second[1:]))
        self.assertEqual(set(b[1:]), set(first[1:]))

    def test_odd_components_must_offset_and_shared_ids_stay_split(self):
        shared = (40, 50, 60, 70, 80)
        first, second = (100, 0, 5, 21, *shared), (110, 1, 20, 25, *shared)
        cost = dict.fromkeys(shared, 0) | {100: 15, 110: 0, 0: 5, 1: 0, 5: 5, 20: -1, 21: 3, 25: -1}
        # Each three-item block must swap together. A single flip alone
        # would create one ten-item row and one eight-item row.
        a, b = self.check_optimum(cost, first, second)
        self.assertEqual((load(cost, a), load(cost, b)), (13, 13))
        for row in (a, b):
            self.assertTrue(set(shared).issubset(row))

    def test_all_singletons_and_large_integer_precision(self):
        # Every subset of eight is legal. Tiny differences ride on a shared
        # large component, so floating-point sorting would collapse candidates.
        first, second = tuple(range(0, 90, 10)), tuple(range(100, 190, 10))
        cost = {i: 2**90 + i // 10 for i in first + second}
        cost[first[0]] += 1
        a, b = self.check_optimum(cost, first, second)
        self.assertEqual(abs(load(cost, a) - load(cost, b)), 1)

    def test_fixed_anchors_pin_the_entire_chain(self):
        first, second = tuple(range(0, 45, 5)), tuple(range(1, 46, 5))
        cost = dict.fromkeys(first, 4) | dict.fromkeys(second, -5)
        self.assertIsNone(self.check_optimum(cost, first, second))

    def test_unchanged_difference_and_invalid_inputs(self):
        first, second = tuple(range(0, 90, 10)), tuple(range(100, 190, 10))
        cost = dict.fromkeys(first + second, 0)
        cost[first[0]] = 7
        self.assertIsNone(trade(cost, first, second, 7))
        for left, gap in ((first[:-1], 7), (first, 6), ((0, *first[2:], 20), 7)):
            with self.subTest(left=left, gap=gap), self.assertRaises(ValueError):
                trade(cost, left, second, gap)


if __name__ == "__main__":
    unittest.main()
