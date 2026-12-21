"""Find the smallest breach probability at fixed inclusion probabilities.

Derive a bound valid for any law, then look for a matching lottery on each
of the recorded tapes. The paper's positive-part objective is separate.
"""

import argparse
from bisect import bisect_left, bisect_right
from fractions import Fraction
from itertools import accumulate
from math import ceil
import csv
import gzip
import io
from pathlib import Path
from statistics import fmean
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.joint_certificate import GAP, K, M, N, inspect, require, signed_ticks, systematic
from scripts.lower_certificates import _balance, _forced, _remainder


def unavoidable(ticks, ranked):
    """All starts for which no legal completion costs at most the limit.

    The same K-1 low values give a valid relaxation for all anchors, even
    when the anchor is one of the K-1. A cheap witness usually certifies
    the other direction. Only ambiguous cases need an interval program.
    """
    if len(ranked) < K or len(set(ranked)) != len(ranked):
        raise ValueError("invalid support")
    if list(ranked) != sorted(ranked, key=lambda i: (-ticks[i], i)):
        raise ValueError("rank starts by loss, breaking ties chronologically")
    relaxed = sum(ticks[i] for i in ranked[-(K - 1) :])
    forced = set()
    for i in ranked:
        if ticks[i] + relaxed > 0:
            forced.add(i)
            continue
        row = [i]
        for j in reversed(ranked):
            if all(abs(r - j) >= GAP for r in row):
                row.append(j)
                if len(row) == K:
                    break
        if len(row) == K and sum(ticks[j] for j in row) <= 0:
            continue
        result = _forced(ticks, [i] + [j for j in ranked if j != i])
        require(result is not None, "no admissible ticket for retained start")
        if result[0] > 0:
            forced.add(i)
    return forced


def occupancy(ids):
    """Maximum number of IDs in a GAP-slot window, including the left end."""
    ids = set(ids)
    return max((sum(j in ids for j in range(i, i + GAP)) for i in ids), default=0)


def pack(reserved, ranked, size):
    """Fill high-cost rows while keeping every local clique small enough."""
    chosen = set(reserved)
    limit = size // K
    if size < len(chosen) or occupancy(chosen) > limit:
        return None
    for i in ranked:
        if len(chosen) == size:
            break
        if i in chosen:
            continue
        if all(
            sum(j in chosen for j in range(a, a + GAP)) < limit for a in range(i - GAP + 1, i + 1)
        ):
            chosen.add(i)
    return chosen if len(chosen) == size else None


def search(ticks, ranked, forced, lower, incumbent):
    """Every tried partition gives each start K tickets within its own side."""
    if lower == 0 and not incumbent.breaches:
        return None
    # Vary the size without treating a failed construction as a bound.
    # Above K*GAP even consecutive IDs can all fit in the high part.
    for size in range(lower, min(incumbent.breaches, len(ranked) - K * GAP + 1)):
        chosen = pack(forced, ranked, size)
        if chosen is None:
            continue
        residual = [j for j in ranked if j not in chosen]
        safe = _remainder(ticks, residual)
        if safe is None:
            continue
        rows = systematic(sorted(chosen)) + safe
        value = inspect(rows, set(ranked), ticks)
        if value.breaches <= size:
            return rows
    return None


