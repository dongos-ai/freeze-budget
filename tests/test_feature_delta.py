"""Synthetic grid checks. No archives, fitting, native library or network."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from scripts import feature_delta as fd


class FeatureDelta(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bundle = Path(folder.name)
        self.a = np.tile((1.0, 0.20, 0.10, 1.0, 500_000.0, 1.0, 0.0), (fd.BINS, 1))
        self.b = self.a.copy()
        self.marks = self.a[:, :4].copy()
        self.marks[-1] = np.nan
        self.digest = "a" * 64
        self.info = dict(
            venue="binance", date="2023-06-01", status="ok",
            first_ms=0, updates=fd.BINS, valid=3600,
        )
        self.ledger = dict(travel_changed_f64="0", travel_changed_f32="0")

    def save(self, basis, array, *, info=None, marks=None, digest=None):
        path = self.bundle / basis / "grids" / "binance" / "2023-06-01.npz"
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            path,
            grid=array,
            marks=self.marks if marks is None else marks,
            info=json.dumps(info or dict(self.info, feature_basis=basis)),
            sha256=digest or self.digest,
        )

    def job(self, split):
        row = {k: str(v) for k, v in self.info.items()}
        return fd.cp.Job(self.bundle, split, row, self.digest)

    def analyze(self, split="joint", audit=None):
        self.save("directions", self.a)
        self.save("cents", self.b)
        result = fd.session(self.job(split), self.ledger, audit)
        for row in result:
            self.assertEqual(row["cells"], 28 * row["rows"])
            self.assertEqual(row["changed_cells"], sum(row[k] for k in fd.COLUMNS))
            self.assertLessEqual(row["changed_rows"], row["changed_cells"])
        rows = {(r["comparison"], r["scope"]): r for r in result}
        self.assertEqual(len(rows), len(result))
        return rows

    def test_flat_decimal_midpoint_changes_only_the_expected_channels(self):
        # At 121 the true midpoint stays flat, while binary64 goes down
        # then up. The trailing 120-bin rate sees at least one for 121 rows.
        self.a[121, 1:3] = self.b[121, 1:3] = (0.21, 0.09)
        rows = self.analyze()
        direction = rows["original_directions", "origin"]
        self.assertEqual(direction["rows"], 3597)
        self.assertEqual(direction["retained"], 0)
        self.assertEqual(direction["changed_rows"], 121)
        self.assertEqual(direction["x06_flat_rate"], 121)
        self.assertEqual(direction["x07_up_minus_down"], 2)
        self.assertEqual([direction[fd.COLUMNS[i]] for i in (11, 16, 21, 26)], [2, 5, 21, 121])
        numeric = rows["directions_cents", "origin"]
        self.assertEqual(numeric["x08_mid_delta_1"], 2)
        self.assertEqual(numeric["changed_cells"], 8)
        # Columns are disjoint, but the row counts cannot be added.
        combined = rows["original_cents", "origin"]
        self.assertEqual(combined["changed_cells"], direction["changed_cells"] + 8)
        self.assertEqual(combined["changed_rows"], 121)

    def test_identical_raw_casts_can_give_different_rolling_travel(self):
        # In dollars the large prefix loses precision on the following
        # half-cent. In integer half-cents the same subtraction is exact.
        self.a[120:122, 6] = self.b[120:122, 6] = (100_000_000, 0.005)
        rows = self.analyze("train", (120, dict(origins=3597, changed_rates=0, grid_changes=0)))
        grid = rows["directions_cents", "grid"]
        self.assertEqual(grid["rows"], 3722)
        self.assertEqual(grid["travel_changed_f32"], 0)
        self.assertEqual(json.loads(grid["raw_f32_events"]), [])
        train = rows["directions_cents", "train"]
        self.assertEqual(train["rows"], 3597)
        self.assertEqual(train["x10_travel_1"], 1)
        self.assertEqual(train["x15_travel_4"], 1)
        self.assertEqual(train["x20_travel_20"], 1)
        self.assertEqual(train["x25_travel_120"], 1)
        self.assertEqual(train["changed_rows"], 4)
        self.assertEqual(rows["original_directions", "grid"]["changed_cells"], 0)

    def test_raw_incidents_and_clocks_do_not_duplicate_training_inputs(self):
        for grid in (self.a, self.b):
            grid[:2] = 0
            grid[:2, 4] = -1
        self.info.update(first_ms=1000, updates=fd.BINS - 2, valid=3599)
        self.a[100, 6] = 1e-12
        self.ledger.update(travel_changed_f64="1", travel_changed_f32="1")
        rows = self.analyze("train", (122, dict(origins=3595, changed_rates=0, grid_changes=0)))
        self.assertEqual(rows["original_cents", "train"]["rows"], 3595)
        emitted = [r for r in rows.values() if r["raw_f32_events"]]
        self.assertEqual(len(emitted), 1)
        (event,) = json.loads(emitted[0]["raw_f32_events"])
        self.assertEqual(event["bin"], 100)
        self.assertEqual(event["before64"], 1e-12)
        self.assertEqual(event["before32"], float(np.float32(1e-12)))
        self.assertEqual(event["after64"], 0)
        self.assertEqual(event["after32"], 0)
        other = self.analyze()
        self.assertEqual(other["original_cents", "origin"]["rows"], 3597)
        self.assertEqual(other["original_cents", "clean_origin"]["rows"], 3595)

    def test_bad_metadata_grid_marks_and_counts_fail_closed(self):
        self.save("directions", self.a)
        changed_marks = self.marks.copy()
        changed_marks[7, 0] += 1
        for key, value in (
            ("digest", "b" * 64),
            ("info", dict(self.info, feature_basis="directions")),
            ("info", dict(self.info, feature_basis="cents", valid=3600.0)),
            ("marks", changed_marks),
        ):
            self.save("cents", self.b, **{key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                fd.session(self.job("joint"), self.ledger, None)
        self.b[100, 1] += 1
        with self.assertRaisesRegex(ValueError, "changed endpoints"):
            self.analyze()
        self.b[100, 1] = self.a[100, 1]
        self.b[100, 6] = 0.005
        with self.assertRaisesRegex(ValueError, "travel count"):
            self.analyze()

    def test_changed_mask_or_unrelated_feature_is_rejected(self):
        original = fd.features
        for fault in ("mask", "unrelated"):
            def broken(array, *, basis, fault=fault):
                values = original(array, basis=basis)
                if basis == "cents":
                    if fault == "mask":
                        values[-1][151] = False
                    else:
                        values[0][151, 0] = 1
                return values

            with self.subTest(fault=fault), patch.object(fd, "features", broken):
                with self.assertRaises(ValueError):
                    self.analyze()

    def test_ledger_is_pinned_and_follows_the_source_calendar(self):
        path = self.bundle / "grid.csv"
        path.write_bytes((
            ",".join(fd.GRID_FIELDS) + "\n"
            + f"train,binance,2023-06-02,ok,{self.digest},3722,0,0\n"
        ).encode("ascii"))
        with self.assertRaisesRegex(ValueError, "unexpected grid ledger"):
            fd.tasks(self.bundle)
        directory = self.bundle / "midpoint"
        directory.mkdir()
        (directory / "daily.csv").write_text(",".join(fd.midpoint.DAILY) + "\n", encoding="ascii")
        with (
            patch.object(fd, "GRID_SHA", sha256(path.read_bytes()).hexdigest()),
            patch.object(fd.cp, "RESULTS", self.bundle),
            patch.object(fd.midpoint, "calendar", return_value=[]),
            patch.object(fd.cp, "jobs", return_value=[self.job("train")]),
        ):
            with self.assertRaisesRegex(ValueError, "grid ledger mismatch"):
                fd.tasks(self.bundle)
