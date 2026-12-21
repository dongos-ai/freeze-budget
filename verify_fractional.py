"""Check compressed breach lotteries and strict lower bounds, without the search.

Run verify_breach.py separately for the original panel. This audit keeps its
68 solved dates and checks new witnesses only for the eight remaining gaps.
Overruns and conditional severities are in raw half-Brier units per miss.
"""

import argparse
from collections import deque
import csv
from datetime import timedelta
from fractions import Fraction
import gzip
from itertools import pairwise
from math import ceil, floor, lcm
from pathlib import Path

from verify_placement import ROOT, rank, tapes
from verify_reserve import records, require
from verify_tilt import CALENDARS

M, K, GAP = 3270, 9, 5
FIELDS = ("date", "scale", "lower", "cutoff", "upper", "overrun", "conditional", "rows")
COLUMNS = ("date", "weight", *(f"start_{j}" for j in range(K)))


def rational(text):
    """Only nonnegative reduced p/q, or an integer if the denominator is one."""
    parts = text.split("/", 1)
    require(text.isascii() and all(s.isdigit() for s in parts), "invalid fraction")
    require(len(parts) == 1 or int(parts[1]) > 0, "zero denominator")
    value = Fraction(text)
    require(str(value) == text, "noncanonical fraction")
    return value


