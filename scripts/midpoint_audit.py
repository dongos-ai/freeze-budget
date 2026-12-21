"""Check decimal midpoint directions against the original binary64 labels.

Run after FULL=1 bash venues.sh and FULL=1 bash tilt.sh. If the latter
used a different cache, give it as --tilt-cache. Use --splits tilt bridge
for those two panels alone. No downloads, fitting or changes to the studies.

For training, targets count the five labels per valid training example,
including repeated uses, and origins count those examples. Elsewhere targets
are the 3,600 scored slots and origins the 3,597 possible four-slot stalls.
affected_origins counts windows containing a changed label. changed_rates
counts origins with a different trailing class rate at the forecast time.
grid_changes also includes warmup. The audit checks cached grid prices and
their recorded source IDs. It does not reconstruct intrabin quote travel,
verify source bytes, or quantify any effect on losses.

Each event is one changed interval on the full grid. The zero-based label t
starts (t+1)*500 milliseconds after midnight and ends one edge later.
Classes 0, 1 and 2 mean down, unchanged and up.
"""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from src.archives import BINS, SPLITS, dates  # noqa: E402
from src.quotes import features  # noqa: E402

FIRST = 121
RETAINED = dict(train=30, fit=31, joint=213, forward=365, pilot=10, reserve=365, tilt=76, bridge=119)
EVENTS = (
    "split venue date t edge_ms bid_cents ask_cents next_bid_cents next_ask_cents "
    "binary_class cents_class"
).split()


def decimal_labels(grid):
    """Compare sums of integer cents. Never round a non-cent price into compliance."""
    if grid.shape != (BINS, 7) or grid.dtype != np.float64 or not np.isfinite(grid).all():
        raise ValueError("invalid cached grid")
    prices = grid[:, 1:3]
    live = grid[:, 4] >= 0
    if (
        np.any(prices[~live] != 0)
        or np.any(prices[live, 0] <= prices[live, 1])
        or np.any(prices[live, 1] <= 0)
        or np.any(prices >= 1e9)
    ):
        raise ValueError("invalid cached quote")
    cents = np.rint(prices * 100).astype(np.int64)
    if not np.array_equal(cents / 100, prices):
        raise ValueError("price outside the cent grid")
    return np.sign(np.diff(cents.sum(axis=1))) + 1


def measure(grid, *, training=False, events=None):
    exact = decimal_labels(grid)
    _, y, rate, _, valid = features(grid)
    old = y[:-1]  # the last grid row is only a label endpoint
    changed = exact != old
    if np.any(changed & (exact != 1)):
        raise ArithmeticError("unexpected mismatch away from an exact tie")
    if events is not None:
        for t in np.flatnonzero(changed).tolist():
            cents = np.rint(grid[t:t + 2, 1:3] * 100).astype(np.int64).tolist()
            events.append(dict(
                t=t, edge_ms=(t + 1) * 500,
                bid_cents=cents[0][1], ask_cents=cents[0][0],
                next_bid_cents=cents[1][1], next_ask_cents=cents[1][0],
                binary_class=int(old[t]), cents_class=int(exact[t]),
            ))

    # The first origin has no earlier midpoint. Thereafter, the previous
    # interval's label is known at the origin, including in the warmup.
    history = np.eye(3, dtype=np.int64)[np.r_[1, exact]]
    cumulative = history.cumsum(axis=0)
    counts = cumulative.copy()
    counts[120:] -= cumulative[:-120]
    revised = (counts + 0.5) / (counts.sum(axis=1, keepdims=True) + 1.5)
    if training:
        origins = np.flatnonzero(np.lib.stride_tricks.sliding_window_view(valid, 5).all(1))
        targets = origins[:, None] + np.arange(5)
        affected = changed[targets].any(axis=1)
    else:
        targets = slice(FIRST, None)
        affected = np.lib.stride_tricks.sliding_window_view(changed[targets], 4).any(axis=1)
        origins = FIRST - 1 + np.arange(len(affected))
    wrong = old[targets][changed[targets]]
    return dict(
        valid=int(valid[FIRST:-1].sum()),
        grid_changes=int(changed.sum()),
        targets=int(old[targets].size),
        changed_targets=len(wrong),
        down_to_flat=int((wrong == 0).sum()),
        up_to_flat=int((wrong == 2).sum()),
        origins=len(origins),
        affected_origins=int(affected.sum()),
        changed_rates=int((rate[origins] != revised[origins]).any(axis=1).sum()),
    )


