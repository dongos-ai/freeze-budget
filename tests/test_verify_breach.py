"""Small exact laws and deliberate corruptions for the standalone frequency audit."""

from fractions import Fraction
from io import StringIO
from itertools import combinations, pairwise, product
from math import inf, nextafter
from unittest import TestCase
from unittest.mock import patch

import verify_breach as v


class BreachProof(TestCase):
    def test_forced_ids_against_exhaustive_tickets(self):
        ticks = {0: 16, 10: -10, 11: -9, 19: -5, 25: 1, 28: 8, 33: 0, 50: 14, 55: -2}
        for k, gap in product(range(1, 5), (1, 3, 5)):
            valid = [
                row
                for row in combinations(sorted(ticks), k)
                if all(b - a >= gap for a, b in pairwise(row))
            ]
            self.assertEqual({i for r in valid for i in r}, set(ticks))
            safe = {i for r in valid if sum(ticks[x] for x in r) <= 0 for i in r}
            self.assertEqual(v.forced_ids(ticks, k, gap), set(ticks) - safe)
        # At 0 the two cheapest companions conflict. The best legal sum is
        # 16 - 10 - 5 = 1. A one-tick change reaches the safe boundary.
        self.assertIn(0, v.forced_ids(ticks, 3, 5))
        self.assertNotIn(0, v.forced_ids({**ticks, 0: 15}, 3, 5))

    def test_spacing_and_cardinality_bounds(self):
        # Two adjacent forced starts must be on different tickets.
        clustered = {0: 2, 1: 2, 10: -1, 20: -1}
        ids = v.forced_ids(clustered, 2, 5)
        self.assertEqual(ids, {0, 1})
        self.assertEqual(max(len(ids), 2 * v.occupancy(ids)), 4)
        spread = {0: 2, 5: 2, 10: 2, 15: -1, 20: -1}
        ids = v.forced_ids(spread, 2, 5)
        self.assertEqual(max(len(ids), 2 * v.occupancy(ids)), 3)
        self.assertEqual(v.occupancy([0, 1, 4, 5, 6, 9]), 3)
        self.assertEqual(v.occupancy([]), 0)

    def test_chronological_offsets_count_duplicates_and_decimal_boundary(self):
        above = 0.0001
        below = nextafter(above, -inf)
        for n, negative in ((48, 0), (48, 11), (47, 34), (54, 54)):
            values = [below] * negative + [above] * (n - negative)
            signed = [Fraction(x) - Fraction(1, 10_000) for x in values]
            slots = [x for x in signed for _ in range(9)]
            expected = sum(sum(slots[j::n]) > 0 for j in range(n))
            self.assertEqual(v.chronological(dict(enumerate(map(v._charge, values)))), expected)

    def test_price_bound_both_capacities_and_fractional_ticks(self):
        unit = v.SCALE // 10_000

        def priced(values):
            ticks = {i: x * unit for i, x in enumerate(values)}
            return v.price_bound(ticks, Fraction(1, 10_000), k=2)

        # Prices (5,2,0,-3) have total 4. No pair pays above 7.
        self.assertEqual(priced([6, 3, -1, -4]), Fraction(8, 7))
        # Prices (5,4,3,-2) have total 10. The third start must contribute.
        self.assertEqual(priced([6, 5, 4, -3]), Fraction(7, 3))
        self.assertEqual(priced([6, 6, 6, -3]), Fraction(13, 5))
        self.assertEqual(priced([2, -3]), 0)
        tiny = Fraction(1, 3 * v.SCALE)
        self.assertEqual(v.price_bound({0: 4, 1: 3, 2: -1}, tiny, k=2), Fraction(34, 19))

    def test_every_small_balanced_pairing_respects_the_price_bound(self):
        for values in product((-5, -1, 0, 2, 8), repeat=4):
            ticks = dict(enumerate(values))
            for price in (Fraction(0), Fraction(1, v.SCALE), Fraction(5, 3 * v.SCALE)):
                bound = v.price_bound(ticks, price, k=2)
                for partner in (1, 2, 3):
                    first = ticks[0] + ticks[partner]
                    second = sum(values) - first
                    self.assertLessEqual(bound, 2 * ((first > 0) + (second > 0)))

    def test_gap_is_reportable_but_false_equality_is_not(self):
        # Either large start can use the eight negatives to reach zero,
        # but only one gets them in the chronological lottery.
        ticks = dict.fromkeys(range(0, 225, 5), 0)
        ticks[0] = ticks[5] = 9 * (v.SCALE // 10_000)
        for i in range(25, 225, 25):
            ticks[i] = -ticks[0] // 8
        old = dict(date="day", breaches="9", lower="0.00002", upper="0.00004")
        values = "day 0 0 9/2 9 9 9 0.00002 0.0001 0 1/80000 5 0"
        row = dict(zip(v.FIELDS, values.split(), strict=True))
        cost = 9 * ticks[0]
        v.audit_day(row, old, ticks, cost, 9)
        for field in v.FIELDS:
            with self.subTest(field), self.assertRaises(ValueError):
                v.audit_day({**row, field: "1"}, old, ticks, cost, 9)
        ticks = dict.fromkeys(ticks, 0)
        old = dict(date="day", breaches="0", lower="0", upper="0")
        fields = ("day", "0", "0", "0", "0", "0", "0", "0", "", "1", "0", "0", "1")
        safe = dict(zip(v.FIELDS, fields, strict=True))
        v.audit_day(safe, old, ticks, 0, 0)
        with self.assertRaisesRegex(ValueError, "undefined conditional"):
            v.audit_day({**safe, "conditional": "0"}, old, ticks, 0, 0)

    def test_integral_optimum_does_not_close_the_arbitrary_law_gap(self):
        # Nine large starts share a ticket. A tenth, smaller start shares
        # the next ticket with all eight negatives. Every ID can be safe.
        ticks = dict.fromkeys(range(0, 225, 5), 0)
        large = 9 * (v.SCALE // 10_000)
        for i in range(0, 225, 25):
            ticks[i] = large
            ticks[i + 5] = -large // 8
        ticks[5] = large // 2
        old = dict(date="day", breaches="9", lower="0.00017", upper="0.00019")
        fields = "day 0 0 135/16 9 9 9 0.00018 0.0009 0 1/80000 9 1"
        row = dict(zip(v.FIELDS, fields.split(), strict=True))
        cost = 9 * 9 * large
        v.audit_day(row, old, ticks, cost, 9)
        for update in (
            {"price": "0"},
            {"price": "2/160000"},
            {"price": "-1/80000"},
            {"price": "1/0"},
            {"lower": "270/32"},
            {"lower": "8.4375"},
            {"lower": "9", "exact": "1"},
            {"exact": "1"},
            {"discrete_lower": "8"},
            {"discrete_exact": "0"},
        ):
            with self.subTest(update), self.assertRaises(ValueError):
                v.audit_day({**row, **update}, old, ticks, cost, 9)

    def test_ticket_archive_rejects_corruption(self):
        day = "2026-11-08"
        loss = str(float(Fraction(0.0001) - Fraction(1, 10_000)))
        old = dict(date=day, breaches="45", lower=loss, upper=loss, exact="1")
        values = (day, "45", "5", "45", "45", "45", "45", loss, loss, "1", "0", "45", "1")
        row = dict(zip(v.FIELDS, values, strict=True))
        header = ",".join(v.COLUMNS)
        rows = [",".join([day, str(i), *(str(x) for x in range(i % 5, 45, 5))]) for i in range(45)]

        def replay(lines):
            with (
                patch.object(v, "M", 45),
                patch.object(v, "verify_overrun", return_value=[old]),
                patch.object(v, "tapes", return_value=(None, [[0.0001] * 45])),
                patch.object(v, "records", return_value=[row]),
                patch.object(v.gzip, "open", return_value=StringIO("\n".join(lines))),
            ):
                return v.verify()

        self.assertEqual(replay([header, *rows]), [row])
        for invalid in (
            rows,
            [header, *rows[:-1]],
            [header, *rows, rows[-1]],
            [header, rows[0].replace(",5,", ",4,"), *rows[1:]],
            [header, rows[0].replace(",40", ",45"), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                replay(invalid)
