"""Two distributions of spaced stalls with exactly the same start marginals.

Every row of a schedule matrix has equal mass, including repeated rows.
A None return for the split construction means this particular witness
violates spacing. It is not a statement about all possible joint laws.
"""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, lcm
from operator import index

import numpy as np


@dataclass(frozen=True)
class Risk:
    mean: float
    excess: float
    incidence: float


def _charges(losses, threshold):
    """Align binary64 inputs and the threshold on a common exact grid."""
    values = np.asarray(losses, dtype=np.float64)
    if values.ndim != 1 or not values.size or not np.isfinite(values).all():
        raise ValueError("expected finite per-start losses")
    if not np.isscalar(threshold) or not isfinite(float(threshold)):
        raise ValueError("expected a finite scalar threshold")
    limit = Fraction(1, 10_000) if float(threshold) == 0.0001 else Fraction(float(threshold))
    # Every binary64 denominator divides the largest one. Python integers
    # also handle subnormals and sums far beyond the int64 range.
    pairs = [x.as_integer_ratio() for x in values.tolist()]
    scale = lcm(limit.denominator, max(b for _, b in pairs))
    base = limit.numerator * (scale // limit.denominator)
    ticks = [a * (scale // b) - base for a, b in pairs]
    return np.array(ticks, dtype=object), scale, base


def start_tail(losses, *, threshold=0.0001):
    """Strict above-limit mask and mean positive part. Same convention as price."""
    ticks, scale, _ = _charges(losses, threshold)
    above = ticks > 0
    return above, sum(ticks[above]) / (scale * len(ticks))


def _positive(n):
    if isinstance(n, (bool, np.bool_)) or index(n) < 1:
        raise ValueError("expected a positive integer")
    return index(n)


def _systematic(ids, count):
    """Draw a row uniformly. Each start receives exactly count tickets."""
    m = len(ids)
    slots = np.arange(m)[:, None] + m * np.arange(count)[None, :]
    return ids[slots // count]


def _valid(rows, ids, count, gap):
    if rows.shape != (len(ids), count) or np.any(np.diff(rows, axis=1) < gap):
        return False
    hist = np.bincount(rows.ravel(), minlength=int(ids[-1]) + 1)
    return bool(np.all(hist[ids] == count) and hist.sum() == count * len(ids))


def construct(losses, retained, *, count=9, gap=5, threshold=0.0001):
    """Return time-sorted retained IDs, the time rule and optional split rule.

    Losses are per start, indexed by time, in half-Brier units. The split
    criterion is strict, with the same threshold convention as price.
    Equal losses at the retention cutoff favor earlier IDs.
    """
    m, count, gap = map(_positive, (retained, count, gap))
    x = np.asarray(losses)
    if (
        x.ndim != 1
        or x.dtype.kind not in "fiu"
        or np.ma.is_masked(losses)
        or not count <= m <= len(x)
        or not np.isfinite(x).all()
        or np.any(x > 1)
        or np.any(x < -1)
    ):
        raise ValueError("invalid losses, support size or threshold")
    x = x.astype(np.float64, copy=False)
    ids = np.sort(np.argsort(-x, kind="stable")[:m])
    chronological = _systematic(ids, count)
    if not _valid(chronological, ids, count, gap):
        raise ValueError("the chronological construction violates the requested spacing")
    above, _ = start_tail(x[ids], threshold=threshold)
    groups = (ids[above], ids[~above])
    split = np.concatenate([_systematic(g, count) for g in groups if len(g)])
    if not _valid(split, ids, count, gap):
        split = None
    return ids, chronological, split


def price(losses, rows, *, threshold=0.0001):
    """Measure the mean, expected excess over a limit and chance of breach.

    The default, including an explicit 0.0001, means exactly 1/10,000.
    Other scalar thresholds use the exact value of their binary64 conversion.
    Losses always use their stored binary64 values. Only the final ratios
    are rounded, so even a positive overrun too small to display counts.
    """
    ticks, scale, base = _charges(losses, threshold)
    selected = ticks[rows]
    if selected.ndim != 2 or not selected.size:
        raise ValueError("missing schedule")
    delta = selected.sum(axis=1, dtype=object)
    breached = delta > 0
    denominator = selected.size * scale
    return Risk(
        (sum(delta) + selected.size * base) / denominator,
        sum(delta[breached]) / denominator,
        np.count_nonzero(breached) / len(delta),
    )
