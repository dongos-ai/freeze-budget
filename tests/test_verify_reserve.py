"""Closed-form reserve paths. No market data, native library or NumPy required."""

from copy import deepcopy
import csv
import gzip
import json
from math import isqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import verify_reserve as check


DAY = "2025-10-01"
GRID, M = 10_000_000, 16_384
SHIFT = 900 / GRID
ORIGINAL = (0.5 - 1e-8) ** 2


def overlap(day=DAY):
    """Opposite forecasts on the first two starts cancel on three shared labels."""
    p = GRID // 2

    def forecast(delta):
        return [[p + delta, p - delta, 0] for _ in range(4)]

    data = dict(
        date=day,
        labels=[0] * 7,
        base=[forecast(0) for _ in range(4)],
        target=[forecast(d) for d in (900, -900, 0, 0)],
        levels=[M] * 4,
    )
    # Moving probability d toward class 0 changes its loss by d²-d. The
    # worst class changes it by d²+d. Opposite shifts add exactly 2d².
    d = SHIFT
    first = (d * d - d) / 4
    settled = [0, 0, first, first + d * d / 2]
    worst = [d * d + d, 2 * d * d + d / 2, 2 * d * d, 2 * d * d]
    rows = []
    for i in range(4):
        actual = (d * d - d if i == 0 else 2 * d * d) + (i + 1) * (0.25 - ORIGINAL)
        rows.append(
            dict(
                date=day,
                origin=i,
                level=M,
                settled=settled[i],
                reserved_total=worst[i],
                limit=(i + 1) * 0.000099,
                realized=actual,
                posthoc_mean=actual / (i + 1),
            )
        )
    return data, rows


def single(level):
    # Moving k/M away from a correct one-hot forecast costs exactly (k/M)².
    data = dict(
        date=DAY,
        labels=[0] * 4,
        base=[[[GRID, 0, 0]] * 4],
        target=[[[0, GRID, 0]] * 4],
        levels=[level],
    )
    charge = (level / M) ** 2
    return data, [
        dict(
            date=DAY,
            origin=0,
            level=level,
            settled=0,
            reserved_total=charge,
            limit=0.000099,
            realized=charge,
            posthoc_mean=charge,
        )
    ]


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def archive(root, days):
    # Three tiny dates, the full policy panel and a deliberately missed damage cap.
    folder = root / "certificates"
    folder.mkdir()
    records, paths = [], []
    means, accounts = {}, {}
    loss = 0.25 + SHIFT**2 / 2
    peak = 0.25 - ORIGINAL + SHIFT**2
    for day in days:
        proof, trace = overlap(day)
        paths.extend(trace)
        with gzip.open(folder / (day + ".json.gz"), "wt") as f:
            json.dump(proof, f)
        for name in check.POLICIES:
            protected = name in check.GUARDED
            means[name] = dict.fromkeys(check.METRICS, 0.0) | dict(
                uniform=loss if protected else ORIGINAL, regret_9=0.24 if protected else 0.25
            )
            records.append(
                dict(
                    date=day,
                    policy=name,
                    **means[name],
                    rate_mix=0.2,
                    verified=int(protected),
                    excess=means[name]["uniform"] - ORIGINAL,
                    max_prefix=peak if protected else 0,
                    zero=0 if protected else "",
                    full=4 if protected else "",
                    fraction=1 if protected else "",
                )
            )
            if protected:
                accounts[name] = dict(
                    checked=3,
                    zero=0,
                    full=12,
                    mean_level=1,
                    maximum_prefix_excess=peak,
                    maximum_mean_excess=loss - ORIGINAL,
                )
    write_csv(root / "reserve_days.csv", records)
    write_csv(root / "reserve_paths.csv", paths)
    effects = {k: dict(mean=0.0, lo14=0.0, hi14=0.0) for k in check.METRICS}
    effects["regret_9"].update(mean=0.01, lo14=0.007, hi14=0.013)
    effects["uniform"]["mean"] = loss - ORIGINAL
    effects["damage_45"]["hi14"] = 0.0007
    effects["overlap_gain"] = dict(mean=0.0)
    for name in set(means) - {"average", "guarded"}:
        effects["vs_" + name] = dict(mean=0 if name in check.GUARDED else 0.01)
    report = dict(
        days=3,
        starts_per_day=4,
        means=means,
        accounts=accounts,
        effects=effects,
        relative=0.04,
        uniform_cap=True,
        material=True,
        all_damage_caps=False,
    )
    (root / "reserve.json").write_text(json.dumps(report))
    return records, report


