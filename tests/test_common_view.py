"""Display and exact-integer checks for the offline common-lottery page."""

from copy import deepcopy
from fractions import Fraction
from html.parser import HTMLParser
import json
import unittest
from unittest.mock import patch

from scripts import common_view as view


class Page(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.tags = []
        self.values = {}
        self.current = None
        self.feed(content)
        self.close()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        self.tags.append((tag, values))
        self.current = values.get("id")

    def handle_data(self, data):
        if self.current:
            self.values[self.current] = self.values.get(self.current, "") + data

    def handle_endtag(self, tag):
        self.current = None


class CommonView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = view.audit.verify(view.audit.ROOT)
        with patch.object(view.audit, "verify", return_value=cls.report):
            cls.content = view.render(view.audit.ROOT)
        cls.page = Page(cls.content)
        cls.data = json.loads(cls.page.values["numbers"])

    def test_offline_document_uses_the_checked_report(self):
        with patch.object(view.audit, "verify", return_value=self.report) as verify:
            self.assertEqual(view.render(view.audit.ROOT), self.content)
            verify.assert_called_once_with(view.audit.ROOT)
        self.assertNotIn("@@", self.content)
        self.assertNotIn("://", self.content)
        self.assertIn('href="docs/COMMON-RESULTS.md"', self.content)
        ids = [a["id"] for _, a in self.page.tags if "id" in a]
        self.assertEqual(len(ids), len(set(ids)))
        for _, attrs in self.page.tags:
            self.assertNotIn("src", attrs)
            for label in ("for", "aria-describedby"):
                self.assertTrue(set(attrs.get(label, "").split()) <= set(ids))
        self.assertIn(("label", {"for": "mix"}), self.page.tags)
        self.assertIn("optimum", ids)
        self.assertIn(str(self.report["weight"]), self.content)
        self.assertIn(str(self.report["mix"]), self.content)
        self.assertIn(str(self.report["value"]), self.content)

    def test_browser_grid_recovers_exact_prices_and_supporting_line(self):
        r, data = self.report, self.data
        unit = int(data["unit"])
        w = Fraction(*map(int, data["weight"]))
        q = Fraction(*map(int, data["mix"]))
        self.assertEqual((w, q), (r["weight"], r["mix"]))
        self.assertNotEqual(w, q)
        self.assertEqual(Fraction(int(data["floor"]), unit), r["value"] * 10**9)
        slider, = [a for t, a in self.page.tags if t == "input" and a.get("id") == "mix"]
        best, ticks = int(slider["value"]), int(slider["max"])
        self.assertEqual(slider["min"], "0")
        self.assertEqual(slider["step"], "1")
        self.assertEqual(round(q * ticks), best)
        self.assertNotEqual(Fraction(best, ticks), q)
        for tick in (0, best - 1, best, best + 1, ticks // 2, ticks):
            p = q if tick == best else Fraction(tick, ticks)
            gaps = []
            for j in range(2):
                value = p * int(data["a"][j]) + (1 - p) * int(data["b"][j])
                self.assertTrue(int(data["low"]) <= value <= int(data["high"]))
                gap = value / unit
                gaps.append(gap)
                base = Fraction(int(data["minima"][j]), unit)
                self.assertEqual(base, r["minima"][j] * 10**9)
                expected = (
                    p * r["prices"]["left"][j]["overrun"]
                    + (1 - p) * r["prices"]["right"][j]["overrun"]
                )
                self.assertEqual(gap + base, expected * 10**9)
            self.assertEqual(w * gaps[0] + (1 - w) * gaps[1], r["value"] * 10**9)
            self.assertEqual(max(gaps) == r["value"] * 10**9, tick == best)
            self.assertEqual(gaps[0] > gaps[1], tick > best)
            self.assertLessEqual(max(gaps) * unit, int(data["maximum"]))

    def test_initial_values_are_billionths_not_millionths(self):
        values, r = self.page.values, self.report
        for key in ("gapO", "gapC", "worst"):
            self.assertEqual(values[key], view.fixed(r["value"] * 10**9, 6))
        self.assertEqual(values["share"], view.fixed(r["mix"] * 100, 4) + "%")
        self.assertEqual(values["costGap"], view.fixed(r["value"] * 10**9, 4))
        for name, price in zip(("costO", "costC"), r["common"], strict=True):
            self.assertEqual(values[name], view.fixed(price * 10**9, 4))
        self.assertEqual(view.fixed(Fraction(1, 20000), 4), "0.0001")

    def test_unrounded_identity_is_required_before_rendering(self):
        changed = deepcopy(self.report)
        changed["prices"]["left"][0]["overrun"] += Fraction(1, 10**80)
        with self.assertRaisesRegex(ValueError, "supporting line"):
            view.fields(changed)
        changed = deepcopy(self.report)
        changed["mix"] += Fraction(1, 10**80)
        with self.assertRaisesRegex(ValueError, "crossing"):
            view.fields(changed)