def signed(path):
    """Numerators of raw loss minus exactly 1/10000, on the retained grid."""
    pairs = {i: path[i].as_integer_ratio() for i in rank(path)[:M]}
    require(len(pairs) == M, "short support")
    d = max(b for _, b in pairs.values())
    return {i: a * (d // b) * 10_000 - d for i, (a, b) in pairs.items()}, d * 10_000


def peak(values):
    """Largest legal ticket price on the entire timeline, including gaps."""
    # History holds the last GAP prefix optima for each exact cardinality.
    # Take i from the prefix ending at i-GAP or skip it. Never take a
    # missing index. None marks an impossible count even for negative prices.
    recent = deque([[0] + [None] * K] * GAP, maxlen=GAP)
    for i in range(max(values) + 1):
        current = recent[-1].copy()
        if i in values:
            for count, prior in enumerate(recent[0][:-1], 1):
                if prior is not None:
                    take = prior + values[i]
                    if current[count] is None or current[count] < take:
                        current[count] = take
        recent.append(current)
    return recent[-1][K]


def price_bound(ticks, unit, price, cutoff):
    """Evaluate the supplied cutoff. Its optimality within the family is unnecessary."""
    # A raw ticket total is a multiple of 1/d, strictly distinct from
    # K/10000. The largest safe multiple leaves at least this much slack.
    d = unit // 10_000
    slack = Fraction(K, 10_000) - Fraction(K * d // 10_000, d)
    # For h positive prices a safe ticket has total price at most
    # -slack-K(h-1)t. Check every h when choosing the per-positive lift.
    lift = min((slack + K * (h - 1) * price) / h for h in range(1, K + 1))
    grid = lcm(unit, price.denominator, cutoff.denominator, lift.denominator)
    t, s, extra = (int(v * grid) for v in (price, cutoff, lift))
    require(s > 0 and t >= 0 and extra > 0, "invalid cutoff or price")
    values = {}
    for i, tick in ticks.items():
        x = tick * (grid // unit)
        high = x - (K - 1) * t
        values[i] = min(s, high + extra) if high > 0 else min(0, x + t)
    total, largest = sum(values.values()), peak(values)
    require(total > 0 and largest is not None and largest > 0, "nonpositive certificate")
    # Capping can only reduce safe-ticket prices. By fixed inclusion,
    # K*total/M is the expected ticket price and at most Pr(B)*largest.
    return Fraction(K * total, largest)


def audit_day(old, row, path, tickets):
    day = old["date"]
    require(tuple(row) == FIELDS and row["date"] == day, day + " summary schema or order")
    ticks, unit = signed(path)
    low = price_bound(ticks, unit, rational(old["price"]), rational(row["cutoff"]))
    require(str(low) == row["lower"] and low > rational(old["lower"]), day + " lower bound")
    scale, n = int(row["scale"]), int(row["rows"])
    require(scale > 0 and str(scale) == row["scale"], day + " scale")
    require(0 < n <= M * scale and str(n) == row["rows"], day + " row count")
    counts = dict.fromkeys(ticks, 0)
    previous = ()
    total = bad = excess = 0
    for _ in range(n):
        line = next(tickets, [])
        require(len(line) == K + 2 and line[0] == day, day + " ticket schema or order")
        weight, *starts = map(int, line[1:])
        require(weight > 0 and line[1:] == list(map(str, (weight, *starts))), day + " ticket")
        ids = tuple(starts)
        require(previous < ids, day + " duplicate or unordered ticket")
        require(all(b - a >= GAP for a, b in pairwise(ids)), day + " spacing")
        require(all(i in ticks for i in ids), day + " unretained ID")
        previous = ids
        for i in ids:
            counts[i] += weight
        cost = sum(ticks[i] for i in ids)
        total += weight
        if cost > 0:
            bad += weight
            excess += weight * cost
    require(total == M * scale, day + " total weight")
    require(all(c == K * scale for c in counts.values()), day + " start marginals")
    upper = Fraction(bad, scale)
    require(low <= upper <= int(old["breaches"]), day + " infeasible interval")
    require(row["upper"] == str(upper), day + " upper bound")
    require(row["overrun"] == str(Fraction(excess, K * unit * total)), day + " overrun")
    require(row["conditional"] == str(Fraction(excess, K * unit * bad)), day + " severity")
    return low, upper


def verify(root=ROOT):
    """Return the eight rows, the panel probability bounds, and improved upper count."""
    root = Path(root)
    start, length, _ = CALENDARS["tilt"]
    days = [(start + timedelta(days=i)).isoformat() for i in range(length)]
    old = list(records(root / "breach/daily.csv"))
    require([r["date"] for r in old] == days, "original calendar")
    _, paths = tapes(root / "placement/tilt.npz", days)
    rows = list(records(root / "fractional/daily.csv"))
    require(len(rows) == 8, "expected eight open dates")
    lower = upper = improved = used = 0
    with gzip.open(root / "fractional/tickets.csv.gz", "rt", newline="", encoding="ascii") as f:
        tickets = csv.reader(f, strict=True)
        require(tuple(next(tickets, ())) == COLUMNS, "ticket columns")
        for previous, path in zip(old, paths, strict=True):
            count = int(previous["breaches"])
            if previous["exact"] == "1":
                require(previous["lower"] == str(count), "original closed endpoint")
                lower += count
                upper += count
                continue
            require(previous["exact"] == "0" and used < len(rows), "original gap count")
            a, b = audit_day(previous, rows[used], path, tickets)
            lower += a
            upper += b
            improved += int(b < count)
            used += 1
        require(used == len(rows) and next(tickets, None) is None, "trailing rows or tickets")
    return rows, lower / (length * M), upper / (length * M), improved


def check_release(rows, lower, upper):
    """Cross-check the published endpoints after reconstructing all exact scores."""
    targets = list(records(Path(__file__).resolve().parent / "docs/fractional_targets.csv"))
    expected = [{"date": r["date"], "target": r["upper"]} for r in rows]
    require(targets == expected, "archive differs from published target fractions")
    require(all(rational(r["lower"]) < rational(r["upper"]) for r in rows), "open endpoints")
    require(sum(int(r["rows"]) for r in rows) == 35_075, "distinct weighted ticket count")
    # The paper reports outward-rounded percentages. Compare integer
    # decimal digits before rendering, including at a rounding boundary.
    lo, hi = floor(lower * 10**10), ceil(upper * 10**10)
    require((lo, hi) == (32_079_012, 32_079_772), "published mean minimum interval")
    require((upper - lower) * 100 < Fraction(8, 10**6), "published gap in percentage points")
    return lo, hi


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    rows, lower, upper, improved = verify(parser.parse_args().root)
    require(improved == len(rows), "expected a strict improvement on every open date")
    closed = sum(r["lower"] == r["upper"] for r in rows)
    print(f"Checked {sum(int(r['rows']) for r in rows):,} distinct weighted tickets.")
    print(f"Strictly stronger lower bounds on all {len(rows)} previously open dates.")
    print(f"Lower breach probability on {improved} dates, {closed} new exact minima.")
    lo, hi = check_release(rows, lower, upper)
    print(f"Mean minimum over 76 dates, rounded outwards: [{lo / 1e8:.8f}%, {hi / 1e8:.8f}%]")
    for r in rows:
        print(f"{r['date']}    M times minimum breach probability in [{r['lower']}, {r['upper']}]")


if __name__ == "__main__":
    main()
