"""Small artificial supports. No archived panels or optional packages needed."""

from collections import Counter
from fractions import Fraction
import unittest

from scripts.joint_certificate import signed_ticks
from scripts.lower_certificates import construct, lower_bound, prices, single_bound


def tape(mapping):
    """Keep excluded times on the clock so spacing uses original indices."""
    ticks = [mapping.get(i, -(10**100)) for i in range(max(mapping) + 1)]
    return ticks, sorted(mapping, key=lambda i: (-mapping[i], i))


class LowerCertificates(unittest.TestCase):
    def check_law(self, ticks, ranked, bound):
        self.assertEqual(lower_bound(ticks, ranked), bound)
        rows = construct(ticks, ranked)
        self.assertIsNotNone(rows)
        self.assertEqual(len(rows), len(ranked))
        self.assertEqual(Counter(i for row in rows for i in row), {i: 9 for i in ranked})
        for row in rows:
            self.assertEqual(len(row), 9)
            self.assertTrue(all(b - a >= 5 for a, b in zip(row, row[1:])))
        scores = [sum(ticks[i] for i in row) for row in rows]
        self.assertEqual(sum(max(0, v) for v in scores), 9 * bound)
        return rows

    def test_one_tick_above_cancellation(self):
        q = 2**100
        values = [8 * q + 1] + [-q] * 17
        ticks, ids = tape(dict(zip(range(0, 90, 5), values)))
        rows = self.check_law(ticks, ids, 1)
        self.assertEqual(sum(0 in row for row in rows), 9)
        self.assertEqual(rows, construct(ticks, ids))

    def test_exchange_avoids_adjacent_companion(self):
        # The weakest high start first takes all eight -10 values. The
        # other high start at 0 cannot take the remaining -12 at 1.
        mapping = {0: 140, 100: 130, 1: -12}
        mapping.update(dict.fromkeys(range(10, 50, 5), -10))
        mapping.update(dict.fromkeys(range(50, 85, 5), -11))
        mapping.update(dict.fromkeys(range(110, 155, 5), -1))
        ticks, ids = tape(mapping)
        rows = self.check_law(ticks, ids, 270 - 12 - 77 - 80)
        self.assertTrue(all(100 in r for r in rows if 1 in r))

    def test_zero_floor_and_nonmultiple_support(self):
        vals = [2] * 8 + [-1] * 94
        ticks, ids = tape(dict(zip(range(0, 510, 5), vals)))
        self.check_law(ticks, ids, 0)
        self.check_law([0] * 48, list(range(48)), 0)

    def test_exchange_rebalances_exactly_zero_mean(self):
        # Greedy first takes the -1 for the 8. Only the row holding the
        # odd start 7 can use it in a lottery with zero positive part.
        vals = [8, 7, -1] + [-2] * 7 + [0] * 8
        ticks, ids = tape(dict(zip(range(0, 90, 5), vals)))
        rows = self.check_law(ticks, ids, 0)
        self.assertTrue(all((5 in r) == (10 in r) for r in rows))

    def test_signed_mean_active_at_binary64_decimal_boundary(self):
        ticks, scale = signed_ticks([0.0001] * 50)
        rows = self.check_law(ticks, list(range(50)), sum(ticks))
        self.assertEqual(
            Fraction(sum(ticks), len(rows) * scale), Fraction(0.0001) - Fraction(1, 10_000)
        )
        self.assertGreater(sum(ticks), 0)

    def test_forced_ticket_replaces_an_incompatible_companion(self):
        # The spacing-free bound is 20. Start 1 cannot accompany start 0.
        mapping = {0: 100, 1: -10}
        mapping.update(dict.fromkeys(range(10, 45, 5), -10))
        mapping.update(dict.fromkeys(range(45, 90, 5), -1))
        ticks, ids = tape(mapping)
        self.assertEqual(single_bound(ticks, ids), 100 - 7 * 10 - 1)
        self.assertIsNone(prices(ticks, ids))
        self.check_law(ticks, ids, 29)

    def test_two_high_prices_and_a_matching_exchange(self):
        # The five most costly starts require 40 companions. Among the
        # cheapest by dual price, a ticket can use at most two IDs in
        # 100..109 and one in 201..205. Two replacements are necessary.
        mapping = {0: 5000, 10: 5000, 20: 5000, 30: 885, 40: 865}
        mapping.update({200: -95, 104: -96, 206: -97, 101: -98, 108: -99, 300: -101})
        mapping.update(dict.fromkeys([100, 102, 103, 105, 106, 107, 109, 201, 203, 205], -100))
        mapping.update(dict.fromkeys(range(305, 440, 5), -120))
        mapping.update(dict.fromkeys(range(500, 710, 5), -88))
        ticks, ids = tape(mapping)
        y, t, p = prices(ticks, ids)
        self.assertEqual((t, p), (100, 5))
        self.assertEqual(set(y), set(ids))
        self.assertEqual((y[40], y[30]), (75, 90))
        # Only three unpenalized companions with price zero fit. The
        # other cheap ones each offset at least 20 of the high price.
        neutral = {i for i in ids[5:] if t + ticks[i] - y[i] < p and -y[i] < 20}
        self.assertEqual(neutral, {*range(100, 110), 201, 203, 205})
        self.assertLessEqual(y[40], 4 * 20)
        self.assertLessEqual(y[30], 5 * 20)
        simple = sum(ticks[i] for i in ids[:5] + ids[-40:])
        self.assertEqual(sum(y.values()), simple + 98 + 99 - 95 - 97)
        rows = self.check_law(ticks, ids, sum(y.values()))
        for row in rows:
            self.assertEqual(sum(y[i] for i in row), max(0, sum(ticks[i] for i in row)))

    def test_unmatched_bound_returns_none(self):
        # The two high starts cannot use all three adjacent companions.
        # A chronological lottery still exists on this support.
        mapping = {0: -10, 1: -10, 2: -10, 10: 100, 15: 100}
        mapping.update(dict.fromkeys(range(20, 85, 5), -10))
        mapping.update(dict.fromkeys(range(85, 130, 5), -1))
        ticks, ids = tape(mapping)
        self.assertEqual(lower_bound(ticks, ids), 40)
        self.assertIsNone(construct(ticks, ids))

    def test_reject_bad_input(self):
        for ticks, ids in (
            ([0.0], [0]),
            ([1], []),
            ([1], [0, 0]),
            ([1], [-1]),
            ([1, 1], [1, 0]),
            ([1, 2], [0, 1]),
        ):
            with self.assertRaises(ValueError):
                construct(ticks, ids)
