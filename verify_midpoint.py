"""Check the midpoint evidence offline with Python 3.10+ and the standard library.

The deposited event prices establish the six local label discrepancies. The
daily counts must follow from those events, the retained date calendars and
the training clock. Checking for omitted events requires the cached grids and
scripts/midpoint_audit.py. Neither check refits models or recomputes losses.
"""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, timedelta
from math import nextafter
from pathlib import Path
import re

from verify_reserve import records, require
from verify_tilt import EXCLUSIONS

ROOT = Path(__file__).resolve().parent / "results"
# First UTC date, scheduled days, retained days per venue.
PANEL = {
    "train": ("2023-06-01", 30, 30),
    "fit": ("2023-07-01", 31, 31),
    "joint": ("2023-08-01", 244, 213),
    "forward": ("2024-04-01", 365, 365),
    "pilot": ("2025-09-01", 10, 10),
    "reserve": ("2025-10-01", 365, 365),
    "tilt": ("2026-10-01", 76, 76),
    "bridge": ("2025-04-01", 153, 119),
}
KEYS = ["split", "venue", "date"]
EVENT = KEYS + (
    "t edge_ms bid_cents ask_cents next_bid_cents next_ask_cents binary_class cents_class"
).split()
DAILY = KEYS + (
    "grid_changes targets changed_targets down_to_flat up_to_flat origins "
    "affected_origins changed_rates"
).split()
CASES = [
    ("joint", "binance", "2023-10-02", 2),
    ("joint", "binance", "2023-10-24", 0),
    ("joint", "binance", "2023-12-19", 2),
    ("forward", "bybit", "2024-05-21", 0),
    ("forward", "bybit", "2024-12-19", 0),
    ("reserve", "bybit", "2026-07-29", 2),
]


def read(path, fields):
    with path.open(encoding="utf8", newline="") as stream:
        rows = csv.DictReader(stream)
        require(rows.fieldnames == fields, f"{path.name} header")
        for row in rows:
            require(None not in row and None not in row.values(), f"{path.name} width")
            yield row


def integer(value):
    require(re.fullmatch(r"0|[1-9][0-9]*", value), "expected a nonnegative integer")
    return int(value)


def calendar(root):
    """Use both original ledgers, retaining only paired dates for the joint panel."""
    for split, (start, days, retained) in PANEL.items():
        folder = root / ("tilt" if split in ("tilt", "bridge") else "venues")
        inputs = list(records(folder / f"inputs_{split}.csv"))
        coverage = list(records(folder / f"coverage_{split}.csv"))
        venues = ("binance", "bybit") if split in ("train", "fit", "joint") else ("bybit",)
        expected = [
            (v, (date.fromisoformat(start) + timedelta(days=i)).isoformat())
            for i in range(days) for v in venues
        ]
        for rows in (inputs, coverage):
            require([(r["venue"], r["date"]) for r in rows] == expected, f"{split} calendar")
        kept = {}
        for key, source, row in zip(expected, inputs, coverage, strict=True):
            digest, status = source["sha256"], row["status"]
            require(digest == "missing" or re.fullmatch("[0-9a-f]{64}", digest), "source digest")
            require((digest == "missing") == (status == "missing"), "input availability")
            require(status == "ok" or status in EXCLUSIONS, "unknown coverage status")
            if status in ("coverage", "ok"):
                n = integer(row["valid"])
                require(n <= 3600 and (n >= 3528) == (status == "ok"), "date eligibility")
            if status == "ok":
                kept[key] = row
        if split == "joint":
            kept = {k: r for k, r in kept.items() if all((v, k[1]) in kept for v in venues)}
        require(Counter(v for v, _ in kept) == dict.fromkeys(venues, retained), "retention")
        for (venue, day), row in kept.items():
            first = 120
            if split == "train":
                # These training tapes have no internal staleness gaps.
                # An update exactly on an edge belongs to the following bin.
                require(row["gaps_gt_30s"] == "0" and integer(row["max_gap_ms"]) <= 30000,
                        "training gap")
                first += integer(row["first_ms"]) // 500
                require(3721 - max(first, 121) == integer(row["valid"]), "training history")
            yield (split, venue, day), first


def event(row):
    t, ms, bid, ask, bid1, ask1, old, new = (integer(row[k]) for k in EVENT[3:])
    require(t < 3721 and ms == 500 * (t + 1), "target time")
    require(0 < bid < ask < 10**11 and 0 < bid1 < ask1 < 10**11, "invalid spread")
    require(bid + ask == bid1 + ask1 and new == 1, "expected a decimal midpoint tie")
    # Round each quote to binary64 separately, then add and halve in
    # precisely the original order. Converting the summed cents loses the effect.
    a, b = (bid / 100 + ask / 100) / 2, (bid1 / 100 + ask1 / 100) / 2
    require(a != b and nextafter(a, b) == b, "midpoints must be adjacent binary64 numbers")
    require(old == (2 if b > a else 0), "wrong binary64 direction")
    return t, old


def exposure(changes, first=120, *, training=False):
    """Reconstruct label and rate exposure using only the changed edge indices."""
    origins = range(first, 3717)
    affected, rates, uses = set(), set(), Counter()
    for t, old in changes.items():
        # A training anchor o predicts o..o+4. A fallback issued at o
        # covers o+1..o+4. Count overlapping training labels repeatedly.
        hit = {o for o in range(t - 4, t + int(training)) if o in origins}
        affected.update(hit)
        uses[old] += len(hit) if training else int(t >= 121)
        # Every correction adds a flat, so overlapping effects cannot cancel.
        rates.update(o for o in range(t + 1, t + 121) if o in origins)
    return dict(
        grid_changes=len(changes),
        targets=5 * len(origins) if training else 3600,
        changed_targets=sum(uses.values()),
        down_to_flat=uses[0],
        up_to_flat=uses[2],
        origins=len(origins),
        affected_origins=len(affected),
        changed_rates=len(rates),
    )


def verify(root=ROOT):
    root = Path(root)
    folder = root / "midpoint"
    events, cases = defaultdict(dict), []
    for row in read(folder / "events.csv", EVENT):
        key = tuple(row[k] for k in KEYS)
        t, old = event(row)
        require(t not in events[key], "duplicate event")
        events[key][t] = old
        cases.append((*key, old))
    require(cases == CASES, "unexpected changed dates or signs")
    daily = read(folder / "daily.csv", DAILY)
    totals, train = Counter(), Counter()
    for key, first in calendar(root):
        row = next(daily, None)
        require(row and tuple(row[k] for k in KEYS) == key, f"missing or misordered day {key}")
        split, venue, _ = key
        expected = exposure(events.pop(key, {}), first, training=split == "train")
        for field, count in expected.items():
            require(row[field] == str(count), f"{key} {field}")
        if split == "train":
            train[venue] += expected["origins"]
        totals.update(expected)
        totals["sessions"] += 1
    require(next(daily, None) is None and not events, "extra date or unassigned event")
    require(train == {"binance": 107901, "bybit": 107850}, "training examples")
    require(
        (totals["sessions"], totals["grid_changes"], totals["changed_targets"],
         totals["affected_origins"], totals["changed_rates"]) == (1483, 6, 6, 24, 720),
        "midpoint totals",
    )
    return dict(totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    result = verify(parser.parse_args().root)
    print(f"Checked {result['sessions']:,} venue sessions and six decimal ties.")
    print("Three false up moves and three false down moves affected 24 stall windows and 720 rates.")
    print("This reconciles deposited counts. Scanning for missing events requires the original grids.")
