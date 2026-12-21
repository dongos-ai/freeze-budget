"""Offline archive replay on tiny synthetic Binance and Bybit prefixes."""

from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from scripts import cent_prepare as cp
from src import archives, books


def prefix(venue, day):
    # A flat midpoint wiggles in binary64 and returns within the first bin.
    # In the second bin a real change of half a cent reverses. The final
    # observation witnesses coverage but cannot contribute to travel.
    rows = [(0, ".20", ".10"), (101, ".21", ".09"), (102, ".20", ".10")]
    rows += [(500, ".21", ".10"), (501, ".20", ".10")]
    rows.extend((t, ".20", ".10") for t in range(10_000, archives.END_MS, 10_000))
    rows.append((archives.END_MS, "500", "499"))
    lines = []
    for i, (ms, ask, bid) in enumerate(rows):
        time = archives.midnight(day) + ms
        if venue == "binance":
            lines.append(f"{i},{bid},3,{ask},2,{time},{time}")
        else:
            topic = "orderbook.200.BTCUSDT" if day >= "2025-08-21" else "orderbook.500.BTCUSDT"
            data = dict(s="BTCUSDT", u=i, a=[[ask, "2"]], b=[[bid, "3"]])
            lines.append(json.dumps(dict(ts=time, topic=topic, type="snapshot", data=data)))
    return ("\n".join(lines) + "\n").encode("ascii")


