"""Extremal start weights under two-sided inclusion bounds and a refresh gap."""

from operator import index

import numpy as np


def _integer(value):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError("expected integer percentages, count and gap")
    try:
        return index(value)
    except TypeError as exc:
        raise ValueError("expected integer percentages, count and gap") from exc


def extreme(x, low, high, *, count=9, gap=5):
    """Maximize w @ x, where w[i] = P(start i is selected) / count.

    Both limits are integer percentages of uniform weight 1/N. For a common
    timing law, pass the per-start difference between the policies. Pass its
    negative to find minimizing weights. Earlier starts win exact ties.

    The sorted optimum over the box is sharp if its integer inclusion masses
    admit systematic sampling with the requested spacing. A failed certificate
    raises ValueError even when a different feasible allocation might exist.
    Only the returned normalized weights use floating-point division.

    Supports 1 to 1,000,000 real finite values, gap in [1,N], and percentages
    0 <= low <= 100 <= high <= 100*N. Time O(N log N), space O(N).
    """
    low, high, count, gap = map(_integer, (low, high, count, gap))
    values = np.asarray(x)
    if (
        values.ndim != 1
        or not 1 <= values.size <= 1_000_000
        or values.dtype.kind not in "biuf"
        or not np.isfinite(values).all()
    ):
        raise ValueError("expected a finite real vector with 1 to 1,000,000 entries")
    n = len(values)
    denominator = 100 * n
    if not 0 <= low <= 100 <= high <= denominator:
        raise ValueError("invalid relative inclusion bounds")
    if not 1 <= gap <= n or not 1 <= count <= 1 + (n - 1) // gap:
        raise ValueError("invalid or infeasible schedule")

    # In 1/(100*N) units, start at the floor. Moving any remaining mass
    # from a lower score to a higher one with slack improves the objective.
    if low == 100 or high == 100:
        ticks = np.full(n, 100, dtype=np.int64)
    else:
        ticks = np.full(n, low, dtype=np.int64)
        full, extra = divmod((100 - low) * n, high - low)
        # Reverse twice for stable descending order without negating unsigned
        # integers or converting large integral scores to inexact floats.
        order = n - 1 - np.argsort(values[::-1], kind="stable")[::-1]
        ticks[order[:full]] = high
        if extra:
            ticks[order[full]] += extra

    # Lay consecutive half-open intervals of length count*ticks[i] in time
    # order. Pick a uniform integer offset in [0, denominator) and repeat it
    # every denominator ticks. Each run of 'gap' consecutive starts must
    # contain at most one ticket. The full sum is <= 100*N^2 <= 10^14.
    end = np.empty(n + 1, dtype=np.int64)
    end[0] = 0
    np.cumsum(count * ticks, out=end[1:])
    if ticks.min() < low or ticks.max() > high or end[-1] != count * denominator:
        raise ArithmeticError("invalid inclusion masses")
    if np.any(end[gap:] - end[:-gap] > denominator):
        raise ValueError("sorted optimum fails the spacing certificate")
    return ticks / denominator
