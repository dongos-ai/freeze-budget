"""Check the two displayed lotteries and the price search against exact arithmetic."""

from collections import Counter
import csv
from fractions import Fraction
import json
from math import ceil, floor, fsum
from pathlib import Path
import re
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts import breach_study, frequency
from scripts.joint_certificate import signed_ticks
import verify_breach as audit
from verify_placement import rank, tapes

ROOT = Path(__file__).resolve().parents[1] / "results"
M = 3270
SVG = "{http://www.w3.org/2000/svg}"


def rows(folder):
    with (ROOT / folder / "daily.csv").open(newline="", encoding="ascii") as stream:
        return list(csv.DictReader(stream))


class FrequencyExhibit(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new, cls.old = rows("breach"), rows("lower")
        cls.data = frequency.dataset(ROOT)
        cls.days = cls.data["days"]

    def test_all_dates_count_scaling_and_pooled_severity(self):
        self.assertEqual(len(self.days), 76)
        tradeoffs = 0
        for item, a, b in zip(self.days, self.new, self.old, strict=True):
            self.assertEqual(item["date"], a["date"])
            self.assertEqual(item["date"], b["date"])
            self.assertEqual(item["lo"], float(Fraction(a["lower"])))
            self.assertEqual(item["exact"], Fraction(a["lower"]) == int(a["breaches"]))
            self.assertEqual(item["count"], int(a["breaches"]))
            self.assertEqual(item["refCount"], int(b["breaches"]))
            self.assertEqual(item["sum"], float(a["overrun"]) * 1e6)
            self.assertEqual(item["refSum"], float(b["lower"]) * 1e6)
            if item["count"]:
                self.assertAlmostEqual(
                    item["sum"] * M / item["count"], float(a["conditional"]) * 1e6, places=8
                )
            else:
                self.assertEqual((a["conditional"], item["refCount"]), ("", 0))
            if item["count"] < item["refCount"]:
                self.assertGreater(item["sum"], item["refSum"])
                tradeoffs += 1
            else:
                self.assertEqual((item["count"], item["sum"]), (item["refCount"], item["refSum"]))
        self.assertEqual(tradeoffs, 50)
        self.assertEqual(sum(not d["count"] for d in self.days), 7)
        for count, cost, n, mean, severity in (
            ("refCount", "refSum", 36_090, 3.493891, 24.059343),
            ("count", "sum", 801, 7.115937, 2207.805934),
        ):
            self.assertEqual(sum(d[count] for d in self.days), n)
            total = fsum(d[cost] for d in self.days)
            self.assertAlmostEqual(total / 76, mean, places=6)
            self.assertAlmostEqual(total * M / n, severity, places=6)

    def test_fractional_bounds_and_outward_rounding(self):
        bounds = [Fraction(r["lower"]) for r in self.new]
        self.assertEqual([ceil(x) for x in bounds], [d["count"] for d in self.days])
        self.assertEqual(floor(10**8 * sum(bounds) / (76 * M)), 320790)
        self.assertEqual(ceil(Fraction(801 * 10**8, 76 * M)), 322309)
        unresolved = {
            r["date"][5:]: floor(10_000 * x)
            for r, x in zip(self.new, bounds, strict=True)
            if x != int(r["breaches"])
        }
        self.assertEqual(
            unresolved,
            {
                "10-02": 76278,
                "10-04": 218776,
                "10-06": 95485,
                "10-08": 92848,
                "10-27": 109293,
                "10-29": 142863,
                "10-31": 124008,
                "11-28": 192721,
            },
        )

    def test_figure_counts_and_bars_condition_on_breaching_tickets(self):
        source = frequency.figure(self.data)
        doc = ET.fromstring(source)
        self.assertEqual(source.encode(), (ROOT / "breach/figure.svg").read_bytes())
        circles = list(doc.iter(SVG + "circle"))
        self.assertEqual(len({(c.get("cx"), c.get("cy")) for c in circles}), 117)
        self.assertEqual(sorted(Counter(c.get("fill") for c in circles).values()), [18, 99])
        bars = [r for r in doc.iter(SVG + "rect") if r.get("x") == "470"]
        self.assertEqual(len(bars), 2)
        focal = self.days[38]
        self.assertEqual((focal["date"], focal["forced"], focal["occupancy"]), ("2026-11-08", 11, 2))
        labels = {e.text for e in doc.iter(SVG + "text")}
        for bar, x, n in ((bars[0], focal["refSum"], 99), (bars[1], focal["sum"], 18)):
            severity = x * M / n
            self.assertIn(f"{severity:,.2f}", labels)
            self.assertAlmostEqual(float(bar.get("width")), severity * 0.12, places=4)
        self.assertTrue({"536.80", "3,527.84"} <= labels)
        bad = self.days.copy()
        bad[38] = {**focal, "count": 17}
        with self.assertRaises(ValueError):
            frequency.figure({"days": bad})

    def test_offline_payload_matches_both_ledgers(self):
        page = frequency.render(self.data)
        marker = re.search(r"const\s+data\s*=\s*", page)
        self.assertIsNotNone(marker)
        payload, _ = json.JSONDecoder().raw_decode(page[marker.end() :])
        self.assertEqual(payload, self.data)
        self.assertNotIn("__DATA__", page)
        self.assertNotIn("fetch(", page)
        self.assertNotRegex(page, r"<(?:script|link)\b[^>]+(?:src|href)=")

    def test_bad_alignment_totals_and_certificates_rejected(self):
        zero = next(i for i, d in enumerate(self.days) if d["count"] == 0)
        cases = (
            (1, {"lower": "8"}),
            (1, {"discrete_lower": "7"}),
            (1, {"discrete_exact": "0"}),
            (38, {"forced": "19"}),
            (38, {"occupancy": "0"}),
            (38, {"occupancy": "3"}),
            (38, {"occupancy": "6"}),
            (38, {"forced": "1"}),
            (38, {"chronological": "17"}),
            (38, {"chronological": "3271"}),
            (38, {"min_overrun": "100"}),
            (38, {"overrun": "nan"}),
            (38, {"conditional": "0"}),
            (zero, {"conditional": "0"}),
        )
        for i, change in cases:
            bad = self.new.copy()
            bad[i] = {**bad[i], **change}
            with self.subTest(change), patch.object(frequency, "read", side_effect=[bad, self.old]):
                with self.assertRaises(ValueError):
                    frequency.dataset(ROOT)
        for old in (
            self.old[:-1],
            self.old[::-1],
            [{**self.old[0], "feasible": "0"}, *self.old[1:]],
        ):
            with patch.object(frequency, "read", side_effect=[self.new, old]):
                with self.assertRaises(ValueError):
                    frequency.dataset(ROOT)


class PriceSearch(TestCase):
    def test_generator_against_independent_bound_at_every_tiny_breakpoint(self):
        scale = 10_000
        for x in (
            [0] * 10,
            [9] * 2 + [0] * 10 + [-1] * 9,
            [9] * 12 + [-1] * 30,
            [10, 10, 4] + [1] * 4 + [-12] * 10,
            [(19 * i) % 41 - 20 for i in range(50)],
        ):
            ticks = {i: value * (audit.SCALE // scale) for i, value in enumerate(x)}
            choices = {Fraction(0)}
            choices.update(Fraction(abs(v), scale if v < 0 else 8 * scale) for v in x)
            expected = max(audit.price_bound(ticks, p) for p in choices)
            bound, chosen, _ = breach_study.price_bound(x, rank(x), scale)
            self.assertIn(chosen, choices)
            self.assertEqual(bound, expected)
            self.assertEqual(bound, audit.price_bound(ticks, chosen))

    def test_archived_prices_and_focal_spacing_witness(self):
        ledger = rows("breach")
        _, paths = tapes(ROOT / "placement/tilt.npz", [r["date"] for r in ledger])
        checked = 0
        for r, path in zip(ledger, paths, strict=True):
            if r["price"] == "0" and r["date"] != "2026-11-08":
                continue
            ids = rank(path)[:M]
            exact = {i: audit._charge(path[i]) for i in ids}
            if r["date"] == "2026-11-08":
                forced = audit.forced_ids(exact)
                self.assertEqual((len(forced), audit.occupancy(forced)), (11, 2))
                self.assertTrue({2805, 2807} <= forced)
                continue
            ticks, scale = signed_ticks(path)
            bound, price, positive = breach_study.price_bound(ticks, ids, scale)
            self.assertEqual(price, Fraction(r["price"]))
            self.assertEqual(bound, audit.price_bound(exact, price))
            self.assertEqual(bound, Fraction(r["lower"]))
            self.assertEqual(positive, sum(ticks[i] > 8 * price * scale for i in ids))
            checked += 1
        self.assertEqual(checked, 8)
