"""Audit breach-frequency bounds and replay the submitted lotteries offline.

Every sign uses the recorded binary64 losses minus the exact decimal limit.
A gap means the supplied lottery leaves the minimum unresolved. All claims
are conditional on a day's retained starts and their fixed probabilities.
"""

import argparse
from bisect import bisect_right
import csv
from fractions import Fraction
import gzip
from itertools import accumulate, pairwise
from math import ceil, floor, fsum
from pathlib import Path
from statistics import fmean

from verify_dependence import SCALE, _charge, legal
from verify_lower import COLUMNS, GAP, K, M, verify as verify_overrun, witness
from verify_placement import ROOT, rank, tapes
from verify_reserve import number, records, require

FIELDS = (
    "date",
    "forced",
    "occupancy",
    "lower",
    "breaches",
    "chronological",
    "min_overrun",
    "overrun",
    "conditional",
    "exact",
    "price",
    "discrete_lower",
    "discrete_exact",
)


def _prefix(positions, values, k, gap):
    """Minimum for exactly j starts among the first n positions. None means infeasible."""
    stops = [bisect_right(positions, i - gap) for i in positions]
    table = [[0] * (len(positions) + 1)]
    for _ in range(1, k):
        previous = table[-1]
        current = [None]
        for value, stop in zip(values, stops, strict=True):
            best = current[-1]
            if previous[stop] is not None:
                use = previous[stop] + value
                if best is None or use < best:
                    best = use
            current.append(best)
        table.append(current)
    return table


def forced_ids(ticks, k=K, gap=GAP):
    """Return starts that cannot appear in a safe ticket on this feasible support."""
    require(1 <= k <= len(ticks) and gap >= 1, "invalid count or gap")
    order = sorted(ticks, key=lambda i: (ticks[i], i))
    cold = order[: k - 1]
    total = sum(ticks[i] for i in cold)
    spaced = all(b - a >= gap for a, b in pairwise(sorted(cold)))
    forced, pending = set(), []
    for i, value in ticks.items():
        # Relax separation, excluding the anchor from its own companions.
        cheapest = total + (ticks[order[k - 1]] if i in cold else value)
        if cheapest > 0:
            forced.add(i)
        elif not spaced or any(abs(i - j) < gap for j in cold):
            # Otherwise these cheapest companions already certify safety.
            pending.append(i)
    if not pending:
        return forced

    # One forward and one reflected DP price all remaining anchors. For a
    # fixed anchor the two compatible sides can be optimized independently.
    ids = sorted(ticks)
    values = [ticks[i] for i in ids]
    reflected = [-i for i in reversed(ids)]
    left = _prefix(ids, values, k, gap)
    right = _prefix(reflected, values[::-1], k, gap)
    for i in pending:
        a = bisect_right(ids, i - gap)
        b = bisect_right(reflected, -i - gap)
        best = min(
            (
                left[j][a] + right[k - 1 - j][b]
                for j in range(k)
                if left[j][a] is not None and right[k - 1 - j][b] is not None
            ),
            default=None,
        )
        require(best is not None, "no legal ticket for a retained start")
        if ticks[i] + best > 0:
            forced.add(i)
    return forced


def occupancy(ids, gap=GAP):
    """Maximum number of forced IDs in a single width-gap window."""
    ordered = sorted(ids)
    return max(
        (bisect_right(ordered, x + gap - 1) - j for j, x in enumerate(ordered)),
        default=0,
    )


