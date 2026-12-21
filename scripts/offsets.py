"""Complete fractional ticket witnesses with exact integer arithmetic.

The caller checks losses before retaining a safe column. Here only spacing,
weights and uniform inclusion are enforced. Residual tickets can be safe too,
so their total mass gives an upper bound until the lottery is rescored.
"""

from bisect import bisect_right
from collections import Counter
from collections.abc import Mapping
from itertools import accumulate, pairwise
from numbers import Integral


def _integer(x, label, minimum=0):
    if isinstance(x, bool) or not isinstance(x, Integral) or x < minimum:
        raise ValueError(f"invalid {label}")
    return int(x)


def _windows(ids, weights, gap):
    """Cardinality and weight of the full conflict window ending at each ID."""
    left = total = 0
    for right, i in enumerate(ids):
        total += weights[i]
        while i - ids[left] >= gap:
            total -= weights[ids[left]]
            left += 1
        yield right - left + 1, total


def pack(residual, mass, k=9, gap=5):
    """Decompose integer marginal counts into tickets of total weight mass.

    Place each ID on an interval of its prescribed length in chronological
    order. Offset u picks the labels at u+j*mass for j=0,...,k-1. Any block
    of conflicting IDs occupies at most one period, so these half-open
    intervals cannot contribute a conflicting pair. Every unit is visited
    once. Only offsets at interval boundaries can change the ticket.
    """
    k = _integer(k, "ticket size", 1)
    gap = _integer(gap, "gap", 1)
    mass = _integer(mass, "period", 1)
    if not isinstance(residual, Mapping):
        raise ValueError("expected residual counts by ID")
    weights = {
        _integer(i, "start ID"): _integer(w, "residual count") for i, w in residual.items()
    }
    ids = sorted(i for i in weights if weights[i])
    if sum(weights.values()) != k * mass:
        raise ValueError("residual total must equal k times the period")
    if any(count > mass for _, count in _windows(ids, weights, gap)):
        raise ValueError("conflicting starts exceed one period")
    ends = list(accumulate(weights[i] for i in ids))
    cuts = sorted({0, mass} | {x % mass for x in ends})
    rows = Counter()
    for u, v in pairwise(cuts):
        row = tuple(ids[bisect_right(ends, u + j * mass)] for j in range(k))
        rows[row] += v - u
    return dict(sorted(rows.items()))


def complete(support, tickets, scale, k=9, gap=5):
    """Return (D, full_counter) with the least D >= scale retaining all counts.

    For M starts, L supplied tickets and start counts c_i, residuals are
    kD-c_i and their period is MD-L. Each conflict window W requires
    (M-k|W|)D >= L-sum(c_i in W). The numerator on the right counts supplied
    rows missing W. If the coefficient is zero, no such row can be retained.
    The bounds suffice by pack(). Multiplicities never require expanding D.
    """
    k = _integer(k, "ticket size", 1)
    gap = _integer(gap, "gap", 1)
    d = _integer(scale, "denominator", 1)
    ids = sorted(_integer(i, "start ID") for i in support)
    m = len(ids)
    if m < k or len(set(ids)) != m:
        raise ValueError("expected at least k distinct support IDs")
    if not isinstance(tickets, Mapping):
        raise ValueError("expected ticket weights")
    counts = dict.fromkeys(ids, 0)
    full = Counter()
    for row, weight in tickets.items():
        if not isinstance(row, tuple) or len(row) != k:
            raise ValueError("expected a sorted k-tuple")
        row = tuple(_integer(i, "start ID") for i in row)
        if any(i not in counts for i in row) or any(b - a < gap for a, b in pairwise(row)):
            raise ValueError("unknown start or invalid ticket spacing")
        weight = _integer(weight, "ticket weight")
        if weight:
            full[row] += weight
            for i in row:
                counts[i] += weight

    supplied = sum(full.values())
    d = max(d, (max(counts.values()) + k - 1) // k)
    for size, used in _windows(ids, counts, gap):
        capacity = m - k * size
        missed = supplied - used
        if capacity < 0 or (capacity == 0 and missed):
            raise ValueError("no uniform completion for this conflict window")
        if capacity:
            d = max(d, (missed + capacity - 1) // capacity)
    period = m * d - supplied
    if period:
        residual = {i: k * d - counts[i] for i in ids}
        full.update(pack(residual, period, k, gap))
    return d, full
