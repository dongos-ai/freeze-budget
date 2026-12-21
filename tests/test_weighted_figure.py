"""Audit the eight weighted witnesses as plotted and as sent to the browser."""

import csv
from fractions import Fraction
import json
from pathlib import Path
import re
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts import frequency


ROOT = Path(__file__).resolve().parents[1] / "results"
M = 3270
SVG = "{http://www.w3.org/2000/svg}"


def ledger(folder):
    with (ROOT / folder / "daily.csv").open(newline="", encoding="ascii") as src:
        return list(csv.DictReader(src))


def labels(doc):
    return {(int(t.get("x")), int(t.get("y"))): t.text for t in doc.iter(SVG + "text")}


class WeightedExhibit(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.equal, cls.minimum, cls.bounds = map(ledger, ("breach", "lower", "fractional"))
        cls.data = frequency.dataset(ROOT)

    def changed(self, **fields):
        rows = [self.bounds[0] | fields, *self.bounds[1:]]
        with patch.object(frequency, "read", side_effect=[self.equal, self.minimum, rows]):
            return frequency.dataset(ROOT)

    def test_all_eight_rows_align_with_the_scale_and_the_two_prices(self):
        source = frequency.weighted_figure(self.data, self.bounds)
        self.assertEqual(source.encode(), (ROOT / "fractional/figure.svg").read_bytes())
        doc = ET.fromstring(source)
        self.assertEqual(doc.get("viewBox"), "0 0 1000 358")
        text = labels(doc)
        self.assertEqual(text[355, 23], "Breaches avoided per 3,270")
        self.assertEqual(text[989, 23], "Gap ≤")
        for j in range(5):
            self.assertEqual(Fraction(text[355 + 95 * j, 348]), Fraction(j, 5))
        bars = [r for r in doc.iter(SVG + "rect") if r.get("height") == "14"]
        self.assertEqual(len(bars), 8)
        counts = {r["date"]: int(r["breaches"]) for r in self.equal}
        targets = ROOT.parent / "docs/fractional_targets.csv"
        with targets.open(newline="", encoding="ascii") as src:
            self.assertEqual(
                [(r["date"], r["upper"]) for r in self.bounds],
                [(r["date"], r["target"]) for r in csv.DictReader(src)],
            )
        for i, (row, bar) in enumerate(zip(self.bounds, bars, strict=True)):
            day = row["date"]
            y = 65 + 35 * i
            low, high = Fraction(row["lower"]), Fraction(row["upper"])
            gain = counts[day] - high
            with self.subTest(day=day):
                self.assertEqual(text[85, y], day[5:])
                self.assertEqual(text[178, y], str(counts[day]))
                self.assertEqual(text[320, y], str(high))
                self.assertEqual((bar.get("x"), bar.get("y")), ("355", str(y - 14)))
                # The distance from tick 0 to tick 0.8 is 380 pixels.
                self.assertEqual(Fraction(bar.get("width")), round(gain * 380 / Fraction(4, 5), 4))
                self.assertEqual(Fraction(text[849, y]), round(gain, 5))
                self.assertRegex(text[989, y], r"^0\.\d{5}$")
                excess = Fraction(text[989, y]) - (high - low)
                self.assertTrue(0 <= excess < Fraction(1, 100_000))

    def test_payload_preserves_integer_weights_percent_and_millionths(self):
        page = frequency.render(self.data)
        marker = re.search(r"const\s+data\s*=\s*", page)
        self.assertIsNotNone(marker)
        data, _ = json.JSONDecoder(parse_float=Fraction).raw_decode(page[marker.end() :])
        weighted = {d["date"]: d["weighted"] for d in data["days"] if "weighted" in d}
        self.assertEqual(list(weighted), [r["date"] for r in self.bounds])
        self.assertEqual(len(weighted), 8)
        for row in self.bounds:
            w = weighted[row["date"]]
            scale = int(row["scale"])
            low, high = Fraction(row["lower"]), Fraction(row["upper"])
            with self.subTest(day=row["date"]):
                self.assertEqual(w["numerator"], high * scale)
                self.assertEqual(w["denominator"], M * scale)
                self.assertEqual(Fraction(w["numerator"], w["denominator"]), high / M)
                self.assertTrue(0 <= low * 100 / M - w["low"] < Fraction(1, 10**7))
                self.assertTrue(0 <= w["high"] - high * 100 / M < Fraction(1, 10**7))
                for display, field in (("severity", "conditional"), ("cost", "overrun")):
                    target = Fraction(row[field]) * 1_000_000
                    self.assertLess(abs(w[display] - target), Fraction(1, 10**10))
                self.assertLess(abs(w["cost"] - high * w["severity"] / M), Fraction(1, 10**10))

    def test_percent_grid_edge_and_sub_ulp_reversals(self):
        # An attainable probability of exactly 0.234% with a lower bound
        # infinitesimally below it. Binary64 alone cannot separate them.
        upper = Fraction(234, 100_000) * M
        tiny = Fraction(1, 10**40)
        severity = Fraction(self.bounds[0]["conditional"])
        fields = dict(
            upper=str(upper),
            scale=str(upper.denominator),
            overrun=str(upper * severity / M),
        )
        self.assertEqual(float(upper - tiny), float(upper + tiny))
        days = self.changed(lower=str(upper - tiny), **fields)["days"]
        self.assertEqual(days[1]["date"], "2026-10-02")
        self.assertEqual(
            (days[1]["weighted"]["low"], days[1]["weighted"]["high"]),
            (0.2339999, 0.234),
        )
        prior = Fraction(self.equal[1]["lower"])
        for lower in (prior - tiny, prior, upper, upper + tiny):
            with self.subTest(lower=lower), self.assertRaises(ValueError):
                self.changed(lower=str(lower), **fields)

    def test_gap_rounding_and_axis_boundary(self):
        # Use a synthetic first row at the final axis tick. A gap just
        # above 0.00001 must print as 0.00002 even if the float is tied.
        edge = Fraction(8) - Fraction(4, 5)
        tiny = Fraction(1, 10**40)
        equal = self.equal.copy()
        equal[1] = equal[1] | {"lower": "71/10"}

        def draw(upper, gap):
            severity = Fraction(self.bounds[0]["conditional"])
            first = self.bounds[0] | dict(
                scale=str(upper.denominator),
                upper=str(upper),
                lower=str(upper - gap),
                overrun=str(upper * severity / M),
            )
            bounds = [first, *self.bounds[1:]]
            with patch.object(frequency, "read", side_effect=[equal, self.minimum, bounds]):
                data = frequency.dataset(ROOT)
            return ET.fromstring(frequency.weighted_figure(data, bounds))

        for extra, printed in ((0, "0.00001"), (tiny, "0.00002")):
            doc = draw(edge, Fraction(1, 100_000) + extra)
            self.assertEqual(labels(doc)[989, 65], printed)
            bar = next(r for r in doc.iter(SVG + "rect") if r.get("height") == "14")
            self.assertEqual(Fraction(bar.get("x")) + Fraction(bar.get("width")), 735)
        with self.assertRaisesRegex(ValueError, "axis"):
            draw(edge - Fraction(1, 10**6), Fraction(1, 100_000))

    def test_misaligned_dates_weights_and_quantities(self):
        for change in (
            {"date": self.bounds[1]["date"]},
            {"scale": "0"},
            {"scale": "1"},
            {"conditional": self.bounds[0]["overrun"]},
            {"overrun": str(Fraction(self.bounds[0]["overrun"]) + Fraction(1, 10**40))},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.changed(**change)
        for bad in (
            self.bounds[:-1],
            self.bounds[::-1],
            [self.bounds[0] | {"lower": "8"}, *self.bounds[1:]],
            [self.bounds[0] | {"upper": "8"}, *self.bounds[1:]],
        ):
            with self.assertRaises(ValueError):
                frequency.weighted_figure(self.data, bad)
