"""A short certificate of impossibility, or a full audit with --exact.

For an upper bound on savings, the challenger need only be evaluated against
one fixed expert and one legal schedule. Average always needs the full max.
--exact reconstructs every cap and level, proves that all submitted schedules
are global maxima, and prices the paired intervals.
"""

import argparse
import csv
from fractions import Fraction
import gzip
from itertools import pairwise
import json
from pathlib import Path
from statistics import fmean
from struct import iter_unpack

from scripts.calendar_replay import intervals
from scripts.ceiling_bound import check, check_trace
from scripts.ticket_prices import (
    GAP, GRID, K, LEVELS, N, SCALE, _controls, _load, _losses, _optimum,
)
from verify_ticket import CALENDAR, PANELS, TAPES, panel_dates, require, tape_digest

ROOT = Path(__file__).resolve().parent / "results"
RESERVES = (0, 49, 99)
METHODS = ("average", "r0", "r49", "r99", "continuous_bound")
FIELDS = "date method regret_exact saving expert starts".split()


def relaxed(base, target, labels, cap):
    """Obtain the quadratic independently by three direct distance evaluations."""
    def evaluate(step):
        return sum(
            ((LEVELS - step) * x + step * y - GRID * LEVELS * (t == c)) ** 2
            for a, b, c in zip(base, target, labels, strict=True)
            for t, (x, y) in enumerate(zip(a, b, strict=True))
        )
    zero, one, two = map(evaluate, range(3))
    h = two - 2 * one + zero
    require(h >= 0 and h % 2 == 0, "loss curvature")
    slope = one - zero - h // 2
    stop = min(cap + 1, LEVELS)
    if 0 < -slope < h * stop:
        # Twice the curvature coefficient is h. Floor the exact rational.
        return (2 * h * zero - slope**2) // (2 * h)
    return min(zero, evaluate(stop))


def maximum(scores, controls):
    return max(
        (_optimum([a - b for a, b in zip(scores, control, strict=True)]), -j)
        for j, control in enumerate(controls[1:], 1)
    )


def record(data, day, method):
    row = next(data, None)
    require(row and None not in row and (row["date"], row["method"]) == (day, method),
            f"wrong row for {day} {method}")
    ids = list(map(int, row["starts"].split()))
    require(len(ids) == K and 0 <= ids[0] and ids[-1] < N and
            all(j-i >= GAP for i,j in pairwise(ids)), "ineligible schedule")
    expert = int(row["expert"])
    require(1 <= expert <= 3, "expert index")
    return ids, expert, Fraction(row["regret_exact"]), row["saving"]


def day_check(path, data, stream, exact):
    a, b, labels, levels, raw = _load(path)
    controls, shift = _controls(raw)
    unit = SCALE << shift
    blob = stream.read(12 * N)
    require(len(blob) == 12 * N, "incomplete level packet")
    cols = list(zip(*iter_unpack("<6H", blob), strict=True))
    caps, chosen = [list(col) for col in cols[::2]], [list(col) for col in cols[1::2]]
    require(all(max(col) <= LEVELS for col in cols), "out of range level")
    base = controls[0]
    variants = {"average": base}
    if exact:
        published = _losses(a, b, labels, levels[2:], base, shift)
        for j, reserve in enumerate(RESERVES):
            losses = check_trace(a, b, labels, caps[j], chosen[j], reserve)
            scores = [x << shift for x in losses]
            variants["r"+str(reserve)] = scores
            require(all(x <= y for x, y in zip(scores, published[j], strict=True)),
                    "hindsight exceeded cost of online choices")
        variants["continuous_bound"] = [
            relaxed(a[i], b[i], labels[i:i+4], caps[0][i]) << shift for i in range(N)
        ]
        require(all(d <= x <= y <= z for x, y, z, d in zip(
            variants["r0"], variants["r49"], variants["r99"], variants["continuous_bound"], strict=True
        )), "violated pointwise ordering")

    savings = {}
    for method in METHODS:
        ids, expert, stated, saving = record(data, path.stem, method)
        if method in variants:
            scores = variants[method]
            value, neg = maximum(scores, controls)
            require(expert == -neg and stated == Fraction(value, K * unit), "suboptimal regret")
            paid = sum(scores[i] for i in ids)
        else:
            # One adversarial schedule suffices to lower bound maximum regret.
            paid = 0
            j = 0 if method == "continuous_bound" else METHODS.index(method) - 1
            for i in ids:
                xs = a[i], b[i], labels[i:i+4]
                amount = check(*xs, caps[j][i], chosen[j][i], 891 - 8 * RESERVES[j])
                if method == "continuous_bound":
                    amount = relaxed(*xs, caps[j][i])
                paid += amount << shift
        price = paid - sum(controls[expert][i] for i in ids)
        require(stated == Fraction(price, K * unit), "witness price")
        if method == "average":
            average = stated
        require(saving == format(float(average - stated), ".17g"), "incorrect saving")
        savings[method] = average - stated
    return savings


def verify(root=ROOT, *, receipts=None, exact=False):
    dest = receipts or root / "ceiling"
    result = {}
    for symbol in PANELS:
        folder = root / "ticket" / symbol
        days = panel_dates(folder, "tilt")
        require(len(days) == 76 and tape_digest(folder, days) == TAPES[symbol], "tape panel")
        with (
            gzip.open(dest/symbol/"levels.u16.gz", "rb") as stream,
            (dest/symbol/"daily.csv").open(encoding="ascii", newline="") as csvfile,
        ):
            data = csv.DictReader(csvfile)
            require(data.fieldnames == FIELDS, "fields")
            rows = [day_check(folder/"tapes"/(d+".npz"), data, stream, exact) for d in days]
            require(next(data, None) is None and not stream.read(1), "extra decision data")
        series = {m:[r[m] for r in rows] for m in METHODS[1:]}
        stats = intervals(days, *CALENDAR["tilt"], series) if exact else {}
        result[symbol] = {
            m: dict(
                mean=fmean(values), minimum=float(min(values)), maximum=float(max(values)),
                best_day=days[values.index(max(values))],
                below_target=sum(v < Fraction(1,200) for v in values),
                interval=stats.get(m),
            ) for m,values in series.items()
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--exact", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    outcomes = verify(args.root, receipts=args.receipts, exact=args.exact)
    if args.json:
        print(json.dumps(outcomes, allow_nan=False, indent=2))
    else:
        print("Verified all per-start optima and schedules." if args.exact
              else "Verified per-date upper bounds on savings with a legal schedule per method.")
        for panel, group in outcomes.items():
            for name, row in group.items():
                print(f"{panel} {name} maximum saving <= {row['maximum']:.12g}, "
                      f"{row['below_target']}/76 below 0.005")
