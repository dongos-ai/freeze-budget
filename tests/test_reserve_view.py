"""Offline exhibit consistency and failure cases. No network or numeric libraries."""

import csv
import json
from pathlib import Path
from statistics import fmean
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from scripts.reserve_view import COUNTS, CREDIT, STEPS, dataset, figure, traces

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "results" / "reserve"


class ReserveTrace(unittest.TestCase):
    def setUp(self):
        self.days = ["2025-10-01", "2025-10-02", "2025-10-03"]
        self.daily = {"guarded": {d: dict(max_prefix=0.0, excess=0.0) for d in self.days}}
        self.rows = [
            dict(
                date=d,
                origin=i,
                level=STEPS,
                limit=CREDIT * (i + 1),
                settled=0.0,
                reserved_total=CREDIT * (i + 1),
                realized=0.0,
                posthoc_mean=0.0,
            )
            for d in self.days
            for i in range(4)
        ]

    def read(self):
        with patch("scripts.reserve_view.rows", return_value=self.rows):
            return traces(FOLDER, self.days, self.daily, 4)

    def test_order_limit_and_realized_score(self):
        self.assertEqual(list(self.read()), self.days)
        for changes, message in [
            ({"level": STEPS + 1}, "level"),
            ({"origin": 1}, "order"),
            ({"reserved_total": 2 * CREDIT}, "inconsistent reserve"),
            ({"realized": 0.001}, "incorrect mean"),
            ({"realized": 0.001, "posthoc_mean": 0.001}, "exceeds reserve"),
        ]:
            with self.subTest(changes=changes), patch.dict(self.rows[0], changes):
                with self.assertRaisesRegex(ValueError, message):
                    self.read()
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, "truncated"):
            self.read()


class ReserveExhibit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = dataset(FOLDER)
        cls.summary = json.loads((FOLDER / "reserve.json").read_bytes())
        with (FOLDER / "reserve_days.csv").open(newline="", encoding="utf-8") as f:
            cls.daily = {(r["policy"], r["date"]): r for r in csv.DictReader(f)}
        cls.days = sorted(d for p, d in cls.daily if p == "guarded")

    def test_recorded_prefixes(self):
        data = self.data
        self.assertEqual(
            list(data["paths"]), [self.days[0], self.days[len(self.days) // 2], self.days[-1]]
        )
        for day, path in data["paths"].items():
            self.assertEqual(len(path), data["n"])
            row = self.daily["guarded", day]
            excess = [item[3] / data["precision"] / (i + 1) for i, item in enumerate(path)]
            self.assertAlmostEqual(max(excess), float(row["max_prefix"]), places=9)
            self.assertAlmostEqual(excess[-1], float(row["excess"]), places=11)
            self.assertAlmostEqual(
                fmean(r[0] / STEPS for r in path), float(row["fraction"]), places=12
            )

    def test_signs_dates_and_checks(self):
        for key, stats in self.data["effects"].items():
            a, b = ("average", "guarded") if key.startswith("regret_") else ("guarded", "average")
            delta = [float(self.daily[a, d][key]) - float(self.daily[b, d][key]) for d in self.days]
            self.assertAlmostEqual(stats["mean"], fmean(delta), places=12)
            self.assertEqual(stats["positive"], sum(x > 0 for x in delta))
        for p, item in self.data["policies"].items():
            failures = sum(float(self.daily[p, d]["max_prefix"]) > 1e-4 for d in self.days)
            self.assertEqual(item["failed"], failures)
        for p, frac in self.data["fractions"].items():
            self.assertAlmostEqual(
                frac, fmean(float(self.daily[p, d]["fraction"]) for d in self.days)
            )
        self.assertEqual(
            self.data["checked"], sum(int(self.daily["guarded", d]["verified"]) for d in self.days)
        )
        for gate, value in self.data["gates"].items():
            self.assertEqual(value, self.summary[gate])

    def test_published_files(self):
        page = (ROOT / "reserve.html").read_text(encoding="utf-8")
        payload = page.split("const data=", 1)[1].split(";\n", 1)[0]
        self.assertEqual(json.loads(payload), self.data)
        template = (ROOT / "scripts" / "reserve.html").read_text(encoding="utf-8")
        self.assertEqual(page, template.replace("__RESERVE__", payload))
        self.assertNotIn("https://", page)
        self.assertNotIn("http://", page)
        svg = (FOLDER / "figure.svg").read_text(encoding="utf-8")
        self.assertEqual(svg, figure(self.data))
        lines = ElementTree.fromstring(svg).findall(".//{*}polyline")
        self.assertEqual([len(x.attrib["points"].split()) for x in lines], [120, 120])
        effects = self.summary["effects"]
        for value in (
            effects["regret_9"]["lo14"],
            max(effects[f"damage_{k}"]["hi14"] for k in COUNTS),
        ):
            self.assertIn(f"{value:+.6f}".replace("-", "−"), svg)


if __name__ == "__main__":
    unittest.main()
