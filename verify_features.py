"""Reconcile the deposited feature sensitivity using Python 3.10+ alone.

python -S verify_features.py [results] [--json]

Infer the training and origin denominators from the coverage clocks. Use the
six archived price pairs to reconstruct the changed direction windows. The
unpaired session and longer-lag changes are release checks, not new evidence
about the underlying quotes. Regenerating feature vectors needs the original
grids and scripts/feature_delta.py. No policy or model is evaluated here.
"""

import argparse
from collections import Counter
import csv
import gzip
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import struct

import verify_midpoint as midpoint
from verify_reserve import records, require
from verify_sensitivity import GRID_FIELDS, grids

ROOT = midpoint.ROOT
PAYLOAD_SHA = "52688fe3b42cfccc62fccd13b98f247e5c27c27f1d5cb4d0e9078833a0ac9c78"
COMPARISONS = ("original_directions", "directions_cents", "original_cents")
FEATURES = (
    "x00_imbalance x01_abs_imbalance x02_log_ask_size x03_log_bid_size x04_spread "
    "x05_age_seconds x06_flat_rate x07_up_minus_down "
    "x08_mid_delta_1 x09_messages_1 x10_travel_1 x11_moves_1 x12_mean_imbalance_1 "
    "x13_mid_delta_4 x14_messages_4 x15_travel_4 x16_moves_4 x17_mean_imbalance_4 "
    "x18_mid_delta_20 x19_messages_20 x20_travel_20 x21_moves_20 x22_mean_imbalance_20 "
    "x23_mid_delta_120 x24_messages_120 x25_travel_120 x26_moves_120 x27_mean_imbalance_120"
).split()
HEADER = (
    "split venue date retained comparison scope rows cells changed_rows changed_cells".split()
    + FEATURES
    + "travel_changed_f64 travel_changed_f32 raw_f32_events".split()
)

# These observations have no matching pair of endpoint prices in events.csv.
# Pin them separately from the six retained direction changes. Each lag entry
# represents one changed midpoint-difference cell, never a second label flip.
UNPAIRED = ("joint", "bybit", "2024-02-08")
GRID_ONLY = ("joint", "binance", "2024-03-01")
LAGS = {
    ("joint", "binance", "2024-03-21"): 13,
    ("reserve", "bybit", "2026-03-12"): 13,
    ("tilt", "bybit", "2026-10-14"): 13,
    GRID_ONLY: 18,
    ("forward", "bybit", "2024-09-20"): 18,
    ("reserve", "bybit", "2026-08-21"): 18,
    ("joint", "bybit", "2023-10-20"): 23,
    ("forward", "bybit", "2025-01-20"): 23,
    ("reserve", "bybit", "2025-12-14"): 23,
    ("reserve", "bybit", "2025-12-19"): 23,
}


def read(path):
    with gzip.open(path, "rb") as stream:
        raw = stream.read(4 << 20)
    require(sha256(raw).hexdigest() == PAYLOAD_SHA, "feature CSV digest")
    rows = csv.reader(StringIO(raw.decode("ascii"), newline=""), strict=True)
    require(next(rows, None) == HEADER, "feature CSV header")
    return rows


def supports(split, coverage):
    # No accepted grid in this release has an interior 30-second gap.
    # An update on a 500 ms boundary belongs to the following bin. The
    # first valid vector needs 120 previous live bins. A clean publication
    # at k needs valid decisions k..k+4 and the endpoint k+5 <= 3721.
    require(
        coverage["gaps_gt_30s"] == "0" and midpoint.integer(coverage["max_gap_ms"]) <= 30000,
        "cannot infer support with an interior gap",
    )
    first = 120 + midpoint.integer(coverage["first_ms"]) // 500
    require(3721 - max(first, 121) == midpoint.integer(coverage["valid"]), "coverage clock")
    ranges = {"grid": range(3722)}
    if split == "train":
        ranges["train"] = range(first, 3717)
    else:
        ranges["origin"] = range(120, 3717)
        ranges["clean_origin"] = range(first, 3717)
    return ranges


def raw_events(grid, event):
    """Check the two recorded casts against their same-bin decimal ties."""
    if grid["travel_changed_f32"] == "0":
        return []
    require(grid["travel_changed_f32"] == "1" and event is not None, "raw event count")
    t, _ = midpoint.event(event)

    def mid(prefix):
        return (
            int(event[prefix + "bid_cents"]) / 100 + int(event[prefix + "ask_cents"]) / 100
        ) / 2

    # At both recorded locations the observed raw travel equals one
    # binary64 midpoint increment. A zero endpoint difference alone would
    # not prove zero travel within a bin. That requires the original tape.
    change = abs(mid("next_") - mid(""))
    single = struct.unpack("<f", struct.pack("<f", change))[0]
    require(single > 0, "unobservable raw cast")
    return [dict(bin=t + 1, before64=change, after64=0.0, before32=single, after32=0.0)]


