"""Small exhaustive checks for weighted completion without an optimizer."""

from collections import Counter
from itertools import combinations, combinations_with_replacement, pairwise
import unittest

from scripts.offsets import complete, pack


def tickets(ids, k, gap):
    return [row for row in combinations(ids, k) if all(b - a >= gap for a, b in pairwise(row))]


def marginals(rows):
    tally = Counter()
    for row, weight in rows.items():
        for i in row:
            tally[i] += weight
    return tally


class OffsetPacking(unittest.TestCase):
    def test_every_small_feasible_residual_matches_expanded_offsets(self):
        ids = (0, 1, 3, 5, 6)
        for k in (1, 2, 3):
            for gap in (1, 2, 3):
                legal = tickets(ids, k, gap)
                for mass in (1, 2, 3):
                    for lottery in combinations_with_replacement(legal, mass):
                        counts = marginals(Counter(lottery))
                        # Supply explicit zeroes and reverse the insertion order.
                        residual = {i: counts[i] for i in reversed(ids)}
                        expanded = [i for i in ids for _ in range(counts[i])]
                        brute = Counter(tuple(expanded[j::mass]) for j in range(mass))
                        out = pack(residual, mass, k, gap)
                        self.assertEqual(out, brute)
                        self.assertEqual(marginals(out), counts)
                        self.assertTrue(set(out).issubset(legal))
                        self.assertEqual(sum(out.values()), mass)

    def test_large_period_and_boundary_changes(self):
        n = 10**80 + 9
        residual = {0: n - 1, 2: 1, 8: n}
        self.assertEqual(pack(residual, n, 2, 5), {(0, 8): n - 1, (2, 8): 1})
        # The distance is exactly gap. Cuts at multiples of n coincide.
        self.assertEqual(pack({i * 5: n for i in range(9)}, n), {tuple(range(0, 45, 5)): n})

    def test_bad_period_totals_ids_and_conflicts(self):
        for residual, mass in (
            ({}, 0),
            ({0: 1, 5: 1}, True),
            ({0: 1, 5: 1}, 2),
            ({0: 1, 5: 1.0}, 1),
            ({0: 2, 5: -1, 9: 1}, 1),
            ({-1: 1, 5: 1}, 1),
            ({False: 1, 5: 1}, 1),
            ({0: 2}, 1),
            ({0: 1, 4: 1}, 1),
            ({0: 2, 2: 1, 4: 1, 12: 2}, 3),
        ):
            with self.subTest(residual=residual), self.assertRaises(ValueError):
                pack(residual, mass, k=2)


class Completion(unittest.TestCase):
    def check_full(self, ids, given, scale, k, gap, expected):
        d, full = complete(iter(ids), given, scale, k, gap)
        self.assertEqual(d, expected)
        self.assertTrue(all(full[row] >= n for row, n in given.items()))
        self.assertTrue(all(type(w) is int and w > 0 for w in full.values()))
        self.assertEqual(marginals(full), dict.fromkeys(ids, k * d))
        self.assertEqual(sum(full.values()), len(ids) * d)
        for row in full:
            self.assertEqual(len(row), k)
            self.assertTrue(all(b - a >= gap for a, b in pairwise(row)))

    def test_minimal_denominator_by_exhaustive_completion(self):
        # Six possible columns at gap 1, three at gap 2. With up to three
        # supplied rows every completable case fits at scale 1 or 2.
        ids = tuple(range(4))
        for gap in (1, 2):
            legal = tickets(ids, 2, gap)
            possible = []
            for d in (1, 2):
                for rows in combinations_with_replacement(legal, len(ids) * d):
                    lottery = Counter(rows)
                    if marginals(lottery) == dict.fromkeys(ids, 2 * d):
                        possible.append((d, lottery))
            for count in range(4):
                for given in combinations_with_replacement(legal, count):
                    partial = Counter(given)
                    best = next((d for d, full in possible if full >= partial), None)
                    if best is None:
                        with self.assertRaises(ValueError):
                            complete(ids, partial, 1, k=2, gap=gap)
                    else:
                        self.check_full(ids, partial, 1, 2, gap, best)

    def test_window_can_require_a_larger_denominator_than_one_id(self):
        # IDs 1 and 2 conflict. All three supplied tickets miss them both.
        # Per-ID capacity permits D=2. Their combined demand requires D=3.
        self.check_full(range(5), {(0, 4): 3}, 1, 2, 2, 3)
        self.check_full(range(5), {(0, 4): 3}, 7, 2, 2, 7)

    def test_zero_residual_and_unchanged_inputs(self):
        ids = [3, 0, 2, 1]
        given = {(0, 2): 2, (1, 3): 2, (0, 3): 0}
        d, full = complete(ids, given, 1, k=2, gap=2)
        self.assertEqual(d, 1)
        self.assertEqual(dict(full), {(0, 2): 2, (1, 3): 2})
        self.assertEqual(ids, [3, 0, 2, 1])
        self.assertEqual(given, {(0, 2): 2, (1, 3): 2, (0, 3): 0})
        self.check_full(range(45), {}, 10**80, 9, 5, 10**80)

    def test_invalid_or_infeasible_columns(self):
        for given in (
            {(0, 3): 1},  # misses the saturated window {1, 2}
            {(0, 1): 1},
            {(3, 0): 1},
            {(0, 4): 1},
            {(0, 2): -1},
            {(0, 2): 1.0},
            {(0, 2): True},
            {(0,): 1},
            {(2, 2): 1},
        ):
            with self.subTest(given=given), self.assertRaises(ValueError):
                complete(range(4), given, 1, k=2, gap=2)
        for support, scale, k, gap in (
            (range(3), 1, 2, 2),
            ([0, 0, 3], 1, 2, 1),
            ([], 1, 1, 1),
            ([0, 1], 0, 2, 1),
            ([0, 1], 1, 0, 1),
            ([0, 1], 1, 2, 0),
        ):
            with self.assertRaises(ValueError):
                complete(support, {}, scale, k, gap)


if __name__ == "__main__":
    unittest.main()
