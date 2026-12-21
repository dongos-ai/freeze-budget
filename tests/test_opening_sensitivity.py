"""Small synthetic gzip prefixes and the deposited calendar. No native models."""

from contextlib import nullcontext, redirect_stdout
import gzip
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from scripts import opening_sensitivity as opening
from src.archives import END_MS, midnight
from src.books import BadSession, prepare

DAY = "2025-04-09"
ARCHIVE = opening.ROOT / "results/tilt"


def event(t, update, kind="delta"):
    return dict(
        type=kind,
        topic="orderbook.500.BTCUSDT",
        ts=midnight(DAY) + t,
        data=dict(s="BTCUSDT", u=update, a=[["101", str(update)]], b=[["100", "1"]]),
    )


class OpeningTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "prefix.gz"

    def store(self, events):
        payload = b"".join(json.dumps(r).encode() + b"\n" for r in events)
        self.path.write_bytes(gzip.compress(payload))
        return sha256(payload).hexdigest()

    def test_only_first_stamp_moves_and_strict_boundary_survives(self):
        later = [500, 499, *range(20000, END_MS, 20000), END_MS]
        events = [event(-2, 1, "snapshot"), *(event(t, i) for i, t in enumerate(later, 2))]
        digest = self.store(events)
        original = self.path.read_bytes()
        with self.assertRaisesRegex(BadSession, "incomplete"):
            prepare("bybit", DAY, self.path)
        grid, marks, info = opening.prepare_opening(self.path, DAY, digest, -2)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual((info["valid"], info["reversals"], info["status"]), (3600, 1, "ok"))
        # The 500 ms delta and the later arrival stamped 499 ms both miss the first bin.
        np.testing.assert_array_equal(grid[:2, 0], [1, 3])
        np.testing.assert_array_equal(grid[:2, 5], [1, 2])
        self.store([event(0, 1, "snapshot"), *events[1:]])
        exact, ref_marks, ref_info = prepare("bybit", DAY, self.path)
        np.testing.assert_array_equal(grid, exact)
        np.testing.assert_array_equal(marks, ref_marks)
        self.assertEqual(info, ref_info)

    def test_hash_and_opening_are_binding(self):
        digest = self.store([event(-2, 1, "snapshot"), event(END_MS, 2)])
        with self.assertRaisesRegex(ValueError, "input changed"):
            opening.prepare_opening(self.path, DAY, "0" * 64, -2)
        for offset in (-4, -1, 0):
            with self.assertRaisesRegex(ValueError, "opening mismatch"):
                opening.prepare_opening(self.path, DAY, digest, offset)
        for record, offset in [(event(-2, 1), -2), (event(-4, 1, "snapshot"), -4)]:
            digest = self.store([record, event(END_MS, 2)])
            with self.assertRaisesRegex(ValueError, "opening mismatch"):
                opening.prepare_opening(self.path, DAY, digest, offset)

    def test_sequence_coverage_and_close_remain_mandatory(self):
        first = event(-3, 1, "snapshot")
        for tail, reason in [
            ([event(0, 2), event(-1, 3), event(END_MS, 4)], "additional_pre_midnight"),
            ([event(1, 3), event(END_MS, 4)], "sequence_gap"),
            ([event(END_MS - 1, 2)], "incomplete"),
        ]:
            digest = self.store([first, *tail])
            with self.assertRaisesRegex(BadSession, reason):
                opening.prepare_opening(self.path, DAY, digest, -3)
        digest = self.store([first, event(END_MS, 2)])
        _, _, info = opening.prepare_opening(self.path, DAY, digest, -3)
        self.assertEqual((info["valid"], info["status"]), (0, "coverage"))

    def test_output_is_isolated(self):
        folder = self.path.parent
        with self.assertRaisesRegex(ValueError, "overlaps"):
            opening.destination(folder / "grids", folder)
        self.store([])
        with self.assertRaisesRegex(ValueError, "empty"):
            opening.destination(folder)

    @unittest.skipUnless((ARCHIVE / "bridge_days.csv").exists(), "requires deposited calendar")
    def test_original_gate_and_directions_are_preserved(self):
        days, by, flags, _, _, openings, _ = opening.panel(ARCHIVE)
        self.assertEqual((len(days), len(openings), flags["coverage"]), (119, 32, False))
        self.assertEqual(openings[DAY], -2)
        self.assertFalse(set(openings) & {*days, "2025-06-18", "2025-08-21"})
        ref = opening.read_json(ARCHIVE / "bridge.json")
        stats = opening.describe(days, by)
        self.assertEqual(stats["breaches"], ref["breaches"])
        for key, pair in ref["paired"].items():
            self.assertAlmostEqual(stats["paired_means"][key], pair["mean"], places=14)

    @unittest.skipUnless((ARCHIVE / "bridge_days.csv").exists(), "requires deposited calendar")
    def test_synthetic_scoring_touches_only_new_grids_and_keeps_failures(self):
        # Admit one synthetic replay and force the others to fail coverage.
        # Substitute a deposited six-policy row block for the native scorer.
        cache = self.path.parent / "cache"
        cache.mkdir()
        (cache / "bybit-forest.npz").write_bytes(b"model stub")
        out = self.path.parent / "sensitivity"

        def fake_prepare(path, day, digest, offset):
            valid = 3600 if day == DAY else 0
            info = dict(valid=valid, status="ok" if valid else "coverage")
            return np.zeros(1), np.zeros(1), info

        def fake_day(scratch, model, coef, offset, day, weights, inspect):
            self.assertEqual(day, DAY)
            self.assertTrue(scratch.is_relative_to(out.resolve()))
            self.assertTrue((scratch / "grids/bybit" / (day + ".npz")).is_file())
            block = list(opening.records(ARCHIVE / "bridge_days.csv"))[:6]
            return [dict(row, date=day) for row in block], [], None, []

        stubs = {
            "scripts.tilt_study": SimpleNamespace(one_day=fake_day),
            "src.venues": SimpleNamespace(calibrated=lambda *_: (nullcontext(), None, None)),
        }
        with (
            patch.dict(sys.modules, stubs),
            patch.object(opening, "prepare_opening", side_effect=fake_prepare) as replay,
            redirect_stdout(StringIO()),
        ):
            report = opening.run(cache, ARCHIVE.parent / "venues", ARCHIVE, out)
        self.assertEqual(replay.call_count, 32)
        self.assertEqual(report["expanded"]["sessions"], 120)
        self.assertFalse(report["frozen_checks"]["coverage"])
        key = "tilted_regret_saved"
        base = report["original"]["paired_means"][key]
        extra = report["added"]["paired_means"][key]
        self.assertAlmostEqual(
            report["expanded_minus_original_paired_means"][key], (extra - base) / 120, places=15
        )
        self.assertEqual(len(report["excluded"]), 33)
        self.assertEqual(len(list(opening.records(out / "calendar.csv"))), 153)
        self.assertEqual(len(list(opening.records(out / "additional_days.csv"))), 6)
        self.assertFalse((cache / "grids").exists())
        self.assertFalse(any(file.is_dir() for file in out.iterdir()))
