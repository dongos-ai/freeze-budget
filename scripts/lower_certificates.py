"""Search for a sharp minimum over lotteries with prescribed start marginals.

Each retained ID must occur on K of M equally likely tickets. The companion
bound applies to arbitrary laws with these marginals. A matching finite law
proves the optimum over that larger class. None means only that this search
did not find a certificate. See docs/LOWER.md.
"""

from bisect import bisect_right
from dataclasses import dataclass
from heapq import heapify, heappop, heappush
from itertools import combinations
from math import lcm

from scripts.joint_certificate import GAP, K, bounds, inspect, systematic


def _bound(ticks, ranked):
    if not ranked or any(type(x) is not int for x in ticks):
        raise ValueError("expected signed integer ticks and nonempty support")
    if any(type(i) is not int or not 0 <= i < len(ticks) for i in ranked):
        raise ValueError("invalid start ID")
    if list(ranked) != sorted(set(ranked), key=lambda i: (-ticks[i], i)):
        raise ValueError("rank by descending ticks with chronological ties")
    return bounds(ticks, ranked, K)


def _forced(ticks, ranked):
    """Cheapest legal ticket containing the largest start, by interval DP."""
    top = ranked[0]
    unconstrained = sorted([top, *ranked[-(K - 1) :]])
    if len(ranked) >= K and all(b - a >= GAP for a, b in zip(unconstrained, unconstrained[1:])):
        return sum(ticks[i] for i in unconstrained), tuple(unconstrained)
    ids = sorted(i for i in ranked if abs(i - top) >= GAP)
    # previous[j] is the cheapest choice of one fewer companion among
    # ids[:j]. Skipping the newest id and taking it exhaust the alternatives.
    cut = [bisect_right(ids, i - GAP) for i in ids]
    previous = [(ticks[top], (top,))] * (len(ids) + 1)
    for _ in range(K - 1):
        current = [None]
        for i, stop in zip(ids, cut, strict=True):
            best = current[-1]
            prior = previous[stop]
            if prior and (not best or prior[0] + ticks[i] < best[0]):
                best = prior[0] + ticks[i], prior[1] + (i,)
            current.append(best)
        previous = current
    return previous[-1]


def single_bound(ticks, ranked):
    """Forced top-ID contribution, or zero if no legal ticket contains it."""
    _bound(ticks, ranked)
    forced = _forced(ticks, ranked)
    return max(0, forced[0]) if forced else 0


@dataclass(frozen=True)
class _Proof:
    value: int
    h: int
    forced: tuple[int, ...] = ()
    exchange: tuple[int, ...] = ()
    dual: tuple[dict[int, int], int, int] | None = None


def _covers(cheap, y, weak, second):
    """Check a sufficient condition for the two extra dual prices.

    A ticket short of the required number of expensive companions must
    contain at least K-2 or K-1 cheap ones. Sort these by increasing -y.
    For each tested prefix, earliest-first packing gives the largest
    number that fit in one ticket. Buy any remaining places at the next
    lowest costs, even if those starts cannot legally occur together.
    """

    def covered(k, price, n, capacity):
        need = max(0, k - capacity)
        if n + need > len(cheap):
            return True
        return -sum(y[i] for i in cheap[n : n + need]) >= price

    for n in range(min(len(cheap), 2 * K) + 1):
        capacity = 0
        last = -GAP
        for i in sorted(cheap[:n]):
            if i - last >= GAP:
                last = i
                capacity += 1
        if covered(K - 2, y[weak], n, capacity) and covered(K - 1, y[second], n, capacity):
            return True
    return False


def _target(ticks, ranked):
    low, _, h = _bound(ticks, ranked)
    result = _Proof(low, h)
    forced = _forced(ticks, ranked)
    if forced and forced[0] > low:
        result = _Proof(forced[0], 1, forced=forced[1])

    # Try exchanging the two least useful cold starts for two just
    # outside the cold group. These rank windows limit search only.
    cut = len(ranked) - (K - 1) * h
    if h < 2 or cut - h < 2:
        return result
    weak, second = ranked[h - 1], ranked[h - 2]
    t = -ticks[ranked[cut + 2]]
    if t <= 0:
        return result
    base = {i: ticks[i] - (K - 1) * t for i in ranked[:h]}
    base.update((i, min(0, ticks[i] + t)) for i in ranked[h:])
    for a, b in combinations(ranked[max(h, cut - GAP + 1) : cut], 2):
        p = t + ticks[a]
        value = low + ticks[a] + ticks[b] - ticks[ranked[cut]] - ticks[ranked[cut + 1]]
        if value <= result.value or p <= 0 or 3 * p > K * t:
            continue
        trial = base.copy()
        trial[weak] += 2 * p
        trial[second] += p
        trial[b] -= ticks[a] - ticks[b]
        cheap = [i for i in ranked[h:] if t + ticks[i] - trial[i] < p]
        for shared in ranked[cut + 2 : cut + 2 + 2 * K]:
            # Discount one contested low so its slack pays for one bonus.
            # Among the other cheap IDs, -y is nondecreasing in rank.
            if not _covers([i for i in cheap if i != shared], trial, weak, second):
                continue
            trial[shared] -= p
            if sum(trial.values()) != value:
                raise ArithmeticError("incorrect exchange objective")
            result = _Proof(value, h, exchange=(a, b), dual=(trial, t, p))
            break
    return result