def chronological(ticks):
    """Count all offsets, retaining duplicate tickets and strict integer signs."""
    ids = sorted(ticks)
    require(legal(ids), "illegal chronological lottery")
    values = [ticks[i] for i in ids]
    m = len(ids)
    return sum(sum(values[(j + q * m) // K] for q in range(K)) > 0 for j in range(m))


def price_bound(ticks, price, k=K):
    """A rational lower bound on b = M times the breach probability.

    A safe row contributes a nonpositive price sum. With h positive prices,
    h >= 1, its price sum is at most its signed loss minus k*(h-1)*price.
    Write z_i = M Pr(start i is present and the row breaches). Then
    k*sum(y) <= sum(z_i*y_i), sum(z)=k*b and each z_i <= min(k,b).
    """
    require(
        1 <= k <= len(ticks) and type(price) in (int, Fraction) and price >= 0,
        "invalid count or price",
    )
    # Use one exact grid even if the price is a fraction of a signed tick.
    factor = price * SCALE
    t, d = factor.numerator, factor.denominator
    y = sorted(
        (max(0, x * d - (k - 1) * t) - max(0, -x * d - t) for x in ticks.values()),
        reverse=True,
    )
    total = sum(y)
    if total <= 0:
        return Fraction(0)
    # z_i <= b permits at most b times the sum of the k highest prices.
    by_ticket = Fraction(k * total, sum(y[:k]))
    # z_i <= k also gives total <= s*b + sum((y_i - s)_+) for any s>0.
    # Use the marginal price where a descending prefix first reaches total.
    stop = next(j for j, value in enumerate(accumulate(y)) if value >= total)
    s = y[stop]
    by_start = Fraction(total - sum(max(0, x - s) for x in y), s)
    return max(by_ticket, by_start)


def _parse_price(text, day):
    require(
        text.isascii() and all(piece.isdecimal() for piece in text.split("/", 1)),
        day + " invalid price",
    )
    try:
        price = Fraction(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(day + " invalid price") from exc
    require(price >= 0 and text == str(price), day + " noncanonical or negative price")
    return price


def audit_day(row, old, ticks, cost, breaches):
    """Compare integer counts and the rounded ratios of exact witness totals."""
    day = old["date"]
    require(tuple(row) == FIELDS and row["date"] == day, day + " breach schema or date")
    forced = forced_ids(ticks)
    peak = occupancy(forced)
    # Each ticket contains at most K forced IDs, and at most one from any
    # gap window. Each forced ID has inclusion probability K / m.
    base = max(len(forced), K * peak)
    price = _parse_price(row["price"], day)
    require(base != breaches or price == 0, day + " unnecessary price")
    low = max(Fraction(base), price_bound(ticks, price))
    discrete = ceil(low)
    time = chronological(ticks)
    prior = int(old["breaches"])
    # The search keeps the better of the two earlier laws as its fallback.
    require(low <= breaches <= min(time, prior), day + " inconsistent ticket counts")
    counts = dict(
        forced=len(forced),
        occupancy=peak,
        lower=low,
        breaches=breaches,
        chronological=time,
        min_overrun=prior,
        exact=int(low == breaches),
        discrete_lower=discrete,
        discrete_exact=int(discrete == breaches),
    )
    for field, expected in counts.items():
        require(row[field] == str(expected), f"{day} {field} mismatch")
    overrun = cost / (len(ticks) * K * SCALE)
    require(number(row["overrun"]) == overrun, day + " overrun")
    require(number(old["lower"]) <= overrun <= number(old["upper"]), day + " severity bounds")
    if breaches:
        require(number(row["conditional"]) == cost / (breaches * K * SCALE), day + " conditional")
    else:
        require(row["conditional"] == "" and cost == 0, day + " undefined conditional")


def verify(root=ROOT):
    root = Path(root)
    # This replays the previous ticket archive, checks its dual prices and
    # recovers its own breach counts independently of the new search.
    earlier = verify_overrun(root)
    require(all(r["exact"] == "1" for r in earlier), "unproved minimum-overrun reference")
    days = [r["date"] for r in earlier]
    _, paths = tapes(root / "placement/tilt.npz", days)
    summary = list(records(root / "breach/daily.csv"))
    require(len(summary) == len(days), "wrong number of breach dates")
    with gzip.open(root / "breach/tickets.csv.gz", "rt", encoding="ascii", newline="") as f:
        tickets = csv.reader(f, strict=True)
        require(tuple(next(tickets, ())) == COLUMNS, "breach ticket schema")
        for old, path, row in zip(earlier, paths, summary, strict=True):
            ids = rank(path)[:M]
            ticks = {i: _charge(path[i]) for i in ids}
            cost, count = witness(tickets, old["date"], ids, ticks)
            audit_day(row, old, ticks, cost, count)
        require(next(tickets, None) is None, "unexpected additional breach tickets")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    rows = verify(parser.parse_args().root)
    matched = sum(int(r["exact"]) for r in rows)
    discrete = sum(int(r["discrete_exact"]) for r in rows)
    # verify() can audit new witnesses with gaps. The release must also
    # substantiate the published counts and the outward-rounded interval.
    require((len(rows), matched, discrete) == (76, 68, 76), "changed sharpness counts")
    fields = ("chronological", "min_overrun", "breaches")
    totals = tuple(sum(int(r[key]) for r in rows) for key in fields)
    require(totals == (88_455, 36_090, 801), "changed panel breach counts")
    count = totals[-1]
    mid = rows[len(rows) // 2]
    require(
        mid["date"] == "2026-11-08" and tuple(int(mid[key]) for key in fields) == (324, 99, 18),
        "changed November 8 comparison",
    )
    unit = Fraction(10**8, M * len(rows))  # millionths of a percentage point per ticket
    low = floor(unit * sum(Fraction(r["lower"]) for r in rows))
    high = ceil(unit * count)
    require((low, high) == (320_790, 322_309), "changed arbitrary-law interval")
    print(f"Checked {M * len(rows):,} tickets in each archive.")
    print(f"Sharp minima over arbitrary distributions on {matched}/{len(rows)} dates.")
    print(f"Sharp minima over {M:,} equiprobable tickets on {discrete}/{len(rows)} dates.")
    print(f"Mean arbitrary-law minimum, rounded outwards: [{low / 1e6:.6f}%, {high / 1e6:.6f}%]")
    print("Equal-date breach probabilities")
    for key, label in (
        ("lower", "Arbitrary-law bound"),
        ("discrete_lower", "Equal-ticket bound"),
        ("breaches", "Frequency witness"),
        ("chronological", "Chronological lottery"),
        ("min_overrun", "Minimum-overrun witness"),
    ):
        print(f"{label:>24}  {fmean(Fraction(r[key]) for r in rows) / M:.6%}")
    mean = fmean(float(r["overrun"]) for r in rows)
    print(f"Frequency witness mean overrun {1e6 * mean:.6f} millionths per miss.")
    if count:
        pooled = fsum(
            int(r["breaches"]) * float(r["conditional"]) for r in rows if r["conditional"]
        )
        print(f"Mean among its breached tickets {1e6 * pooled / count:.6f} millionths per miss.")
    print(f"{mid['date']}  {mid['breaches']}/{M} breaches, lower bound ({mid['lower']})/{M}.")
    for r in rows:
        if r["exact"] == "0":
            gap = int(r["breaches"]) - Fraction(r["lower"])
            print(f"{r['date']}  arbitrary-law gap {100 * float(gap / M):.8f} percentage points")


if __name__ == "__main__":
    main()