def price_bound(ticks, ranked, scale):
    """Price bad-ticket capacity for all nonnegative thresholds at the breakpoints.

    y(x) = (x-8t)_+ - (-x-t)_+. A nonbreaching row has nonpositive total
    price. K times the total price therefore has to fit in the bad rows.
    Compute their fractional count in units of 1/M. Multiplying all ticks
    by K-1 makes both kinds of breakpoints integral.
    """
    k = K - 1
    x = [ticks[i] * k for i in ranked]
    z = [-i for i in x]
    s = list(accumulate(x, initial=0))
    best = Fraction(), Fraction(), 0
    require(len(x) >= K and z == sorted(z) and scale > 0, "invalid price panel")
    for t in sorted({0, *(-v if v < 0 else v // k for v in x)}):
        # Positive prices occupy [0,h), negative prices occupy [j,M).
        h = bisect_left(z, -k * t)
        j = bisect_right(z, t)
        total = s[h] - k * t * h + (s[-1] - s[j]) + (len(x) - j) * t
        if total <= 0:
            continue
        top = sum(max(0, v - k * t) - max(0, -v - t) for v in x[:K])
        if total <= top:
            b = Fraction(K * total, top)
        else:
            # Give each of the most expensive starts its full K slots.
            # The last one may use a fraction of those slots.
            left, right = 0, h
            while right - left > 1:
                mid = (left + right) // 2
                if s[mid] - k * t * mid < total:
                    left = mid
                else:
                    right = mid
            b = left + Fraction(total - (s[left] - k * t * left), x[left] - k * t)
        best = max(best, (b, Fraction(t, k * scale), h))
    return best


def tighten(ticks, ranked, forced, size, positive):
    """Aim for an optimal M-ticket construction when the first pass misses."""
    if size < 1:
        return None
    if size < K:
        # Spend only size copies of the same top K starts. The remaining
        # K-size copies must still appear in good rows.
        costly = tuple(sorted(ranked[:K]))
        if occupancy(costly) > 1:
            return None
        pool = sorted(ranked[:K] * (K - size) + ranked[K:] * K, key=lambda j: (-ticks[j], j))
        count = len(pool) // K
        rest = _balance(ticks, pool[:count], pool[count:], passes=4)
        if rest:
            return [costly] * size + [tuple(sorted(r)) for r in rest]
        return None
    chosen = pack(forced, ranked, size)
    if chosen is None:
        return None
    # Give every remaining positive-price start its own row with K-1
    # companions. A failed swap may become possible on a later pass.
    rest = [i for i in ranked if i not in chosen]
    h = positive - len(set(ranked[:positive]) & chosen)
    if not 0 < h <= len(rest) // K:
        return None
    cut = len(rest) - (K - 1) * h
    strong = _balance(ticks, rest[:h], rest[cut:], passes=4)
    if not strong:
        return None
    neutral = _remainder(ticks, rest[h:cut])
    if neutral is None:
        return None
    return systematic(sorted(chosen)) + [tuple(sorted(r)) for r in strong] * K + neutral


def solve(losses, minimum_witness):
    ticks, scale = signed_ticks(losses)
    ranked = sorted(range(len(losses)), key=lambda i: (-ticks[i], i))[:M]
    support = set(ranked)
    chrono = systematic(sorted(support))
    first = inspect(chrono, support, ticks)
    other = inspect(minimum_witness, support, ticks)
    forced = unavoidable(ticks, ranked)
    clique = occupancy(forced)
    lower = max(len(forced), K * clique)
    best = minimum_witness if other.breaches <= first.breaches else chrono
    rows = search(ticks, ranked, forced, lower, inspect(best, support, ticks)) or best
    value = inspect(rows, support, ticks)
    price = Fraction()
    if value.breaches > lower:
        estimate, price, positive = price_bound(ticks, ranked, scale)
        lower = max(lower, estimate)
        if value.breaches > ceil(lower):
            attempt = tighten(ticks, ranked, forced, ceil(lower), positive)
            if attempt:
                candidate = inspect(attempt, support, ticks)
                if candidate.breaches < value.breaches:
                    rows, value = attempt, candidate
    require(lower <= value.breaches <= min(first.breaches, other.breaches), "breach count")
    require(other.overrun <= value.overrun, "inconsistent overrun certificate")
    return rows, dict(
        forced=len(forced),
        occupancy=clique,
        lower=lower,
        breaches=value.breaches,
        chronological=first.breaches,
        min_overrun=other.breaches,
        overrun=value.overrun / (K * M * scale),
        conditional=value.overrun / (K * value.breaches * scale) if value.breaches else "",
        exact=int(lower == value.breaches),
        price=price,
        discrete_lower=ceil(lower),
        discrete_exact=int(ceil(lower) == value.breaches),
    )


def main():
    import numpy as np

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape", type=Path, help="tilt.npz from the placement study")
    parser.add_argument("lower", type=Path, help="minimum-overrun witness directory")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    with np.load(args.tape, allow_pickle=False) as panel:
        days = panel["dates"].tolist()
        values = panel["tilted"]
    require(
        values.shape == (76, N) and np.all(np.abs(values) <= 1) and len(set(days)) == 76,
        "wrong forward panel",
    )
    args.out.mkdir(exist_ok=True, parents=True)
    header = ["date", "ticket", *(f"start_{j}" for j in range(K))]
    summary = []
    with (
        gzip.open(args.lower / "tickets.csv.gz", "rt", encoding="ascii", newline="") as prior,
        (args.out / "tickets.csv.gz").open("wb") as target,
        gzip.GzipFile(fileobj=target, mode="wb", filename="", mtime=0) as actual,
        io.TextIOWrapper(actual, newline="", encoding="ascii") as out,
    ):
        grid = csv.writer(out, lineterminator="\n")
        grid.writerow(header)
        incoming = csv.reader(prior)
        require(next(incoming, None) == header, "earlier witness schema")
        for date, tape in zip(days, values, strict=True):
            old = []
            for index in range(M):
                r = next(incoming, [])
                require(r[:2] == [date, str(index)], "earlier witness order")
                old.append(tuple(map(int, r[2:])))
            rows, result = solve(tape.tolist(), old)
            grid.writerows((date, idx, *r) for idx, r in enumerate(rows))
            summary.append(dict(date=date, **result))
            print(
                date,
                "matched" if result["exact"] else "gap",
                *(
                    result[k]
                    for k in (
                        "forced",
                        "occupancy",
                        "lower",
                        "breaches",
                        "chronological",
                        "min_overrun",
                    )
                ),
                flush=True,
            )
        require(next(incoming, None) is None, "trailing earlier witness")
    with (args.out / "daily.csv").open("w", encoding="ascii", newline="") as f:
        writer = csv.DictWriter(f, summary[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(summary)
    print(f"Certified {sum(r['exact'] for r in summary)}/{len(summary)} dates.")
    print(
        f"Equal-ticket optima on {sum(r['discrete_exact'] for r in summary)}/{len(summary)} dates."
    )
    for k in ("lower", "breaches", "chronological", "min_overrun"):
        print(k, f"{fmean(r[k] / M for r in summary):.8%}")
    print("Mean overrun", f"{fmean(r['overrun'] for r in summary) * 1e6:.8f} millionths")


if __name__ == "__main__":
    main()
