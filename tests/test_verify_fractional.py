"""Synthetic weighted lotteries for the fractional release audit."""

from collections import Counter
from datetime import timedelta
from fractions import Fraction
from io import StringIO
from itertools import combinations
from math import inf, nextafter
from unittest import TestCase
from unittest.mock import patch

import verify_fractional as v

IDS = tuple(range(0, 90, 5))
PATH = [-1.0] * 90
PATH[::5] = [1 / 2048] * 4 + [0.0] * 14


def fixture(day, mixed=False):
    """18 retained starts. Exactly two or more of the first four cause a breach."""
    first, last = IDS[:9], IDS[9:]
    law = Counter({first: 9, last: 9})
    if mixed:
        # Add a second law with six bad tickets and twelve safe ones.
        # Every high gets three safe appearances. The five low IDs on
        # the bad ticket get three each and the other nine get nine.
        law[first] += 6
        pool = [i for i in IDS[4:] for _ in range(3 if i in first else 9)]
        for j in range(12):
            law[(IDS[j % 4], *pool[j::12])] += 1
    scale = 2 if mixed else 1
    b = Fraction(15, 2) if mixed else Fraction(9)
    severity = Fraction(4, 9 * 2048) - Fraction(1, 10_000)
    # With this t the lift at h=9 binds. Each high price becomes
    # (8/9)/2048. The best legal ticket has four highs and five lows.
    high, low = Fraction(1, 2304), Fraction(-99, 1_000_000)
    lower = 9 * (4 * high + 14 * low) / (4 * high + 5 * low)
    row = dict(
        date=day,
        scale=str(scale),
        lower=str(lower),
        cutoff=str(high),
        upper=str(b),
        overrun=str(severity * b / 18),
        conditional=str(severity),
        rows=str(len(law)),
    )
    tickets = [[day, str(w), *map(str, ids)] for ids, w in sorted(law.items())]
    return row, tickets


class FractionalAudit(TestCase):
    def setUp(self):
        self.day = "2026-10-02"
        # Toy inherited endpoints intentionally leave room for refinements.
        self.prior = dict(date=self.day, price="1/1000000", lower="1", breaches="9", exact="0")
        self.row, self.tickets = fixture(self.day)

    def check(self, row, tickets):
        with patch.object(v, "M", 18):
            return v.audit_day(self.prior, row, PATH, iter(tickets))

    def test_weighted_totals_keep_safe_rows_in_the_mean(self):
        for mixed in (False, True):
            row, tickets = fixture(self.day, mixed)
            self.assertEqual(
                self.check(row, tickets),
                (Fraction(row["lower"]), Fraction(15, 2) if mixed else Fraction(9)),
            )

    def test_calendar_and_panel_weighting(self):
        start, n, _ = v.CALENDARS["tilt"]
        ledger, rows, lines = [], [], [",".join(v.COLUMNS)]
        for i in range(n):
            day = (start + timedelta(days=i)).isoformat()
            if i < 8:
                ledger.append({**self.prior, "date": day})
                row, tickets = fixture(day, i % 2)
                rows.append(row)
                lines.extend(",".join(t) for t in tickets)
            else:
                ledger.append(dict(date=day, exact="1", lower="9", breaches="9"))

        def replay(data, source):
            with (
                patch.object(v, "M", 18),
                patch.object(v, "records", side_effect=[ledger, data]),
                patch.object(v, "tapes", return_value=(None, [PATH] * n)),
                patch.object(v.gzip, "open", return_value=StringIO("\n".join(source))),
            ):
                return v.verify()

        checked, lo, hi, improved = replay(rows, lines)
        self.assertEqual(checked, rows)
        self.assertEqual(improved, 4)
        self.assertEqual(lo, (68 * 9 + 8 * Fraction(rows[0]["lower"])) / (76 * 18))
        self.assertEqual(hi, Fraction(72 * 9 + 30, 76 * 18))
        for broken in (lines[1:], lines[:-1], lines + lines[-1:]):
            with self.assertRaises(ValueError):
                replay(rows, broken)
        for changed in (rows[::-1], rows[1:], rows + rows[:1]):
            with self.assertRaises(ValueError):
                replay(changed, lines)

    def test_ticket_mutations_including_same_total_wrong_marginals(self):
        a, b = self.tickets
        for bad in (
            [b, a],
            [a, a],
            [a[:-1], b],
            [[self.day, "0", *a[2:]], b],
            [[self.day, "10", *a[2:]], b],
            [[self.day, "10", *a[2:]], [self.day, "8", *b[2:]]],
            [[*a[:3], "4", *a[4:]], b],
            [a, [*b[:-1], "86"]],
            [[self.day, "09", *a[2:]], b],
        ):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.check(self.row, bad)

    def test_claims_must_match_replay_exactly(self):
        for key, value in (
            ("scale", "2"),
            ("rows", "3"),
            ("lower", "1"),
            ("upper", "18/2"),
            ("overrun", self.row["conditional"]),
            ("conditional", self.row["overrun"]),
            ("cutoff", "1/4608"),
            ("cutoff", "2/4608"),
            ("cutoff", "1/0"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check({**self.row, key: value}, self.tickets)
        self.prior["lower"] = self.row["lower"]
        with self.assertRaisesRegex(ValueError, "lower bound"):
            self.check(self.row, self.tickets)

    def test_release_rejects_nearly_identical_rounded_value_and_changed_law(self):
        rows = list(v.records(v.ROOT / "fractional/daily.csv"))
        lo = Fraction(32_079_012, 10**10)
        hi = Fraction(32_079_772, 10**10)
        self.assertEqual(v.check_release(rows, lo, hi), (32_079_012, 32_079_772))
        tiny = Fraction(1, 10**35)
        self.assertEqual(float(hi + tiny), float(hi))
        for a, b in ((lo - tiny, hi), (lo, hi + tiny)):
            with self.assertRaisesRegex(ValueError, "published mean"):
                v.check_release(rows, a, b)
        for change in ({"rows": "1"}, {"upper": "8"}, {"lower": rows[0]["upper"]}):
            with self.subTest(change), self.assertRaises(ValueError):
                v.check_release([{**rows[0], **change}, *rows[1:]], lo, hi)

    def test_decimal_sign_and_exact_cardinality_with_conflicts(self):
        x = 0.0001
        charges, _ = v.signed([x, nextafter(x, -inf)] + [0.0] * (v.M - 2))
        self.assertGreater(charges[0], 0)
        self.assertLess(charges[1], 0)
        values = {0: 50, 1: 51, 2: 52, 6: -3, 9: -2, **{i: -1 for i in range(15, 55, 5)}}
        legal = (
            sum(values[i] for i in ids)
            for ids in combinations(sorted(values), 9)
            if all(b - a >= 5 for a, b in zip(ids, ids[1:]))
        )
        self.assertEqual(v.peak(values), max(legal))
