"""Search for tight, legal weighted schedules on seven unresolved Bybit dates.

The four-plus-four search and the optimizer only propose columns and weights.
Exact integer rescoring and interval completion give the certificate. The
independent verify_reweight.py reader only needs Python's standard library.
"""

import argparse
from collections import Counter
import csv
from datetime import timedelta
from fractions import Fraction
import gzip
import json
from math import lcm
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, hstack
from scipy.sparse.linalg import splu

from scripts.lower_certificates import _remainder
from scripts.offsets import complete
from verify_fractional import GAP, K, CALENDARS, records, require, signed, tapes
from verify_reweight import audit_day

DAY4 = "2026-10-04"
SEED = 18421


def inputs(root):
    start, length, _ = CALENDARS["tilt"]
    days = [(start + timedelta(days=i)).isoformat() for i in range(length)]
    _, values = tapes(root / "placement/tilt.npz", days)
    costs = dict(zip(days, values, strict=True))
    price = {r["date"]: Fraction(r["price"]) for r in records(root / "breach/daily.csv")}
    panel = {r["date"]: r for r in records(root / "fractional/daily.csv") if r["date"] != DAY4}
    require(len(panel) == 7, "unexpected number of input dates")
    old = {day: [] for day in panel}
    with gzip.open(root / "fractional/tickets.csv.gz", "rt", encoding="ascii", newline="") as f:
        source = csv.reader(f, strict=True)
        next(source)
        for day, _, *row in source:
            if day in old:
                old[day].append(tuple(map(int, row)))
    for day, record in panel.items():
        ticks, unit = signed(costs[day])
        t, s = price[day], Fraction(record["cutoff"])
        grid = lcm(unit, t.denominator, s.denominator)
        x = {i: v * (grid // unit) for i, v in ticks.items()}
        require(len(old[day]) == int(record["rows"]), "missing old columns")
        yield record, x, grid, int(t * grid), int(s * grid), old[day]


def quartets(pool, discount, n, rng):
    """Sort a sample of legal quartets by discount, retaining ties stably."""
    q = np.asarray(pool, np.int32)
    ix = rng.integers(0, len(q), size=(n, 4), dtype=np.int32)
    weights = np.asarray(discount)[ix].sum(axis=1)
    ids = np.sort(q[ix], axis=1)
    keep = np.flatnonzero(np.all(np.diff(ids, axis=1) >= GAP, axis=1))
    keep = keep[np.argsort(weights[keep], kind="stable")]
    return ids[keep], weights[keep]


def proposal_sets(pool, discounts, n, rng):
    """Supplement a broad proposal with both tails of the cold distribution."""
    # The two extreme requirements get very few useful matches from
    # uniform samples. Stratify by rank, retaining the full option too.
    parts = [quartets(pool, discounts, n, rng)]
    for count in (len(pool) // 3, len(pool) // 10):
        for which in (slice(0, count), slice(-count, None)):
            parts.append(quartets(pool[which], discounts[which], n // 4, rng))
    ids = np.concatenate([p[0] for p in parts])
    discounts = np.concatenate([p[1] for p in parts])
    take = np.argsort(discounts, kind="stable")
    return ids[take], discounts[take]


def additions(anchor, need, x, ids, discounts, rng, trials, per, existing):
    """Find distinct legal near-boundary tickets for this anchor.

    Probe a random left quartet and the first right quartet that can
    cover its deficit. A quartet more expensive than the whole requirement
    is skipped. A near match is retained only after an exact sign check.
    This heuristic intentionally misses some feasible combinations.
    """
    end = np.searchsorted(discounts, need)
    if not end:
        return
    # Bound scratch space even if we increase the search budget.
    best = {}
    left_count = min(int(end), trials)
    for first in range(0, left_count, 65536):
        last = min(left_count, first + 65536)
        if end <= trials:
            left = np.arange(first, last)
        else:
            left = rng.integers(0, end, size=last - first)
        right = np.searchsorted(discounts, need - discounts[left])
        legal = np.flatnonzero(right < len(discounts))
        diff = discounts[left[legal]] + discounts[right[legal]] - need
        keep = np.flatnonzero(diff < 0.00015)
        # Inspect the closest candidates first. Reject conflicts and
        # duplicates without expanding all proposed pairs to 8-tuples.
        if len(keep) > per * 16:
            keep = keep[np.argpartition(diff[keep], per * 16)[: per * 16]]
        close = legal[keep]
        tickets = np.concatenate((ids[left[close]], ids[right[close]]), axis=1)
        tickets.sort(axis=1)
        ok = np.all(np.diff(tickets, axis=1) >= GAP, axis=1)
        ok &= np.all(np.abs(tickets - anchor) >= GAP, axis=1)
        for j in np.flatnonzero(ok):
            row = (anchor, *map(int, tickets[j]))
            if row not in existing:
                slack = -sum(x[i] for i in row)
                if slack >= 0:
                    best[row] = slack
        if len(best) > per:
            best = dict(sorted(best.items(), key=lambda kv: (kv[1], kv[0]))[:per])
    yield from best


def refine(matrix, target, solution):
    """Project the proposed active basis back toward the inclusion equations.

    This reduces the size of the uniform completion. Every outcome of
    this step, including fallback on a degenerate basis, still goes through
    exact integer completion and a full sign check.
    """
    active = np.flatnonzero(solution > 0)
    if len(active) < matrix.shape[0]:
        return solution
    if len(active) > matrix.shape[0]:
        active = np.sort(np.argsort(-solution)[: matrix.shape[0]])
    block = matrix[:, active].tocsc()
    try:
        lu = splu(block)
    except RuntimeError:
        return solution
    weights = solution[active].copy()
    for _ in range(3):
        weights += lu.solve(target - block @ weights)
    if np.any(weights < -1e-10) or not np.all(np.isfinite(weights)):
        return solution
    result = np.zeros_like(solution)
    result[active] = np.maximum(weights, 0)
    return (
        result
        if np.max(np.abs(matrix @ result - target)) < np.max(np.abs(matrix @ solution - target))
        else solution
    )


def mass(x, rows, anchors, cold, edge, free, cutoff):
    """Scale one unit of inclusion to nine tickets. Maximize the shared fill."""
    pos = {i: j for j, i in enumerate(anchors + cold)}
    u, v = zip(*[(pos[i], j) for j, row in enumerate(rows) for i in row if i != edge])
    incidence = csr_matrix((np.ones(len(u)), (u, v)), shape=(len(pos), len(rows)))
    rhs = np.ones(len(pos))
    rhs[:free] = 0
    matrix = hstack([incidence, (rhs - 1).reshape(-1, 1)], format="csr")
    # On this face all strict cold degrees are fixed. The total slack of
    # the retained rows is a constant minus fill times the sum of the
    # positive anchor prices. Scaling slack makes tiny differences visible.
    cost = np.array([-sum(x[i] for i in row) / cutoff * 1.0e8 for row in rows] + [0.0])
    require(np.all(cost >= 0), "unsafe candidate column")
    lp = linprog(
        cost,
        A_eq=matrix,
        b_eq=rhs,
        method="highs-ipm",
        bounds=(0, None),
        options={
            "primal_feasibility_tolerance": 1e-9,
            "dual_feasibility_tolerance": 1e-9,
            "ipm_optimality_tolerance": 1e-10,
        },
    )
    require(lp.success, "restricted program failed: " + lp.message)
    proposed = refine(matrix, rhs, lp.x)
    require(0 <= proposed[-1] <= 1 and np.all(proposed >= 0), "invalid proposed weights")
    return proposed[:-1]


def finish(x, ranked, middle, rows, weights, *, den=10**17):
    safe = Counter()
    for row, w in zip(rows, weights, strict=True):
        a, b = float(w).as_integer_ratio()
        num = a * K * den // b
        if num:
            safe[tuple(sorted(row))] += num
    # The edge belongs partly to anchor rows. Two middle packings cover
    # respectively all middle points and all except that boundary ID.
    used = sum(wt for row, wt in safe.items() if middle[-1] in row) // K
    require(0 <= used <= den, "edge overfilled")
    for pool, wt in ((middle, den - used), (middle[:-1], used)):
        if not wt:
            continue
        rest = _remainder(x, pool)
        require(rest is not None, "middle pack failed")
        for row in rest:
            require(sum(x[i] for i in row) <= 0, "unsafe middle ticket")
            safe[tuple(sorted(row))] += wt
    scale, full = complete(ranked, safe, den)
    return packet(x, scale, full)


def packet(x, scale, full):
    bad = sum(wt for row, wt in full.items() if sum(x[i] for i in row) > 0)
    return dict(
        scale=scale,
        b=str(Fraction(bad, scale)),
        rows=[[wt, *row] for row, wt in sorted(full.items())],
    )


def search(record, x, grid, t, s, prior, *, draws, trials, per, seed):
    ranked = sorted(x, key=lambda i: (-x[i], i))
    h = [i for i in ranked if x[i] > 8 * t]
    cold = [i for i in ranked if x[i] < -t]
    (edge,) = [i for i in ranked if x[i] == -t]
    middle = ranked[len(h) : -len(cold)]
    require(middle[-1] == edge, "unexpected boundary")
    # Hide the floor of the previous breach mass among the hottest
    # starts. Below nine, keep all nine leading degrees equal instead.
    upper = Fraction(record["upper"])
    anchors = h[int(upper) :] if upper >= K else h
    free = 1 if upper >= K else K
    available = set(anchors)
    pool = cold + [edge]
    companions = set(pool)
    columns = set()
    for row in prior:
        which = available.intersection(row)
        if which and sum(x[i] for i in row) <= 0:
            (anchor,) = which
            other = tuple(i for i in row if i != anchor)
            require(companions.issuperset(other), "unexpected anchor support")
            columns.add((anchor, *other))
    before = len(columns)
    if draws:
        rng = np.random.default_rng(seed)
        ids, discounts = proposal_sets(pool, [(-x[i] - t) / s for i in pool], draws, rng)
        for anchor in anchors:
            need = (x[anchor] - 8 * t) / s
            columns.update(additions(anchor, need, x, ids, discounts, rng, trials, per, columns))
    rows = sorted(columns)
    print(record["date"], before, "previous anchor rows,", len(rows) - before, "new.", flush=True)
    weights = mass(x, rows, anchors, cold, edge, free, s)
    data = finish(x, ranked, middle, rows, weights)
    result = audit_day(record, data, x, grid)
    gap = Fraction(data["b"]) - Fraction(record["lower"])
    print(
        record["date"],
        "b",
        float(Fraction(data["b"])),
        "residual",
        float(gap),
        "reduction",
        float(Fraction(result["gap_reduction"])),
        "rows",
        len(data["rows"]),
        "extra",
        data["scale"] - 10**17,
        flush=True,
    )
    return data


def write(data, path):
    raw = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    path.write_bytes(gzip.compress(raw, mtime=0))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--draws", type=int, default=3200000)
    p.add_argument("--trials", type=int, default=524288)
    p.add_argument("--per", type=int, default=48)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--day", action="append")
    args = p.parse_args()
    if min(args.draws, args.trials, args.per) <= 0 or args.seed < 0:
        p.error("expected positive search counts and a nonnegative seed")
    if args.out.resolve().is_relative_to(args.root.resolve()):
        p.error("choose an output outside the published results")
    days = {}
    for data in inputs(args.root):
        day = data[0]["date"]
        if args.day and day not in args.day:
            continue
        start = perf_counter()
        days[day] = search(
            *data, draws=args.draws, trials=args.trials, per=args.per, seed=args.seed
        )
        print(day, round(perf_counter() - start, 2), "seconds", flush=True)
        write(days, args.out)
    require(len(days) == (len(set(args.day)) if args.day else 7), "unknown date")


if __name__ == "__main__":
    main()
