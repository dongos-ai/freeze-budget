"""Portable midpoint checks using synthetic spreads and session clocks."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import verify_midpoint as check


def event():
    return dict(
        split="reserve", venue="bybit", date="2026-07-29", t="130", edge_ms="65500",
        bid_cents="10000040", ask_cents="10000050",
        next_bid_cents="10000030", next_ask_cents="10000060",
        binary_class="2", cents_class="1",
    )


class Directions(unittest.TestCase):
    def test_integer_tie_is_one_float_step_in_each_direction(self):
        row = event()
        self.assertEqual(check.event(row), (130, 2))
        for field in ("bid_cents", "ask_cents"):
            row[field], row["next_" + field] = row["next_" + field], row[field]
        row["binary_class"] = "0"
        self.assertEqual(check.event(row), (130, 0))

    def test_reject_wrong_clock_wrong_sign_true_move_and_float_tie(self):
        for change in (
            dict(edge_ms="65000"), dict(t="3721", edge_ms="1861000"), dict(t="0130"),
            dict(binary_class="0"), dict(cents_class="2"), dict(ask_cents="10000051"),
            dict(next_bid_cents="10000040", next_ask_cents="10000050"),
            dict(next_bid_cents="10000060", next_ask_cents="10000030"),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check.event(event() | change)

    def test_exposure_merges_overlapping_windows_and_preserves_training_reuse(self):
        # The first correction is just before the scoring period. It changes
        # trailing rates but is a direct target only for training.
        changes = {120: 2, 121: 0}
        r = check.exposure(changes)
        self.assertEqual((r["changed_targets"], r["affected_origins"], r["changed_rates"]), (1, 1, 121))
        train = check.exposure(changes, training=True)
        self.assertEqual((train["down_to_flat"], train["up_to_flat"]), (2, 1))
        self.assertEqual((train["affected_origins"], train["changed_rates"]), (2, 121))
        final = check.exposure({3720: 0})
        self.assertEqual((final["affected_origins"], final["changed_rates"]), (1, 0))
        middle = check.exposure({250: 2, 251: 0})
        self.assertEqual((middle["affected_origins"], middle["changed_rates"]), (5, 121))


class Calendar(unittest.TestCase):
    def entries(self, split, coverage):
        manifest = [dict(venue=r["venue"], date=r["date"], sha256="c" * 64) for r in coverage]
        design = {split: ("2023-06-01", len(coverage) // 2, 1)}
        with (
            patch.dict(check.PANEL, design, clear=True),
            patch.object(check, "records", side_effect=[manifest, coverage]),
        ):
            return list(check.calendar(Path(".")))

    def test_training_eligibility_uses_strict_edges_and_no_internal_gap(self):
        row = dict(
            date="2023-06-01", status="ok", first_ms="499", gaps_gt_30s="0",
            valid="3600", max_gap_ms="30000",
        )
        a, b = dict(row, venue="binance"), dict(row, venue="bybit", first_ms="500")
        self.assertEqual([i for _, i in self.entries("train", [a, b])], [120, 121])
        for invalid in (dict(b, max_gap_ms="30001"), dict(b, first_ms="1000")):
            with self.assertRaises(ValueError):
                self.entries("train", [a, invalid])

    def test_pairing_rejects_orphans_duplicate_dates_and_bad_statuses(self):
        row = dict(date="2023-06-01", status="ok", valid="3600")
        a, b = dict(row, venue="binance"), dict(row, venue="bybit")
        c = dict(a, date="2023-06-02", status="coverage", valid="3527")
        d = dict(b, date="2023-06-02")
        paired = self.entries("joint", [a, b, c, d])
        self.assertEqual([k for k, _ in paired], [
            ("joint", "binance", "2023-06-01"), ("joint", "bybit", "2023-06-01")
        ])
        for bad in (a, dict(c, status="missing"), dict(c, valid="3528"), dict(c, status="ok")):
            with self.assertRaises(ValueError):
                self.entries("joint", [a, b, bad, d])

    def test_malformed_fields_and_truncation(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "daily.csv"
            for data in ("a,a\n1,2\n", "a,b\n1\n", "a,b\n1,2,3\n"):
                path.write_text(data, encoding="utf8")
                with self.assertRaises(ValueError):
                    list(check.read(path, ["a", "b"]))

    @unittest.skipUnless((check.ROOT / "midpoint/events.csv").exists(), "requires event evidence")
    def test_deposited_tables_and_tampered_day(self):
        totals = check.verify()
        self.assertEqual((totals["down_to_flat"], totals["up_to_flat"]), (3, 3))
        self.assertEqual((totals["targets"], totals["origins"]), (6201555, 5334282))
        load = check.read

        def altered(path, fields):
            for row in load(path, fields):
                if fields == check.DAILY and row["date"] == "2026-07-29":
                    row["changed_rates"] = "119"
                yield row

        with patch.object(check, "read", altered), self.assertRaisesRegex(ValueError, "changed_rates"):
            check.verify()


if __name__ == "__main__":
    unittest.main()
