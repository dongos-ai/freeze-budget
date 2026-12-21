"""Trace the two midpoint interventions through the actual 28 binary32 features.

python -B -m scripts.feature_delta BUNDLE output.csv --workers 2

Each venue-day has three comparisons on overlapping supports. Never sum across
supports or comparisons. "grid" covers all 3,722 input vectors, including warmup.
"train" is the exact five-horizon training sample, once per example. On other
splits "origin" is the 3,597 last healthy publications before possible stalls,
and "clean_origin" requires all five endpoints valid. "retained" excludes only
the extra unpaired joint sessions. Each xNN column counts numerical differences
in that input, with rows as its denominator. No predictions or losses are read.

Raw travel counts and zero-based incidents appear once on directions_cents/grid.
The manifest identifies source prefixes. Checking source bytes still requires
cent_prepare. This diagnostic consumes only the local, validated grid bundle.
"""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from scripts import cent_prepare as cp
from src.archives import BINS
from src.quotes import features
import verify_midpoint as midpoint
from verify_reserve import require


GRID_SHA = "6ff98b9607be2345afffd57f642f5fcc9a35d66d56a319018e3baeabd77f0ec4"
GRID_FIELDS = "split venue date status sha256 bins travel_changed_f64 travel_changed_f32".split()
NAMES = (
    "imbalance", "abs_imbalance", "log_ask_size", "log_bid_size", "spread",
    "age_seconds", "flat_rate", "up_minus_down",
    *(f"{name}_{w}" for w in (1, 4, 20, 120)
      for name in ("mid_delta", "messages", "travel", "moves", "mean_imbalance")),
)
COLUMNS = tuple(f"x{i:02d}_{name}" for i, name in enumerate(NAMES))
DIRECTION = {6, 7, 11, 16, 21, 26}
CONTINUOUS = {4, 8, 10, 13, 15, 18, 20, 23, 25}


def tasks(bundle):
    """Follow the original calendar, including independently usable joint dates."""
    path = bundle / "grid.csv"
    require(sha256(path.read_bytes()).hexdigest() == GRID_SHA, "unexpected grid ledger")
    reference = cp.RESULTS / "midpoint"
    retained = {}
    daily = midpoint.read(reference / "daily.csv", midpoint.DAILY)
    for (key, first), row in zip(midpoint.calendar(cp.RESULTS), daily, strict=True):
        require(key == tuple(row[k] for k in midpoint.KEYS), "midpoint calendar mismatch")
        retained[key] = (first, row)
    ledger = midpoint.read(path, GRID_FIELDS)
    work = []
    for job, row in zip(cp.jobs(bundle, bundle), ledger, strict=True):
        key = (job.split, job.coverage["venue"], job.coverage["date"])
        require(
            key == tuple(row[k] for k in midpoint.KEYS)
            and row["status"] == "ok"
            and row["sha256"] == job.digest
            and row["bins"] == str(BINS),
            f"grid ledger mismatch {key}",
        )
        audit = retained.pop(key, None)
        require(audit is not None or job.split == "joint", f"omitted session {key}")
        work.append((job, row, audit))
    require(not retained and len(work) == 1514, "missing grid sessions")
    return work


def load(job, basis):
    row = job.coverage
    path = job.cache / basis / "grids" / row["venue"] / (row["date"] + ".npz")
    grid, marks, info = cp._cache(path, job.digest)
    expected = {k: v if k in ("venue", "date", "status") else int(v) for k, v in row.items()}
    expected["feature_basis"] = basis
    require(
        info == expected and all(type(info[k]) is type(v) for k, v in expected.items()),
        "metadata or basis mismatch",
    )
    require(
        np.isfinite(grid).all()
        and (grid[:, 6] >= 0).all()
        and np.isnan(marks[-1]).all()
        and not np.isinf(marks).any(),
        "invalid grid or marks",
    )
    return grid, marks


def travel(before, after, ledger):
    a, b = before[:, 6], after[:, 6]
    x, y = a.astype(np.float32), b.astype(np.float32)
    changed = np.flatnonzero(x != y)
    n64, n32 = int(np.count_nonzero(a != b)), len(changed)
    require(
        ledger["travel_changed_f64"] == str(n64) and ledger["travel_changed_f32"] == str(n32),
        "travel count mismatch",
    )
    events = [
        dict(bin=int(i), before64=float(a[i]), after64=float(b[i]),
             before32=float(x[i]), after32=float(y[i]))
        for i in changed
    ]
    return n64, n32, json.dumps(events, allow_nan=False, separators=(",", ":"))


