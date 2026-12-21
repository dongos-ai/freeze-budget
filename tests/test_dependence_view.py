"""Check the offline witness exhibit against every uncompressed schedule."""

from collections import Counter
import csv
from html.parser import HTMLParser
import json
from math import fsum
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import dependence_view as view
from scripts.joint_certificate import certificate

ROOT = Path(view.__file__).resolve().parents[1]
TILT = ROOT / "results/tilt"


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids, self.links, self.sources = [], [], []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.append(fields["id"])
        if "href" in fields:
            self.links.append(fields["href"])
        if "src" in fields:
            self.sources.append(fields["src"])


class DependenceView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.losses, cls.laws = certificate(TILT)
        cls.html = view.render(TILT)
        cls.data = json.loads(
            cls.html.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        )

    def test_every_ticket_retains_its_frequency_and_outcome(self):
        retained = self.data["retained"]
        ranked = sorted(range(3597), key=lambda j: (-self.losses[j], j))
        self.assertEqual(retained, sorted(ranked[:3270]))
        self.assertEqual(self.data["values"], [x * 1e6 for x in self.losses])
        for key, rows in self.laws.items():
            law = self.data["laws"][key]
            decoded = [tuple(law["rows"][i]) for i in law["tickets"]]
            self.assertEqual(decoded, rows)
            self.assertLess(len(law["rows"]), len(decoded))
            self.assertEqual(Counter(j for row in decoded for j in row), {j: 9 for j in retained})
            scores = [fsum(self.losses[j] for j in row) * 1e6 / 9 for row in rows]
            for t, score in zip(law["tickets"], scores, strict=True):
                self.assertAlmostEqual(law["means"][t], score, places=9)
            self.assertAlmostEqual(fsum(scores) / 3270, self.data["mean"], places=11)
            above = [s - 100 for s in scores if s > 100]
            self.assertEqual(law["breaches"], len(above))
            self.assertEqual(law["probability"], len(above) / 3270)
            self.assertAlmostEqual(law["severity"], fsum(above) / len(above), places=11)
            self.assertAlmostEqual(law["overrun"], fsum(above) / 3270, places=11)

    def test_default_start_and_visible_comparison(self):
        d = self.data
        self.assertEqual((d["retained"][0], d["largest"], d["smallest"]), (3, 1975, 1478))
        self.assertEqual((d["heavy"], d["positive"]), (11, 243))
        for key, first, above in (
            ("minimum", 61.83, 0),
            ("chronological", 108.76, 6),
            ("maximum", 175.79, 9),
        ):
            law = d["laws"][key]
            matches = [law["means"][i] for i in law["tickets"] if 3 in law["rows"][i]]
            self.assertEqual(len(matches), 9)
            self.assertAlmostEqual(matches[0], first, places=2)
            self.assertEqual(sum(s > 100 for s in matches), above)
            self.assertIn(f"{law['overrun']:.6f}", self.html)
            self.assertIn(f"{law['breaches']} / 3,270", self.html)

    def test_offline_markup_and_reproducible_bytes(self):
        p = Page(self.html)
        self.assertEqual(len(set(p.ids)), len(p.ids))
        self.assertTrue({"start", "position", "buttons", "schedules", "notice"} <= set(p.ids))
        self.assertTrue(
            {"tilt.html", "scripts/joint_certificate.py", "docs/DEPENDENCE-RESULTS.md"}
            <= set(p.links)
        )
        self.assertFalse(p.sources)
        self.assertNotIn("fetch(", self.html)
        self.assertNotIn("@@", self.html)
        self.assertNotIn("\r", self.html)
        self.assertEqual(self.html.encode(), (ROOT / "dependence.html").read_bytes())

    def test_calendar_endpoints_match_and_share_the_example(self):
        days = self.data["days"]
        self.assertEqual(len(days), 76)
        with (TILT.parent / "lower/daily.csv").open(encoding="ascii", newline="") as stream:
            for record, row in zip(csv.DictReader(stream), days, strict=True):
                self.assertEqual(row[0], record["date"])
                self.assertEqual(
                    row[1:], [float(record[x]) * 1e6 for x in ("lower", "chronological", "upper")]
                )

        def width(row):
            return row[3] - row[1]

        self.assertEqual(min(days, key=width)[0], "2026-11-08")
        self.assertEqual(max(days, key=width)[0], "2026-11-09")
        self.assertTrue(all(x in self.html for x in ("3.49", "33.80", "67.86")))
        self.assertEqual(sum(row[1] > 0 for row in days), 69)

    def test_invalid_witness_cannot_be_published(self):
        bad = self.laws["minimum"].copy()
        bad[0] = bad[1]
        with patch.object(
            view, "certificate", return_value=(self.losses, {**self.laws, "minimum": bad})
        ):
            with self.assertRaisesRegex(ValueError, "marginals"):
                view.dataset(TILT)


if __name__ == "__main__":
    unittest.main()
