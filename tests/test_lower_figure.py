"""Verify the static chart against every archived date and loss."""

import csv
from io import StringIO
from pathlib import Path
import re
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts.lower_figure import figure

ROOT = Path(__file__).resolve().parents[1] / "results/lower"
SVG = "{http://www.w3.org/2000/svg}"


class LowerFigure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "daily.csv").open(newline="", encoding="utf-8") as f:
            cls.rows = list(csv.DictReader(f))
        cls.source = figure(ROOT)
        cls.svg = ET.fromstring(cls.source)

    def test_calendar_and_linear_scale(self):
        dates = [g for g in self.svg.iter(SVG + "g") if g.get("id")]
        self.assertEqual(len(dates), 76)
        for k, (row, group) in enumerate(zip(self.rows, dates, strict=True)):
            self.assertEqual(group.get("id"), "d" + row["date"])
            stem, upper, lower = group.findall(SVG + "path")
            dot = group.find(SVG + "circle")
            x, bottom, top = map(float, re.findall(r"[0-9.]+", stem.get("d")))
            self.assertAlmostEqual(x, 58 + k * 726 / 75, delta=0.006)
            self.assertEqual(x, float(dot.get("cx")))
            for py, key in (
                (top, "upper"),
                (bottom, "lower"),
                (float(dot.get("cy")), "chronological"),
            ):
                self.assertAlmostEqual(py, 328 - 250 * 1e6 * float(row[key]) / 170, delta=0.006)
            for y, cap in ((top, upper), (bottom, lower)):
                self.assertIn(f" {y:.2f}h", cap.get("d"))
                separation = abs(float(dot.get("cy")) - y)
                self.assertGreater(
                    separation, float(dot.get("r")) + float(cap.get("stroke-width")) / 2
                )

    def test_static_bytes_and_labeled_means(self):
        self.assertEqual(self.source.encode(), (ROOT / "figure.svg").read_bytes())
        self.assertEqual(self.svg.get("viewBox"), "0 0 1060 420")
        self.assertEqual(self.svg.get("aria-labelledby"), "title desc")
        self.assertNotIn("href=", self.source)
        self.assertNotIn("<script", self.source)
        text = {t.text for t in self.svg.iter()}
        self.assertTrue({"3.49", "33.80", "67.86"} <= text)
        self.assertTrue({"Narrowest range on 8 Nov", "16.25–23.37"} <= text)
        self.assertTrue({"Widest range on 9 Nov", "0.82–165.89"} <= text)

    def test_reject_incomplete_or_uncertified_chart(self):
        for changes in (
            {"date": self.rows[1]["date"]},
            {"exact": "0"},
            {"feasible": "0.1"},
            {"upper": "nan"},
            {"chronological": "0"},
        ):
            data = StringIO()
            writer = csv.DictWriter(data, self.rows[0])
            writer.writeheader()
            writer.writerows([self.rows[0] | changes, *self.rows[1:]])
            data.seek(0)
            with self.subTest(changes), patch.object(Path, "open", return_value=data):
                with self.assertRaises(ValueError):
                    figure(ROOT)