def prices(ticks, ranked):
    """Return (y, t, p) for a strictly stronger two-start dual, else None.

    On a ticket without a high, every price is nonpositive. With m highs,
    sum(ticks-y) equals K*(m-1)*t plus companion slacks t+ticks-y minus
    at most 3*p in bonuses. Thus m >= 2 is safe. With exactly one high,
    only the weakest two have bonuses, respectively 2*p and p. Enough
    companions paying at least p cover that bonus. Otherwise _covers
    ensures sum(y) <= 0. In all cases sum(y) <= max(0, sum(ticks)).
    """
    return _target(ticks, ranked).dual


def lower_bound(ticks, ranked):
    """Return an integer lower bound in units 1 / (len(ranked) * tick scale).

    ticks are signed around the exact threshold, as in joint_certificate.
    ranked lists only the IDs with nonzero marginal probability.
    """
    return _target(ticks, ranked).value


def _fits(i, row, replacing=None):
    return all(abs(i - j) >= GAP for j in row if j != replacing)


def _take(pool, row, start):
    """Take the preferred compatible ID, deferring any forced clash to repair."""
    for j in range(start, -1, -1):
        if _fits(pool[j], row):
            return pool.pop(j)
    for j in range(start + 1, len(pool)):
        if _fits(pool[j], row):
            return pool.pop(j)
    return pool.pop()


def _repair(rows, cost, fixed=0, *, defer=False):
    """Exchange movable starts until every row is legal with sum <= 0.

    A spacing swap removes at least one clash and introduces none. A cost
    swap decreases a positive sum without making a donor positive. These
    are sufficient moves only. The caller checks the whole lottery again.
    """
    loads = [sum(cost[x] for x in row) for row in rows]

    def swap(i, j, a, b):
        x, y = rows[i][a], rows[j][b]
        rows[i][a], rows[j][b] = y, x
        loads[i] -= cost[x] - cost[y]
        loads[j] += cost[x] - cost[y]

    for i, row in enumerate(rows):
        for a in range(fixed, K):
            x = row[a]
            if _fits(x, row, x):
                continue
            # A swap may change the sign of a row. Prefer exchanges that
            # leave both rows solvent before attempting the cost pass.
            best = None
            for j, other in enumerate(rows):
                if j == i or not all(abs(x - z) >= GAP for z in other[:fixed]):
                    continue
                for b in range(fixed, K):
                    y = other[b]
                    delta = cost[x] - cost[y]
                    debt = max(0, loads[i] - delta) + max(0, loads[j] + delta)
                    if best and debt >= best[0]:
                        continue
                    if _fits(x, other, y) and _fits(y, row, x):
                        best = debt, j, b
                if best and best[0] == 0:
                    break
            if best is None:
                return False
            swap(i, best[1], a, best[2])

    for i in sorted(range(len(rows)), key=loads.__getitem__, reverse=True):
        row = rows[i]
        for _ in range(2 * K):
            if loads[i] <= 0:
                break
            best = None
            for j in sorted(range(len(rows)), key=loads.__getitem__):
                if loads[j] >= 0:
                    break
                for a in range(fixed, K):
                    x = row[a]
                    for b in range(fixed, K):
                        y = rows[j][b]
                        delta = cost[x] - cost[y]
                        if not 0 < delta <= -loads[j] or (best and delta <= best[0]):
                            continue
                        if _fits(x, rows[j], y) and _fits(y, row, x):
                            best = delta, j, a, b
                if best and best[0] >= loads[i]:
                    break
            if best is None:
                if defer:
                    break
                return False
            swap(i, *best[1:])
        if loads[i] > 0 and not defer:
            return False
    return all(value <= 0 for value in loads)


