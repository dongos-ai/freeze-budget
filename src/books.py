"""Decode Binance BBO and reconstruct Bybit snapshots/deltas in file order."""

from collections import Counter
import gzip
import heapq
import json
import numpy as np
from .archives import BINS, STEP_MS, midnight
from .quotes import features


class BadSession(ValueError):
    """A documented exclusion. Unexpected parsing failures are never swallowed."""


class Side:
    """Signed price heap with lazy deletion. Negative keys on the bid side."""

    def __init__(self, sign):
        self.sign = sign
        self.levels = {}
        self.heap = []

    def apply(self, updates):
        for p, q in updates:
            price, size = float(p) * self.sign, float(q)
            if not 0 < price * self.sign < 1e9 or not 0 <= size < 1e9:
                raise BadSession("invalid_level")
            if size == 0:
                self.levels.pop(price, None)
            else:
                if price not in self.levels:
                    heapq.heappush(self.heap, price)
                self.levels[price] = size
        if not self.levels:
            raise BadSession("empty_book")
        if len(self.heap) > 4 * len(self.levels):
            self.heap = list(self.levels)
            heapq.heapify(self.heap)
        while self.heap[0] not in self.levels:
            heapq.heappop(self.heap)
        return self.heap[0] * self.sign, self.levels[self.heap[0]]


def deltas(rows, *, check=False, depth=500, symbol="BTCUSDT"):
    if symbol not in ("BTCUSDT", "ETHUSDT"):
        raise ValueError("unknown Bybit symbol")
    last = None
    for raw in rows:
        rec = json.loads(raw)
        d = rec["data"]
        if d["s"] != symbol or rec["topic"] != f"orderbook.{depth}.{symbol}":
            raise BadSession("identity")
        if rec["type"] == "snapshot":
            bid, ask = Side(-1), Side(1)
        elif rec["type"] != "delta" or last is None or d["u"] != last + 1:
            raise BadSession("sequence_gap")
        last = d["u"]
        b, bq = bid.apply(d["b"])
        a, aq = ask.apply(d["a"])
        if check and (a != min(ask.levels) or -b != min(bid.levels)):
            raise ArithmeticError("invalid heap")
        yield rec["ts"], aq, a, b, bq, int(rec["type"] == "snapshot")


def decode(venue, path, check=False, depth=500, *, symbol="BTCUSDT"):
    if venue == "bybit":
        with gzip.open(path, "rb") as f:
            data = np.array(list(deltas(f, check=check, depth=depth, symbol=symbol)), dtype=np.float64)
        return data[:, 0], data[:, 1:5], dict(snapshots=int(data[:, 5].sum()), id_reversals=0)
    if venue != "binance" or symbol != "BTCUSDT":
        raise ValueError("unknown archive")
    data = np.loadtxt(path, delimiter=",", ndmin=2)
    if data.shape[1] != 7 or not np.isfinite(data).all():
        raise BadSession("format")
    rev = int((np.diff(data[:, 0]) <= 0).sum())
    return data[:, 6], data[:, [4, 3, 1, 2]], dict(snapshots=0, id_reversals=rev)


def build(times, book, day, bins=BINS):
    """Use only records strictly earlier than the decision. FIFO timestamp high water."""
    if not len(times) or book.shape != (len(times), 4):
        raise BadSession("format")
    raw = times - midnight(day)
    if raw[0] < 0 or raw[-1] < bins * STEP_MS or np.any(raw[:-1] >= bins * STEP_MS):
        raise BadSession("incomplete")
    if not np.isfinite(book).all() or np.any(book <= 0) or np.any(book[:, 1] <= book[:, 2]):
        raise BadSession("invalid_top")
    if not np.isfinite(raw).all() or np.any(raw != np.floor(raw)):
        raise BadSession("clock")
    # A late record never retroactively precedes a record already published.
    t = np.maximum.accumulate(raw.astype(np.int64))
    high = np.arange(1, bins + 1) * STEP_MS
    stop = np.searchsorted(t, high, side="left")
    select = np.maximum(stop - 1, 0)
    grid = np.zeros((bins, 7))
    grid[:, :4] = book[select]
    grid[:, 4] = (high - t[select]) * 1000
    grid[stop == 0, :4] = 0
    grid[stop == 0, 4] = -1
    grid[:, 5] = np.diff(stop, prepend=0)
    mid = book[:, 1:3].mean(1)
    increments = np.abs(np.diff(mid, prepend=mid[0]))
    grid[:, 6] = np.bincount(t[:-1] // STEP_MS, increments[:-1], minlength=bins)
    # The last latency mark is deliberately unavailable. Economic trials stop earlier.
    at100 = np.searchsorted(t, high + 100, side="left") - 1
    marks = book[np.maximum(at100, 0)].copy()
    marks[(at100 < 0) | (high + 100 > bins * STEP_MS)] = np.nan
    info = dict(
        updates=len(t) - 1,
        first_ms=int(t[0]),
        max_gap_ms=int(np.diff(t).max(initial=0)),
        reversals=int((np.diff(raw) < 0).sum()),
        ties=int((np.diff(t) == 0).sum()),
        **{f"gaps_gt_{s}s": int((np.diff(t) > 1000 * s).sum()) for s in [1, 2, 5, 30]},
    )
    return grid, marks, info


def prepare(venue, day, path):
    times, book, meta = decode(venue, path, depth=200 if day >= "2025-08-21" else 500)
    grid, marks, info = build(times, book, day)
    valid = features(grid)[-1]
    counts = Counter((valid[121:-1]).tolist())
    info.update(meta)
    info["valid"] = counts[True]
    info["status"] = "ok" if counts[True] >= 0.98 * (len(grid) - 122) else "coverage"
    return grid, marks, info