def supports(grid, valid, job):
    """Reconstruct the feature clock directly from the quote ages."""
    age, count = grid[:, 4:6].T
    row = job.coverage
    first = int(row["first_ms"]) // 500
    updates = count > 0
    carried = (np.arange(BINS) > first) & ~updates
    require(
        (count >= 0).all()
        and (count == np.floor(count)).all()
        and count.sum() == int(row["updates"])
        and np.argmax(updates) == first
        and np.all(age[:first] == -1)
        and np.all((age[updates] > 0) & (age[updates] <= 500_000))
        and np.all(np.diff(age)[carried[1:]] == 500_000),
        "receipt chronology",
    )
    live = (age >= 0) & (age <= 30_000_000)
    # Input k uses k-120..k and its next target endpoint k+1. Five
    # consecutive valid decisions require k-120..k+5, including both ends.
    windows = np.lib.stride_tricks.sliding_window_view
    expected = np.zeros(BINS, dtype=bool)
    expected[120:-1] = windows(live, 122).all(1)
    require(
        np.array_equal(valid, expected) and int(valid[121:-1].sum()) == int(row["valid"]),
        "validity clock",
    )
    good = 120 + np.flatnonzero(windows(live, 126).all(1))
    require(np.array_equal(good, np.flatnonzero(windows(valid, 5).all(1))), "five-slot mask")
    groups = {"grid": slice(None)}
    if job.split == "train":
        groups["train"] = good
    else:
        groups["origin"] = slice(120, BINS - 5)
        groups["clean_origin"] = good
    return groups


def counts(delta, where):
    diff = delta[where]
    by_feature = np.count_nonzero(diff, axis=0)
    return dict(
        rows=len(diff),
        cells=diff.size,
        changed_rows=int(np.count_nonzero(diff.any(axis=1))),
        changed_cells=int(by_feature.sum()),
        **dict(zip(COLUMNS, by_feature.tolist(), strict=True)),
    )


def session(job, ledger, audit):
    old, marks = load(job, "directions")
    new, delayed = load(job, "cents")
    require(old[:, :6].tobytes() == new[:, :6].tobytes(), "changed endpoints")
    require(marks.tobytes() == delayed.tobytes(), "changed marks")
    raw = travel(old, new, ledger)
    views = (
        features(old, basis="binary64"),
        features(old, basis="directions"),
        features(new, basis="cents"),
    )
    for x, _, _, load4, mask in views:
        require(
            x.shape == (BINS, 28) and x.dtype == np.float32 and np.isfinite(x).all(),
            "invalid feature matrix",
        )
        require(np.array_equal(mask, views[0][4]), "changed validity mask")
        require(np.array_equal(load4, views[0][3]), "changed message load")
    require(
        all(np.array_equal(views[1][k], views[2][k]) for k in (1, 2)),
        "directions and cents disagree on classes or rates",
    )
    groups = supports(old, views[0][4], job)
    if audit is not None:
        first, ref = audit
        origin = groups["train" if job.split == "train" else "origin"]
        if job.split == "train":
            require(np.array_equal(origin, np.arange(first, BINS - 5)), "training support")
        rates = (views[0][2][origin] != views[1][2][origin]).any(1)
        require(
            len(rates) == int(ref["origins"])
            and rates.sum() == int(ref["changed_rates"])
            and np.count_nonzero(views[0][1] != views[1][1]) == int(ref["grid_changes"]),
            "archived midpoint exposure",
        )

    a, b, c = (view[0] for view in views)
    rows = []
    for comparison, diff, eligible in (
        ("original_directions", a != b, DIRECTION),
        ("directions_cents", b != c, CONTINUOUS),
        ("original_cents", a != c, DIRECTION | CONTINUOUS),
    ):
        require(set(np.flatnonzero(diff.any(0))) <= eligible, "unexpected feature channel")
        for scope, where in groups.items():
            show_raw = (comparison, scope) == ("directions_cents", "grid")
            f64, f32, events = raw if show_raw else ("", "", "")
            rows.append(
                dict(
                    split=job.split, venue=job.coverage["venue"], date=job.coverage["date"],
                    retained=int(audit is not None), comparison=comparison, scope=scope,
                    **counts(diff, where),
                    travel_changed_f64=f64, travel_changed_f32=f32, raw_f32_events=events,
                )
            )
    return rows


def inspect(args):
    job = args[0]
    try:
        return session(*args)
    except (ValueError, ArithmeticError, OSError, KeyError) as err:
        name = f"{job.split} {job.coverage['venue']} {job.coverage['date']}"
        raise ValueError(f"{name} | {err}") from err


def run(bundle, output, workers=1):
    require(not output.exists() and not output.is_symlink(), "choose a new output file")
    work = tasks(bundle)
    if workers == 1:
        batches = list(map(inspect, work))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            batches = list(pool.map(inspect, work, chunksize=4))
    rows = [r for batch in batches for r in batch]
    train = Counter()
    for r in rows:
        if r["comparison"] == "original_cents" and r["scope"] == "train":
            train[r["venue"]] += r["rows"]
    require(train == {"binance": 107901, "bybit": 107850}, "training totals")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="ascii", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    totals = {}
    fields = ("rows", "cells", "changed_rows", "changed_cells")
    for row in run(args.bundle, args.output, args.workers):
        key = row["comparison"], row["scope"]
        totals.setdefault(key, Counter()).update({k: row[k] for k in fields})
        if row["travel_changed_f32"]:
            print(row["split"], row["venue"], row["date"], row["raw_f32_events"])
    print("All eligible sessions, including unpaired venue-days. Supports overlap.")
    for (comparison, scope), n in sorted(totals.items()):
        print(
            comparison, scope,
            f"{n['changed_rows']}/{n['rows']} rows", f"{n['changed_cells']}/{n['cells']} cells",
        )


if __name__ == "__main__":
    main()
