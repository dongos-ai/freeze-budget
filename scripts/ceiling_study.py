"""Best achievable realized losses for every cap-constrained interpolation.

This diagnostic sees all outcomes. Never use it to select a live forecast.
"""

import argparse
import csv
from fractions import Fraction
import gzip
from math import isqrt
from pathlib import Path
from struct import pack

import numpy as np

from scripts.ticket_study import integer_controls, schedule
from verify_ticket import PANELS, TAPES, panel_dates, tape_digest

Q, M = 10_000_000, 16_384
UNIT = 8 * (Q * M) ** 2
RESERVES = (0, 49, 99)
NAMES = ("average", "r0", "r49", "r99", "continuous_bound")
HEADER = ("date", "method", "regret_exact", "saving", "expert", "starts")


def coefficients(base, target, labels):
    """A u² + B u + C is the absolute loss. A u² + W u is the worst charge."""
    a = b = w = c = 0
    for x, y, label in zip(base, target, labels, strict=True):
        v = [j - k for k, j in zip(x, y, strict=True)]
        dot = sum(z * k for z, k in zip(v, x, strict=True))
        a += sum(z * z for z in v)
        b += dot - Q * v[label]
        w += dot - Q * min(v)
        c += sum(z * z for z in x) - 2 * Q * x[label] + Q * Q
    return a, 2 * M * b, M * M * c, 2 * M * w


def minimize(a, b, c, w, r):
    """Return inclusive cap, earliest minimizing level and exact loss numerator."""
    if not a:
        return M, 0, c
    budget = (891 - 8 * r) * (UNIT // 1_000_000)
    cap = min(M, (isqrt(w * w + 4 * a * budget) - w) // (2 * a))
    # Nearest integer to -b/(2a), resolving exact halves downward.
    choice = min(cap, max(0, (a - 1 - b) // (2 * a)))
    return cap, choice, c + choice * (b + a * choice)


def continuous(a, b, c, cap):
    """Floor the real minimum after enlarging the cap by at most one step."""
    end = min(M, cap + 1)
    if b >= 0:
        return c
    if -b >= 2 * end * a:
        return c + end * (b + end * a)
    return c - (b * b + 4 * a - 1) // (4 * a)


def price(scores, controls, denominator):
    maxima = [
        schedule([x - y for x, y in zip(scores, column, strict=True)]) for column in controls[1:]
    ]
    expert = max(range(3), key=lambda j: maxima[j][0])
    cost, starts = maxima[expert]
    return Fraction(cost, 9 * UNIT * denominator), expert + 1, starts


def day(path, stream):
    with np.load(path, allow_pickle=False) as f:
        base, target, labels = (f[s].tolist() for s in ("base", "target", "labels"))
        controls, den = integer_controls(f["controls"])
    columns = [controls[0], [], [], [], []]
    levels = []
    for i, (x, y) in enumerate(zip(base, target, strict=True)):
        a, b, c, w = coefficients(x, y, labels[i:i+4])
        for j, reserve in enumerate(RESERVES, 1):
            cap, level, loss = minimize(a, b, c, w, reserve)
            levels.extend((cap, level))
            columns[j].append(loss * den)
            if j == 1:
                columns[-1].append(continuous(a, b, c, cap) * den)
    stream.write(pack(f"<{len(levels)}H", *levels))
    for name, scores in zip(NAMES, columns, strict=True):
        regret, expert, starts = price(scores, controls, den)
        if name == "average":
            average = regret
        yield [path.stem, name, str(regret), format(float(average - regret), ".17g"),
               expert, " ".join(map(str, starts))]


def build(root, out):
    out.mkdir(parents=True, exist_ok=False)
    for symbol in PANELS:
        source = root / symbol
        days = panel_dates(source, "tilt")
        if tape_digest(source, days) != TAPES[symbol]:
            raise ValueError("different forecast tapes")
        dest = out / symbol
        dest.mkdir()
        with (
            (dest / "levels.u16.gz").open("xb") as file,
            gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as stream,
            (dest / "daily.csv").open("x", encoding="ascii", newline="") as table,
        ):
            rows = csv.writer(table, lineterminator="\n")
            rows.writerow(HEADER)
            for date in days:
                rows.writerows(day(source / "tapes" / (date + ".npz"), stream))
        print(symbol, len(days), "sessions", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tapes", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build(args.tapes, args.out)
