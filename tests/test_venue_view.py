"""Portable checks for the offline HTML and the two estimands in the figure."""

import json
import unittest
from pathlib import Path
from statistics import fmean
from xml.etree import ElementTree

from scripts.venue_view import COUNTS, PANELS, dataset, figure

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "results" / "venues"


class VenueViewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = dataset(FOLDER)

    def test_daily_pairing_and_comparators(self):
        self.assertEqual(len(self.data["joint"]["calendar"]), 244)
        self.assertEqual(len(self.data["joint"]["days"]), 213)
        self.assertEqual(len(self.data["forward"]["days"]), 365)
        full = json.loads((FOLDER / "summary.json").read_text(encoding="utf-8"))
        for panel in PANELS:
            split = "forward" if panel == "forward" else "joint"
            days = self.data[split]["days"]
            for j, k in enumerate(COUNTS):
                for i, key in [(1, f"regret_{k}"), (2, f"guard_gain_{k}")]:
                    gains = {}
                    for day, rows in days.items():
                        if panel == "binance":
                            rows = rows[:1]
                        if panel == "bybit":
                            rows = rows[1:]
                        gains[day] = fmean(r[0][j] - r[i][j] for r in rows)
                    effect = full[panel]["effects"][key]
                    self.assertAlmostEqual(fmean(gains.values()), effect["mean"], places=9)
                    self.assertEqual(sum(v > 0 for v in gains.values()), effect["positive"])
                    self.assertEqual(min(gains, key=gains.get), effect["min_date"])
                    self.assertEqual(max(gains, key=gains.get), effect["max_date"])

    def test_local_artifacts(self):
        html = (ROOT / "venues.html").read_text(encoding="utf-8")
        raw = html.split("const study = ", 1)[1].split(";\n", 1)[0]
        self.assertEqual(json.loads(raw), self.data)
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html)
        svg = (FOLDER / "figure.svg").read_text(encoding="utf-8")
        self.assertEqual(svg, figure(self.data))
        self.assertEqual(len(ElementTree.fromstring(svg).findall(".//{*}circle")), 4)
        for panel in ("joint", "forward"):
            for metric in ("regret_9", "uniform"):
                value = self.data["panels"][panel]["effects"][metric]["mean"]
                self.assertIn(f"{value:+.6f}", svg)