def columns(key, scope, indices, event, raw):
    """Recover the two disjoint column sets and the overlap in row counts."""
    direction, continuous = [0] * 28, [0] * 28
    if event is not None or key == UNPAIRED:
        # One false nonflat label becomes flat. At t+1 the trailing count
        # changes for exactly w consecutive windows of width w. Both rate
        # columns move by one count over the smoothed 120-bin denominator.
        # For the unpaired day only the full window lengths were deposited.
        for col, width in ((6, 120), (7, 120), (11, 1), (16, 4), (21, 20), (26, 120)):
            n = width
            if event is not None:
                start = int(event["t"]) + 1
                n = max(0, min(indices.stop, start + width) - max(indices.start, start))
            direction[col] = n
        continuous[8] = direction[11]
        continuous[10] = sum(item["bin"] in indices for item in raw)
    if key in LAGS and (key != GRID_ONLY or scope == "grid"):
        continuous[LAGS[key]] = 1
    combined = [a + b for a, b in zip(direction, continuous, strict=True)]
    # The observed one-bin travel changes share the changed midpoint row.
    # At an adjacent tie this row is also the first changed rate window.
    overlap = continuous[8]
    return (direction, continuous, combined), overlap


def block(rows, grid, coverage, retained, event):
    key = tuple(grid[k] for k in midpoint.KEYS)
    require(retained or key[0] == "joint", "unexpected exclusion")
    require(key != UNPAIRED or not retained, "unpaired date included")
    raw = raw_events(grid, event)
    ranges = supports(key[0], coverage)
    expected = {s: columns(key, s, ix, event, raw) for s, ix in ranges.items()}
    checked = []
    for j, comparison in enumerate(COMPARISONS):
        for scope, indices in ranges.items():
            fields = [*key, str(int(retained)), comparison, scope]
            row = next(rows, None)
            where = " ".join(fields)
            require(row and len(row) == len(HEADER) and row[:6] == fields, f"row order {where}")
            n = len(indices)
            require(row[6:8] == [str(n), str(28 * n)], f"denominators {where}")
            vectors, overlap = expected[scope]
            vector = vectors[j]
            require(row[10:38] == list(map(str, vector)), f"feature channels {where}")
            changed = (vectors[0][6], max(vectors[1]))
            union = sum(changed) - overlap
            actual = changed[j] if j < 2 else union
            require(row[8:10] == [str(actual), str(sum(vector))], f"changed rows/cells {where}")
            tail = ["", "", ""]
            if j == 1 and scope == "grid":
                tail = [
                    grid["travel_changed_f64"], grid["travel_changed_f32"],
                    json.dumps(raw, separators=(",", ":")),
                ]
            require(row[38:] == tail, f"raw travel details {where}")
            counts = Counter(
                sessions=1, rows=n, cells=28 * n, changed_sessions=int(actual > 0),
                changed_rows=actual, changed_cells=sum(vector),
            )
            counts.update({name: k for name, k in zip(FEATURES, vector, strict=True) if k})
            if j == 2:
                counts["overlap_rows"] = overlap
            checked.append((scope, comparison, counts))
    return checked, raw


def verify(root=ROOT):
    root = Path(root)
    folder = root / "midpoint"
    midpoint.verify(root)
    travel = grids(root)
    kept = dict(midpoint.calendar(root))
    events = {
        tuple(row[k] for k in midpoint.KEYS): row
        for row in midpoint.read(folder / "events.csv", midpoint.EVENT)
    }
    coverage = {}
    for split in midpoint.PANEL:
        parent = root / ("tilt" if split in ("tilt", "bridge") else "venues")
        for day in records(parent / f"coverage_{split}.csv"):
            if day["status"] == "ok":
                coverage[split, day["venue"], day["date"]] = day
    rows = read(folder / "feature.csv.gz")
    totals = {"all": {}, "retained": {}}
    incidents = []
    count = 0
    for grid in midpoint.read(folder / "grid.csv", GRID_FIELDS):
        key = tuple(grid[k] for k in midpoint.KEYS)
        retained = key in kept
        checked, raw = block(rows, grid, coverage[key], retained, events.get(key))
        count += len(checked)
        for item in raw:
            incidents.append(dict(split=key[0], venue=key[1], date=key[2], **item))
        for population in ("all", "retained") if retained else ("all",):
            for scope, comparison, counts in checked:
                summary = totals[population].setdefault(scope, {})
                summary.setdefault(comparison, Counter()).update(counts)
    require(next(rows, None) is None and count == 13446, "extra or missing feature records")
    return dict(
        csv_sha256=PAYLOAD_SHA, records=count, retained_sessions=len(kept),
        travel=travel, raw_f32_events=incidents, totals=totals,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    summary = verify(args.root)
    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
        return
    print(f"Checked {summary['records']:,} feature records. Supports overlap.")
    for scope, group in summary["totals"]["retained"].items():
        n = group["original_cents"]
        print(
            f"Retained {scope}, original to cents | {n['changed_rows']:,}/{n['rows']:,} rows"
            f" | {n['changed_cells']:,}/{n['cells']:,} feature cells"
        )
    print("This reconciles saved counts. Recomputing inputs requires the original grids.")


if __name__ == "__main__":
    main()
