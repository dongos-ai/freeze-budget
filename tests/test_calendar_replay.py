"""Check all reported statistics and the random stream independently."""

import csv
from datetime import date, timedelta
from itertools import islice
import json
from math import isnan
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import calendar_replay as c

try:
    import numpy as np
    from scripts import venue_stats
except ModuleNotFoundError as exc:
    if exc.name not in ("numpy", "scipy"):
        raise
    venue_stats = None


class CalendarReplay(unittest.TestCase):
    def assert_statistics(self, actual, expected):
        self.assertEqual(expected.keys(), actual.keys())
        for name, stats in expected.items():
            self.assertEqual(stats.keys(), actual[name].keys())
            for field, expected_value in stats.items():
                with self.subTest(series=name, field=field):
                    observed = actual[name][field]
                    self.assertIs(type(observed), type(expected_value))
                    if type(expected_value) is float:
                        self.assertLess(abs(observed - expected_value), 1e-13)
                    else:
                        self.assertEqual(observed, expected_value)

    def test_deposited_complete_and_excluded_calendars_without_numpy(self):
        folder = Path(__file__).resolve().parents[1] / "results" / "tilt"
        for split, start, length in (("tilt", "2026-10-01", 76), ("bridge", "2025-04-01", 153)):
            with (folder / f"{split}_days.csv").open(encoding="utf8", newline="") as stream:
                rows = {(r["date"], r["policy"]): r for r in csv.DictReader(stream)}
            days = sorted({d for d, _ in rows})
            series = {}
            for key, a, b, field in (
                ("extra_regret", "tilted", "guarded", "regret_9"),
                ("lower_tilted_loss", "guarded", "tilted", "r110"),
            ):
                series[key] = [float(rows[d, a][field]) - float(rows[d, b][field]) for d in days]
            paired = json.loads((folder / f"{split}.json").read_text(encoding="utf8"))["paired"]
            expected = {key: paired[key] for key in series}
            self.assert_statistics(c.intervals(days, start, length, series), expected)

    @unittest.skipIf(venue_stats is None, "requires the NumPy study environment")
    def test_integer_draws_including_frequent_rejection(self):
        for n in (76, 153, 365, (1 << 31) + 1):
            expected = np.random.default_rng(917030).integers(n, size=1003).tolist()
            self.assertEqual(list(islice(c.bounded(n, 917030), len(expected))), expected)

    @unittest.skipIf(venue_stats is None, "requires the NumPy study environment")
    def test_direct_replay_with_exact_and_shortened_final_blocks(self):
        start = date(2024, 1, 22)
        for length in (56, 76):
            calendar = [(start + timedelta(days=j)).isoformat() for j in range(length)]
            kept = [j for j in range(length) if j not in (0, 2, 6, 7, 15, length - 1)]
            days = [calendar[j] for j in kept]
            series = {
                "ties": [(j % 3) - 1 for j in kept],
                "weighted": [((j * 73) % 19 - 9) / (j + 3) for j in kept],
                "constant": [0.125] * len(days),
            }
            with patch.dict(venue_stats.SPLITS, {"study": (calendar[0], calendar[-1])}):
                expected = venue_stats.intervals(days, "study", series)
            actual = c.intervals(days, calendar[0], length, series)
            self.assert_statistics(actual, expected)
            self.assertEqual(actual["ties"]["min_date"], calendar[3])
            self.assertEqual(actual["ties"]["max_date"], calendar[5])

    def test_one_month_undefined_deletion_and_first_ties(self):
        days = ["2025-01-01", "2025-01-02", "2025-01-04", "2025-01-05"]
        row = c.intervals(days, days[0], 5, {"x": [2, -1, -1, 2]})["x"]
        self.assertEqual((row["min_date"], row["max_date"]), (days[1], days[0]))
        self.assertEqual((row["loo_min"], row["loo_max"]), (0, 1))
        self.assertTrue(isnan(row["lom_min"]) and isnan(row["lom_max"]))
        for width in (7, 14, 28):
            self.assertEqual((row[f"lo{width}"], row[f"hi{width}"]), (0.5, 0.5))

    def test_bad_calendar_contrasts_and_zero_mass_resample(self):
        a, b = "2026-01-31", "2026-02-01"
        for days, start, length, series in (
            ([], a, 4, {"x": []}),
            ([a, a], a, 4, {"x": [0, 0]}),
            ([b, a], a, 4, {"x": [0, 0]}),
            ([a, b], b, 4, {"x": [0, 0]}),
            ([a, b], a, 1, {"x": [0, 0]}),
            ([a, b], a, 2, {"x": [0]}),
            ([a, b], a, 2, {"x": [0, float("inf")]}),
        ):
            with self.subTest(days=days, length=length), self.assertRaises(ValueError):
                c.intervals(days, start, length, series)
        with patch.object(c, "_starts", return_value=(2,) * (2 * c.REPS)):
            with self.assertRaisesRegex(ArithmeticError, "empty resample"):
                c.intervals([a, b], a, 14, {"x": [1, 2]})


if __name__ == "__main__":
    unittest.main()
