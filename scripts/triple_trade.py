"""Refine three legal tickets with fixed anchors and identical companion counts.

The first row is searched by subsets of its 24 possible companions. Once
it is fixed the remaining row pair is an interval graph coloring problem.
A bounded search may fail on a feasible input. Every returned partition
can be checked directly, without relying on the search.
"""

from bisect import bisect_left
from itertools import chain, pairwise
from random import Random
from operator import index

from scripts.joint_certificate import K, GAP


def _options(parts):
    """One of the alternating colors in each component belongs to the first row."""
    rows = [(0, 0, 0)]
    for opts in parts:
        rows = [
            (k + n, value + v, bits | b)
            for k, value, bits in rows
            for n, v, b in opts
            if k + n <= K
        ]
    return rows


def fill(cost, a, b, pool, limit=0):
    """Find a feasible partition of a pair, including anchors a and b.

    Consecutive starts at distance < GAP must be opposite colors.
    A conflict skipping a vertex would form a triangle, so testing all
    consecutive triples for that obstruction is sufficient.
    """
    if len(pool) != 2 * (K - 1):
        raise ValueError("wrong pair size")
    limit = index(limit)
    ids = tuple(map(index, (a, b, *pool)))
    if min(ids) < 0:
        raise ValueError("negative start")
    cost = {i: index(cost[i]) for i in ids}
    positions = sorted(range(2 * K), key=ids.__getitem__)
    parts = []
    group = []
    for j, i in enumerate(positions):
        if j >= 2 and ids[i] - ids[positions[j - 2]] < GAP:
            return None
        if not group or ids[i] - ids[group[-1]] >= GAP:
            group = []
            parts.append(group)
        group.append(i)
    choices = []
    for group in parts:
        opts = []
        for parity in (0, 1):
            subset = group[parity::2]
            if (0 in group and 0 not in subset) or 1 in subset:
                continue
            opts.append(
                (len(subset), sum(cost[ids[j]] for j in subset), sum(1 << j for j in subset))
            )
        if not opts:
            return None
        choices.append(opts)

    target = sum(cost[i] for i in ids)
    if target > 2 * limit:
        return None
    mid = len(choices) // 2
    table = {}
    for n, value, bits in _options(choices[mid:]):
        table.setdefault(n, []).append((value, bits))
    for values in table.values():
        values.sort()
    for n, value, bits in _options(choices[:mid]):
        options = table.get(K - n, [])
        j = bisect_left(options, (target - limit - value,))
        if j >= len(options) or value + options[j][0] > limit:
            continue
        take = bits | options[j][1]
        return tuple(ids[i] for i in range(2 * K) if take >> i & 1), tuple(
            ids[i] for i in range(2 * K) if not (take >> i & 1)
        )
    return None


def _subsets(cost, pool, offset):
    # Each half is already sorted. Check the cross-boundary gap after the join.
    rows = [(0, 0, 0, -GAP)]
    for j, v in enumerate(pool, offset):
        rows += [
            (k + 1, value + cost[v], bits | (1 << j), v)
            for k, value, bits, last in rows
            if k < K - 1 and v - last >= GAP
        ]
    return rows


def repartition(cost, rows, limit=0, *, budget=80):
    """Try up to budget two-row completions, or all when budget is None."""
    if len(rows) != 3 or any(len(row) != K for row in rows):
        raise ValueError("three fixed-size tickets required")
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("invalid search budget")
    rows = [tuple(map(index, row)) for row in rows]
    if any(min(row) < 0 or any(b - a < GAP for a, b in pairwise(sorted(row))) for row in rows):
        raise ValueError("invalid start or spacing")
    limit = index(limit)
    cost = {i: index(cost[i]) for row in rows for i in row}
    order = sorted(range(3), key=lambda i: cost[rows[i][0]], reverse=True)
    a, b, c = (rows[i][0] for i in order)
    pool = sorted(chain.from_iterable(row[1:] for row in rows))
    total = sum(cost[i] for row in rows for i in row)
    if total > 3 * limit:
        return None
    mid = len(pool) // 2
    left = _subsets(cost, pool[:mid], 0)
    right = [[] for _ in range(K)]
    for n, amount, bits, last in _subsets(cost, pool[mid:], mid):
        right[n].append((amount, bits))
    for entries in right:
        entries.sort()
    seen = set()
    for n, v, bits, _ in left:
        lookup = right[K - 1 - n]
        lo = bisect_left(lookup, (total - 2 * limit - cost[a] - v,))
        hi = bisect_left(lookup, (limit - cost[a] - v + 1,))
        for j in range(lo, hi):
            mask = bits | lookup[j][1]
            first = tuple(x for i, x in enumerate(pool) if mask >> i & 1)
            if first in seen or any(abs(a - x) < GAP for x in first):
                continue
            if any(y - x < GAP for x, y in pairwise(first)):
                continue
            if budget is not None and len(seen) >= budget:
                return None
            seen.add(first)
            rest = [x for i, x in enumerate(pool) if not (mask >> i & 1)]
            pair = fill(cost, b, c, rest, limit)
            if pair:
                result = [None] * 3
                for i, row in zip(order, ((a, *first), *pair), strict=True):
                    result[i] = row
                return result
    return None


def finish(cost, initial, *, draws=120):
    """Retire the largest positive rows with pairs of negative rows."""
    if type(draws) is not int or draws < 0:
        raise ValueError("invalid donor draw count")
    rng = Random(73)
    rows = list(initial)
    if not rows:
        return rows
    sums = [sum(cost[i] for i in r) for r in rows]
    for _ in range(len(rows)):
        i = max(range(len(rows)), key=sums.__getitem__)
        if sums[i] <= 0:
            return rows
        donors = sorted((j for j, v in enumerate(sums) if v < 0), key=sums.__getitem__)
        if len(donors) < 2:
            return None
        done = False
        # Schedules with similar slack can have almost identical companions.
        # Draw pairs from the whole negative pool. Each success retires
        # one more positive row. This is only a search, not a lower bound.
        for _ in range(draws):
            j, k = rng.sample(donors, 2)
            if sums[i] + sums[j] + sums[k] > 0:
                continue
            offer = repartition(cost, [rows[i], rows[j], rows[k]], 0)
            if offer:
                for idx, r in zip((i, j, k), offer, strict=True):
                    rows[idx] = r
                    sums[idx] = sum(cost[v] for v in r)
                done = True
                break
        if not done:
            return None
    return None if any(x > 0 for x in sums) else rows
