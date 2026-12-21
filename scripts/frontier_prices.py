"""Exact parametric prices for a cap on the number of breaching schedules.

For each non-forced start i let u_i be M times the probability of using
that start on a breach, in [0,K]. Forced starts have u_i = K. Maximize
the negative-cost contribution of other starts with a total and window
capacities. An attained bound still requires actual schedules.
"""

from dataclasses import dataclass
from fractions import Fraction
from itertools import chain


@dataclass(frozen=True)
class Piece:
    left: Fraction
    right: Fraction
    # Each map gives M times the probability of including i on a breach.
    start: dict
    end: dict
    # Prices have the same units as a tick. Each window spans gap positions.
    total: int
    windows: dict


def _add(row, other, factor):
    """row += factor * other, in place, dropping zeros."""
    for j, a in other.items():
        value = row.get(j, 0) + factor * a
        if value:
            row[j] = value
        else:
            row.pop(j, None)


def basis(cost, constraints, at):
    """Optimal dictionary immediately to the right of at.

    Maximize cost @ u subject to u >= 0 and, for every (a, b, cols),
    sum(u[i] for i in cols) <= a + b*q. Rows have consecutive ones in
    time order up to a common column permutation. The augmented matrix
    is totally unimodular, so every positive pivot has value one.

    Use an infinitesimal rightward step in ratio comparisons. Bland's
    index rule resolves any remaining ties. Exact sparse integer pivots
    keep both a feasible affine solution and a price at each step.
    """
    at = Fraction(at)
    n = len(cost)
    gain = {j: v for j, v in enumerate(cost) if v}
    rows = [{j: 1 for j in cols} for _, _, cols in constraints]
    base = [n + i for i in range(len(rows))]
    rhs = [[a, b] for a, b, _ in constraints]
    if any((a + b * at, b) < (0, 0) for a, b in rhs):
        raise ValueError("initial point outside domain")
    while True:
        entering = min((j for j, g in gain.items() if g > 0), default=None)
        if entering is None:
            break
        candidates = [i for i, row in enumerate(rows) if row.get(entering, 0) > 0]
        if not candidates:
            raise ArithmeticError("unbounded cold contribution")

        def ratio(i):
            if rows[i][entering] != 1:
                raise ArithmeticError("non-unit pivot in interval system")
            a, b = rhs[i]
            return a * at.denominator + b * at.numerator, b, base[i]

        p = min(candidates, key=ratio)
        pivot = rows[p]
        del pivot[entering]
        pivot[base[p]] = 1
        base[p] = entering
        _add(gain, pivot, -gain.pop(entering))
        for i, row in enumerate(rows):
            change = -row.pop(entering, 0)
            if change:
                rhs[i][0] += change * rhs[p][0]
                rhs[i][1] += change * rhs[p][1]
                _add(row, pivot, change)
    soln = {j: tuple(v) for j, v in zip(base, rhs, strict=True) if j < n}
    dual = [-gain.get(n + i, 0) for i in range(len(rows))]
    # Every constraint, including each nonbasic slack, remains feasible
    # until some affine basic variable falls below zero.
    end = min((Fraction(a, -b) for a, b in rhs if b < 0), default=None)
    if end is not None and end <= at:
        raise ArithmeticError("empty price segment")
    return soln, dual, end


def _small(ticks, forced, cold, first, stop, k, gap, size):
    """Price the region where windows can bind. Return None to enlarge the pool."""
    pool = cold[:size]
    n = len(pool)
    cost = [-ticks[i] for i in cold[: n + 1]]
    # The extra variable is an unlimited supply at the best excluded
    # price. It takes no window capacity. An unused extra proves the
    # small solution feasible, while its dual price covers the rest.
    index = {i: j for j, i in enumerate(pool)}
    rows = [(-k * len(forced), k, range(len(cost)))]
    windows = []
    for begin in sorted(chain(pool, forced)):
        group = range(begin, begin + gap)
        count = sum(i in forced for i in group)
        cols = [index[i] for i in group if i in index]
        if (count + len(cols)) * k > first:
            windows.append(begin)
            rows.append((-k * count, 1, cols))
    rows.extend((k, 0, [j]) for j in range(n))
    answer = []
    left = Fraction(first)
    fixed = dict.fromkeys(forced, k)
    while left < stop:
        soln, dual, end = basis(cost, rows, left)
        if soln.get(n, (0, 0)) != (0, 0):
            return None
        right = min(end, stop) if end is not None else stop

        def plan(q):
            result = fixed.copy()
            for j, (a, b) in soln.items():
                u = a + q * b
                if u:
                    result[pool[j]] = u
            return result

        prices = {i: v for i, v in zip(windows, dual[1:]) if v}
        answer.append(Piece(left, right, plan(left), plan(right), dual[0], prices))
        left = right
    return answer


def frontier(ticks, ids, forced, first, k=9, gap=5):
    """Return an exact lower hull, without assuming any joint law attains it."""
    forced = set(forced)
    ids = set(ids)
    h = len(forced)
    stop = k * h
    if not (forced <= ids and k > 1 and gap >= 1 and h <= first < stop):
        raise ValueError("invalid domain or support")
    if any(k * sum(j in forced for j in range(i, i + gap)) > first for i in forced):
        raise ValueError("forced spacing already exceeds cap")
    cold = sorted((i for i in ids - forced if ticks[i] < 0), key=lambda i: (ticks[i], i))
    if len(cold) < stop - h:
        raise ValueError("inadequate negative starts for this construction")
    cut = max(first, min(k * gap, stop))
    size = max(2 * (cut - h), k)
    while True:
        parts = _small(ticks, forced, cold, first, cut, k, gap, size)
        if parts is not None:
            break
        size *= 2
    # At q >= k*gap every window is redundant. The next cheapest start
    # gives both the marginal cost and the price for the total capacity.
    for a in range(cut, stop):
        i = cold[a - h]
        u = dict.fromkeys([*forced, *cold[: a - h]], k)
        parts.append(Piece(Fraction(a), Fraction(a + 1), u, {**u, i: k}, -ticks[i], {}))
    # At ties and degenerate pivots there can be several optimal incidence
    # vectors and identical supporting lines. Retain true slope changes only.
    result = []
    for p in parts:
        if result:
            prev = result[-1]
            before = k * prev.total + sum(prev.windows.values())
            after = k * p.total + sum(p.windows.values())
            if after > before:
                raise ArithmeticError("nonconvex minimum")
            if after == before:
                result[-1] = Piece(prev.left, p.right, prev.start, p.end, p.total, p.windows)
                continue
        result.append(p)
    return result
