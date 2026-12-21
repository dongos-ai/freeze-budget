"""Exact minimum breach probability on October 4, using only Python integers.

The lottery and a matching linear price are checked without the basis used
to discover them. A separate meet-in-the-middle calculation tests every
single expensive member against an enlarged choice of eight companions.
"""

import argparse
from bisect import bisect_left
from collections import Counter
from datetime import timedelta
from fractions import Fraction
import gzip
import json
from itertools import combinations, pairwise
from math import lcm
from operator import itemgetter
from pathlib import Path

from verify_fractional import M, K, GAP, ROOT, signed, tapes, records, require
from verify_tilt import CALENDARS

DAY = "2026-10-04"


def packet(path):
    def unique(pairs):
        data = dict(pairs)
        require(len(data) == len(pairs), "duplicate field")
        return data
    with gzip.open(path, "rb") as stream:
        raw = stream.read(1_000_001)
    require(len(raw) <= 1_000_000, "oversized sharp packet")
    data = json.loads(raw, object_pairs_hook=unique)
    require(set(data) == {"date", "scale", "b", "prices", "rows"} and data["date"] == DAY,
            "certificate fields")
    return data


def primal(data, x):
    d = data["scale"]
    require(type(d) is int and d > 0, "scale")
    total = failures = excess = 0
    counts = Counter()
    last = []
    for mass, *ids in data["rows"]:
        require(type(mass) is int and mass > 0 and len(ids) == K and
                all(type(i) is int and i in x for i in ids) and
                all(b-a >= GAP for a,b in pairwise(ids)) and last < ids, "invalid ticket")
        last = ids
        total += mass
        for i in ids:
            counts[i] += mass
        charge = sum(x[i] for i in ids)
        if charge > 0:
            failures += mass
            excess += charge * mass
    require(total == M*d and set(counts) == set(x) and set(counts.values()) == {K*d},
            "wrong mass or nonuniform inclusion")
    b = Fraction(failures,d)
    require(str(b) == data["b"], "wrong attained objective")
    return b, Fraction(excess, K*total)


def halves(positions, cost, penalty):
    """Index four-element choices by actual time. Compress indices, never prices."""
    groups = []
    for i, j, k, m in combinations(range(len(positions)), 4):
        if (positions[j]-positions[i] >= GAP and positions[k]-positions[j] >= GAP
                and positions[m]-positions[k] >= GAP):
            groups.append((penalty[i]+penalty[j]+penalty[k]+penalty[m],
                           cost[i]+cost[j]+cost[k]+cost[m], i, m))
    groups.sort(key=itemgetter(0))
    return groups


def violation(groups, positions, charge, price):
    """Is any eligible set safe (total charge <=0) with *positive* total price?

    Sweep left halves in descending penalty. Right halves enter once, as
    soon as the two penalties sum to strictly less than the anchor price.
    A Fenwick tree indexed by reversed first position returns the minimum
    cost over suffixes. Requiring first R >= last L + GAP keeps the halves
    disjoint and includes each chronological 4+4 split exactly once.
    """
    n = len(positions)
    tree = [None] * (n+1)
    suffix = [n-bisect_left(positions, t+GAP) for t in positions]
    right = 0
    for penalty, loss, _, end in reversed(groups):
        limit = price - penalty
        if limit <= 0 or suffix[end] < 4:
            continue
        while right < len(groups) and groups[right][0] < limit:
            _, candidate, first, _ = groups[right]
            right += 1
            pos = n - first
            while pos <= n:
                if tree[pos] is None or candidate < tree[pos]:
                    tree[pos] = candidate
                else:
                    # Every ancestor already includes the previous minimum.
                    break
                pos += pos & -pos
        pos = suffix[end]
        target = -charge - loss
        while pos:
            if tree[pos] is not None and tree[pos] <= target:
                return True
            pos -= pos & -pos
    return False


def price(data, x, t, s):
    """Prices are signed numerators over d. Monetary values share one unit."""
    d = data["scale"]
    w = dict.fromkeys(x, 0)
    prior = -1
    for i, v in data["prices"]:
        require(type(i) is int and prior < i and i in x and type(v) is int and v != 0 and v <= d,
                "price ID or cap")
        w[i] = v
        prior = i
    require(t > 0 and s > 0, "auxiliary price scale")
    for i, value in x.items():
        y = max(0, value-8*t) - max(0, -value-t)
        require((w[i] > 0) == (value>8*t) and (w[i] < 0) == (value < -t),
                "price support")
        require(w[i]*s <= d*(y+t), "multi-anchor domination")
    # A safe set with h>=2 positive entries satisfies sum y <= -9(h-1)t.
    # Therefore sum w <= 0 there. A row with no positive entries is trivial.
    hot = [i for i in x if w[i] > 0]
    cold = sorted(i for i in x if w[i] < 0)
    zeros = sorted(x[i] for i in x if w[i] == 0)
    require((len(hot),len(cold)) == (31,72) and len(zeros) >= 8, "unexpected core")
    cheapest = sum(sorted(x.values())[:8])
    active = [i for i in hot if x[i] + cheapest <= 0]
    # Any q zero-price companions can be replaced by the q cheapest, with
    # no spacing conflicts. This can only make a safe violation easier.
    virtual = list(range(-80, 0, 10))
    first = dict(zip(virtual, zeros[:8], strict=True))
    checks = 0
    blocked = {}
    for i in active:
        allow = tuple(c for c in cold if abs(c-i) >= GAP)
        blocked.setdefault(allow, []).append(i)
    for allow, anchors in blocked.items():
        positions = virtual + list(allow)
        costs = [first[j] if j<0 else x[j] for j in positions]
        penalties = [0 if j<0 else -w[j] for j in positions]
        groups = halves(positions, costs, penalties)
        for i in anchors:
            require(not violation(groups, positions, x[i], w[i]), f"unpriced safe row with {i}")
            checks += 1
        del groups
    return Fraction(sum(w.values()),d), checks


def verify(root=ROOT, *, source=None):
    start,length,_ = CALENDARS["tilt"]
    days = [(start+timedelta(days=i)).isoformat() for i in range(length)]
    _, values = tapes(root/"placement/tilt.npz",days)
    ticks, denominator = signed(values[days.index(DAY)])
    old = next(r for r in records(root/"breach/daily.csv") if r["date"] == DAY)
    row = next(r for r in records(root/"fractional/daily.csv") if r["date"] == DAY)
    t,s = Fraction(old["price"]), Fraction(row["cutoff"])
    unit = lcm(denominator, t.denominator, s.denominator)
    x = {i:v*(unit//denominator) for i,v in ticks.items()}
    data = packet(source or root/"fractional/sharp_four.json.gz")
    b, excess = primal(data, x)
    lower, checks = price(data, x, int(t*unit), int(s*unit))
    require(lower == b and Fraction(row["lower"]) <= b < Fraction(row["upper"]),
            "nonmatching optimum")
    return dict(b=str(b), probability=str(b/M), overrun=str(excess/unit),
                conditional=str(excess/unit*M/b), rows=len(data["rows"]), priced=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--packet", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.root, source=args.packet), indent=2))