def _balance(cost, anchors, pool, fixed=0, *, passes=1):
    """Alternative deal ordered by remaining balance per slot.

    In the high block allocate costly companions to rows with the most
    credit. In the residual block allocate the cheapest to those with the
    most debt. Count a locked anchor in the divisor to damp the last step.
    """
    direction = -1 if fixed else 1
    scale = lcm(*range(1, K + 1))
    rows = [[x] for x in anchors]

    def priority(j, value):
        slots = K - len(rows[j]) + fixed
        return -direction * value * (scale // slots), value, j

    heap = [priority(j, cost[x]) for j, x in enumerate(anchors)]
    heapify(heap)
    for x in sorted(pool, key=lambda i: direction * cost[i]):
        skipped = []
        while heap and not _fits(x, rows[heap[0][2]]):
            skipped.append(heappop(heap))
        _, load, j = heappop(heap) if heap else skipped.pop(0)
        for entry in skipped:
            heappush(heap, entry)
        rows[j].append(x)
        if len(rows[j]) < K:
            heappush(heap, priority(j, load + cost[x]))
    # The frequency search can revisit a row after its neighbors have
    # traded. The original expected-overrun construction takes one pass.
    for _ in range(passes):
        if _repair(rows, cost, fixed, defer=passes > 1):
            return rows
    return None


def _extremes(ticks, ranked, h):
    # For equality every high start gets K-1 cold companions. Give the
    # smallest high starts the least negative compatible companions first.
    pool = list(reversed(ranked[len(ranked) - (K - 1) * h :]))
    rows = []
    for x in reversed(ranked[:h]):
        row = [x]
        while len(row) < K:
            row.append(_take(pool, row, len(pool) - 1))
        rows.append(row)
    # These rows must be nonnegative in the original units. Lock the high ID.
    cost = [-x for x in ticks]
    if not _repair(rows, cost, fixed=1):
        rows = _balance(cost, ranked[:h], ranked[-(K - 1) * h :], fixed=1)
        if rows is None:
            return None
    return [tuple(sorted(row)) for row in rows] * K


def _exchange_rows(ticks, ranked, h, exchange):
    """Give one replacement to each weak high before the ordinary deal."""
    cut = len(ranked) - (K - 1) * h
    pool = list(reversed(ranked[cut + 2 :]))
    locked = []
    for x, extra in zip(reversed(ranked[h - 2 : h]), exchange, strict=True):
        row = [x, extra]
        while len(row) < K:
            row.append(_take(pool, row, len(pool) - 1))
        locked.append(tuple(sorted(row)))
    remaining = [*ranked[: h - 2], *reversed(pool)]
    other = _extremes(ticks, remaining, h - 2)
    return None if other is None else locked * K + other


def _remainder(cost, ids):
    """Pack all remaining starts in rows with nonpositive signed sum."""
    if all(cost[i] <= 0 for i in ids):
        return systematic(sorted(ids))
    pool = sorted(ids, key=lambda i: (cost[i], -i))
    tail = []
    if len(pool) % K:
        # Hold back a small all-nonpositive group for systematic sampling.
        # At least K*GAP starts guarantee separation, even if consecutive.
        keep = len(pool) % K + K * GAP
        stop = bisect_right(pool, 0, key=cost.__getitem__)
        if stop < keep:
            return systematic(sorted(ids))
        tail = pool[stop - keep : stop]
        del pool[stop - keep : stop]
    active = list(reversed(pool))
    rows = []
    while pool:
        # Start with the largest outstanding cost. Prefer a companion
        # covering its share of the remaining balance, conserving scarce
        # low values for the other positive starts.
        row = [pool.pop()]
        total = cost[row[0]]
        while len(row) < K:
            target = -total // (K - len(row))
            pos = bisect_right(pool, target, key=cost.__getitem__) - 1
            x = _take(pool, row, pos)
            row.append(x)
            total += cost[x]
        rows.append(row)
    if not _repair(rows, cost):
        count = len(active) // K
        rows = _balance(cost, active[:count], active[count:])
        if rows is None:
            return None
    return [tuple(sorted(r)) for r in rows] * K + systematic(sorted(tail))


def construct(ticks, ranked):
    """Return M checked equiprobable schedules attaining lower_bound, or None."""
    proof = _target(ticks, ranked)
    h = proof.h
    cut = len(ranked) - (K - 1) * h
    if proof.forced:
        high = [tuple(sorted(proof.forced))] * K
        middle = [i for i in ranked if i not in proof.forced]
    elif proof.exchange:
        high = _exchange_rows(ticks, ranked, h, proof.exchange)
        middle = [i for i in ranked[h : cut + 2] if i not in proof.exchange]
    else:
        high = _extremes(ticks, ranked, h)
        middle = ranked[h:cut]
    if high is None:
        return None
    # For h=0 the signed mean itself can be the active bound. Then every
    # row needs a nonnegative sum, so pack with the opposite sign.
    cost = [-x for x in ticks] if not h and proof.value > 0 else ticks
    rest = _remainder(cost, middle)
    if rest is None:
        return None
    rows = high + rest
    if any(b - a < GAP for r in rows for a, b in zip(r, r[1:])):
        return None
    total = inspect(rows, set(ranked), ticks)
    return rows if total.overrun == K * proof.value else None
