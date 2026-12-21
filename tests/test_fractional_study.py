"""Synthetic weighted lotteries and independent checks of companion exchanges."""

from collections import Counter
from fractions import Fraction
from itertools import combinations
import unittest
from unittest.mock import patch

from scripts import companion_trades as trades
from scripts import fractional_study as study
from scripts.offsets import complete


def inclusion(rows):
    counts = Counter()
    for row, weight in rows.items():
        for i in row:
            counts[i] += weight
    return counts


def legal(row):
    return len(row) == 9 and all(abs(a - b) >= 5 for a, b in combinations(row, 2))


class FractionalAllocation(unittest.TestCase):
    def test_partial_start_exactly_saturates_a_window(self):
        # Ten full starts and one partial. Only 90 and 91 conflict.
        ranked = [10 * i for i in range(10)] + [91] + list(range(100, 400, 10))
        ticks = {x: 4 if i < 12 else -1 for i, x in enumerate(ranked)}
        n, high, _, _, _ = study.plan(ticks, ranked, 12, Fraction(81, 8))
        self.assertEqual(n, 8)
        # Explicit residual law. Omit each of the first nine IDs equally
        # often and use exactly one member of the conflicting pair per row.
        law = {}
        for keep in combinations(ranked[:9], 8):
            law[keep + (90,)] = 8
            law[keep + (91,)] = 1
        self.assertTrue(all(legal(row) for row in law))
        self.assertEqual(sum(law.values()), 81)
        observed = inclusion(law)
        for i in ranked[:12]:
            self.assertEqual(observed[i], 9 * (n - high.count(i)))
        # The neighboring fraction needs 9*(7+1)=72 visits in just 71 rows.
        self.assertIsNone(study.plan(ticks, ranked, 12, Fraction(71, 7)))

    def test_systematic_fallback_can_return_positive_middle_rows(self):
        # The one high row costs 3-8. Ten remaining positive starts are
        # all well spaced, but ANY nine of them breach. An unchecked
        # systematic remainder would mislabel ten tickets as safe.
        ranked = list(range(0, 140, 5))
        ticks = dict(zip(ranked, [100] * 9 + [3] + [1] * 10 + [-1] * 8, strict=True))
        _, high, cold, middle, _ = study.plan(ticks, ranked, 10, Fraction(9))
        self.assertEqual(sum(ticks[i] for i in high + cold), -5)
        self.assertEqual(middle, ranked[10:20])
        self.assertIsNone(study.build(ticks, ranked, 10, Fraction(9)))

    def test_completion_and_rescoring_across_the_nine_ticket_boundary(self):
        # Below nine all reserved IDs have partial weights. At nine the
        # high block is empty. Above nine a cold ID straddles both layers.
        cases = ((8, 9, 26, 9), (9, 9, 18, 1), (Fraction(28, 3), 11, 34, 3))
        for target, h, size, expected in cases:
            with self.subTest(target=target):
                ranked = [5 * i for i in range(size)]
                ticks = {x: 4 if i < h else -1 for i, x in enumerate(ranked)}
                n, safe = study.build(ticks, ranked, h, target)
                self.assertEqual(n, expected)
                self.assertTrue(all(sum(ticks[x] for x in row) <= 0 for row in safe))
                self.assertEqual(sum(safe.values()), (size - target) * n)
                d, law = complete(ranked, safe, n)
                self.assertEqual(d, n)
                self.assertEqual(inclusion(law), dict.fromkeys(ranked, 9 * n))
                self.assertEqual(sum(law.values()), size * n)
                self.assertTrue(all(legal(row) and mass > 0 for row, mass in law.items()))
                bad = sum(w for row, w in law.items() if sum(ticks[x] for x in row) > 0)
                self.assertEqual(Fraction(bad, n), target)
                if target > 9:
                    # Index 20 supplies one of three units to cold companions
                    # and two to the middle. Each unit gives nine inclusions.
                    split = Counter()
                    for row, weight in safe.items():
                        if ranked[20] in row:
                            split[any(ticks[i] > 0 for i in row)] += weight
                    self.assertEqual(split, {True: 9, False: 18})


