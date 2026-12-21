"""The chart must plot a common width, without optimizing each date separately."""

from fractions import Fraction
from math import ceil
from unittest import TestCase
from xml.etree import ElementTree as ET

from scripts.resolution_figure import svg
from verify_resolution import summarize


NS = "{http://www.w3.org/2000/svg}"


def sample(d=27):
    # Four dates round sharply down at q=d. Three others nearly reach a
    # different integer then. The rest have no rounding cost at any width.
    a = Fraction(1, d)
    prices = [a] * 4 + [1 - a + Fraction(1, 10000)] * 3 + [Fraction(10)] * 69
    return summarize(
        {
            f"day{i}": {
                "lower": str(p),
                "breaches": [ceil(q * p) for q in range(1, 33)],
                "direct": [],
            }
            for i, p in enumerate(prices)
        }
    )


class ResolutionFigure(TestCase):
    def test_exact_points_use_log_of_probability_difference(self):
        report = sample()
        doc = ET.fromstring(svg(report))
        self.assertEqual(doc.get("viewBox"), "0 0 1060 474")
        self.assertEqual(svg(report), svg(report))
        labels = [t.text for t in doc.iter(NS + "text")]
        self.assertIn("Best at q = 27 · 88,290 tickets", labels)
        self.assertTrue(any("3,270 × q" in t for t in labels))
        self.assertTrue(all(int(t.get("font-size")) >= 21 for t in doc.iter(NS + "text")))
        dots = [node for node in doc.iter(NS + "circle") if node.get("id")]
        self.assertEqual(len(dots), 32)
        floor = sum(Fraction(v["lower"]) for v in report["days"].values()) / (76 * 3270)
        for q, dot in enumerate(dots, 1):
            self.assertEqual(dot.get("id"), f"q{q}")
            self.assertEqual(int(dot.get("cx")), 79 + (q - 1) * 30)
            gap = (Fraction(report["widths"][q - 1]["mean"]) - floor) * 10**6
            decoded = 16 * 2 ** ((143 - float(dot.get("cy"))) / 42)
            self.assertAlmostEqual(decoded / float(gap), 1.0, delta=0.00001)

    def test_annotation_and_common_staircase_follow_the_data(self):
        report = sample(29)
        doc = ET.fromstring(svg(report))
        self.assertIn("Best at q = 29 · 94,830 tickets", list(doc.itertext()))
        self.assertNotEqual(report["widths"][-1]["daily_cap"], report["widths"][-1]["common_cap"])
        path = doc.find(f'.//{NS}path[@id="cap"]').get("d")
        self.assertTrue(path.endswith("H949H979H1009"))
        self.assertIn("width 29 is best", doc.findtext(NS + "desc"))

    def test_reject_partial_or_inconsistent_reports_even_below_display_precision(self):
        report = sample()
        report["exact"] -= 1
        with self.assertRaises(ValueError):
            svg(report)
        for field in ("mean", "common_cap"):
            report = sample()
            row = report["widths"][-1]
            v = Fraction(row[field])
            row[field] = str(v + Fraction(1, 10**25))
            self.assertEqual(float(v), float(Fraction(row[field])))
            with self.assertRaises(ValueError):
                svg(report)
        report = sample()
        report["widths"][-1]["common_cap"] = report["widths"][-1]["daily_cap"]
        with self.assertRaises(ValueError):
            svg(report)
