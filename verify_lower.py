"""Prove the recorded schedule costs against exact lower bounds, using only Python.

This script never calls the schedule search. It replays the deposited
nine-stall tickets and compares their aggregate positive part to an
independent integer bound on the same calendar and exact decimal cap.
"""

import argparse
from bisect import bisect_right
import csv
import gzip
from itertools import accumulate, pairwise
from pathlib import Path
from statistics import fmean

from verify_dependence import SCALE, _charge, cell, compare
from verify_placement import ROOT, inputs, rank, tapes
from verify_reserve import require, records, read_json

K, M, GAP = 9, 3270, 5
FIELDS = ("date", "lower", "feasible", "chronological", "upper", "exact", "breaches")
COLUMNS = ("date", "ticket", *(f"start_{i}" for i in range(K)))


def endpoints(ordered, k=K):
    """The top h starts have at most (k-1)h other places per unit mass.

    Positive part is at least zero and at least the signed mean. Fill the companion
    places with the most negative starts. Positive companions never help.
    Both bounds are in units of the sum, before division by support size.
    """
    require(k > 0 and len(ordered) >= k and all(a >= b for a, b in pairwise(ordered)), "rank")
    negative = list(accumulate((min(0, v) for v in reversed(ordered)), initial=0))
    positive = list(accumulate((v for v in ordered if v > 0), initial=0))
    best = max(pos + negative[min((k - 1) * h, len(ordered))] for h, pos in enumerate(positive))
    return max(best, sum(ordered)), positive[-1]


def forced(ticks, top, k=K, gap=GAP):
    """Least positive part on any row forced to contain the top start.

    Each stage stores only improvements in cost as the last eligible index
    moves to the right. Look up the final compatible improvement from the
    previous stage, excluding all starts within one gap of the forced ID.
    """
    require(k >= 1 and gap >= 1 and top in ticks, "forced start")
    eligible = sorted(i for i in ticks if abs(i - top) >= gap)
    ends, costs = [-gap], [ticks[top]]
    for _ in range(k - 1):
        positions, best = [], []
        for i in eligible:
            j = bisect_right(ends, i - gap) - 1
            if j < 0:
                continue
            cost = costs[j] + ticks[i]
            if not best or cost < best[-1]:
                positions.append(i)
                best.append(cost)
        require(best, "forced start has no legal schedule")
        ends, costs = positions, best
    return max(0, costs[-1])


def _max_price(y, available, flagged, cap, count, gap):
    """Maximum price of exactly count spaced companions, at most cap flagged.

    Keep the best value at each prefix and exact (size,flags) pair. Values
    can be negative. Absence of a key means that combination is impossible.
    """
    ends = sorted(available)
    prev = [{(0, 0): 0}]
    for j, i in enumerate(ends):
        new = prev[-1].copy()
        compatible = bisect_right(ends, i - gap, hi=j)
        for (size, used), value in prev[compatible].items():
            state = size + 1, used + (i in flagged)
            if state[0] <= count and state[1] <= cap:
                candidate = value + y[i]
                if state not in new or candidate > new[state]:
                    new[state] = candidate
        prev.append(new)
    return max((value for (size, _), value in prev[-1].items() if size == count), default=None)