class CompanionExchange(unittest.TestCase):
    def test_best_legal_exchange_of_at_most_four_companions(self):
        # Eight close pairs and two isolated anchors. Every legal row must
        # take exactly one from each pair. This allows a complete search by
        # orientation, independent of the implementation's sum-index search.
        first = (0, *range(10, 90, 10))
        for shared, offset in ((False, 0), (False, 1), (True, 0)):
            second = (100, 10 if shared else 11, *range(21, 91, 10))
            cost = dict.fromkeys(second[1:], -5)
            cost.update(dict.fromkeys(first[1:], -1))
            cost[0], cost[100] = 23 + offset, 23

            def load(row):
                return sum(cost[i] for i in row)

            def imbalance(a, b):
                return abs(load(a) - load(b))

            gap = load(first) - load(second)
            best = gap
            for mask in range(256):
                if mask.bit_count() > 4:
                    continue
                a, b = [first[0]], [second[0]]
                for j, (x, y) in enumerate(zip(first[1:], second[1:], strict=True)):
                    if mask & (1 << j):
                        x, y = y, x
                    a.append(x)
                    b.append(y)
                best = min(best, imbalance(a, b))
            a, b = trades.trade(cost, first, second, gap)
            self.assertEqual((a[0], b[0]), (first[0], second[0]))
            self.assertEqual(Counter(a + b), Counter(first + second))
            self.assertTrue(legal(a) and legal(b))
            self.assertLess(best, gap)
            self.assertEqual(imbalance(a, b), best)
            self.assertLess(load(a) ** 2 + load(b) ** 2, load(first) ** 2 + load(second) ** 2)
            if not shared:
                self.assertEqual(len(set(a) - set(first)), 4)

    def test_bounded_sweeps_preserve_counts_and_use_only_local_randomness(self):
        import random

        initial = [tuple(range(k, k + 90, 10)) for k in range(0, 400, 100)]
        before = Counter(i for row in initial for i in row)
        # Each of the first two rows needs one of the larger credits.
        costs = {i: -1 for i in before}
        for k in (0, 100):
            costs[k] = 9
            costs[k + 200] = 7
            costs[k + 210] = -3
        state = random.getstate()
        self.assertIsNone(trades._sweeps(costs, initial, 0))
        rows = trades._sweeps(costs, initial, 8)
        self.assertIsNotNone(rows)
        self.assertEqual(rows, trades._sweeps(costs, initial, 8))
        self.assertEqual(random.getstate(), state)
        self.assertEqual([r[0] for r in rows], [r[0] for r in initial])
        self.assertEqual(Counter(i for row in rows for i in row), before)
        self.assertTrue(all(legal(r) and sum(costs[i] for i in r) <= 0 for r in rows))

    def test_debt_queue_accepts_a_fix_and_rejects_no_improvement(self):
        first, second = tuple(range(0, 90, 10)), tuple(range(100, 190, 10))
        anchors, pool = [first[0], second[0]], first[1:] + second[1:]
        # Hold the initial deal fixed to test the debt queue separately.
        with patch.object(trades, "deal", return_value=[first, second]):
            cost = dict.fromkeys(pool, -1)
            cost[0], cost[100] = 9, 5
            self.assertIsNone(trades.balanced(cost, anchors, pool))
            cost[first[1]], cost[second[1]] = 0, -2
            rows = trades.balanced(cost, anchors, pool)
        self.assertEqual([row[0] for row in rows], anchors)
        self.assertEqual(Counter(i for row in rows for i in row), Counter(first + second))
        self.assertTrue(all(legal(row) and sum(cost[i] for i in row) <= 0 for row in rows))


if __name__ == "__main__":
    unittest.main()
