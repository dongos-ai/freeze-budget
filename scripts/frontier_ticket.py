"""Build an optimal lottery on a certified historical loss tape.

Budget b means 3,270 times the maximum breach probability. Use an integer,
decimal or fraction. CSV start IDs are zero-based. Divide each integer weight
by their sum to get its ticket probability. No search or numerical solver.
"""

import argparse
from collections import Counter
import csv
from datetime import timedelta
from fractions import Fraction
import gzip
from itertools import pairwise
import json
from math import lcm
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.offsets import pack  # noqa: E402
import verify_frontier as frontier  # noqa: E402
from verify_placement import tapes  # noqa: E402
from verify_reserve import require  # noqa: E402

K, GAP = 9, 5


def support(path, size=3270):
    """Rebuild the retained support and subtract the exact decimal threshold."""
    ranked = sorted(range(len(path)), key=lambda i: (-path[i], i))
    require(len(ranked) >= size, "short tape")
    return {i: Fraction(path[i]) - Fraction(1, 10000) for i in ranked[:size]}


def charge(row, signed):
    require(len(row) == K and all(type(i) is int and i in signed for i in row), "ticket IDs")
    require(all(j - i >= GAP for i, j in pairwise(row)), "ticket spacing")
    return sum((signed[i] for i in row), Fraction()) / K


def price(weights, signed):
    """Rescore strict breaches and check all inclusion probabilities directly."""
    total = bad = 0
    cost = Fraction()
    counts = Counter()
    for row, weight in weights.items():
        require(type(weight) is int and weight > 0, "expected positive integer weights")
        loss = charge(row, signed)
        if loss > 0:
            bad += weight
            cost += loss * weight
        total += weight
        for i in row:
            counts[i] += weight
    m = len(signed)
    require(total > 0 and all(counts[i] * m == K * total for i in signed), "wrong marginals")
    return Fraction(m * bad, total), cost / total


def endpoint(packet, index, signed):
    """Complete one law on its own integer grid before mixing probabilities."""
    knot = packet["knots"][index]
    scale = knot["scale"]
    core = packet["cores"][knot["core"]]
    remaining = dict.fromkeys(signed, K * scale)
    weights = Counter()
    for rows, factor, breach in ((core, scale, False), (knot["bad"], 1, True)):
        for weight, *ids in rows:
            require(type(weight) is int and weight > 0, "invalid stored weight")
            require((charge(ids, signed) > 0) == breach, "stored ticket sign")
            weights[tuple(ids)] += weight * factor
            for i in ids:
                remaining[i] -= weight * factor
    require(all(v >= 0 and (not v or signed[i] <= 0) for i, v in remaining.items()), "residual")
    mass = len(signed) * scale - sum(weights.values())
    if mass:
        weights.update(pack(remaining, mass, K, GAP))
    require(sum(weights.values()) == len(signed) * scale, "wrong total weight")
    return weights


def lottery(packet, points, signed, budget):
    """Return integer ticket weights, actual b and expected positive overrun."""
    require(type(budget) in (int, Fraction), "use an exact budget")
    require(budget >= points[0][0], f"infeasible budget, minimum is {points[0][0]}")
    target = min(Fraction(budget), points[-1][0])
    right = next(i for i, (b, _) in enumerate(points) if b >= target)
    mix = [(right, Fraction(1))]
    if target < points[right][0]:
        lo, hi = points[right - 1][0], points[right][0]
        alpha = (target - lo) / (hi - lo)
        mix = [(right - 1, 1 - alpha), (right, alpha)]

    probabilities = Counter()
    optimum = Fraction()
    for index, share in mix:
        law = endpoint(packet, index, signed)
        require(price(law, signed) == points[index], "endpoint disagrees with certificate")
        optimum += share * points[index][1]
        factor = share / sum(law.values())
        for row, weight in law.items():
            probabilities[row] += factor * weight
    # Coalesce identical schedules, then use the least common denominator.
    denominator = lcm(*(p.denominator for p in probabilities.values()))
    weights = {row: int(p * denominator) for row, p in sorted(probabilities.items())}
    require(sum(weights.values()) == denominator, "mixture does not sum to one")
    actual, overrun = price(weights, signed)
    require((actual, overrun) == (target, optimum), "mixture missed the certified frontier")
    return weights, actual, overrun


def reconstruct(root, day, budget):
    reports = frontier.verify(root)
    selected = {r["date"]: r["points"] for r in reports}
    require(day in selected, "date outside the certified panel")
    with gzip.open(root / "frontier/certificates.json.gz", "rt", encoding="utf8") as f:
        packet = next(p for p in json.load(f) if p["date"] == day)
    start, length, _ = frontier.CALENDARS["tilt"]
    days = [(start + timedelta(days=i)).isoformat() for i in range(length)]
    _, paths = tapes(root / "placement/tilt.npz", days)
    signed = support(paths[days.index(day)])
    return signed, lottery(packet, selected[day], signed, budget)


def export(path, weights, signed):
    with path.open("x", newline="", encoding="ascii") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["weight", "breach", *(f"start_{i}" for i in range(1, K + 1))])
        for row, weight in weights.items():
            writer.writerow([weight, int(charge(row, signed) > 0), *row])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=frontier.ROOT)
    parser.add_argument("--date", default="2026-11-08")
    parser.add_argument("--budget", default="117/2")
    parser.add_argument("--csv", type=Path, help="write a new CSV, refusing to overwrite")
    args = parser.parse_args(argv)
    try:
        budget = Fraction(args.budget)
        signed, (weights, b, overrun) = reconstruct(args.root, args.date, budget)
        if args.csv:
            export(args.csv, weights, signed)
    except (OSError, ValueError, ZeroDivisionError) as exc:
        parser.error(str(exc))
    probability = b / len(signed)
    print(f"{args.date} | {len(weights):,} distinct tickets | total weight {sum(weights.values())}")
    print(f"Requested cap b={budget} ({float(budget / len(signed)):.8%})")
    print(f"Actual breaches b={b} ({float(probability):.8%})")
    print(f"Expected overrun {float(overrun * 10**6):.8f} millionths per miss")
    print(f"Mean overrun given breach {float(overrun * 10**6 / probability):.8f} millionths per miss")


if __name__ == "__main__":
    main()