def fixture(root, venue="binance", day="2023-06-01", split="train"):
    path = archives.filename(root, venue, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = prefix(venue, day)
    digest = sha256(raw).hexdigest()
    path.write_bytes(gzip.compress(raw))
    grid, marks, info = books.prepare(venue, day, path)
    info.update(venue=venue, date=day)
    file = root / "grids" / venue / f"{day}.npz"
    file.parent.mkdir(parents=True, exist_ok=True)
    np.savez(file, grid=grid, marks=marks, info=json.dumps(info), sha256=digest)
    return cp.Job(root, split, {k: str(v) for k, v in info.items()}, digest)


class CentPreparation(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.first, self.second, self.dest = (Path(temp.name) / p for p in ("a", "b", "dest"))
        self.first.mkdir()
        self.second.mkdir()

    def test_calendar_routes_accepted_sessions_only(self):
        tasks = list(cp.jobs(self.first, self.second))
        counts = Counter(t.split for t in tasks)
        self.assertEqual(set(counts), set(cp.VENUE_SPLITS + cp.TILT_SPLITS))
        self.assertEqual((counts["reserve"], counts["tilt"], counts["bridge"]), (365, 76, 119))
        ids = {(t.coverage["venue"], t.coverage["date"]) for t in tasks}
        self.assertEqual(len(ids), len(tasks))
        for task in tasks:
            self.assertEqual(task.coverage["status"], "ok")
            self.assertEqual(task.cache, self.second if task.split in cp.TILT_SPLITS else self.first)

    def test_manifest_cannot_skip_or_misclassify_a_qualified_session(self):
        venue, day = next(archives.dates("train"))
        coverage = dict(venue=venue, date=day, valid="3600", status="ok")
        entry = dict(venue=venue, date=day, sha256="f" * 64)
        for row, item in [
            (coverage, dict(entry, date="2023-06-02")),
            (coverage, dict(entry, sha256="missing")),
            (dict(coverage, status="coverage"), entry),
            (dict(coverage, status="incomplete"), entry),
        ]:
            with patch.object(cp, "records", side_effect=([row], [item])):
                with self.assertRaises(ValueError):
                    next(cp.jobs(self.first, self.second))

    def test_both_venues_and_bybit_depth_change(self):
        tasks = [
            fixture(self.first),
            fixture(self.second, "bybit", "2025-08-20", "bridge"),
            fixture(self.second, "bybit", "2025-08-21", "bridge"),
        ]
        with patch.object(cp, "jobs", return_value=tasks), patch.object(
            archives, "compressed_blocks", side_effect=AssertionError("network")
        ):
            rows = cp.run(self.first, self.second, self.dest, 1)
        records = list(cp.records(self.dest / "grid.csv"))
        self.assertEqual(records, [{k: str(v) for k, v in row.items()} for row in rows])
        for task, row in zip(tasks, rows, strict=True):
            venue, day = task.coverage["venue"], task.coverage["date"]
            self.assertEqual((row["venue"], row["date"]), (venue, day))
            relative = Path("grids") / venue / f"{day}.npz"
            original, marks, info = cp._cache(task.cache / relative, task.digest)
            self.assertNotIn("feature_basis", info)
            self.assertGreater(original[0, 6], 0)
            for basis in ("directions", "cents"):
                array, delayed, meta = cp._cache(self.dest / basis / relative, task.digest)
                self.assertEqual(meta, dict(info, feature_basis=basis))
                self.assertEqual(marks.tobytes(), delayed.tobytes())
                if basis == "directions":
                    self.assertEqual(original.tobytes(), array.tobytes())
                    continue
                self.assertEqual(original[:, :6].tobytes(), array[:, :6].tobytes())
                np.testing.assert_array_equal(array[:2, 6], [0, 0.01])
                self.assertFalse(array[2:, 6].any())
                for dtype, field in [
                    (np.float64, "travel_changed_f64"),
                    (np.float32, "travel_changed_f32"),
                ]:
                    changed = original[:, 6].astype(dtype) != array[:, 6].astype(dtype)
                    self.assertEqual(row[field], int(changed.sum()))
                    self.assertGreaterEqual(row[field], 1)

    def test_missing_basis_on_written_grid_refuses_publication(self):
        one = fixture(self.first)
        save = np.savez

        def lose_tag(path, **kwargs):
            info = json.loads(kwargs["info"])
            if info.pop("feature_basis") == "cents":
                kwargs["info"] = json.dumps(info)
            save(path, **kwargs)

        with patch.object(cp, "jobs", return_value=[one]), patch.object(np, "savez", lose_tag):
            with self.assertRaisesRegex(ValueError, "intervention grid"):
                cp.run(self.first, self.second, self.dest, 1)
        self.assertFalse(self.dest.exists())

    def test_modified_archive_cannot_publish_partial_output(self):
        one = fixture(self.first)
        two = fixture(self.second, "bybit", "2026-10-01", "tilt")
        path = archives.filename(self.second, "bybit", "2026-10-01")
        # Whitespace leaves decoded prices unchanged but alters the digest.
        path.write_bytes(gzip.compress(b" " + gzip.decompress(path.read_bytes())))
        with patch.object(cp, "jobs", return_value=[one, two]):
            with self.assertRaisesRegex(ValueError, "archive digest"):
                cp.run(self.first, self.second, self.dest, 1)
        self.assertFalse(self.dest.exists())

    def test_source_grid_mark_metadata_and_digest_are_checked_separately(self):
        task = fixture(self.first)
        path = self.first / "grids" / "binance" / "2023-06-01.npz"
        with np.load(path) as source:
            arrays = dict(source)
        stale = task._replace(coverage=dict(task.coverage, updates="0"))
        with self.assertRaisesRegex(ValueError, "coverage mismatch"):
            cp.prepare(stale, self.dest)
        for key, error in [
            ("grid", "original grid"),
            ("marks", "original marks"),
            ("info", "metadata"),
            ("sha256", "cache digest"),
        ]:
            with self.subTest(key=key):
                fields = arrays.copy()
                if key in ("grid", "marks"):
                    fields[key] = fields[key].copy()
                    fields[key][0, -1] += 1
                elif key == "info":
                    fields[key] = json.dumps(dict(json.loads(str(fields[key])), date="2023-06-02"))
                else:
                    fields[key] = "0" * 64
                np.savez(path, **fields)
                with self.assertRaisesRegex(ValueError, error):
                    cp.prepare(task, self.dest)
        self.assertFalse(self.dest.exists())

    def test_every_quote_and_total_movement_are_bounded(self):
        day = "2023-06-01"
        times = archives.midnight(day) + np.array([0, 1, 2, 3, 4, archives.END_MS])
        book = np.tile([2.0, 0.2, 0.1, 3.0], (len(times), 1))
        for i in (1, -1):
            bad = book.copy()
            bad[i, 1] = 0.211
            with self.assertRaisesRegex(ValueError, "round-trip"):
                cp.cent_grid(times, bad, day, *books.build(times, bad, day))
        book[[1, 3], 1:3] = (2**43, 2**42)
        with self.assertRaisesRegex(ValueError, "excessive half-cent"):
            cp.cent_grid(times, book, day, *books.build(times, book, day))

    def test_destination_must_be_separate_and_new(self):
        self.dest.mkdir()
        for path in (self.dest, self.first / "sub", self.second / "sub", cp.RESULTS / "sub"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                cp.destination(self.first, self.second, path)


if __name__ == "__main__":
    unittest.main()
