"""Compare the compact ticket check with literal offsets and exact rational losses."""

from collections import Counter
from fractions import Fraction
from math import inf, nextafter
from random import Random
import unittest

import verify_dependence as v


def brute(ids):
    """Use all offsets, preserving multiplicity even when schedules repeat."""
    n = len(ids)
    return [tuple(ids[(j + t * n) // 9] for t in range(9)) for j in range(n)]


def spaced(rows):
    return all(b - a >= 5 for row in rows for a, b in zip(row, row[1:]))


def price(path, rows):
    centered = [Fraction(x) - Fraction(1, 10_000) for x in path]
    positive = [max(0, sum(centered[i] for i in row) / 9) for row in rows]
    return float(sum(positive) / len(rows)), sum(x > 0 for x in positive) / len(rows)


class JointLaws(unittest.TestCase):
    def test_spacing_including_short_lists_and_exact_boundary(self):
        rng = Random(65)
        for n in range(55):
            for ids in (
                list(range(n)),
                list(range(0, 5 * n, 5)),
                sorted(rng.sample(range(120), n)),
            ):
                rows = brute(ids)
                self.assertEqual(spaced(rows), v.legal(ids))
                self.assertEqual(Counter(i for r in rows for i in r), {i: 9 for i in ids})

    def test_exact_offset_means_incidence_and_repeated_rows(self):
        # Different gcds with 9 exercise uncompressed and repeated schedules.
        for n in (90, 93, 97):
            for loss in (-0.01, 0.0):
                path = [0.001] * 45 + [loss] * (n - 45)
                chronological = brute(range(n))
                separated = brute(range(45)) + brute(range(45, n))
                self.assertTrue(spaced(separated))
                self.assertEqual(
                    len(set(chronological)), n if n == 97 else n // (3 if n == 93 else 9)
                )
                result, strict = v.cell(path, range(n))
                self.assertTrue(strict)
                for rows, x, y in (
                    (chronological, "chronological", "incidence"),
                    (separated, "separated", "separated_incidence"),
                ):
                    cost, chance = price(path, rows)
                    self.assertAlmostEqual(result[x], cost, places=15)
                    self.assertEqual(result[y], chance)
                # Maximizing positive-part loss can raise or lower incidence.
                self.assertEqual(result["separated_incidence"] > result["incidence"], loss < 0)

    def test_strict_threshold_empty_group_and_infeasibility(self):
        path = [0.0001] * 90
        high, strict = v.cell(path, range(90))
        self.assertFalse(strict)
        self.assertEqual((high["incidence"], high["above"], high["feasible"]), (1, 90, 1))
        self.assertEqual(high["separated"], float(Fraction(path[0]) - Fraction(1, 10_000)))
        path = [nextafter(0.0001, -inf)] * 90
        low, strict = v.cell(path, range(90))
        self.assertEqual((low["incidence"], low["above"], low["feasible"]), (0, 0, 1))
        path[0] = 0.0002
        result, strict = v.cell(path, range(90))
        self.assertEqual(result["above"], 1)
        self.assertEqual(result["incidence"], 0.1)
        self.assertEqual(result["feasible"], 0)
        self.assertIsNone(result["separated"])
        self.assertFalse(strict)
        row = {k: "" if val is None else str(val) for k, val in result.items()}
        v.compare(row, result, "legal blanks")
        for key in ("separated", "separated_incidence"):
            with self.assertRaisesRegex(ValueError, key):
                v.compare({**row, key: "0.0"}, result, "false attainment")

    def test_sub_ulp_overruns_match_exact_decimal_lottery(self):
        high, low = 0.0001, nextafter(0.0001, -inf)
        for below, chance in ((30, 1), (35, 0.5), (40, 0)):
            path = [low] * below + [high] * (90 - below)
            cost, probability, mixed = v.chronological(path)
            expected = price(path, brute(range(90)))
            self.assertEqual((cost, probability), expected)
            self.assertEqual(probability, chance)
            self.assertTrue(mixed)
        path = [high] * 45 + [low] * 45
        actual, _ = v.cell(path, range(90))
        self.assertEqual(actual["separated_incidence"], 0.5)
        self.assertEqual(actual["upper"], float((Fraction(high) - Fraction(1, 10_000)) / 2))

    def test_wrong_calendar_policy_support_and_duplicate(self):
        rows = list(v.records(v.ROOT / "dependence/daily.csv"))
        calendars = {
            s: [
                r["date"]
                for r in rows
                if r["split"] == s and r["policy"] == "guarded" and r["starts"] == "3597"
            ]
            for s in v.COUNTS
        }
        for key, bad in (
            ("split", "bridge"),
            ("date", rows[1]["date"]),
            ("policy", "tilted"),
            ("starts", "3270"),
        ):
            with self.assertRaisesRegex(ValueError, "identity"):
                v.index_rows([{**rows[0], key: bad}, *rows[1:]], calendars)
        with self.assertRaisesRegex(ValueError, "row"):
            v.index_rows(rows + rows[-1:], calendars)

    def test_tampered_price_counts_and_flags(self):
        path = [0.001] * 45 + [-0.001] * 45
        expected, _ = v.cell(path, range(90))
        recorded = {k: str(x) for k, x in expected.items()}
        for k in expected:
            with self.assertRaisesRegex(ValueError, k):
                v.compare({**recorded, k: "0.123456"}, expected, "altered")
        for value in ("", "nan", "inf"):
            with self.assertRaises(ValueError):
                v.compare(dict(recorded, incidence=value), expected, "missing")

    def test_archive_and_prespecified_midpoint(self):
        panels = v.verify()
        self.assertEqual(sum(map(len, panels.values())), 780)
        self.assertTrue(all(strict for panel in panels.values() for _, strict in panel.values()))
        r, _ = panels["tilt", "tilted", 3270]["2026-11-08"]
        self.assertEqual(r["above"], 243)
        self.assertEqual(r["incidence"], 108 / 1090)
        self.assertEqual(r["separated_incidence"], 243 / 3270)
        self.assertAlmostEqual(r["mean"] * 1e6, 98.295862, places=6)


if __name__ == "__main__":
    unittest.main()
