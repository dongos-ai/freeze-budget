"""Exercise the offline join while keeping the original figures reproducible."""

from copy import deepcopy
from fractions import Fraction
import json
from math import ceil, floor
from pathlib import Path
from unittest import TestCase

from scripts import frequency
import verify_reweight

ROOT = Path(__file__).resolve().parents[1] / "results"
FOURTH = "2026-10-04"
TICK = Fraction(1, 10**15)


class LaterBounds(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = frequency.dataset(ROOT)
        cls.first = frequency.read(ROOT / "fractional/daily.csv")
        cls.report = verify_reweight.verify(ROOT)
        cls.latest = frequency.overlay(cls.data["days"], cls.first, cls.report)

    def test_offline_dates_and_historical_figures(self):
        annotated = self.data | {"latest": self.latest}
        page = frequency.render(annotated)
        payload, _ = json.JSONDecoder().raw_decode(page.split("const data = ", 1)[1])
        self.assertEqual(payload, annotated)
        self.assertNotIn("fetch(", page)
        for control in ("date", "mix", "weightedDays", "updates", "latestDate", "latestRange"):
            self.assertEqual(page.count(f'id="{control}"'), 1)
        self.assertEqual(
            list(payload["latest"]["laws"]),
            [d["date"] for d in payload["days"] if "weighted" in d],
        )
        self.assertEqual(sum(d["exact"] for d in payload["days"]), 68)
        for name, text in (
            ("breach", frequency.figure(annotated)),
            ("fractional", frequency.weighted_figure(annotated, self.first)),
            ("frontier", frequency.frontier_figure(annotated)),
        ):
            self.assertEqual(text.encode(), (ROOT / name / "figure.svg").read_bytes())

    def test_probabilities_multiplicities_and_loss_units(self):
        def pct(value):
            return Fraction(value.removesuffix("%"))

        closed = sum(d["count"] for d in self.data["days"] if d["exact"])
        a = z = closed
        for old in self.first:
            day = old["date"]
            row = self.latest["laws"][day]
            lo, hi = Fraction(row["lower"]), Fraction(row["upper"])
            bad = int(row["breaching"].replace(",", ""))
            total = int(row["copies"].replace(",", ""))
            self.assertEqual(Fraction(bad, total), hi / 3270)
            self.assertAlmostEqual(row["cost"], row["severity"] * bad / total, places=10)
            self.assertEqual(row["exact"], day == FOURTH)
            if day == FOURTH:
                self.assertEqual(lo, hi)
                self.assertEqual((bad, total), (115502051653061281, 17263842613801690800))
                self.assertEqual(row["rows"], 742)
                self.assertLessEqual(abs(pct(row["highPct"]) - hi * 100 / 3270), TICK / 2)
            else:
                self.assertEqual(lo, Fraction(old["lower"]))
                self.assertTrue(lo < hi < Fraction(old["upper"]))
                self.assertTrue(0 <= lo * 100 / 3270 - pct(row["lowPct"]) < TICK)
                self.assertTrue(0 <= pct(row["highPct"]) - hi * 100 / 3270 < TICK)
            width = Fraction(old["upper"]) - Fraction(old["lower"])
            self.assertEqual(row["remainingPct"], float((hi - lo) * 100 / width))
            a += lo
            z += hi
        self.assertTrue(0 <= a * 100 / (76 * 3270) - pct(self.latest["lowPct"]) < TICK)
        self.assertTrue(0 <= pct(self.latest["highPct"]) - z * 100 / (76 * 3270) < TICK)

    def test_sides_of_a_decimal_boundary(self):
        point = Fraction("0.0032")
        tiny = Fraction(1, 10**40)
        self.assertEqual(frequency.percent(point, ceil), "0.320000000000000%")
        self.assertEqual(frequency.percent(point + tiny, ceil), "0.320000000000001%")
        self.assertEqual(frequency.percent(point - tiny, floor), "0.319999999999999%")

    def test_stale_or_mixed_reports_fail_before_render(self):
        days = self.data["days"]
        with self.assertRaisesRegex(ValueError, "dates"):
            frequency.overlay(days, self.first[::-1], self.report)
        with self.assertRaisesRegex(ValueError, "mean"):
            frequency.overlay(days, self.first, self.report | {"lower": self.report["upper"]})
        day = self.first[0]["date"]
        for field in ("lower", "old_upper", "probability", "overrun"):
            bad = deepcopy(self.report)
            row = bad["days"][day]
            row[field] = str(Fraction(row[field]) + Fraction(1, 10**40))
            with self.subTest(field=field), self.assertRaises(ValueError):
                frequency.overlay(days, self.first, bad)