class ReserveReceipt(unittest.TestCase):
    def test_exact_integer_maximum_and_neighbors(self):
        k = isqrt(99 * M * M // 1_000_000)
        result = check.certificate(DAY, *single(k), 1)
        self.assertEqual((result["average"], result["proposal"]), (0, 1))
        self.assertEqual(result["fraction"], k / M)
        with self.assertRaisesRegex(ValueError, "affordable successor"):
            check.certificate(DAY, *single(k - 1), 1)
        with self.assertRaisesRegex(ValueError, "unaffordable"):
            check.certificate(DAY, *single(k + 1), 1)

    def test_overlapping_labels_signed_settlement_and_rounding(self):
        proof, rows = overlap()
        result = check.certificate(DAY, proof, rows, 4)
        self.assertAlmostEqual(result["uniform"], 0.25 + SHIFT**2 / 2)
        self.assertAlmostEqual(result["excess"], result["uniform"] - ORIGINAL)
        self.assertEqual(result["full"], 4)
        self.assertLess(rows[2]["settled"], 0)
        # Treating each age as an independent outcome overcharges the second start.
        rows[1]["reserved_total"] = 2 * rows[0]["reserved_total"]
        with self.assertRaisesRegex(ValueError, "reserved_total"):
            check.certificate(DAY, proof, rows, 4)

    def test_reject_corrupt_forecasts_labels_and_paths(self):
        for change in (
            dict(labels=[0] * 6),
            dict(labels=[0] * 6 + [3]),
            dict(labels=[False] + [0] * 6),
            dict(date="2025-10-02"),
            dict(levels=[M] * 3),
            dict(levels=[M] * 3 + [M - 1]),
        ):
            data, rows = overlap()
            with self.subTest(change=change), self.assertRaises(ValueError):
                check.certificate(DAY, data | change, rows, 4)
        for invalid in ([1, 0, 1], [GRID + 1, -1, 0], [0, GRID, False], [0, GRID, 0.0], [GRID, 0]):
            data, rows = overlap()
            data["target"][1][2] = invalid
            with self.subTest(ticks=invalid), self.assertRaisesRegex(ValueError, "grid"):
                check.certificate(DAY, data, rows, 4)
        for field, value in dict(
            origin=4, settled=0, level=-1, limit=1, realized=1e-6, posthoc_mean="NaN", date="wrong"
        ).items():
            data, rows = overlap()
            rows[2][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check.certificate(DAY, data, rows, 4)
        data, rows = overlap()
        with self.assertRaises(ValueError):
            check.certificate(DAY, data, rows[:-1], 4)

    @patch.multiple(check, DATES=(DAY, "2026-04-01", "2026-09-30"), STARTS=4)
    def test_small_archive_and_inconsistent_headlines(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            daily, report = archive(root, check.DATES)
            receipt = check.verify(root)
            self.assertEqual(receipt["exact_prefixes"], 12)
            self.assertFalse(receipt["all_damage_caps"])
            for change in (dict(material=False), dict(all_damage_caps=True), dict(relative=0.05)):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    check.summary(report | change, check.daily(root))
            altered = deepcopy(report)
            altered["means"]["guarded"]["regret_9"] += 0.01
            with self.assertRaisesRegex(ValueError, "mean regret_9"):
                check.summary(altered, check.daily(root))
            for rows in (daily[:-1], daily + [daily[0]]):
                write_csv(root / "reserve_days.csv", rows)
                with self.assertRaises(ValueError):
                    check.verify(root)

    @patch.object(check, "DATES", (DAY, "2025-10-02", "2025-10-03", "2025-10-04"))
    def test_recorded_coverage_and_successor_counts(self):
        with TemporaryDirectory() as tmp:
            folder, venues = Path(tmp) / "reserve", Path(tmp) / "venues"
            folder.mkdir()
            venues.mkdir()
            days = check.DATES
            certs = (days[0], days[2], days[3])
            panel, inputs, coverage, ledger = {}, [], [], []
            for i, d in enumerate(days):
                full = (3597, 0, 121, 42)[i]
                peak = i * 1e-5
                panel[d] = {"guarded": dict(full=full, max_prefix=peak)}
                identity = dict(venue="bybit", date=d)
                inputs.append(dict(**identity, sha256=f"{i:064x}"))
                coverage.append(
                    dict(**identity, status="ok", valid=3528, updates=80, snapshots=1, first_ms=0)
                )
                ledger.append(
                    dict(
                        date=d,
                        accepted=3597,
                        successors=3597 - full,
                        max_prefix=peak,
                        certificate=int(d in certs),
                    )
                )
            sources = venues / "inputs_reserve.csv"
            observed = venues / "coverage_reserve.csv"
            counts = folder / "verification.csv"
            write_csv(sources, inputs)
            write_csv(observed, coverage)
            write_csv(counts, ledger)
            result = check.recorded_counts(folder, panel, certs)
            self.assertEqual(result["recorded_prefixes"], 4 * 3597)
            self.assertEqual(result["recorded_rejected_successors"], 3 * 3597 - 121 - 42)
            # Corrupt a date without a stored trajectory. Each check uses
            # the day-level record even when it cannot replay that day.
            for path, original, change in (
                (sources, inputs, {"sha256": "missing"}),
                (sources, inputs, {"date": DAY}),
                (observed, coverage, {"venue": "binance"}),
                (observed, coverage, {"status": "coverage"}),
                (observed, coverage, {"valid": 3527}),
                (observed, coverage, {"valid": 3601}),
                (observed, coverage, {"first_ms": -1}),
                (counts, ledger, {"date": DAY}),
                (counts, ledger, {"accepted": 3596}),
                (counts, ledger, {"successors": 3596}),
                (counts, ledger, {"certificate": 1}),
                (counts, ledger, {"max_prefix": 0.0}),
            ):
                changed = original.copy()
                changed[1] = original[1] | change
                write_csv(path, changed)
                with self.subTest(change=change), self.assertRaises(ValueError):
                    check.recorded_counts(folder, panel, certs)
                write_csv(path, original)
            for bad in (ledger[:-1], [*ledger, ledger[0]]):
                write_csv(counts, bad)
                with self.assertRaises(ValueError):
                    check.recorded_counts(folder, panel, certs)