def check_dual(ticks, high, y, t, p, k=K, gap=GAP):
    """Certify sum(y_i on A) <= positive_part(sum(x_i on A)) for *all* tickets A.

    With no high start, all dual prices are nonpositive. With q >= 2,
    sum(y-x) is bounded by total bonuses minus k*(q-1)*t. For a single
    high start, either flag discounts cover its bonus or the dynamic
    program bounds the largest remaining possible price by zero.
    """
    require(
        k >= 2 and gap >= 1 and high and high <= ticks.keys() and ticks.keys() == y.keys(),
        "dual support",
    )
    require(all(type(a) is int for a in (t, p, *y.values())) and min(t, p) > 0, "dual units")
    other = ticks.keys() - high
    bonus = {i: y[i] - ticks[i] + (k - 1) * t for i in high}
    require(sum(max(0, b) for b in bonus.values()) <= k * t, "multiple high starts")
    discount = {i: t + ticks[i] - y[i] for i in other}
    require(all(y[i] <= 0 and discount[i] >= 0 for i in other), "invalid companion price")
    flagged = {i for i, d in discount.items() if d >= p}
    for i, b in bonus.items():
        if b <= 0:
            continue
        eligible = [j for j in other if abs(i - j) >= gap]
        bound = _max_price(y, eligible, flagged, (b - 1) // p, k - 1, gap)
        require(bound is None or y[i] + bound <= 0, "unsupported high price")
    return sum(y.values())


def audit_prices(raw, ticks, ranked):
    require(
        set(raw) == {"top", "t", "p", "scale", "prices"}
        and type(raw["top"]) is int
        and 1 <= raw["top"] <= len(ranked),
        "dual layout",
    )
    unit = raw["scale"]
    require(type(unit) is int and unit >= 1 and SCALE % unit == 0, "dual scale")
    require(
        len(raw["prices"]) == len(ranked)
        and all(type(a) is int for a in [*raw["prices"], raw["t"], raw["p"]]),
        "integer prices",
    )
    f = SCALE // unit
    y = dict(zip(ranked, (f * z for z in raw["prices"]), strict=True))
    return check_dual(ticks, set(ranked[: raw["top"]]), y, raw["t"] * f, raw["p"] * f)


def witness(rows, day, support, ticks, k=K, gap=GAP):
    """Consume exactly M tickets for this date, counting every start."""
    frequency = dict.fromkeys(support, 0)
    cost = breaches = 0
    for ticket in range(len(support)):
        r = next(rows, ())
        require(
            len(r) == k + 2 and r[0] == day and r[1] == str(ticket),
            f"{day} missing ticket {ticket}",
        )
        items = tuple(map(int, r[2:]))
        require(all(b - a >= gap for a, b in pairwise(items)), f"{day} invalid spacing")
        subtotal = 0
        for i in items:
            require(i in frequency, f"{day} unretained start")
            frequency[i] += 1
            subtotal += ticks[i]
        if subtotal > 0:
            cost += subtotal
            breaches += 1
    require(all(v == k for v in frequency.values()), f"{day} unequal inclusion")
    return cost, breaches


def verify(root=ROOT):
    root = Path(root)
    days, _ = inputs(root / "tilt", "tilt")
    _, losses = tapes(root / "placement/tilt.npz", days)
    earlier = [
        r
        for r in records(root / "dependence/daily.csv")
        if (r["split"], r["policy"], r["starts"]) == ("tilt", "tilted", str(M))
    ]
    require([r["date"] for r in earlier] == list(days), "wrong reference dates")
    summary = list(records(root / "lower/daily.csv"))
    duals = read_json(root / "lower/duals.json")
    require(type(duals) is dict and duals.keys() <= set(days), "dual dates")
    require([r["date"] for r in summary] == list(days), "wrong lower-bound dates")
    with gzip.open(root / "lower/tickets.csv.gz", "rt", encoding="ascii", newline="") as f:
        rows = csv.reader(f, strict=True)
        require(tuple(next(rows, ())) == COLUMNS, "ticket schema")
        for date, path, old, prices in zip(days, losses, earlier, summary, strict=True):
            require(tuple(prices) == FIELDS, "price schema")
            ids = rank(path)[:M]
            ticks = {i: _charge(path[i]) for i in ids}
            original, strict = cell(path, sorted(ids))
            compare(old, original, date + " earlier laws")
            require(strict and original["feasible"] == 1, date + " unattained upper bound")
            require(sum(ticks.values()) < 0, date + " daily mean crosses the threshold")
            low, high = endpoints(list(ticks.values()))
            low = max(low, forced(ticks, ids[0]))
            if date in duals:
                candidate = audit_prices(duals[date], ticks, ids)
                require(candidate > low, date + " redundant certificate")
                low = candidate
            actual, breaches = witness(rows, date, ids, ticks)
            denominator = M * SCALE
            require(K * low <= actual <= K * high, date + " impossible price")
            require(prices["exact"] == str(int(actual == K * low)), date + " claimed equality")
            require(prices["breaches"] == str(breaches), date + " breach count")
            require(float(prices["lower"]) == low / denominator, date + " incorrect lower bound")
            require(float(prices["feasible"]) == actual / (K * denominator), date + " ticket total")
            require(
                float(prices["upper"]) == high / denominator == float(old["upper"]), date + " upper"
            )
            require(
                float(prices["feasible"])
                <= float(prices["chronological"])
                == original["chronological"]
                <= float(prices["upper"]),
                date + " chronological",
            )
        require(next(rows, None) is None, "unexpected additional tickets")
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, nargs="?", default=ROOT)
    summary = verify(p.parse_args().root)
    print(f"Checked {len(summary) * M:,} tickets and {len(summary) * M * K:,} placements.")
    print(f"Sharp minima proved on {sum(int(r['exact']) for r in summary)}/{len(summary)} dates.")
    require(all(r["exact"] == "1" for r in summary), "recorded panel does not prove all minima")
    print(
        f"Every daily mean lies below the threshold. {sum(float(r['lower']) > 0 for r in summary)} dates have positive minimum overrun."
    )
    print("Equal-date means in millionths of half-Brier per missed forecast")
    for name in ("lower", "feasible", "chronological", "upper"):
        print(f"{name:>14}  {1e6 * fmean(float(r[name]) for r in summary):12.6f}")


if __name__ == "__main__":
    main()