def retained(split, manifest, coverage):
    """Use the two-venue intersection for the joint test, as in the primary analysis."""
    expected = list(dates(split))
    for rows in (manifest, coverage):
        if [(r["venue"], r["date"]) for r in rows] != expected:
            raise ValueError(f"{split} calendar changed")
    good = {(r["venue"], r["date"]) for r in coverage if r["status"] == "ok"}
    if split == "joint":
        good = {(v, d) for v, d in good if ("binance", d) in good and ("bybit", d) in good}
    if Counter(v for v, _ in good) != {v: RETAINED[split] for v, _ in expected}:
        raise ValueError(f"{split} retention changed")
    for key, src, row in zip(expected, manifest, coverage, strict=True):
        if key in good:
            yield row, src["sha256"]


def session(cache, split, row, digest, *, events=None):
    venue, day = row["venue"], row["date"]
    path = cache / "grids" / venue / (day + ".npz")
    with np.load(path, allow_pickle=False) as data:
        info = json.loads(str(data["info"]))
        if (
            len(digest) != 64 or str(data["sha256"]) != digest
            or any(str(info[k]) != row[k] for k in ("venue", "date", "status", "valid"))
        ):
            raise ValueError(f"{path} metadata mismatch")
        detail = [] if events is not None else None
        stats = measure(data["grid"], training=split == "train", events=detail)
    if stats.pop("valid") != int(row["valid"]):
        raise ValueError(f"{path} validity mismatch")
    keys = dict(split=split, venue=venue, date=day)
    if detail:
        events.extend({**keys, **event} for event in detail)
    return {**keys, **stats}


def audit(cache, splits, *, tilt_cache=None, events=None):
    for split in splits:
        tilt = split in ("tilt", "bridge")
        source_cache = tilt_cache if tilt and tilt_cache is not None else cache
        folder = ROOT / "results" / ("tilt" if tilt else "venues")
        with (
            (folder / f"inputs_{split}.csv").open(encoding="utf8", newline="") as source,
            (folder / f"coverage_{split}.csv").open(encoding="utf8", newline="") as kept,
        ):
            rows = retained(split, list(csv.DictReader(source)), list(csv.DictReader(kept)))
            for row, digest in rows:
                yield session(source_cache, split, row, digest, events=events)


def summarize(rows):
    result = {}
    for row in rows:
        totals = result.setdefault(row["split"], {}).setdefault(row["venue"], Counter())
        totals["days"] += 1
        totals["days_changed"] += int(row["changed_targets"] > 0)
        totals.update({k: v for k, v in row.items() if k not in ("split", "venue", "date")})
    return result


def write(path, fields, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path, help="parent of grids/")
    parser.add_argument("--tilt-cache", type=Path, help="separate parent of grids/ for tilt and bridge")
    parser.add_argument("--splits", choices=tuple(SPLITS), nargs="+", default=tuple(SPLITS))
    parser.add_argument("--daily", type=Path, help="optional CSV of per-session counts")
    parser.add_argument("--events", type=Path, help="optional CSV of just the changed intervals")
    args = parser.parse_args(argv)
    if len(set(args.splits)) != len(args.splits):
        parser.error("duplicate split")
    if args.events and args.daily and args.events.resolve() == args.daily.resolve():
        parser.error("daily and event CSVs need distinct paths")
    events = [] if args.events else None
    records = list(audit(args.cache, args.splits, tilt_cache=args.tilt_cache, events=events))
    if args.daily:
        write(args.daily, records[0], records)
    if args.events:
        write(args.events, EVENTS, events)
    print(json.dumps(summarize(records), indent=2))


if __name__ == "__main__":
    main()
