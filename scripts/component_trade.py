"""Find an exact two-ticket improvement with both anchors fixed, using integers."""

from bisect import bisect_left
from operator import index

from scripts.joint_certificate import GAP, K


def _components(ids, costs):
    """Yield cardinality transfer, twice cost transfer and mask for each free block."""
    # A bit identifies a particular occurrence. An ID shared by both rows
    # appears twice in the same connected block and stays split across rows.
    anchors = 1 | (1 << K)
    last = [-GAP, -GAP]
    previous = -GAP
    count = amount = mask = 0
    for pos in sorted(range(2 * K), key=ids.__getitem__):
        i = ids[pos]
        side = int(pos >= K)
        if i - last[side] < GAP:
            raise ValueError("invalid start or spacing in input ticket")
        if i - previous >= GAP:
            if mask and not mask & anchors:
                yield count, amount, mask
            count = amount = mask = 0
        sign = 1 if side == 0 else -1
        count += sign
        amount += 2 * sign * costs[pos]
        mask |= 1 << pos
        previous = last[side] = i
    if not mask & anchors:
        yield count, amount, mask


def _subsets(parts):
    entries = [(0, 0, 0)]
    for size, value, mask in parts:
        entries += [(n + size, v + value, bits | mask) for n, v, bits in entries]
    return entries


def _best(parts, gap):
    """Join complementary counts and find the nearest transfer on either side."""
    middle = len(parts) // 2
    buckets = {}
    for n, amount, bits in _subsets(parts[middle:]):
        buckets.setdefault(n, []).append((amount, bits))
    for options in buckets.values():
        options.sort()

    best, selected = abs(gap), 0
    for n, amount, bits in _subsets(parts[:middle]):
        options = buckets.get(-n)
        if not options:
            continue
        target = gap - amount
        split = bisect_left(options, (target,))
        for j in (split, split - 1):
            if 0 <= j < len(options):
                other, extra = options[j]
                distance = abs(target - other)
                if distance < best:
                    best, selected = distance, bits | extra
                    # A transfer changes the difference by an even integer.
                    if best <= 1:
                        return selected
    return selected


def trade(cost, first, second, gap):
    """Minimize absolute load difference over legal repartitions of two rows.

    The first element of each input stays first in that row. The signed gap
    is the first sum minus the second. Return two tuples only for a strict
    improvement. None says nothing about exchanges involving more rows.
    """
    if len(first) != K or len(second) != K:
        raise ValueError("expected two nine-start tickets")
    ids = tuple(map(index, first)) + tuple(map(index, second))
    if min(ids) < 0:
        raise ValueError("negative start")
    costs = tuple(index(cost[i]) for i in ids)
    gap = index(gap)
    if gap != sum(costs[:K]) - sum(costs[K:]):
        raise ValueError("stale signed difference")
    parts = list(_components(ids, costs))
    chosen = _best(parts, gap)
    if not chosen:
        return None

    rows = ([ids[0]], [ids[K]])
    for pos, i in enumerate(ids):
        if pos not in (0, K):
            side = int(pos >= K) ^ ((chosen >> pos) & 1)
            rows[side].append(i)
    return tuple(rows[0]), tuple(rows[1])
