"""Synthetic decimal-price checks. No quote archives are needed."""

from contextlib import redirect_stdout
import csv
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from scripts import midpoint_audit as audit


# Each pair is (ask, bid). Both decimal midpoints are exactly 100000.45.
NARROW = ("100000.5", "100000.4")
WIDE = ("100000.6", "100000.3")


def example(start=audit.FIRST + 10, before=NARROW, after=WIDE):
    grid = np.zeros((audit.BINS, 7), dtype=np.float64)
    grid[:, 0] = grid[:, 3] = 1
    grid[:, 4] = 1000
    grid[:start, 1:3] = before
    grid[start:, 1:3] = after
    return grid


class PriceDirections(unittest.TestCase):
    def test_event_prices_are_cents_in_bid_ask_order_at_the_original_target(self):
        events = []
        audit.measure(example(start=150), events=events)
        self.assertEqual(events, [dict(
            t=149, edge_ms=75000, bid_cents=10000040, ask_cents=10000050,
            next_bid_cents=10000030, next_ask_cents=10000060,
            binary_class=2, cents_class=1,
        )])
        audit.measure(example(after=NARROW), events=events)
        self.assertEqual(len(events), 1)

    def test_equal_decimal_sums_can_look_like_opposite_moves(self):
        self.assertEqual(sum(map(Decimal, NARROW)), sum(map(Decimal, WIDE)))
        for before, after, down, up in ((NARROW, WIDE, 0, 1), (WIDE, NARROW, 1, 0)):
            grid = example(before=before, after=after)
            self.assertTrue(np.all(audit.decimal_labels(grid) == 1))
            r = audit.measure(grid)
            self.assertEqual((r["targets"], r["origins"]), (3600, 3597))
            self.assertEqual((r["down_to_flat"], r["up_to_flat"]), (down, up))
            self.assertEqual((r["grid_changes"], r["changed_targets"]), (1, 1))
            self.assertEqual((r["affected_origins"], r["changed_rates"]), (4, 120))

    def test_training_counts_all_five_uses_of_one_target(self):
        r = audit.measure(example(), training=True)
        self.assertEqual(r["targets"], 3597 * 5)
        self.assertEqual((r["grid_changes"], r["changed_targets"]), (1, 5))
        self.assertEqual((r["affected_origins"], r["changed_rates"]), (5, 120))

    def test_warmup_final_label_and_real_move(self):
        early = audit.measure(example(start=audit.FIRST - 1))
        self.assertEqual((early["grid_changes"], early["changed_targets"]), (1, 0))
        self.assertEqual((early["affected_origins"], early["changed_rates"]), (0, 120))
        last = audit.measure(example(start=audit.BINS - 1))
        self.assertEqual((last["changed_targets"], last["affected_origins"]), (1, 1))
        self.assertEqual(last["changed_rates"], 0)
        shifted = example(after=("100000.6", "100000.5"))
        self.assertEqual(audit.decimal_labels(shifted)[audit.FIRST + 9], 2)
        self.assertEqual(audit.measure(shifted)["grid_changes"], 0)

    def test_reject_unrepresentable_prices_and_stale_placeholders(self):
        for price in (100000.501, np.nan, 1e10, 0.0):
            grid = example()
            grid[0, 1] = price
            with self.assertRaises(ValueError):
                audit.measure(grid)
        grid = example()
        grid[0, 4] = -1
        with self.assertRaises(ValueError):
            audit.measure(grid)
        grid[0, :4] = 0
        self.assertEqual(audit.measure(grid)["grid_changes"], 1)


class Provenance(unittest.TestCase):
    def test_separate_tilt_cache_and_reproducible_csv_headers(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            primary, other = root / "primary", root / "other"
            for split, day, cache in (
                ("reserve", "2026-07-29", primary),
                ("tilt", "2026-10-01", other),
                ("bridge", "2025-04-01", other),
            ):
                folder = root / "results" / ("venues" if split == "reserve" else "tilt")
                folder.mkdir(parents=True, exist_ok=True)
                info = dict(venue="bybit", date=day, status="ok", valid=3600)
                manifest = dict(venue="bybit", date=day, sha256="a" * 64)
                audit.write(folder / f"inputs_{split}.csv", manifest, [manifest])
                audit.write(folder / f"coverage_{split}.csv", info, [info])
                path = cache / "grids/bybit"
                path.mkdir(parents=True, exist_ok=True)
                grid = example() if split == "reserve" else example(after=NARROW)
                np.savez(path / (day + ".npz"), grid=grid, info=json.dumps(info), sha256="a" * 64)
            dates = {"reserve": "2026-07-29", "tilt": "2026-10-01", "bridge": "2025-04-01"}
            daily, events = root / "daily.csv", root / "events.csv"
            with (
                patch.object(audit, "ROOT", root),
                patch.object(audit, "dates", side_effect=lambda split: [("bybit", dates[split])]),
                patch.dict(audit.RETAINED, dict.fromkeys(dates, 1)),
                redirect_stdout(StringIO()),
            ):
                audit.main([
                    str(primary), "--tilt-cache", str(other), "--splits", *dates,
                    "--daily", str(daily), "--events", str(events),
                ])
            with events.open(newline="", encoding="utf8") as src:
                header, row = csv.reader(src)
            self.assertEqual(header, audit.EVENTS)
            self.assertEqual(row[:4], ["reserve", "bybit", dates["reserve"], "130"])
            with daily.open(newline="", encoding="utf8") as src:
                self.assertEqual([r["grid_changes"] for r in csv.DictReader(src)], ["1", "0", "0"])

    def test_retained_dates_are_paired_only_in_joint_calendar(self):
        keys = [(v, d) for d in ("day1", "day2") for v in ("binance", "bybit")]
        inputs = [dict(venue=v, date=d, sha256="a" * 64) for v, d in keys]
        coverage = [dict(venue=v, date=d, status="ok") for v, d in keys]
        coverage[2]["status"] = "missing"
        with patch.object(audit, "dates", return_value=keys), patch.dict(audit.RETAINED, joint=1):
            rows = list(audit.retained("joint", inputs, coverage))
            self.assertEqual([r for r, _ in rows], coverage[:2])
            for bad in (coverage[:-1], coverage + coverage[:1], coverage[::-1]):
                with self.assertRaisesRegex(ValueError, "calendar"):
                    list(audit.retained("joint", inputs, bad))
            coverage[2]["status"] = "ok"
            with self.assertRaisesRegex(ValueError, "retention"):
                list(audit.retained("joint", inputs, coverage))

    def test_metadata_and_recomputed_coverage_are_both_checked(self):
        info = dict(venue="bybit", date="2026-10-01", status="ok", valid=3600)
        row = dict(info, valid="3600")
        digest = "f" * 64
        with TemporaryDirectory() as d:
            cache = Path(d)
            folder = cache / "grids" / "bybit"
            folder.mkdir(parents=True)
            path = folder / "2026-10-01.npz"
            grid = example()
            np.savez(path, info=json.dumps(info), grid=grid, sha256=digest)
            daily = audit.session(cache, "tilt", row, digest)
            self.assertEqual(audit.summarize([daily])["tilt"]["bybit"]["days_changed"], 1)
            with self.assertRaisesRegex(ValueError, "metadata"):
                audit.session(cache, "tilt", row, "e" * 64)
            grid[400, 4] = 31_000_000
            np.savez(path, info=json.dumps(info), grid=grid, sha256=digest)
            with self.assertRaisesRegex(ValueError, "validity"):
                audit.session(cache, "tilt", row, digest)


if __name__ == "__main__":
    unittest.main()
