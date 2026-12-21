"""Small exact checks for frequency budgets, with separate rounding and packing."""

from collections import Counter
from fractions import Fraction as F
from itertools import product
import random
from unittest import TestCase

from scripts.frontier_prices import basis, frontier
from scripts.frontier_study import hot, _exchange


def exhaustive(ticks, forced, q, k=3, gap=2):
    """Try all integral incidence counts on the half-ticket or whole-ticket grid."""
    d = q.denominator
    free = sorted(set(ticks) - forced)
    best = 0
    for values in product(range(k * d + 1), repeat=len(free)):
        if sum(values) > k * (q * d - len(forced) * d):
            continue
        u = {**dict.fromkeys(forced, k * d), **dict(zip(free, values, strict=True))}
        gain = -sum(ticks[i] * u[i] for i in free)
        if gain <= best:
            continue
        if all(sum(u.get(j, 0) for j in range(i, i + gap)) <= q * d for i in u):
            best = gain
    return F(best, d)


def credit(p, ticks, forced, q, k=3, gap=2):
    """Evaluate the relaxation's dual independently."""
    extra = 0
    for j in set(ticks) - forced:
        cover = sum(v for a, v in p.windows.items() if a <= j < a + gap)
        extra += k * max(0, -ticks[j] - p.total - cover)
    spent = p.total * k * (q - len(forced))
    for a, v in p.windows.items():
        spent += v * (q - k * sum(j in forced for j in range(a, a + gap)))
    return spent + extra


class IntervalPrices(TestCase):
    def setUp(self):
        self.forced = {0, 10}
        self.ticks = {0: 100, 10: 90, 1: -7, 2: -6, 4: -5, 6: -4, 8: -3}

    def check_piece(self, p, ticks, forced, k=3, gap=2):
        self.assertGreater(p.right, p.left)
        self.assertGreaterEqual(p.total, 0)
        self.assertTrue(all(v > 0 for v in p.windows.values()))
        for q, u in ((p.left, p.start), (p.right, p.end)):
            self.assertTrue(all(0 < v <= k for v in u.values()))
            self.assertEqual(sum(u.values()), k * q)
            self.assertTrue(all(u[i] == k for i in forced))
            self.assertTrue(all(sum(u.get(j, 0) for j in range(i, i + gap)) <= q for i in u))
            primal = -sum(ticks[i] * v for i, v in u.items() if i not in forced)
            self.assertEqual(primal, credit(p, ticks, forced, q, k, gap))

    def test_window_price_creates_noninteger_breakpoint(self):
        s = frontier(self.ticks, self.ticks, self.forced, 3, 3, 2)
        self.assertEqual([(p.left, p.right) for p in s], [(3, F(9, 2)), (F(9, 2), 6)])
        for p in s:
            self.check_piece(p, self.ticks, self.forced)
        for q in map(F, ("3", "7/2", "4", "9/2", "5", "11/2", "6")):
            p = next(p for p in s if p.left <= q <= p.right)
            self.assertEqual(
                credit(p, self.ticks, self.forced, q), exhaustive(self.ticks, self.forced, q)
            )
        d, rows = hot(s[0].end, F(9, 2), self.forced, 3, 2)
        self.assertEqual((d, sum(rows.values())), (2, 9))
        self.assertTrue(all(self.forced.intersection(r) for r in rows))

    def test_sparse_prices_against_exhaustive_incidence_search(self):
        rng = random.Random(41)
        for _ in range(12):
            ticks = {i: -rng.randint(1, 9) for i in rng.sample(range(1, 10), 5)}
            ticks.update({0: 40, 10: 50})
            pieces = frontier(ticks, ticks, self.forced, 3, 3, 2)
            self.assertEqual((pieces[0].left, pieces[-1].right), (3, 6))
            for p in pieces:
                self.check_piece(p, ticks, self.forced)
            for q in range(3, 7):
                p = next(p for p in pieces if p.left <= q <= p.right)
                self.assertEqual(
                    credit(p, ticks, self.forced, q), exhaustive(ticks, self.forced, q)
                )

    def test_equal_cost_ties_and_excluded_candidates(self):
        ticks = {i: -13 for i in range(1, 61)}
        ticks.update({0: 80, 65: 80, 67: 80})
        pieces = frontier(ticks, ticks, {0, 65, 67}, 3, 3, 2)
        self.assertEqual(len(pieces), 1)
        self.check_piece(pieces[0], ticks, {0, 65, 67})
        self.assertEqual((pieces[0].left, pieces[0].right), (3, 9))

    def test_repair_preserves_ends(self):
        rows = [[0, 10, 22], [3, 8, 15]]
        before = Counter(i for row in rows for i in row)
        repaired = _exchange(rows, self.forced, 2)
        self.assertEqual(Counter(i for row in repaired for i in row), before)
        self.assertTrue(all(len(self.forced.intersection(r)) == 1 for r in repaired))
        with self.assertRaises(ArithmeticError):
            _exchange([[1, 3, 5]], {8}, 2)

    def test_rejects_infeasible_or_unbounded_input(self):
        with self.assertRaises(ValueError):
            frontier(self.ticks, self.ticks, {0, 1}, 3, 3, 2)
        with self.assertRaises(ValueError):
            frontier({0: 1, 10: 2}, [0, 10], {0, 10}, 3, 3, 2)
        with self.assertRaises(ValueError):
            basis([1], [(-10, 2, [0])], F(4))
        with self.assertRaises(ArithmeticError):
            basis([1], [], F(0))
