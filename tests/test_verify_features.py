"""Archive checks and structural mutations beneath the feature digest."""

from hashlib import sha256
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import verify_features as vf


class FeatureArchive(unittest.TestCase):
    def test_release_and_scopes(self):
        result = vf.verify()
        self.assertEqual(result["records"], 13446)
        self.assertEqual(result["retained_sessions"], 1483)
        self.assertEqual(result["travel"], {"days": 1514, "f64": 887160, "f32": 2})
        self.assertEqual([r["bin"] for r in result["raw_f32_events"]], [189, 898])
        totals = result["totals"]
        grid = totals["all"]["grid"]["original_cents"]
        self.assertEqual((grid["changed_rows"], grid["changed_cells"]), (850, 2714))
        retained = totals["retained"]
        train = retained["train"]["original_cents"]
        self.assertEqual((train["rows"], train["changed_rows"]), (215751, 0))
        for scope in ("origin", "clean_origin"):
            group = retained[scope]
            self.assertEqual(group["original_directions"]["changed_cells"], 2310)
            self.assertEqual(group["directions_cents"]["changed_rows"], 15)
            combined = group["original_cents"]
            self.assertEqual(combined["overlap_rows"], 6)
            self.assertEqual((combined["changed_rows"], combined["changed_cells"]), (729, 2327))
        self.assertEqual(retained["grid"]["original_cents"]["changed_rows"], 730)

    def test_digest_is_for_the_content_and_header_is_fixed(self):
        raw = (",".join(vf.HEADER) + "\n").encode("ascii")
        with TemporaryDirectory() as tmp, patch.object(vf, "PAYLOAD_SHA", sha256(raw).hexdigest()):
            path = Path(tmp) / "feature.csv.gz"
            for level in (1, 9):
                path.write_bytes(gzip.compress(raw, compresslevel=level))
                self.assertEqual(list(vf.read(path)), [])
            bad = raw.replace(b"rows", b"bins")
            path.write_bytes(gzip.compress(bad))
            with self.assertRaisesRegex(ValueError, "digest"):
                vf.read(path)
            with patch.object(vf, "PAYLOAD_SHA", sha256(bad).hexdigest()):
                with self.assertRaisesRegex(ValueError, "header"):
                    vf.read(path)

    def test_clock_uses_the_preceding_publication_even_on_an_edge(self):
        coverage = dict(first_ms="500", max_gap_ms="30000", gaps_gt_30s="0", valid="3600")
        self.assertEqual(vf.supports("train", coverage)["train"], range(121, 3717))
        sizes = vf.supports("fit", coverage)
        self.assertEqual(sizes["origin"], range(120, 3717))
        self.assertEqual(sizes["clean_origin"], range(121, 3717))
        with self.assertRaisesRegex(ValueError, "gap"):
            vf.supports("fit", dict(coverage, gaps_gt_30s="1"))
        with self.assertRaisesRegex(ValueError, "coverage"):
            vf.supports("fit", dict(coverage, valid="3599"))

    def test_may_price_tie_and_inconsistent_counts(self):
        # Exercise the semantic checks separately from the payload hash.
        key = ["forward", "bybit", "2024-05-21"]
        grid = dict(zip(vf.midpoint.KEYS, key, strict=True))
        grid.update(travel_changed_f64="1425", travel_changed_f32="1")
        coverage = dict(first_ms="3500", max_gap_ms="4000", gaps_gt_30s="0", valid="3594")
        event = dict(
            t="188", edge_ms="94500", bid_cents="7142380", ask_cents="7142410",
            next_bid_cents="7142390", next_ask_cents="7142400", binary_class="0", cents_class="1",
        )
        cast = dict(bin=189, before64=2**-36, after64=0.0, before32=2**-36, after32=0.0)
        direction = {6: 120, 7: 120, 11: 1, 16: 4, 21: 20, 26: 120}
        numeric = {8: 1, 10: 1}
        rows = []
        for comparison, changes, changed in (
            ("original_directions", direction, 120),
            ("directions_cents", numeric, 1),
            ("original_cents", direction | numeric, 120),
        ):
            for scope, n in (("grid", 3722), ("origin", 3597), ("clean_origin", 3590)):
                fields = [*key, "1", comparison, scope, n, n * 28, changed, sum(changes.values())]
                fields.extend(changes.get(i, 0) for i in range(28))
                tail = ["", "", ""]
                if comparison == "directions_cents" and scope == "grid":
                    tail = ["1425", "1", json.dumps([cast], separators=(",", ":"))]
                rows.append(list(map(str, fields)) + tail)

        _, raw = vf.block(iter(rows), grid, coverage, True, event)
        self.assertEqual(raw, [cast])
        for i, field, replacement in (
            (0, "date", "2024-05-22"),
            (0, "retained", "0"),
            (1, "scope", "grid"),
            (2, "rows", "3597"),
            (3, "travel_changed_f64", "1424"),
            (3, "raw_f32_events", rows[3][-1].replace("189", "188")),
            (4, "travel_changed_f32", "1"),
            (5, "x10_travel_1", "0"),
            (6, "changed_rows", "121"),  # Adds one row despite the overlap.
            (7, "changed_cells", "386"),
            (8, "cells", "100716"),
        ):
            bad = [row.copy() for row in rows]
            bad[i][vf.HEADER.index(field)] = replacement
            with self.subTest(field=field), self.assertRaises(ValueError):
                vf.block(iter(bad), grid, coverage, True, event)
        with self.assertRaises(ValueError):
            vf.block(iter(rows[:-1]), grid, coverage, True, event)
        with self.assertRaises(ValueError):
            vf.block(iter(rows), grid, coverage, True, dict(event, next_ask_cents="7142401"))
