"""Verify a single advertised cutoff, independently of how it was found."""

from fractions import Fraction
from itertools import combinations
from math import comb
from unittest import TestCase

from scripts.strict_price import _lift, bound, optimize
from verify_placement import ROOT, rank, tapes
from verify_reserve import records


def weights(path, ids, price, cutoff):
    d = max(path[i].as_integer_ratio()[1] for i in ids)
    slack = Fraction(9, 10_000) - Fraction(9 * d // 10_000, d)
    lift = min((slack + 9 * (h - 1) * price) / h for h in range(1, 10))
    out = {}
    for i in ids:
        x = Fraction(path[i]) - Fraction(1, 10_000)
        value = x - 8 * price + lift if x > 8 * price else min(0, x + price)
        out[i] = min(value, cutoff)
    return out


def reprice(path, ids, price, cutoff):
    """Full timeline DP, including excluded IDs and all ranks below 73."""
    scores = weights(path, ids, price, cutoff)
    previous = [0] * (len(path) + 1)
    for _ in range(9):
        current = [None]
        for i in range(len(path)):
            best = current[-1]
            prior = previous[max(0, i + 1 - 5)]
            if i in scores and prior is not None:
                candidate = prior + scores[i]
                if best is None or candidate > best:
                    best = candidate
            current.append(best)
        previous = current
    return 9 * sum(scores.values()) / previous[-1]


class StrictPrice(TestCase):
    def test_gap_envelope_has_optimum_between_score_breakpoints(self):
        # Each pair is a clique. A legal ticket takes exactly one from
        # each, switching at most once from left to right. The all-left
        # and all-right maxima cross at 2+2+s = 4+3+3 in 1/1024 units.
        pairs = [(2, 4), (2, 3), (10, 3)] + [(-1, -1)] * 6
        path = [-1.0] * 45
        for j, (a, b) in enumerate(pairs):
            path[5 * j : 5 * j + 2] = [a / 1024, b / 1024]
        ids = rank(path)[:18]
        value, s = optimize(path, ids, Fraction())
        self.assertEqual((value, s), (18, Fraction(6, 1024)))
        self.assertEqual(value, reprice(path, ids, Fraction(), s))
        self.assertNotIn(s, weights(path, ids, Fraction(), Fraction(1)).values())

    def test_every_safe_ticket_keeps_nonpositive_price(self):
        path = [-1.0] * 60
        path[::5] = [x / 1024 for x in (-6, -4, -3, -1, 0, 0, 1, 1, 2, 2, 3, 4)]
        ids = rank(path)[:12]
        for t in (Fraction(), Fraction(1, 100_000), Fraction(1, 5000)):
            y = weights(path, ids, t, Fraction(1))
            scores, scale = _lift(path, ids, t)
            self.assertEqual([Fraction(p, scale) for p in scores], [y[i] for i in ids])
            breaches = 0
            for row in combinations(ids, 9):
                if sum(Fraction(path[i]) for i in row) <= Fraction(9, 10_000):
                    self.assertLessEqual(sum(y[i] for i in row), 0)
                else:
                    breaches += 1
            # Average over all 9-subsets is one admissible upper witness.
            self.assertLessEqual(bound(path, ids, t), Fraction(12 * breaches, comb(12, 9)))

    def test_no_information_and_invalid_support(self):
        path = [0.0] * 45
        ids = rank(path)
        self.assertEqual(optimize(path, ids, Fraction()), (0, 0))
        for bad in (ids[::-1], ids[:-1], ids[:8], [0] * 45):
            with self.subTest(ids=bad), self.assertRaises(ValueError):
                bound(path, bad, 0)
        for price in (-1, 0.0001):
            with self.assertRaises(ValueError):
                optimize(path, ids, price)

    def test_strict_improvement_checked_on_every_open_date(self):
        ledger = list(records(ROOT / "breach/daily.csv"))
        _, paths = tapes(ROOT / "placement/tilt.npz", [r["date"] for r in ledger])
        checked = 0
        for row, path in zip(ledger, paths, strict=True):
            if row["exact"] == "1":
                continue
            with self.subTest(day=row["date"]):
                ids = rank(path)[:3270]
                t = Fraction(row["price"])
                result, cutoff = optimize(path, ids, t)
                self.assertIsInstance(result, Fraction)
                self.assertIsInstance(cutoff, Fraction)
                self.assertGreater(result, Fraction(row["lower"]))
                self.assertLessEqual(result, int(row["breaches"]))
                self.assertEqual(result, reprice(path, ids, t, cutoff))
                checked += 1
        self.assertEqual(checked, 8)
