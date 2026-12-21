"""Parse the local receipt tape and construct causal features."""

from __future__ import annotations

import calendar
import datetime as dt
import gzip
import subprocess
from pathlib import Path

import numpy as np

GRID = Path(__file__).resolve().parents[1] / "build" / "grid"
BINS = 172_800
STEP = 500_000
COLS = ("ask_size", "ask", "bid", "bid_size", "age_us", "messages", "travel")


def origin(day):
    return calendar.timegm(dt.date.fromisoformat(day).timetuple()) * 1_000_000


def read_grid(path, day, asset="BTC"):
    with subprocess.Popen(["gzip", "-dc", str(path)], stdout=subprocess.PIPE) as src:
        try:
            result = subprocess.run(
                [str(GRID), str(origin(day)), str(BINS), asset + "-PERPETUAL"],
                stdin=src.stdout,
                capture_output=True,
            )
        finally:
            src.stdout.close()
        if result.returncode or src.wait():
            raise ValueError(f"{day}: {result.stderr.decode()}")
    metrics = list(map(int, result.stderr.split()))
    return np.frombuffer(result.stdout, dtype=np.float64).reshape(BINS, len(COLS)), dict(
        zip(
            ("updates", "receipt_ties", "exchange_reversals", "gaps_gt_30s", "max_gap_us"),
            metrics,
            strict=True,
        )
    )


def python_grid(rows, start, bins, asset="BTC"):
    """Slow independent oracle for tests and recorded prefixes."""
    out = np.zeros((bins, 7))
    prev = None
    for raw in rows:
        venue, symbol, ex, t, a, ask, bid, b = raw.strip().split(",")
        if venue != "deribit" or symbol != asset + "-PERPETUAL" or int(ex) <= 0:
            raise ValueError("identity")
        t = int(t)
        quote = np.array([a, ask, bid, b], dtype=float)
        j = (t - start) // STEP
        if not 0 <= j < bins or (prev and t < prev[0]):
            raise ValueError("receipt")
        if not np.isfinite(quote).all() or min(quote) <= 0 or quote[1] <= quote[2]:
            raise ValueError("prices")
        out[j, :4] = quote
        out[j, 4] = start + (j + 1) * STEP - t
        out[j, 5] += 1
        mid = (quote[1] + quote[2]) / 2
        if prev:
            out[j, 6] += abs(mid - prev[1])
        prev = t, mid
    for j in range(bins):
        if out[j, 5] == 0:
            out[j, 4] = -1
            if j and out[j - 1, 4] >= 0:
                out[j, :4] = out[j - 1, :4]
                out[j, 4] = out[j - 1, 4] + STEP
    return out


def check_prefix(path, day, bins=7200, asset="BTC"):
    start = origin(day)
    with gzip.open(path, "rt") as f:
        header = next(f)
        rows = []
        for line in f:
            if int(line.split(",", 4)[3]) >= start + bins * STEP:
                break
            rows.append(line)
    ref = python_grid(rows, start, bins, asset)
    fast = subprocess.check_output(
        [str(GRID), str(start), str(bins), asset + "-PERPETUAL"],
        input=(header + "".join(rows)).encode(),
        stderr=subprocess.PIPE,
    )
    np.testing.assert_array_equal(np.frombuffer(fast, dtype=np.float64).reshape(ref.shape), ref)
    return len(rows)


def total(x, window):
    cum = np.cumsum(x, dtype=np.float64)
    result = cum.copy()
    result[window:] -= cum[:-window]
    return result


def lag(x, k):
    return np.r_[np.repeat(x[0], k), x[:-k]]


def _cent_units(value, units, name):
    """Require a lossless conversion. Prices are cents, path lengths half cents."""
    if not np.isfinite(value).all() or np.any(value < 0) or np.any(value >= 10**10):
        raise ValueError(f"invalid {name}")
    ticks = np.rint(value * units).astype(np.int64)
    if not np.array_equal(ticks / units, value):
        raise ValueError(f"off-grid {name}")
    return ticks


def features(grid, *, basis="binary64"):
    """Features, next direction, recent frequency, activity and validity.

    The recorded studies used binary64. For the two sensitivity replays,
    directions uses exact price sums for labels and their derived features.
    cents also uses exact spreads and midpoint changes. That mode requires
    the corresponding intrabin travel reconstructed from integer prices.
    """
    if basis not in ("binary64", "directions", "cents"):
        raise ValueError("unknown price basis")
    a, ask, bid, b, age, count, travel = grid.T
    mid = (ask + bid) / 2
    spread = ask - bid
    unit = 1
    if basis == "binary64":
        direction = mid
    else:
        cents = _cent_units(grid[:, 1:3], 100, "price")
        direction = cents.sum(axis=1)
        if basis == "cents":
            mid = direction
            unit = 200
            spread = (cents[:, 0] - cents[:, 1]) / 100
            travel = _cent_units(travel, unit, "travel")
            # total() uses binary64 prefix sums. This integer bound makes
            # every prefix and subtraction exact, even on long sessions.
            if len(travel) * int(travel.max()) >= 2**53:
                raise ValueError("travel would exceed exact summation range")
    past_sign = np.sign(direction - lag(direction, 1)).astype(int) + 1
    target = np.r_[past_sign[1:], 1]
    available = (age >= 0) & (age <= 30_000_000)
    # A usable decision has 60s of valid history and an observed label endpoint.
    complete = total(available, 121) == 121
    valid = complete & np.r_[available[1:], False]
    imbalance = (b - a) / np.maximum(a + b, 1e-12)
    changes = past_sign != 1
    counts = np.stack([total(past_sign == c, 120) for c in range(3)], axis=1)
    rate = (counts + 0.5) / (counts.sum(axis=1, keepdims=True) + 1.5)
    f = [
        imbalance,
        np.abs(imbalance),
        np.log1p(a),
        np.log1p(b),
        spread,
        age / 1e6,
        rate[:, 1],
        rate[:, 2] - rate[:, 0],
    ]
    for window in (1, 4, 20, 120):
        f.extend(
            (
                (mid - lag(mid, window)) / unit,
                total(count, window),
                total(travel, window) / unit,
                total(changes, window),
                total(imbalance, window) / window,
            )
        )
    return np.column_stack(f).astype(np.float32), target, rate, total(count, 4), valid
