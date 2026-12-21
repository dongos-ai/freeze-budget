"""Check the paired inputs to inference without running the bootstrap or native code."""

from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from scripts import reserve_study as study
from scripts.rebuild_reserve import rebuild
from src.venues import table


def rows(days):
    panel = []
    for i, day in enumerate(days):
        for j, name in enumerate(study.POLICIES):
            guarded = name in ("guarded", "separate", "no_tail", "guarded_envelope")
            delta = (i + 1) * (j + 1) / 1e6
            r = {
                "date": day,
                "policy": name,
                "fraction": 0.5 + delta if guarded else "",
                "zero": 0 if guarded else "",
                "full": 0 if guarded else "",
                "verified": 0,
                "max_prefix": delta,
                "uniform": 0.12 + delta,
                "excess": delta - (i + 1) / 1e6,
                "cost": 2 + delta,
                "trip": -1 + delta,
            }
            for k in study.COUNTS:
                r[f"regret_{k}"] = 0.2 - delta
                r[f"damage_{k}"] = 0.4 + delta
            panel.append(r)
    return panel


class ReserveOrder(unittest.TestCase):
    def setUp(self):
        self.days = ["2025-10-01", "2025-10-05", "2025-11-03"]
        self.records = rows(self.days)

    def test_shuffled_inputs_preserve_each_date_and_signed_contrast(self):
        def capture(days, split, differences):
            self.assertEqual(days, self.days)
            self.assertEqual(split, "reserve")
            # Guarded has index eight and Average index zero in the original policy order.
            gain = np.array([8, 16, 24]) * 1e-6
            for field in ("regret_9", "damage_1", "uniform", "trip"):
                np.testing.assert_allclose(differences[field], gain, rtol=0, atol=1e-14)
            np.testing.assert_allclose(differences["cost"], -gain, rtol=0, atol=1e-14)
            return {
                key: dict(mean=float(x.mean()), lo14=float(x.min()), hi14=float(x.max()))
                for key, x in differences.items()
            }

        with patch.object(study, "intervals", side_effect=capture):
            original = study.summarize(self.records, self.days, "reserve")
            Random(917030).shuffle(self.records)
            shuffled = study.summarize(self.records, self.days, "reserve")
        self.assertEqual(original, shuffled)
        self.assertEqual(tuple(shuffled["means"]), study.POLICIES)

    def test_invalid_grid(self):
        first, *rest = self.records
        for records, error in (
            (rest, "missing"),
            ([first, first, *rest[1:]], "duplicate"),
            ([first | {"policy": "typo"}, *rest], "unexpected"),
            ([first | {"date": "2025-10-02"}, *rest], "unexpected"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                study.summarize(records, self.days, "reserve")
        for dates in (self.days[::-1], self.days + self.days[-1:]):
            with self.subTest(days=dates), self.assertRaisesRegex(ValueError, "chronological"):
                study.summarize(self.records, dates, "reserve")

    def test_rebuild_detects_wholly_missing_date_using_coverage(self):
        days = [f"2025-09-{x:02d}" for x in range(1, 11)]
        with TemporaryDirectory() as tmp:
            archive = Path(tmp) / "reserve"
            archive.mkdir()
            venues = Path(tmp) / "venues"
            venues.mkdir()
            table(
                venues / "coverage_pilot.csv",
                [dict(date=d, venue="bybit", status="ok") for d in days],
            )
            table(archive / "pilot_days.csv", rows(days[:-1]))
            with self.assertRaisesRegex(ValueError, "missing reserve row average 2025-09-10"):
                rebuild(archive, Path(tmp), "pilot")
