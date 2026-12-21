"""Small exact witnesses for the clairvoyant Ticket ceiling."""

from copy import deepcopy
from itertools import product
import unittest

from scripts.ceiling_bound import check, check_trace, check_units


Q, M = 10_000_000, 16_384
S = 8 * (Q * M) ** 2
PPM = S // 1_000_000


def loss(base, target, labels, u):
    """Interpolate each baseline residual and sum its square."""
    return sum(
        (M * (p - Q * (c == label)) + u * (q - p)) ** 2
        for a, b, label in zip(base, target, labels, strict=True)
        for c, (p, q) in enumerate(zip(a, b, strict=True))
    )


def binary(ticks):
    return [[Q - t, t, 0] for t in ticks]


class CeilingBound(unittest.TestCase):
    def test_all_completions_at_exact_non_ppm_allowance(self):
        # Different ages have different worst classes. Counting one common
        # worst class across all ages would admit a larger forecast change.
        base = [[Q, 0, 0], [0, Q, 0], [0, 0, Q], [Q, 0, 0]]
        target = [[0, 0, Q], [Q, 0, 0], [0, Q, 0], [0, Q, 0]]
        paths = [list(path) for path in product(range(3), repeat=4)]
        cap = 7

        def charge(labels):
            return loss(base, target, labels, cap) - loss(base, target, labels, 0)

        allowance = max(map(charge, paths))
        self.assertGreater(allowance, max(charge([c] * 4) for c in range(3)))
        self.assertNotEqual(allowance % PPM, 0)
        for labels in paths:
            values = [loss(base, target, labels, u) for u in range(cap + 1)]
            first = values.index(min(values))
            with self.subTest(labels=labels):
                got = check_units(base, target, labels, cap, first, allowance)
                self.assertEqual(got, min(values))

        labels = [0, 1, 2, 0]
        with self.assertRaisesRegex(ValueError, "exceeds allowance"):
            check_units(base, target, labels, cap, 0, allowance - 1)
        with self.assertRaisesRegex(ValueError, "not maximal"):
            check_units(base, target, labels, cap - 1, 0, allowance)

    def test_strict_left_weak_right_at_an_interior_tie(self):
        # With one class-one outcome the ideal class-one forecast is Q/4.
        # Start three ticks below and move two ticks per level. Levels one
        # and two tie. At level ten the worst charge just exceeds one ppm.
        p = Q // 4 - 3
        base, target = binary([p] * 4), binary([p + 2 * M] * 4)
        labels = [1, 0, 0, 0]
        values = [loss(base, target, labels, u) for u in range(10)]
        self.assertEqual([u for u, x in enumerate(values) if x == min(values)], [1, 2])
        self.assertEqual(check(base, target, labels, 9, 1, 1), min(values))
        for wrong in (0, 2, 3, 9):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                check(base, target, labels, 9, wrong, 1)

    def test_feasible_cap_can_be_best_or_worst(self):
        base = binary([0] * 4)
        target = binary([360_000, 120_000, 120_000, 0])
        # Exactly 99 ppm worst charge at half movement. For observed class
        # one the unshifted loss equals 1 - .015 + .000099.
        args = base, target, [1] * 4
        half = M // 2
        self.assertEqual(check(*args, half, half, 99), S - 14_901 * PPM)
        self.assertEqual(check(base, target, [0] * 4, half, 0, 99), 0)
        self.assertEqual(check(*args, 0, 0, 0), S)
        self.assertEqual(check(*args, M, M, 891), loss(*args, M))
        for cap, level in ((half - 1, half - 1), (half + 1, 0), (half, half + 1)):
            with self.subTest(cap=cap, level=level), self.assertRaises(ValueError):
                check(*args, cap, level, 99)

    def test_no_movement_full_cap_first_level(self):
        row = binary([0, 123, Q, Q // 2])
        args = row, row, [1, 0, 1, 2]
        self.assertEqual(check(*args, M, 0, 0), loss(*args, 0))
        with self.assertRaises(ValueError):
            check(*args, M, 1, 0)
        with self.assertRaises(ValueError):
            check(*args, M - 1, 0, 0)

    def test_nonpositive_debits_do_not_expand_later_caps(self):
        # Nine compatible starts exist. Even after large earlier gains the
        # empty predecessor set still imposes the singleton constraint.
        n = 41
        bases = [binary([0] * 4)] * n
        targets = [binary([360_000, 120_000, 120_000, 0])] * n
        labels = [1] * (n + 3)
        for reserve, cap in ((0, M), (49, M), (99, M // 2)):
            path = [cap] * n
            expected = loss(bases[0], targets[0], labels[:4], cap)
            got = check_trace(bases, targets, labels, path, path, reserve)
            self.assertEqual(got, [expected] * n)
        half = [M // 2] * n
        with self.assertRaises(ValueError):
            check_trace(bases, targets, labels, half[:-1] + [M], half[:-1] + [M], 99)
        with self.assertRaises(ValueError):
            check_trace(bases, targets, labels, half, half[:-1] + [0], 99)

    def test_tail_outcome_and_overlapping_windows(self):
        n = 7
        bases = [binary([0] * 4)] * n
        targets = [binary([0, 0, 0, 100_000])] * n
        labels = [0, 0, 0, 1, 0, 1, 1, 0, 0, 1]
        caps = [M] * n
        path = [M * c for c in labels[3:]]
        expected = [loss(bases[i], targets[i], labels[i : i + 4], u) for i, u in enumerate(path)]
        self.assertEqual(check_trace(bases, targets, labels, caps, path, 49), expected)
        with self.assertRaises(ValueError):
            check_trace(bases, targets, labels[:-1] + [0], caps, path, 49)
        for args in (
            ([], [], [], [], [], 49),
            (bases, targets[:-1], labels, caps, path, 49),
            (bases, targets, labels[:-1], caps, path, 49),
            (bases, targets, labels, caps[:-1], path, 49),
            (bases, targets, labels, caps, path[:-1], 49),
            (bases, targets, labels, caps, path, 100),
            (bases, targets, labels, caps, path, False),
        ):
            with self.assertRaises(ValueError):
                check_trace(*args)

    def test_reject_non_integer_or_out_of_domain_claims(self):
        base = binary([0] * 4)
        valid = [base, deepcopy(base), [0] * 4, M, 0, 891]
        for field, value in (
            (0, base[:3]),
            (1, None),
            (2, [False] * 4),
            (2, [0, 1, 2, 3]),
            (2, [0] * 5),
            (3, float(M)),
            (3, M + 1),
            (4, False),
            (4, -1),
            (5, -1),
            (5, 892),
            (5, True),
        ):
            args = valid.copy()
            args[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                check(*args)
        for row in ([Q, 0], [Q - 1, 0, 0], [Q - 1, True, 0], [Q, -1, 1]):
            args = deepcopy(valid)
            args[1][2] = row
            with self.assertRaises(ValueError):
                check(*args)
        for allowance in (False, -1, 891 * PPM + 1):
            with self.assertRaises(ValueError):
                check_units(*valid[:-1], allowance)
