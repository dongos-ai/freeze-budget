"""Balance high starts by trading sets of companions in pairs of schedules.

A failed trade or an exhausted pass is a search failure only. The only
certificate is the returned list of schedules, checked independently.
"""

from functools import lru_cache
from random import Random
from heapq import heapify, heappop, heappush
from itertools import pairwise
from math import lcm

from scripts.joint_certificate import GAP, K
from scripts.component_trade import trade
from scripts.triple_trade import finish


def legal(row):
    return all(b - a >= GAP for a, b in pairwise(sorted(row)))


def deal(cost, anchors, pool):
    """Give the lowest costs to the largest remaining debt per slot, with damping."""
    if len(pool) != len(anchors) * (K - 1):
        raise ValueError("one anchor and eight companions per row")
    # Measure remaining debt relative to padding each open slot with
    # the least helpful companion. One extra slot damps the last few
    # choices. A common multiple keeps comparisons exact.
    base = max((cost[i] for i in pool), default=0)
    unit = lcm(*range(2, K + 1))

    def priority(value, slots, j):
        return (-(value + base * slots) * (unit // (slots + 1)), value, j)

    rows = [[a] for a in anchors]
    queue = [priority(cost[i], K - 1, j) for j, i in enumerate(anchors)]
    heapify(queue)
    for v in sorted(pool, key=cost.__getitem__):
        deferred = []
        while queue and any(abs(v - w) < GAP for w in rows[queue[0][-1]]):
            deferred.append(heappop(queue))
        if queue:
            _, s, j = heappop(queue)
        else:
            _, s, j = deferred.pop(0)
        for item in deferred:
            heappush(queue, item)
        rows[j].append(v)
        if len(rows[j]) < K:
            s += cost[v]
            heappush(queue, priority(s, K - len(rows[j]), j))
    # A last item can be forced into the sole remaining slot. Restore
    # spacing without moving either anchor, trading with a legal donor.
    for j, r in enumerate(rows):
        if legal(r):
            continue
        for a in range(1, K):
            if all(i == a or abs(r[a] - v) >= GAP for i, v in enumerate(r)):
                continue
            fixed = False
            for i, other in enumerate(rows):
                if i == j or not legal(other):
                    continue
                for b in range(1, K):
                    x, y = r[a], other[b]
                    if all(t == b or abs(x - v) >= GAP for t, v in enumerate(other)) and all(
                        t == a or abs(y - v) >= GAP for t, v in enumerate(r)
                    ):
                        r[a], other[b] = y, x
                        fixed = True
                        break
                if fixed:
                    break
            if not fixed:
                return None
    return [tuple(r) for r in rows]


def _extreme(cost, initial, width):
    rows = list(initial)
    loads = [sum(cost[v] for v in row) for row in rows]
    if sum(loads) >= 0:
        # A zero-sum safe block would require equality on every ticket.
        # The input tapes exclude equality by the denominator argument.
        return rows if not any(loads) else None
    debt, credit = [], []

    def insert(j):
        value = loads[j]
        if value > 0:
            heappush(debt, (-value, j))
        elif value < 0:
            heappush(credit, (value, j))

    for j in range(len(rows)):
        insert(j)
    # Every trade strictly reduces the sum of squared row totals. Limit
    # attempts to keep the search bounded even for pathological inputs.
    deferred = []
    failures = 0
    for _ in range(len(rows) * 6):
        if not debt:
            return None if deferred else rows
        _, i = heappop(debt)
        held = []
        ok = False
        seen = set()
        while credit and len(seen) < width:
            value, j = heappop(credit)
            partner = tuple(sorted(rows[j]))
            if partner in seen:
                held.append((value, j))
                continue
            seen.add(partner)
            pair = trade(cost, rows[i], rows[j], loads[i] - value)
            if pair is not None:
                rows[i], rows[j] = pair
                for t in (i, j):
                    loads[t] = sum(cost[v] for v in rows[t])
                    insert(t)
                ok = True
                break
            held.append((value, j))
        for item in held:
            heappush(credit, item)
        if ok:
            # Some rows have no compatible exchange with any of the most
            # solvent donors. A different trade changes the donor pool.
            for index in deferred:
                insert(index)
            deferred.clear()
        else:
            failures += 1
            if failures > 100:
                return None
            deferred.append(i)
    return None if debt or deferred else rows


def _sweeps(cost, initial, rounds, *, triples=False):
    """Allow donors to meet other donors, and debtors to meet other debtors.

    If the richest donor cannot help one of the most expensive schedules,
    a less extreme schedule may contain a compatible set of companions.
    Each pass chooses disjoint pairs. Ordering changes exploration only.
    """
    rng = Random(101)
    rows = [(row[0], *sorted(row[1:])) for row in initial]
    loads = [sum(cost[i] for i in row) for row in rows]
    if sum(loads) >= 0:
        return None

    @lru_cache(8192)
    def pair(a, b, gap):
        return trade(cost, a, b, gap)

    def move(i, j):
        if loads[i] <= loads[j]:
            return
        offer = pair(rows[i], rows[j], loads[i] - loads[j])
        if offer is not None:
            for k, r in zip((i, j), offer, strict=True):
                rows[k] = (r[0], *sorted(r[1:]))
                loads[k] = sum(cost[v] for v in r)

    for turn in range(rounds):
        debt = [i for i, x in enumerate(loads) if x > 0]
        credit = [i for i, x in enumerate(loads) if x < 0]
        if not debt:
            return rows
        rng.shuffle(credit)
        rng.shuffle(debt)
        if turn % 3 != 1:
            credit.sort(key=loads.__getitem__)
            debt.sort(key=loads.__getitem__, reverse=True)
        if turn % 4 == 3:
            # Reshuffle both signs together. An unmatched last row sits out.
            allids = debt + credit
            rng.shuffle(allids)
            for i, j in zip(allids[::2], allids[1::2]):
                if loads[i] < loads[j]:
                    i, j = j, i
                move(i, j)
        else:
            for i, j in zip(debt, credit):
                move(i, j)
    if any(x > 0 for x in loads):
        return finish(cost, rows) if triples else None
    return rows


def balanced(cost, anchors, pool, *, width=24, rounds=80):
    """Return a verified partition or None if both bounded searches fail."""
    rows = deal(cost, anchors, pool)
    if rows is None:
        return None
    result = _extreme(cost, rows, width)
    if result is None:
        result = _sweeps(cost, rows, rounds, triples=True)
    if result is None:
        return None
    if any(not legal(row) or sum(cost[v] for v in row) > 0 for row in result):
        raise ArithmeticError("unsafe companion assignment")
    return result
