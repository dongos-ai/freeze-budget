"""Check the signed positions, interval endpoints and labels on synthetic panels."""

from fractions import Fraction as F
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts import lead_figure as view

SVG = "{http://www.w3.org/2000/svg}"


def metric(q):
    return {"exact": str(q), "millionths": float(q * 10**6)}


def panel(count, date, points, example):
    def mean(q):
        return {"mean": metric(q)}

    low, high, own, union = (F(x, 1000) for x in points)
    a, b, x, y = (F(x, 1000) for x in example)
    return dict(
        dates=76,
        impossible=count,
        below=count,
        above=0,
        low=mean(low),
        high=mean(high),
        own=mean(own),
        own_minus_low=dict(negative=count, **mean(own - low)),
        sets={"union": {"delta": mean(union)}},
        example=dict(
            date=date,
            low=metric(a),
            high=metric(b),
            own=metric(x),
            sets={"union": {"delta": metric(y)}},
        ),
    )


def sample():
    return {
        "BTCUSDT": panel(23, "2026-12-03", [-120, 150, -110, 95], [-120, 170, -218, 132]),
        "ETHUSDT": panel(54, "2026-10-29", [-70, 110, -113, 84], [-83, 155, -261, 106]),
    }


class BoundFigure(TestCase):
    def test_signed_coordinates_follow_the_same_half_brier_axis(self):
        doc = ET.fromstring(view.figure(sample()))
        self.assertEqual(doc.get("viewBox"), "0 0 1060 416")
        self.assertTrue(all(int(t.get("font-size")) >= 18 for t in doc.iter(SVG + "text")))
        self.assertIn("Early minus ordinary", doc.findtext(SVG + "desc"))
        for key, label, values in (
            ("btc", "Own below on 23/76 days", [-120, 150, -110, 95]),
            ("eth", "Own below on 54/76 days", [-70, 110, -113, 84]),
            ("example", "ETH · 29 Oct 2026", [-83, 155, -261, 106]),
        ):
            row = doc.find(f".//{SVG}g[@id='{key}']")
            labels = {t.text: F(t.get("x")) for t in row.iter(SVG + "text")}
            self.assertIn(label, labels)
            for i in values:
                text = f"{i / 1000:+.5f}".replace("-", "−")
                self.assertEqual(labels[text], 710 + F(3 * i, 2))
            self.assertEqual(F(row.find(SVG + "circle").get("cx")), 710 + F(3 * values[3], 2))
        self.assertIn("0.17800 below", labels)

    def test_example_tracks_the_widest_daily_violation(self):
        report = sample()
        report["BTCUSDT"]["example"]["own"] = metric(F(-3, 10))
        chart = view.figure(report)
        self.assertIn("BTC · 3 Dec 2026", chart)
        self.assertIn("0.18000 below", chart)
        self.assertNotIn("29 Oct 2026", chart)

    def test_exact_rounding_at_a_display_boundary(self):
        target = F("0.106375")
        tiny = F(1, 10**40)
        self.assertEqual(view._fmt(target - tiny), "+0.10637")
        self.assertEqual(view._fmt(target + tiny), "+0.10638")
        self.assertEqual(view._fmt(-target - tiny), "−0.10638")

    def test_reject_a_bad_scale_miscount_or_impossible_union(self):
        for change in (
            {"below": 55},
            {"low": {"mean": {"exact": "-7/100", "millionths": -0.07}}},
            {"sets": {"union": {"delta": {"mean": metric(F(12, 100))}}}},
            {"own_minus_low": {"negative": 54, "mean": metric(F(-4, 100))}},
        ):
            report = sample()
            report["ETHUSDT"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                view.figure(report)

    def test_cli_uses_the_replayed_folder_and_deterministic_bytes(self):
        report = sample()
        with (
            TemporaryDirectory() as tmp,
            patch.object(view.lead_envelope, "run", return_value=report) as run,
        ):
            path = Path(tmp) / "figure.svg"
            view.main(["results", str(path), "--folder", "alternate"])
            run.assert_called_once_with(Path("results"), folder=Path("alternate"))
            self.assertEqual(path.read_bytes(), view.figure(report).encode("utf8"))
