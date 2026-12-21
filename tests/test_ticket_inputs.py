"""Entirely local Bybit inputs, from named ZIP members through preflight."""

from contextlib import redirect_stdout
from datetime import date, timedelta
import gzip
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from scripts import ticket_inputs as ti
from src import archives, books


BTC, ETH = "BTCUSDT", "ETHUSDT"
DAY = "2026-10-01"
CALENDAR = {"train": ("2023-06-01", 30), "fit": ("2023-07-01", 31), "tilt": (DAY, 76)}


def raw(day, symbol, first=0):
    """Fresh snapshots every twenty seconds plus a close exactly at 1,861 s."""
    depth = 500 if day < "2025-08-21" else 200
    price = "3000" if symbol == ETH else "60000"
    rows = []
    for i, ms in enumerate([*range(first, 1_861_000, 20_000), 1_861_000]):
        data = dict(s=symbol, u=i, b=[[price + ".01", "3"]], a=[[price + ".02", "2"]])
        record = dict(
            ts=archives.midnight(day) + ms,
            topic=f"orderbook.{depth}.{symbol}",
            type="snapshot",
            data=data,
        )
        rows.append(json.dumps(record))
    return ("\n".join(rows) + "\n").encode("ascii")


def member(name, body):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(name, body)
    return stream.getvalue()


