"""Check the continuous breach-budget frontier from weighted schedules and prices.

Run python -S verify_frontier.py [results]. Run verify_breach.py separately
to replay the published witnesses that define the selection rule. No search
code or numerical optimizer enters this check.
"""

import argparse
from collections import Counter, deque
from datetime import timedelta
from fractions import Fraction
import gzip
from itertools import pairwise
import json
from math import lcm
from pathlib import Path

from verify_breach import forced_ids, occupancy
from verify_fractional import rational
from verify_placement import ROOT, rank, tapes
from verify_reserve import records, require
from verify_tilt import CALENDARS, N


K, M, GAP = 9, 3270, 5
FOCUS = "2026-11-08"


def _object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def _fraction(text):
    require(type(text) is str, "expected a nonnegative rational string")
    return rational(text)


def signed(path):
    """Exactly subtract 1/10000 from stored binary64 values on the retained support."""
    pairs = {i: path[i].as_integer_ratio() for i in rank(path)[:M]}
    require(len(pairs) == M, "wrong support size")
    # Every binary64 denominator is a power of two.
    unit = lcm(10_000, max(d for _, d in pairs.values()))
    ticks = {i: n * (unit // d) - unit // 10_000 for i, (n, d) in pairs.items()}
    return ticks, unit


def _rows(rows, ticks, *, breach):
    """Count occurrences and signed losses without expanding integer weights."""
    require(type(rows) is list, "expected rows")
    used = Counter()
    mass = cost = 0
    for row in rows:
        require(
            type(row) is list and len(row) == K + 1 and all(type(i) is int for i in row),
            "expected integer weight and nine start IDs",
        )
        w, *ids = row
        require(w > 0 and all(i in ticks for i in ids), "invalid weight or ID")
        require(all(j - i >= GAP for i, j in pairwise(ids)), "invalid ticket spacing")
        charge = sum(ticks[i] for i in ids)
        require((charge > 0) == breach, "wrong ticket sign")
        mass += w
        cost += w * charge
        for i in ids:
            used[i] += w
    return used, mass, cost


def _core(rows, ticks):
    used, mass, _ = _rows(rows, ticks, breach=False)
    require(all(count == K for count in used.values()), "core marginal")
    return used.keys(), mass, sorted(ticks.keys() - used.keys())


def _residual(ticks, ids, counts, scale, mass):
    """Constructive feasibility test for the remaining nonpositive starts.

    Lay out their required counts as consecutive half-open intervals in
    time order. Sampling at u+j*mass for j=0,...,8 hits each start exactly
    its required number of times over integer offsets 0 <= u < mass. Every
    conflicting window spans at most one period, so all tickets are legal.
    For zero mass every remaining count must vanish.
    """
    require(mass >= 0, "negative residual mass")
    active = deque()
    total = window = 0
    for i in ids:
        left = K * scale - counts[i]
        require(left >= 0, "overdrawn start")
        if not left:
            continue
        require(ticks[i] <= 0, "positive residual loss")
        while active and i - active[0][0] >= GAP:
            window -= active.popleft()[1]
        active.append((i, left))
        total += left
        window += left
        require(window <= mass, "residual conflict window")
    require(total == K * mass, "residual count")


def _knot(knot, cores, ticks, unit):
    require(
        type(knot) is dict and set(knot) == {"b", "scale", "core", "bad", "overrun"},
        "knot schema",
    )
    scale, j = knot["scale"], knot["core"]
    require(type(scale) is int and scale > 0, "scale")
    require(type(j) is int and 0 <= j < len(cores), "core index")
    covered, core_mass, free = cores[j]
    counts, mass, cost = _rows(knot["bad"], ticks, breach=True)
    require(covered.isdisjoint(counts), "overlap with core")
    b = _fraction(knot["b"])
    require(mass == b * scale, "breach mass")
    _residual(ticks, free, counts, scale, (len(ticks) - core_mass) * scale - mass)
    overrun = Fraction(cost, K * len(ticks) * unit * scale)
    require(str(overrun) == knot["overrun"], "knot overrun")
    return b, overrun


def dual_line(dual, ticks, unit, forced):
    """Return intercept and nonnegative discount for a bound intercept - q*discount.

    Charge nonnegative prices for total and window capacities, subtracting
    the capacity already consumed by forced IDs. Minimize the resulting
    linear form separately over each remaining 0 <= z_i <= 1. One common
    integer grid avoids a Fraction allocation per ID and per segment.
    """
    require(type(dual) is dict and set(dual) == {"total", "windows"}, "dual schema")
    total = _fraction(dual["total"])
    require(type(dual["windows"]) is list, "window list")
    windows = []
    grid = lcm(unit, total.denominator)
    for entry in dual["windows"]:
        require(type(entry) is list and len(entry) == 2, "window entry")
        start, raw = entry
        require(type(start) is int and 0 <= start < N, "window position")
        value = _fraction(raw)
        grid = lcm(grid, value.denominator)
        windows.append((start, value))

    multiplier = grid // unit
    price = int(total * grid)
    cover = Counter()
    slope = K * price
    for start, value in windows:
        weight = int(value * grid)
        slope += weight
        for i in range(start, start + GAP):
            cover[i] += weight
    intercept = 0
    for i, x in ticks.items():
        adjusted = x * multiplier + price + cover.get(i, 0)
        if i in forced or adjusted < 0:
            intercept += adjusted
    denominator = grid * len(ticks)
    return Fraction(intercept, denominator), Fraction(slope, K * denominator)


def audit_day(packet, old, ticks, unit):
    """Verify attainable knots, matching supporting lines and both tails."""
    require(
        type(packet) is dict
        and set(packet) == {"date", "cores", "knots", "duals"}
        and packet["date"] == old["date"],
        "date or certificate schema",
    )
    forced = forced_ids(ticks)
    f, peak = len(forced), occupancy(forced)
    first, last = max(f, K * peak), K * f
    require(
        old["forced"] == str(f)
        and old["occupancy"] == str(peak)
        and old["breaches"] == old["lower"] == str(first)
        and old["min_overrun"] == str(last)
        and first < last,
        "selection or forced set",
    )
    knots, duals = packet["knots"], packet["duals"]
    require(
        all(type(packet[k]) is list for k in ("cores", "knots", "duals"))
        and len(knots) >= 2 and len(duals) == len(knots) - 1,
        "missing knots or segments",
    )
    cores = [_core(rows, ticks) for rows in packet["cores"]]
    points = tuple(_knot(k, cores, ticks, unit) for k in knots)
    require(points[0][0] == first and points[-1][0] == last, "frontier endpoints")
    for j, ((a, x), (b, y)) in enumerate(pairwise(points)):
        require(a < b and x > y, "budgets or overrun out of order")
        intercept, discount = dual_line(duals[j], ticks, unit, forced)
        # Mixing the two endpoint laws attains the line at every real
        # intermediate budget. The lower bound certifies the same value.
        require(
            intercept - discount * a == x and intercept - discount * b == y,
            f"unmatched dual on segment {j}",
        )

    # A forced start has unit normalized mass on breaches. A conflict
    # window containing peak forced starts requires b >= K*peak. Also b>=f.
    # For any larger budget, retain only rows containing a forced start.
    # These all breach and their scaled mass is at most K*f by the union
    # bound. They preserve every forced marginal and obey the last dual's
    # capacities at K*f. Discarded rows have nonnegative overrun, so the
    # final supporting line evaluated at K*f still bounds the total.
    # A simpler independent bound uses at most (K-1)*f companion mass,
    # taking the cheapest negative costs first with unit capacity per ID.
    cold = sorted(x for i, x in ticks.items() if i not in forced and x < 0)
    floor = sum(ticks[i] for i in forced) + sum(cold[: (K - 1) * f])
    cheap = Fraction(floor, unit * len(ticks))
    require(cheap <= points[-1][1], "invalid terminal overrun")
    return dict(date=old["date"], forced=f, points=points, cheap=cheap == points[-1][1])


def _check_bends(points):
    """Count only maximal affine pieces in the archive.

    audit_day permits extra attainable examples along a line. The published
    counts require a strict slope change at each interior knot. Compare the
    two decreases per unit budget directly from the verified rational points.
    """
    for (a, x), (b, y), (c, z) in zip(points[:-2], points[1:-1], points[2:], strict=True):
        require(
            (x - y) * (c - b) > (y - z) * (b - a),
            f"redundant or nonconvex frontier knot at {b}",
        )


def verify(root=ROOT):
    root = Path(root)
    start, length, _ = CALENDARS["tilt"]
    days = [(start + timedelta(days=i)).isoformat() for i in range(length)]
    old = list(records(root / "breach/daily.csv"))
    require([r["date"] for r in old] == days, "breach calendar")
    selected = [
        i
        for i, r in enumerate(old)
        if K * int(r["forced"]) == int(r["min_overrun"]) > int(r["breaches"])
    ]
    require(len(selected) == 20 and days.index(FOCUS) in selected, "frontier selection")
    with gzip.open(root / "frontier/certificates.json.gz", "rt", encoding="utf8") as src:
        packets = json.load(src, object_pairs_hook=_object)
    require(type(packets) is list and len(packets) == len(selected), "certificate count")
    _, paths = tapes(root / "placement/tilt.npz", days)
    reports = []
    for packet, i in zip(packets, selected, strict=True):
        try:
            report = audit_day(packet, old[i], *signed(paths[i]))
            _check_bends(report["points"])
            reports.append(report)
        except ValueError as exc:
            raise ValueError(f"{days[i]} | {exc}") from exc
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    rows = verify(parser.parse_args().root)
    segments = sum(len(r["points"]) - 1 for r in rows)
    simple = sum(r["cheap"] for r in rows)
    print(f"Verified {segments} exact segments across all {len(rows)} selected dates.")
    print(f"All terminal values hold for larger budgets. Cheapest companions suffice on {simple}.")
    points = next(r["points"] for r in rows if r["date"] == FOCUS)
    print(f"{FOCUS} | {M} times breach probability | expected overrun in millionths per miss")
    for b, overrun in (points[0], points[-1]):
        print(f"{b} | {float(overrun * 1_000_000):.8f}")


if __name__ == "__main__":
    main()
