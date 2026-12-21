"""Direct squared losses, all tiny schedules and all four-label continuations."""

from copy import deepcopy
from itertools import combinations, pairwise, product
import unittest

from scripts.ticket_bound import check


Q, M = 10_000_000, 16_384
UNIT = 8 * (Q * M) ** 2 // 1_000_000


def shifts(n, ticks):
    base = [[[Q, 0, 0] for _ in ticks] for _ in range(n)]
    target = [[[Q - step, step, 0] for step in ticks] for _ in range(n)]
    return base, target


def direct(before, after, level):
    """Recompute the two squared distances to each one-hot label."""
    charges = []
    for p, q in zip(before, after, strict=True):
        row = []
        for label in range(3):
            old = new = 0
            for c in range(3):
                error = M * (p[c] - Q * (c == label))
                old += error**2
                new += (error + level * (q[c] - p[c])) ** 2
            row.append(new - old)
        charges.append(row)
    return charges


def exhaustive(base, target, labels, floor):
    """No recurrence. Enumerate all compatible sets for each newest start."""
    levels, realized, accounts = [], [], []
    for i, (p, q) in enumerate(zip(base, target, strict=True)):
        settled = max(
            sum(realized[j] for j in subset) + (8 - r) * floor * UNIT
            for r in range(9)
            for subset in combinations(range(i), r)
            if all(b - a >= 5 for a, b in pairwise((*subset, i)))
        )

        def worst(level):
            a, b, c, d = direct(p, q, level)
            return max(sum(path) for path in product(a, b, c, d))

        lo, hi = 0, M + 1
        while hi - lo > 1:
            level = (lo + hi) // 2
            if settled + worst(level) <= 891 * UNIT:
                lo = level
            else:
                hi = level
        levels.append(lo)
        accounts.append((settled, settled + worst(lo)))
        charges = direct(p, q, lo)
        realized.append(sum(row[labels[i + h]] for h, row in enumerate(charges)))
    return levels, accounts


class TicketBound(unittest.TestCase):
    def test_all_small_schedules_and_continuations(self):
        base = [[[6_000_000, 3_000_000, 1_000_000] for _ in range(4)] for _ in range(14)]
        target = []
        for i, row in enumerate(base):
            ages = []
            for h, (a, b, c) in enumerate(row):
                step = 3_001 * ((i + 2 * h) % 5)
                ages.append([a - step, b + step, c] if h % 2 else [a - step, b, c + step])
            target.append(ages)
        labels = [0, 0, 0, 0, 1, 2, 0, 0, 0, 0, 0, 0, 2, 0, 1, 0, 2]
        for floor in (0, 49, 99):
            with self.subTest(floor=floor):
                levels, accounts = exhaustive(base, target, labels, floor)
                self.assertEqual(check(base, target, labels, levels, floor), accounts)

    def test_last_label_first_matters_at_i_five(self):
        # Full movement costs exactly 891 ppm if all four labels are zero.
        base, target = shifts(6, [180_000, 180_000, 0, 540_000])
        labels = [0] * 9
        first = check(base, target, labels, [M] * 5 + [0], 0)
        self.assertEqual(first, [(0, 891 * UNIT)] * 5 + [(891 * UNIT, 891 * UNIT)])
        with self.assertRaisesRegex(ValueError, "unaffordable.*5"):
            check(base, target, labels, [M] * 5 + [1], 0)
        labels[3] = 1  # A realized gain on start 0. The empty set still competes.
        second = check(base, target, labels, [M] * 6, 0)
        self.assertEqual(second, [(0, 891 * UNIT)] * 6)
        with self.assertRaisesRegex(ValueError, "nonmaximal.*5"):
            check(base, target, labels, [M] * 5 + [0], 0)

    def test_only_eight_predecessors_may_count(self):
        base, target = shifts(46, [180_000, 60_000, 60_000, 0])
        accounts = check(base, target, [0] * 49, [M] * 46, 0)
        for i, pair in enumerate(accounts):
            prior = min(8, i // 5) * 99 * UNIT
            self.assertEqual(pair, (prior, prior + 99 * UNIT))

    def test_exact_boundary_and_successor_at_per_start_floor(self):
        base, target = shifts(1, [360_000, 120_000, 120_000, 0])
        args = base, target, [2] * 4
        self.assertEqual(check(*args, [M // 2], 99), [(792 * UNIT, 891 * UNIT)])
        with self.assertRaisesRegex(ValueError, "nonmaximal"):
            check(*args, [M // 2 - 1], 99)
        with self.assertRaisesRegex(ValueError, "unaffordable"):
            check(*args, [M // 2 + 1], 99)
        with self.assertRaisesRegex(ValueError, "nonmaximal"):
            check(base, base, [1] * 4, [M - 1], 0)

    def test_malformed_inputs_and_censored_tail(self):
        base, target = shifts(1, [0] * 4)
        for path, value in (
            ((0,), []),
            ((1,), []),
            ((1, 0), [[Q, 0, 0]] * 3),
            ((0, 0, 1), [Q, 0]),
            ((1, 0, 3), [Q, 1, -1]),
            ((1, 0, 3), [Q - 1, True, 0]),
            ((0, 0, 0), [Q - 1, 0, 0]),
            ((2,), [1] * 3),
            ((2, 3), 3),
            ((2, 0), False),
            ((3,), []),
            ((3, 0), float(M)),
            ((3, 0), M + 1),
            ((4,), -1),
            ((4,), 100),
            ((4,), True),
        ):
            args = deepcopy([base, target, [0] * 4, [M], 99])
            location = args
            for key in path[:-1]:
                location = location[key]
            location[path[-1]] = value
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                check(*args)
