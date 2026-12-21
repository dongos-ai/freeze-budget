"""Loss limits under nonuniform start probabilities. All intervals are half-open."""

import ctypes as ct
from functools import lru_cache
from heapq import heappop, heappush
from math import gcd
from operator import index
from pathlib import Path

import numpy as np

from .reserve import DEN, STEPS, Guarded, _native_labels, _observed, quantize

RATIOS = ((1, 1), (101, 100), (21, 20), (11, 10), (5, 4), (2, 1))


def _count(x):
    if isinstance(x, (bool, np.bool_)) or index(x) < 1:
        raise ValueError("expected a positive integer")
    return index(x)


def _vector(d):
    d = _observed(d).astype(np.float64, copy=False)
    if d.ndim != 1 or not len(d) or not np.isfinite(d).all():
        raise ValueError("need a nonempty, finite loss vector")
    return d


def bounds(d, ratios=RATIOS):
    """Sharp upper tail given only a cap p/(qN) on normalized weights."""
    d = _vector(d)
    x = np.sort(d)[::-1]
    sums = np.r_[0.0, np.cumsum(x)]
    out = []
    for p, q in ratios:
        p, q = map(_count, (p, q))
        if p < q:
            raise ValueError("infeasible weight cap")
        u, v = divmod(q * len(x), p)
        tail = v * x[u] if v else 0.0
        out.append(float((p * sums[u] + tail) / (q * len(x))))
    return out


def prefix_risks(d):
    """Recompute all 1.10 risks from realized, unclipped losses in O(n log n)."""
    top, rest, result = [], [], []
    total = 0.0
    for i, value in enumerate(_vector(d), 1):
        x = float(value)
        # Min heap for the largest u, max heap for the remaining values.
        if top and x >= top[0]:
            heappush(top, x)
            total += x
        else:
            heappush(rest, -x)
        u, v = divmod(10 * i, 11)
        if len(top) > u:
            y = heappop(top)
            total -= y
            heappush(rest, -y)
        elif len(top) < u:
            y = -heappop(rest)
            total += y
            heappush(top, y)
        result.append((11 * total - v * rest[0]) / (10 * i))
    return np.array(result)


def schedules(d, count=9, gap=5, p=11, q=10):
    """Construct an attaining law when the sorted weights satisfy spacing.

    Returns an array of equiprobable complete schedules. A schedule start
    appears in as many rows as its exact integer inclusion mass requires.
    """
    d = _vector(d)
    count, gap, p, q = map(_count, (count, gap, p, q))
    n = len(d)
    if p < q or gap > n or count > 1 + (n - 1) // gap:
        raise ValueError("infeasible or invalid schedule")
    units = q * n
    # Bound the uncompressed integer grid before allocating any matrices.
    if units * count > 20_000_000 or p > units:
        raise ValueError("offset grid too large or redundant")
    mass = np.zeros(n, dtype=np.int64)
    whole, r = divmod(units, p)
    order = np.argsort(-d, kind="stable")
    mass[order[:whole]] = count * p
    if r:
        mass[order[whole]] = count * r
    step = gcd(units, int(np.gcd.reduce(mass)))
    mass //= step
    periods = units // step
    ends = np.cumsum(mass)
    window = ends[gap - 1 :] - np.r_[0, ends[:-gap]]
    if int(window.max()) > periods:
        raise ValueError("marginal optimum violates spacing")
    ticks = np.arange(periods)[:, None] + periods * np.arange(count)
    result = np.searchsorted(ends, ticks, side="right")
    if (
        result.max() >= n
        or np.any(np.diff(result, axis=1) < gap)
        or not np.array_equal(np.bincount(result.ravel(), minlength=n), mass)
        or abs(float(d[result].mean()) - bounds(d, [(p, q)])[0]) > 1e-12
    ):
        raise ArithmeticError("invalid attaining law")
    return result


@lru_cache(maxsize=1)
def native():
    f = ct.CDLL(str(Path(__file__).resolve().parents[1] / "build" / "tilt.so")).tilt
    p, i = ct.c_void_p, ct.c_int
    f.argtypes = [p, p, p, i, i, p, p]
    f.restype = i
    return f


def protect_tilt(base, target, labels, shared=True):
    base, target = quantize(base), quantize(target)
    n = len(base)
    if (
        base.shape != target.shape
        or not 1 <= n <= 100_000
        or type(shared) is not bool
    ):
        raise ValueError("invalid tilted account")
    y = _native_labels(labels, n)
    steps = np.empty(n, np.int32)
    health = np.empty((n, 2), np.float64)
    status = native()(
        base.ctypes.data,
        target.ctypes.data,
        y.ctypes.data,
        n,
        int(shared),
        steps.ctypes.data,
        health.ctypes.data,
    )
    if status:
        raise ArithmeticError(f"tilted reserve rejected with status {status}")
    if (
        np.min(steps) < 0
        or np.max(steps) > STEPS
        or not np.isfinite(health).all()
        or np.any(health[:, 0] > 0.000099 + 1e-15)
        or np.any(health[steps < STEPS, 1] < 0.000099 - 1e-15)
        or np.any(health[steps == STEPS, 1] != -1)
    ):
        raise ArithmeticError("inconsistent level or charge")
    out = (base * STEPS + (target - base) * steps[:, None, None]) / DEN
    return Guarded(steps, out, health, base, target)