class TicketInputs(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "raw"
        network = patch("urllib.request.urlopen", side_effect=AssertionError("no network"))
        network.start()
        self.addCleanup(network.stop)

    def cache_file(self, day, symbol, body):
        path = archives.filename(self.cache, "bybit", day, symbol=symbol)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(gzip.compress(body))
        return path

    def prepare(self, day, symbol, body):
        self.cache_file(day, symbol, body)
        stage = self.root / symbol
        (stage / "grids/bybit").mkdir(exist_ok=True, parents=True)
        return ti.prepare(
            day,
            src=self.cache,
            symbol=symbol,
            expected={day: sha256(body).hexdigest()},
            stage=stage,
            offline=True,
        )

    def test_same_day_named_members_and_cache_keys_are_disjoint(self):
        blobs = {}
        for symbol in (BTC, ETH):
            for day, depth in (("2025-08-20", 500), ("2025-08-21", 200), (DAY, 200)):
                name = f"{day}_{symbol}_ob{depth}.data"
                url = f"https://quote-saver.bycsi.com/orderbook/linear/{symbol}/{name}.zip"
                self.assertEqual(archives.source("bybit", day, symbol=symbol), (url, name))
            url, name = archives.source("bybit", DAY, symbol=symbol)
            blobs[url] = member(name, raw(DAY, symbol) + b"do not consume beyond close\n")

        def local(url):
            yield blobs[url]

        with patch.object(archives, "compressed_blocks", local):
            btc = archives.ensure(self.cache, "bybit", DAY)
            eth = archives.ensure(self.cache, "bybit", DAY, symbol=ETH)
        self.assertNotEqual(btc, eth)
        legacy = archives.filename(self.cache, "bybit", DAY)
        self.assertEqual(legacy, self.cache / "archives/bybit" / f"{DAY}.gz")
        self.assertNotEqual(legacy, archives.filename(self.cache, "bybit", DAY, symbol=ETH))
        for symbol, digest in ((BTC, btc), (ETH, eth)):
            path = archives.filename(self.cache, "bybit", DAY, symbol=symbol)
            self.assertEqual(gzip.decompress(path.read_bytes()), raw(DAY, symbol))
            self.assertEqual(digest, sha256(raw(DAY, symbol)).hexdigest())
        with self.assertRaisesRegex(ValueError, "input changed"):
            archives.ensure(self.cache, "bybit", DAY, expected=btc, offline=True, symbol=ETH)
        wrong_zip = blobs[archives.source("bybit", DAY)[0]]
        with self.assertRaisesRegex(ValueError, "unexpected ZIP member"):
            list(archives.prefix("bybit", DAY, [wrong_zip], symbol=ETH))
        partial = raw(DAY, ETH).rsplit(b"\n", 2)[0] + b"\n"
        incomplete = member(archives.source("bybit", DAY, symbol=ETH)[1], partial)
        with self.assertRaisesRegex(ValueError, "no closing observation"):
            list(archives.prefix("bybit", DAY, [incomplete], symbol=ETH))

    def test_wrong_symbol_in_a_late_record_is_never_admitted(self):
        for field in ("topic", "symbol", "depth"):
            lines = raw(DAY, ETH).splitlines()
            closing = json.loads(lines[-1])
            if field == "symbol":
                closing["data"]["s"] = BTC
            elif field == "topic":
                closing["topic"] = f"orderbook.200.{BTC}"
            else:
                closing["topic"] = f"orderbook.500.{ETH}"
            lines[-1] = json.dumps(closing).encode()
            _, row = self.prepare(DAY, ETH, b"\n".join(lines) + b"\n")
            self.assertEqual(row["status"], "identity")
        self.assertFalse((self.root / ETH / "grids/bybit" / f"{DAY}.npz").exists())
        with self.assertRaises(ValueError):
            archives.source("binance", DAY, symbol=ETH)
        with self.assertRaises(ValueError):
            archives.filename(self.cache, "bybit", DAY, symbol="OTHER")
        with self.assertRaises(ValueError):
            books.decode("binance", BytesIO(b""), symbol=ETH)
        with self.assertRaises(ValueError):
            list(books.deltas([], symbol="OTHER"))

    def test_actual_coverage_boundary_clock_and_integer_price_requirement(self):
        # The strict clock delays a snapshot exactly on the bin edge.
        # Starting one tick later removes one more complete history.
        for first, valid, status in ((36_500, 3528, "ok"), (37_000, 3527, "coverage")):
            day = "2023-06-01" if status == "ok" else "2023-06-02"
            item, row = self.prepare(day, ETH, raw(day, ETH, first))
            self.assertEqual((row["status"], row["valid"], row["first_ms"]), (status, valid, first))
            path = self.root / ETH / "grids/bybit" / f"{day}.npz"
            self.assertEqual(path.exists(), status == "ok")
            if path.exists():
                with np.load(path, allow_pickle=False) as data:
                    self.assertEqual(data["grid"].shape, (3722, 7))
                    self.assertEqual(str(data["sha256"]), item["sha256"])
                    expected = dict(row, symbol=ETH, feature_basis="cents")
                    self.assertEqual(json.loads(str(data["info"])), expected)
        _, row = self.prepare(DAY, ETH, raw(DAY, ETH, -1))
        self.assertEqual(row["status"], "incomplete")
        _, row = self.prepare(DAY, ETH, raw("2026-10-02", ETH))
        self.assertEqual(row["status"], "incomplete")
        with self.assertRaisesRegex(ValueError, "round-trip in cents"):
            self.prepare(DAY, ETH, raw(DAY, ETH).replace(b"3000.01", b"3000.011"))

    def test_manifest_absence_and_replacement_between_hash_and_decode(self):
        options = dict(src=self.cache, symbol=ETH, stage=self.root / ETH, offline=True)
        item, row = ti.prepare(DAY, expected={DAY: "missing"}, **options)
        self.assertEqual((item["sha256"], row["status"]), ("missing", "missing"))
        with self.assertRaises(FileNotFoundError):
            ti.prepare(DAY, expected={}, **options)
        ensure = archives.ensure

        def replace(*args, **kwargs):
            digest = ensure(*args, **kwargs)
            self.cache_file(DAY, ETH, raw(DAY, ETH, 1))
            return digest

        with patch.object(archives, "ensure", replace), self.assertRaisesRegex(
            ValueError, "archive changed"
        ):
            self.prepare(DAY, ETH, raw(DAY, ETH))

    def test_preflight_binds_same_date_grids_to_metadata_and_input_bytes(self):
        for symbol in (BTC, ETH):
            item, row = self.prepare(DAY, symbol, raw(DAY, symbol))
            out = self.root / symbol
            ti.table(out / "inputs_tilt.csv", [item])
            ti.table(out / "coverage_tilt.csv", [row])
        stage = self.root / ETH
        path = stage / "grids/bybit" / f"{DAY}.npz"
        with self.assertRaises(FileExistsError):
            ti.prepare(DAY, src=self.cache, symbol=BTC, expected={}, stage=stage, offline=True)
        with np.load(path, allow_pickle=False) as data:
            original = {k: data[k] for k in data.files}
        info = json.loads(str(original["info"]))
        with (
            patch.object(ti, "CALENDARS", ("tilt",)),
            patch.object(archives, "dates", return_value=[("bybit", DAY)]),
        ):
            ti.preflight(stage, stage, ETH)
            with self.assertRaises(ValueError):
                ti.preflight(self.root / BTC, stage, ETH)
            for changed in (
                {"symbol": BTC},
                {"feature_basis": "binary64"},
                {"date": "2026-10-02"},
                {"valid": 3599},
            ):
                np.savez(path, **(original | {"info": json.dumps(info | changed)}))
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    ti.preflight(stage, stage, ETH)
            np.savez(path, **(original | {"sha256": "0" * 64}))
            with self.assertRaises(ValueError):
                ti.preflight(stage, stage, ETH)

    def test_frozen_calendar_and_symbol_specific_input_locks(self):
        self.assertEqual(ti.CALENDARS, tuple(CALENDAR))
        with patch.object(ti, "ROOT", self.root):
            for split, (start, length) in CALENDAR.items():
                first = date.fromisoformat(start)
                days = [(first + timedelta(days=i)).isoformat() for i in range(length)]
                self.assertEqual([d for v, d in archives.dates(split) if v == "bybit"], days)
                for symbol in (BTC, ETH):
                    folder = self.root / ("tilt" if split == "tilt" else "venues")
                    if symbol == ETH:
                        folder = self.root / "ticket" / ETH
                    folder.mkdir(parents=True, exist_ok=True)
                    path = folder / f"inputs_{split}.csv"
                    digest = ("b" if symbol == BTC else "e") * 64
                    rows = [dict(venue="bybit", date=d, sha256=digest) for d in days]
                    ti.table(path, rows)
                    expected = dict.fromkeys(days, digest)
                    self.assertEqual(ti.lock(symbol, split, False), expected)
                    initial = {} if symbol == ETH else expected
                    self.assertEqual(ti.lock(symbol, split, True), initial)
                    for bad in (rows[:-1], rows[::-1], [rows[0], *rows[:-1]]):
                        ti.table(path, bad)
                        with self.assertRaises(ValueError):
                            ti.lock(symbol, split, False)
                    ti.table(path, [rows[0] | {"sha256": digest.upper()}, *rows[1:]])
                    with self.assertRaises(ValueError):
                        ti.lock(symbol, split, False)
                    ti.table(path, rows[:-1])
                    with path.open("a", encoding="ascii") as stream:
                        stream.write(f"bybit,{days[-1]}\n")
                    with self.assertRaises(ValueError):
                        ti.lock(symbol, split, False)

    def test_build_routes_late_dates_and_requires_twenty_in_each_fit_month(self):
        late = self.root / "late"
        for train, fit in ((20, 20), (19, 20), (20, 19)):
            out = self.root / f"out-{train}-{fit}"
            stage = self.root / f"stage-{train}-{fit}"

            def prepare(day, *, src, symbol, expected, stage, offline):
                self.assertEqual((symbol, expected, offline), (ETH, {}, True))
                self.assertEqual(src, late if day >= DAY else self.cache)
                stop = {"2023-06": train, "2023-07": fit}.get(day[:7], 31)
                status = "ok" if int(day[-2:]) <= stop else "coverage"
                return dict(venue="bybit", date=day, sha256="e" * 64), dict(
                    venue="bybit", date=day, status=status
                )

            with (
                patch.object(ti, "ProcessPoolExecutor") as pool,
                patch.object(ti, "prepare", prepare),
                redirect_stdout(StringIO()),
            ):
                pool.return_value.__enter__.return_value.map.side_effect = map
                if min(train, fit) < 20:
                    with self.assertRaisesRegex(ValueError, "insufficient"):
                        ti.build(self.cache, late, stage, out, ETH, initial=True, offline=True)
                else:
                    ti.build(self.cache, late, stage, out, ETH, initial=True, offline=True)
                    for split, (_, length) in CALENDAR.items():
                        self.assertEqual(len(list(ti.records(out / f"inputs_{split}.csv"))), length)
