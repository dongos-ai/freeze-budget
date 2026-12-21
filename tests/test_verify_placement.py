"""Independent replay and mutation tests for the placement verifier. No site packages."""

from copy import deepcopy
from io import BytesIO
from math import inf, nextafter
from struct import pack
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import verify_placement as v
from verify_tilt import risk


def archive(day, *, dtype="<f8", mask=False, first=0.0, truncate=False):
    """An in-memory single-date NPZ with known NPY v1 payloads."""
    buffer = BytesIO()
    with ZipFile(buffer, "w") as z:

        def add(key, dtype, shape, data):
            header = repr(dict(descr=dtype, fortran_order=False, shape=shape)).encode()
            header = header.ljust(117) + b"\n"
            z.writestr(key + ".npy", b"\x93NUMPY\x01\0" + pack("<H", len(header)) + header + data)

        add("dates", "<U10", (1,), day.encode("utf-32-le"))
        data = pack("<d", first) + bytes(8 * (v.N - 1))
        add("guarded", dtype, (1, v.N), data)
        add("tilted", "<f8", (1, v.N), data[:-1] if truncate else data)
        if mask:
            z.writestr("mask.npy", b"")
    return buffer


class PlacementChecks(unittest.TestCase):
    def test_all_archived_prices_and_flags(self):
        verified = v.verify()
        for split, n, pairs, breaches in (
            ("tilt", 76, 75, [72, 60, 76, 74]),
            ("bridge", 119, 105, [113, 92, 119, 111]),
        ):
            bands = verified[split]
            self.assertEqual(list(bands), ["0-101", "99-101", "0-110", "90-110"])
            for panel, count in zip(bands.values(), breaches, strict=True):
                self.assertEqual(panel["sessions"], n)
                self.assertEqual(panel["previous_day"]["sessions"], pairs)
                self.assertEqual(panel["adjustable"]["max_guarded"]["breaches"], count)

    def test_npz_identity_dtype_members_length_and_loss_range(self):
        day = "2026-11-08"
        self.assertEqual(v.tapes(archive(day, first=0.1), [day])[0][0][0], 0.1)
        for bad in (
            archive("2026-11-09"),
            archive(day, dtype="<i8"),
            archive(day, mask=True),
            archive(day, first=float("nan")),
            archive(day, first=-1.1),
            archive(day, truncate=True),
        ):
            with self.assertRaises(ValueError):
                v.tapes(bad, [day])

    def test_bridge_rejects_gap_filling_reordering_and_band_changes(self):
        rows = list(v.records(v.ROOT / "placement/bridge.csv"))
        days = [r["date"] for r in rows[:119]]
        self.assertEqual(v.layout(rows, days, 105)["2025-04-11"], "")
        for i, change in (
            (0, {"date": days[1]}),
            (119, {"low": "0"}),
            (-1, {"high": "101"}),
            (0, {"extra": "0"}),
            (1, {"prior_tilted": ""}),
            (1, {"prior_date": days[1]}),
            (8, {"prior_date": days[7], "prior_guarded": "0", "prior_tilted": "0"}),
        ):
            altered = rows.copy()
            altered[i] = {**rows[i], **change}
            with self.assertRaises(ValueError):
                v.layout(altered, days, 105)
        with self.assertRaisesRegex(ValueError, "row count"):
            v.layout(rows[:-1], days, 105)

    def test_coverage_mask_must_match_exclusion_ledger(self):
        folder = v.ROOT / "tilt"
        coverage = list(v.records(folder / "coverage_bridge.csv"))
        manifest = list(v.records(folder / "inputs_bridge.csv"))
        excluded = list(v.records(folder / "exclusions.csv"))
        with patch.object(v, "records", side_effect=[coverage, manifest, excluded[1:]]):
            with self.assertRaisesRegex(ValueError, "coverage mask"):
                v.inputs(folder, "bridge")

    def test_opposite_single_origin_shocks_cancel_under_every_fixed_law(self):
        days = ["2026-10-01", "2026-10-02", "2026-10-04"]
        prior = dict(zip(days, ("", days[0], "")))
        x, y, z = ([a] + [0.0] * (v.N - 1) for a in (1.0, -1.0, 0.0))
        losses = [[x, y, z], [y, x, z]]
        by = {
            (d, p): {
                **{k: risk(row, *ratio) for k, ratio in zip(v.COLUMNS, v.RATIOS)},
                "max_prefix": max(0.0, row[0]),
                "worst9": max(0.0, row[0]) / 9,
            }
            for p, paths in zip(v.POLICIES, losses)
            for d, row in zip(days, paths)
        }
        band = (99, 101)
        first, second, gap = v.reprice(days, losses, by, prior)[band]
        lo, hi = 99 / 359700, 101 / 359700
        self.assertEqual((first["tilted_at_guarded"], first["guarded_at_tilted"]), (-hi, lo))
        self.assertEqual(tuple(first[k] for k in v.BOUNDS), (-2 * hi, -2 * lo))
        self.assertEqual((second["prior_guarded"], second["prior_tilted"]), (-hi, hi))
        self.assertEqual(second["max_guarded"], -lo)
        self.assertNotIn("prior_guarded", gap)
        fixed = v.fixed(losses)[band]
        self.assertEqual((fixed["guarded"]["mean"], fixed["guarded"]["breaches"]), (0.0, 1))
        self.assertEqual(tuple(fixed[k] for k in v.BOUNDS), (0.0, 0.0))
        for k in v.COLUMNS:
            r = by[days[0], "guarded"].copy()
            r[k] = nextafter(r[k], inf)
            with self.assertRaisesRegex(ValueError, k):
                v.check_caps(x, v.rank(x), r, "changed")

    def test_reordering_preserves_cap_prices_but_changes_prefix_or_spacing(self):
        day = "2026-10-01"
        shock = 2**-14
        spread = [0.0] * v.N
        spread[:45:5] = [shock] * 9
        row = {k: risk(spread, *ratio) for k, ratio in zip(v.COLUMNS, v.RATIOS)}
        row.update(max_prefix=shock, worst9=shock)
        by = {(day, p): row for p in v.POLICIES}
        v.reprice([day], [[spread], [spread]], by, {day: ""})

        # Delaying the nine shocks lowers the peak while preserving spacing.
        # Clustering them at the start preserves the peak but permits only two.
        delayed = [0.0] + spread[:-1]
        clustered = [shock] * 9 + [0.0] * (v.N - 9)
        for path, metric in ((delayed, "max_prefix"), (clustered, "worst9")):
            with self.subTest(metric):
                v.check_caps(path, v.rank(path), row, "permuted")
                with self.assertRaisesRegex(ValueError, f"{day} tilted {metric}"):
                    v.reprice([day], [[spread], [path]], by, {day: ""})

    def test_summary_must_match_exact_values_types_and_fields(self):
        expected = v.read_json(v.ROOT / "placement/tilt.json")
        for keys in (
            ("fixed", "guarded", "mean"),
            ("fixed", "max_common_difference"),
            ("adjustable", "tilted_at_guarded", "breaches"),
            ("common", "contains_zero"),
            ("previous_day", "prices", "prior_tilted", "mean"),
        ):
            actual = deepcopy(expected)
            parent = actual["0-101"]
            for key in keys[:-1]:
                parent = parent[key]
            parent[keys[-1]] += 1
            with self.assertRaises(ValueError):
                v.compare(actual, expected, "changed")
        for bad in ({"0-101": {}}, {**expected, "10-110": {}}):
            with self.assertRaisesRegex(ValueError, "fields"):
                v.compare(bad, expected, "changed")
        with self.assertRaisesRegex(ValueError, "type"):
            v.compare(False, 0, "breaches")


if __name__ == "__main__":
    unittest.main()
