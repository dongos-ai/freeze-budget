"""Independent checks of the offline sensitivity exhibit and both examples."""

from collections import Counter
import csv
import json
from pathlib import Path
from statistics import fmean
import unittest
from xml.etree import ElementTree

from scripts.tilt_view import CAPS, COLUMNS, LIMIT, POLICIES, dataset, figure, law, risk, starts


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "results" / "tilt"


class TiltViewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = dataset(FOLDER)

    def test_all_offsets_match_time_ordered_inclusion_and_archive(self):
        # An independent grid assigns each retained index three consecutive
        # tickets. Grouping tickets modulo 1090 gives the expected shifts.
        for split, p in self.data["panels"].items():
            with (FOLDER / f"{split}_paths.csv").open(newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 3597)
            self.assertEqual({r["date"] for r in rows}, {p["dates"][len(p["dates"]) // 2]})
            for policy in POLICIES:
                path = p["paths"][policy]
                values = [float(r[policy]) for r in rows]
                self.assertEqual(path["values"], values)
                # Remove lowest scores. Ties remove later indices first.
                dropped = set(sorted(range(len(values)), key=lambda i: (values[i], -i))[:327])
                tickets = [i for i in range(3597) if i not in dropped for _ in range(3)]
                means = []
                counts = Counter()
                for shift in range(1090):
                    ids = starts(path["kept"], shift)
                    self.assertEqual(ids, tickets[shift::1090])
                    self.assertEqual(len(ids), 9)
                    self.assertTrue(all(b - a >= 5 for a, b in zip(ids, ids[1:])))
                    counts.update(ids)
                    means.append(fmean(values[i] for i in ids))
                self.assertEqual(len(counts), 3270)
                self.assertEqual(set(counts.values()), {3})
                self.assertAlmostEqual(fmean(means), path["expected"], places=12)
                self.assertEqual(sum(v > LIMIT for v in means), path["above"])
                self.assertEqual(means[path["high"]], max(means))
                self.assertEqual(means[path["low"]], min(means))

    def test_calendars_signs_and_breach_counts(self):
        for split, p in self.data["panels"].items():
            with (FOLDER / f"{split}_days.csv").open(newline="", encoding="utf-8") as f:
                rows = {(r["date"], r["policy"]): r for r in csv.DictReader(f)}
            for name in POLICIES:
                daily = [rows[d, name] for d in p["dates"]]
                for j, k in enumerate(COLUMNS):
                    observed = [float(row[k]) for row in daily]
                    self.assertEqual(
                        p["stats"][name]["failed"][j], sum(x > 0.0001 for x in observed)
                    )
                    self.assertEqual(observed, [r[j] for r in p["stats"][name]["daily"]])
                saved = fmean(
                    float(rows[d, "average"]["regret_9"]) - float(rows[d, name]["regret_9"])
                    for d in p["dates"]
                )
                self.assertAlmostEqual(saved, p["saved"][name]["mean"], places=12)
            self.assertAlmostEqual(
                p["saved"]["guarded"]["mean"] - p["saved"]["tilted"]["mean"], p["extra"]["mean"]
            )
        bridge = self.data["panels"]["bridge"]
        self.assertEqual((len(bridge["dates"]), bridge["scheduled"]), (119, 153))
        self.assertFalse(bridge["checks"]["coverage"])
        self.assertFalse(self.data["panels"]["tilt"]["checks"]["regret"])

    def test_fractional_boundary_and_ties(self):
        self.assertAlmostEqual(risk([2.0, 1.0, -1.0], 125), (125 * 3 - 50) / 300)
        raw = [0.0] * 3597
        recorded = {f"r{cap}": 0.0 for cap in CAPS}
        tied = law(raw, recorded)
        self.assertEqual(tied["kept"], list(range(3270)))
        for shift in (-1, 1090):
            with self.assertRaises(ValueError):
                starts(tied["kept"], shift)
        raw[-1] = 1.0
        with self.assertRaisesRegex(ValueError, "wrong risk"):
            law(raw, recorded)

    def test_delivered_artifacts(self):
        html = (ROOT / "tilt.html").read_text(encoding="utf8")
        payload = html.split("const data=", 1)[1].split(";\n", 1)[0]
        self.assertEqual(json.loads(payload), self.data)
        template = (ROOT / "scripts" / "tilt.html").read_text(encoding="utf8")
        self.assertEqual(html, template.replace("__TILT__", payload))
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html)
        svg = (FOLDER / "figure.svg").read_text(encoding="utf8")
        self.assertEqual(svg, figure(self.data))
        self.assertEqual(len(ElementTree.fromstring(svg).findall(".//{*}circle")), 4)
        self.assertIn("119/153 dates", svg)
        self.assertIn("descriptive only", svg)
        for p in self.data["panels"].values():
            for v in p["saved"].values():
                self.assertIn(f"{v['mean']:+.6f}", svg)


if __name__ == "__main__":
    unittest.main()
