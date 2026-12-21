"""Construct lotteries and supporting prices for the frequency/overrun frontier.

All searches are exploratory on fixed tapes. A failed search is not a bound.
Use verify_frontier.py to check the result independently of these routines.
"""

import argparse
from collections import Counter
import csv
from fractions import Fraction
import gzip
from itertools import pairwise
import json
from math import lcm
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.breach_study import unavoidable, occupancy
from scripts.frontier_prices import frontier
from scripts.joint_certificate import GAP, K, M, signed_ticks
from scripts.lower_certificates import _remainder
from scripts.offsets import pack


def _exchange(rows, forced, gap):
    """Spread unavoidable starts across breaching tickets by legal swaps.

    Every initial row is spaced. A repair preserves the two row sizes
    and every occurrence, and strictly reduces the empty-row count.
    """

    def swap(receiver):
        for donor in rows:
            if sum(i in forced for i in donor) < 2:
                continue
            for p, i in enumerate(donor):
                if i not in forced:
                    continue
                for q, j in enumerate(receiver):
                    if all(abs(t - j) >= gap for t in donor if t != i) and all(
                        abs(t - i) >= gap for t in receiver if t != j
                    ):
                        donor[p], receiver[q] = j, i
                        return True
        return False

    for row in rows:
        if not forced.intersection(row) and not swap(row):
            raise ArithmeticError("forced-start exchange failed")
    return [tuple(sorted(row)) for row in rows]


def hot(masses, b, forced, k=K, gap=GAP):
    """Realize an LP incidence vector. Verify every count after reassignment."""
    d = lcm(b.denominator, *(v.denominator for v in masses.values()))
    counts = {i: int(v * d) for i, v in masses.items()}
    if any(n <= 0 or n > k * d for n in counts.values()) or any(
        counts.get(i) != k * d for i in forced
    ):
        raise ArithmeticError("invalid incidence")
    size = int(b * d)
    if size > 50_000:
        raise ArithmeticError("ticket expansion exceeds the constructor's limit")
    packed = pack(counts, size, k, gap)
    rows = [list(row) for row, n in packed.items() for _ in range(n)]
    repaired = _exchange(rows, forced, gap)
    if Counter(i for row in repaired for i in row) != counts or any(
        not forced.intersection(row) or any(j - i < gap for i, j in pairwise(row))
        for row in repaired
    ):
        raise ArithmeticError("invalid hot ticket")
    return d, Counter(repaired)


def encode(rows):
    return [[weight, *row] for row, weight in sorted(rows.items())]


def make_core(cost, ranked, used):
    """Keep the same certified safe tickets at all knots.

    Leave at least K*GAP nonpositive IDs outside both this core and every
    hot set. The residual offset construction can then tolerate even five
    consecutive starts at full weight.
    """
    remaining = [i for i in ranked if i not in used]
    fill = K * GAP + len(remaining) % K
    free = {i for i in remaining if cost[i] <= 0}
    if len(free) < fill:
        raise ArithmeticError("not enough nonpositive padding")
    pad = set([i for i in remaining if i in free][:fill])
    ids = [i for i in remaining if i not in pad]
    core = _remainder(cost, ids)
    if core is None or any(
        sum(cost[i] for i in row) > 0 or any(j - i < GAP for i, j in pairwise(row)) for row in core
    ):
        raise ArithmeticError("cannot pack common safe core")
    if Counter(i for row in core for i in row) != dict.fromkeys(ids, K):
        raise ArithmeticError("wrong core degree")
    return Counter(core)


def day_law(tape, day):
    ticks, unit = signed_ticks(tape)
    ranked = sorted(range(len(ticks)), key=lambda i: (-ticks[i], i))[:M]
    forced = unavoidable(ticks, ranked)
    first = max(len(forced), K * occupancy(forced))
    if len(forced) != int(day["forced"]) or first != int(day["breaches"]):
        raise ValueError("unexpected inherited endpoint")
    parts = frontier(ticks, ranked, forced, first)
    plans = [(part.left, part.start) for part in parts] + [(parts[-1].right, parts[-1].end)]
    used = {i for _, u in plans for i in u}
    core = make_core(ticks, ranked, used)
    spare = set(ranked) - {i for row in core for i in row}
    knots = []
    for b, u in plans:
        try:
            d, law = hot(u, b, forced)
        except (ValueError, ArithmeticError) as err:
            raise ArithmeticError(f"b={b}, hot construction: {err}") from err
        counts = {i: d * K - int(d * u.get(i, 0)) for i in spare}
        # Explicitly construct the remaining rows here. The release need
        # only store the core, hot rows and the integer denominator.
        safe = pack(counts, int((len(spare) - b) * d))
        if any(sum(ticks[i] for i in r) > 0 for r in safe) or any(
            sum(ticks[i] for i in r) <= 0 for r in law
        ):
            raise ArithmeticError("ticket has wrong sign")
        cost = sum(ticks[i] * n for r, n in law.items() for i in r)
        overrun = Fraction(cost, M * K * d * unit)
        knots.append(dict(b=str(b), scale=d, core=0, bad=encode(law), overrun=str(overrun)))
    duals = [
        dict(
            total=str(Fraction(p.total, unit)),
            windows=[[i, str(Fraction(v, unit))] for i, v in sorted(p.windows.items())],
        )
        for p in parts
    ]
    return dict(date=day["date"], cores=[encode(core)], knots=knots, duals=duals)


def main():
    import numpy as np

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    with (args.root / "breach/daily.csv").open(newline="", encoding="ascii") as stream:
        days = list(csv.DictReader(stream))
    with np.load(args.root / "placement/tilt.npz", allow_pickle=False) as data:
        if [r["date"] for r in days] != data["dates"].tolist():
            raise ValueError("misaligned calendars")
        tapes = data["tilted"].tolist()
    results = []
    failures = []
    for day, tape in zip(days, tapes, strict=True):
        top = int(day["min_overrun"])
        if top != K * int(day["forced"]) or top <= int(day["breaches"]):
            continue
        try:
            result = day_law(tape, day)
        except (ArithmeticError, ValueError) as err:
            failures.append(day["date"])
            print(day["date"], "open:", err, flush=True)
            continue
        results.append(result)
        knots = result["knots"]
        print(
            day["date"],
            len(knots),
            "knots,",
            sum("/" in r["b"] for r in knots),
            "fractional,",
            sum(bool(r["windows"]) for r in result["duals"]),
            "window prices,",
            knots[0]["b"],
            "to",
            knots[-1]["b"],
            flush=True,
        )
    if failures or len(results) != 20:
        raise ArithmeticError(f"got {len(results)} complete, failed on {failures}")
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "certificates.json.gz").open("wb") as f:
        with gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as g:
            g.write(json.dumps(results, sort_keys=True, separators=(",", ":")).encode("ascii"))


if __name__ == "__main__":
    main()
