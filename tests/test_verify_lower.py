"""Falsification tests for independent all-ticket reconciliation."""

from itertools import combinations, pairwise, permutations, product
from unittest import TestCase

from verify_lower import _max_price, check_dual, endpoints, forced, witness


class LowerProof(TestCase):
    def test_integer_bounds_cover_every_balanced_tiny_lottery(self):
        # Two stalls, four starts. Any matching, including crossings, gives
        # equal inclusion after repeating each pair twice over four tickets.
        for values in product((-7, -2, 0, 1, 3, 17), repeat=4):
            ordered = sorted(values, reverse=True)
            low, high = endpoints(ordered, 2)
            for partner in (1, 2, 3):
                rest = set(range(4)) - {0, partner}
                cost = max(0, values[0] + values[partner]) + max(0, sum(values[i] for i in rest))
                self.assertLessEqual(low, cost)
                self.assertLessEqual(cost, high)

    def test_order_validation_and_nontrivial_bound(self):
        self.assertEqual(endpoints([15, 1, -7, -8], 2), (7, 16))
        for bad in permutations([15, 1, -7, -8]):
            if bad != (15, 1, -7, -8):
                with self.assertRaises(ValueError):
                    endpoints(bad, 2)

    def test_forced_start_vs_all_compatible_rows(self):
        t = {0: 20, 3: -8, 5: -7, 8: -6, 9: -1, 12: 2, 15: 2, 19: 17, 22: -3, 23: 7}
        for g, k, top in product((1, 3, 5), (1, 2, 3, 4), t):
            choices = [
                sum(t[i] for i in ids)
                for ids in combinations(t, k)
                if top in ids and all(b - a >= g for a, b in pairwise(ids))
            ]
            if choices:
                self.assertEqual(forced(t, top, k, g), max(0, min(choices)))
            else:
                with self.assertRaises(ValueError):
                    forced(t, top, k, g)
        # Ignoring the gap silently assigns two overlapping companions.
        self.assertEqual(forced({0: 20, 10: -10, 11: -9, 19: -5}, 0, 3, 5), 5)

    def test_flagged_price_dp_matches_every_tiny_subset(self):
        y = {0: -7, 1: -1, 4: -9, 7: -3, 8: -1, 11: -2, 16: 0, 21: -30}
        special = {4, 7, 16}
        for k, cap, gap in product((1, 2, 3, 4), (0, 1, 2, 4), (1, 3, 5, 7)):
            costs = [
                sum(y[i] for i in ids)
                for ids in combinations(y, k)
                if len(special.intersection(ids)) <= cap
                and all(b - a >= gap for a, b in pairwise(ids))
            ]
            self.assertEqual(_max_price(y, y, special, cap, k, gap), max(costs, default=None))

    def test_price_bonus_needs_either_a_flag_or_sufficient_offset(self):
        ticks = {0: 8, 5: -12, 10: -2}
        y = {0: 6, 5: -8, 10: 0}
        self.assertEqual(check_dual(ticks, {0}, y, 4, 2, 2), -2)
        for bad in ({**y, 0: 7}, {**y, 5: -7}, {**y, 10: 1}, {**y, 10: False}, {**y, 0: 19}):
            with self.assertRaises(ValueError):
                check_dual(ticks, {0}, bad, 4, 2, 2)

    def test_every_marginal_and_spacing_and_row_required(self):
        tape = {0: 15, 3: 1, 10: -7, 20: -8}

        def verify(rows):
            data = iter(("day", str(j), str(x), str(y)) for j, (x, y) in enumerate(rows))
            return witness(data, "day", tape, tape, k=2, gap=5)

        good = [(0, 20), (3, 10)] * 2
        self.assertEqual(verify(good), (14, 2))
        for changed in (
            good[:-1],
            [(0, 3), (10, 20)] * 2,
            [(0, 21), *good[1:]],
            [(20, 0), *good[1:]],
            [*good[:3], (0, 20)],
            [(0, 0), *good[1:]],
        ):
            with self.assertRaises(ValueError):
                verify(changed)
