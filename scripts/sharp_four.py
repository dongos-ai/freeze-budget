"""Reconstruct the October 4 optimum from a discovered incidence basis.

Run python -B -m scripts.sharp_four results output.json.gz. The basis fixes
candidate safe columns only. Both masses and prices are solved afresh, then
checked against all schedules, including columns outside the search space.
See docs/SHARP-FOUR.md for the reduction and the exploratory search history.
"""

import argparse
from collections import Counter
import csv
from fractions import Fraction
import gzip
from itertools import combinations, pairwise
import json
from math import gcd, lcm
from pathlib import Path

import numpy as np

from scripts.joint_certificate import GAP, K, M, require
from scripts.lower_certificates import _remainder
from scripts.offsets import complete

DAY = "2026-10-04"

# Each row is one optional anchor by descending loss (0 = start 404),
# then eight companions by chronological rank among the 72 strictly cold
# IDs and the one boundary ID. All ranks are zero-based. Five basic
# variables turn out to be zero. Even those columns constrain the dual.
BASIS = (
    (0, 11, 26, 31, 32, 40, 47, 68, 71),
    (1, 2, 11, 25, 26, 29, 45, 47, 72),
    (1, 7, 8, 11, 27, 33, 35, 44, 68),
    (1, 7, 13, 18, 26, 31, 36, 47, 70),
    (1, 8, 12, 21, 22, 44, 47, 68, 71),
    (1, 10, 26, 33, 39, 44, 47, 48, 72),
    (2, 0, 25, 27, 32, 45, 49, 68, 69),
    (2, 1, 12, 17, 22, 23, 32, 69, 72),
    (2, 2, 9, 10, 14, 16, 31, 44, 56),
    (2, 4, 12, 20, 25, 31, 34, 44, 61),
    (2, 5, 12, 20, 25, 33, 42, 70, 71),
    (2, 10, 17, 23, 27, 29, 32, 40, 49),
    (2, 11, 22, 24, 43, 49, 59, 66, 68),
    (2, 11, 27, 29, 40, 60, 67, 70, 72),
    (2, 12, 21, 22, 35, 44, 61, 70, 71),
    (2, 13, 16, 20, 27, 44, 45, 66, 72),
    (2, 13, 29, 31, 35, 45, 59, 69, 72),
    (3, 1, 9, 12, 17, 33, 67, 68, 71),
    (3, 1, 10, 12, 21, 29, 43, 57, 72),
    (3, 2, 21, 33, 35, 44, 49, 63, 71),
    (3, 3, 5, 9, 11, 20, 22, 36, 43),
    (3, 5, 7, 16, 20, 22, 24, 33, 34),
    (3, 5, 7, 26, 29, 40, 43, 49, 61),
    (3, 7, 24, 25, 29, 36, 42, 64, 72),
    (3, 8, 11, 36, 40, 42, 44, 56, 59),
    (3, 11, 19, 20, 43, 54, 64, 68, 72),
    (3, 12, 14, 20, 22, 26, 32, 53, 58),
    (4, 0, 8, 33, 43, 45, 49, 50, 63),
    (4, 1, 18, 23, 25, 33, 35, 51, 61),
    (4, 1, 18, 29, 42, 49, 58, 67, 70),
    (4, 2, 12, 14, 16, 45, 67, 70, 71),
    (4, 2, 18, 23, 25, 43, 59, 69, 70),
    (4, 3, 12, 19, 25, 27, 31, 60, 67),
    (4, 8, 10, 23, 40, 48, 52, 59, 71),
    (4, 8, 10, 23, 40, 48, 60, 63, 71),
    (4, 8, 12, 24, 41, 64, 67, 69, 70),
    (4, 9, 16, 25, 41, 42, 56, 69, 71),
    (4, 9, 24, 32, 34, 48, 50, 61, 72),
    (4, 11, 27, 29, 32, 38, 48, 56, 59),
    (5, 0, 11, 20, 48, 58, 65, 69, 71),
    (5, 0, 13, 25, 34, 42, 49, 64, 69),
    (5, 1, 4, 25, 40, 44, 53, 59, 65),
    (5, 1, 13, 19, 34, 41, 48, 65, 72),
    (5, 2, 3, 6, 22, 41, 49, 61, 63),
    (5, 2, 3, 24, 25, 33, 34, 42, 53),
    (5, 2, 9, 24, 36, 41, 54, 58, 69),
    (5, 2, 16, 18, 45, 48, 49, 52, 64),
    (5, 2, 17, 23, 31, 36, 41, 42, 60),
    (5, 6, 8, 24, 25, 41, 42, 48, 64),
    (5, 7, 16, 24, 33, 34, 37, 54, 59),
    (5, 10, 16, 21, 27, 36, 42, 65, 67),
    (6, 0, 8, 17, 42, 49, 52, 64, 65),
    (6, 1, 3, 6, 10, 37, 53, 60, 63),
    (6, 1, 21, 33, 34, 50, 54, 61, 63),
    (6, 2, 4, 42, 43, 49, 55, 58, 63),
    (6, 3, 12, 23, 34, 48, 59, 62, 71),
    (6, 3, 22, 24, 51, 58, 62, 64, 71),
    (6, 4, 20, 29, 38, 48, 52, 60, 67),
    (6, 5, 14, 17, 33, 38, 60, 67, 69),
    (6, 5, 20, 29, 42, 46, 48, 52, 60),
    (6, 6, 11, 17, 43, 56, 59, 65, 67),
    (6, 6, 19, 23, 27, 37, 41, 48, 65),
    (6, 13, 21, 35, 38, 41, 52, 56, 60),
    (6, 13, 21, 35, 38, 41, 56, 60, 63),
    (7, 0, 6, 35, 38, 41, 50, 61, 65),
    (7, 2, 5, 17, 23, 32, 53, 60, 64),
    (7, 2, 6, 43, 48, 51, 52, 63, 66),
    (7, 3, 16, 17, 21, 24, 34, 54, 56),
    (7, 7, 19, 37, 42, 51, 53, 61, 67),
    (7, 9, 14, 24, 38, 53, 59, 63, 66),
    (8, 0, 4, 14, 34, 41, 45, 54, 61),
    (8, 3, 5, 14, 34, 41, 45, 51, 52),
    (8, 3, 5, 29, 38, 42, 51, 52, 54),
    (8, 4, 9, 19, 37, 50, 56, 58, 66),
    (8, 5, 14, 18, 21, 51, 56, 63, 67),
    (8, 9, 19, 37, 51, 54, 60, 64, 67),
    (9, 0, 4, 15, 28, 30, 39, 46, 64),
    (9, 3, 15, 17, 23, 30, 46, 54, 67),
    (9, 3, 15, 17, 28, 39, 46, 61, 67),
    (9, 3, 23, 28, 30, 48, 54, 65, 67),
    (9, 15, 28, 30, 39, 46, 55, 57, 62),
)


def solve(matrix, rhs):
    """Fraction-free elimination on a square integer system, with row swaps."""
    n = len(matrix)
    require(n > 0 and len(rhs) == n and all(len(row) == n for row in matrix), "system shape")
    a = [list(row) + [b] for row, b in zip(matrix, rhs, strict=True)]
    divisor = 1
    for j in range(n):
        k = next((k for k in range(j, n) if a[k][j]), None)
        require(k is not None, "singular incidence basis")
        a[j], a[k] = a[k], a[j]
        pivot = a[j][j]
        for row in a[j + 1 :]:
            mult = row[j]
            for k in range(j + 1, n + 1):
                row[k], rem = divmod(pivot * row[k] - mult * a[j][k], divisor)
                require(rem == 0, "inexact elimination")
        divisor = pivot
    result = [Fraction()] * n
    for i in reversed(range(n)):
        value = Fraction(a[i][-1]) - sum(a[i][j] * result[j] for j in range(i + 1, n))
        result[i] = value / a[i][i]
    return result


def inputs(root):
    def read(panel, field):
        with (root / panel / "daily.csv").open(newline="", encoding="ascii") as stream:
            (value,) = (row[field] for row in csv.DictReader(stream) if row["date"] == DAY)
        return Fraction(value)

    t, s = read("breach", "price"), read("fractional", "cutoff")
    with np.load(root / "placement/tilt.npz", allow_pickle=False) as data:
        (j,) = np.flatnonzero(data["dates"] == DAY)
        tape = data["tilted"][j].tolist()
    ids = sorted(range(len(tape)), key=lambda i: (-tape[i], i))[:M]
    raw = {i: Fraction(tape[i]) - Fraction(1, 10000) for i in ids}
    unit = lcm(t.denominator, s.denominator, *(v.denominator for v in raw.values()))
    return ids, {i: int(v * unit) for i, v in raw.items()}, int(t * unit), int(s * unit)


def incidence(hot, cold, edge):
    anchors = hot[21:]
    pool = sorted([*cold, edge])
    equations = anchors[1:] + cold
    columns = [tuple(sorted([anchors[j], *(pool[k] for k in rest)])) for j, *rest in BASIS]
    matrix = [[int(i in row) for row in columns] for i in equations]
    objective = [int(anchors[0] in row) for row in columns]
    mass = solve(matrix, [1] * len(equations))
    dual = solve(list(zip(*matrix, strict=True)), objective)
    require(min(mass) >= 0, "negative column mass")
    weights = dict(zip(columns, mass, strict=True))
    prices = dict.fromkeys(hot[:22], Fraction(1))
    prices.update((i, -w) for i, w in zip(equations, dual, strict=True))
    mu = sum(w for row, w in weights.items() if anchors[0] in row)
    nu = sum(w for row, w in weights.items() if edge in row)
    require(mu == sum(dual) and 0 < nu == 8 * mu < 1, "incidence balance")
    return weights, prices, nu


def single_anchor(pool, anchors):
    """Largest price of a safe single-anchor row per anchor, or None if absent.

    Inputs map positions to integer pairs. A companion contributes discount
    and price. An anchor requires a total discount and contributes its price.
    Ordered by position, all legal eight-companion sets split uniquely into
    two legal quartets. Only the join between them still needs a gap check.
    """
    require(8 <= len(pool) <= 80 and anchors, "pricing size")
    limit = (1 << 63) - 1
    for coords in (pool, anchors):
        require(all(type(i) is int and abs(i) <= limit // 2 for i in coords), "position range")
        require(
            all(type(z) is int and abs(z) <= limit // 9 for pair in coords.values() for z in pair),
            "pricing range",
        )
    ids = np.array(sorted(pool), dtype=np.int64)
    discounts, prices = np.array([pool[i] for i in ids.tolist()], dtype=np.int64).T
    ix = np.fromiter(combinations(range(len(ids)), 4), dtype=np.dtype(("i2", (4,))))
    ix = ix[(np.diff(ids[ix], axis=1) >= GAP).all(axis=1)]
    sums = discounts[ix].sum(axis=1)
    order = sums.argsort()
    ix, sums = ix[order], sums[order]
    values = prices[ix].sum(axis=1)
    # Filter quartets colliding with the anchor before the suffix maximum.
    conflicts = {
        i: (np.abs(ids[ix] - i) < GAP).any(axis=1) for i in anchors if min(np.abs(ids - i)) < GAP
    }
    best = dict.fromkeys(anchors)
    for j in range(3, len(pool) - 4):
        left = np.flatnonzero(ix[:, 3] == j)
        right = np.flatnonzero(ids[ix[:, 0]] >= int(ids[j]) + GAP)
        if not len(left) or not len(right):
            continue
        for i, (required, price) in anchors.items():
            blocked = conflicts.get(i)
            a = left if blocked is None else left[~blocked[left]]
            b = right if blocked is None else right[~blocked[right]]
            if not len(a) or not len(b):
                continue
            suffix = np.maximum.accumulate(values[b][::-1])[::-1]
            cut = np.searchsorted(sums[b], required - sums[a])
            ok = cut < len(b)
            if ok.any():
                candidate = price + int((values[a[ok]] + suffix[cut[ok]]).max())
                if best[i] is None or candidate > best[i]:
                    best[i] = candidate
    return best


def prove(ids, x, t, s, hot, cold, prices):
    """Prove that no safe schedule has positive total price."""
    require(
        t > 0
        and s > 0
        and set(prices) == set(hot + cold)
        and all(0 < prices[i] <= 1 for i in hot)
        and all(prices[i] < 0 for i in cold),
        "price signs",
    )
    cheapest = sum(x[i] for i in ids[-8:])
    require(all(x[i] + cheapest > 0 for i in hot[:21]), "unproved forced start")
    for i in ids:
        # For two or more hot starts, the previous safe-price inequality has
        # at least 9t slack. A perturbation of at most t per ID preserves it.
        y = max(x[i] - 8 * t, 0) - max(-x[i] - t, 0)
        require(s * prices.get(i, 0) <= y + t, "multi-anchor price")

    # Any p zero-price companions can be replaced in the relaxed problem by
    # the p cheapest such IDs. Their virtual positions never conflict.
    zeros = [i for i in reversed(ids) if i not in prices][:8]
    pool = {i: i for i in cold}
    pool.update({-100 + j * 6: i for j, i in enumerate(zeros)})
    # Compress discounts exactly. Rounding a required discount upwards in
    # these units preserves feasibility because every sum is a multiple.
    unit = gcd(*(x[i] + t for i in pool.values()))
    den = lcm(*(w.denominator for w in prices.values()))
    companions = {
        slot: ((-x[i] - t) // unit, int(den * prices.get(i, 0))) for slot, i in pool.items()
    }
    anchors = {i: (-((8 * t - x[i]) // unit), int(den * prices[i])) for i in hot[21:]}
    best = single_anchor(companions, anchors)
    require(all(value is None or value <= 0 for value in best.values()), "single-anchor price")
    return sum(prices.values())


def construct(ids, x, hot, cold, edge, weights, prices, nu):
    """Restore the two middle layers and the residual breach tickets."""
    scale = lcm(*(v.denominator for v in [*weights.values(), *prices.values()]))
    safe = Counter()
    for row, w in weights.items():
        if w:
            safe[row] += K * int(scale * w)
    middle = ids[len(hot) : -len(cold)]
    require(middle[-1] == edge, "wrong middle boundary")
    for group, fraction in ((middle, 1 - nu), (middle[:-1], nu)):
        layer = _remainder(x, group)
        require(layer is not None, "no middle construction")
        for row in layer:
            safe[row] += int(scale * fraction)
    require(all(sum(x[i] for i in row) < 0 for row in safe), "unsafe candidate")
    final, lottery = complete(ids, safe, scale)
    require(final == scale, "residual scale changed")
    appearances = Counter()
    breaches = 0
    for row, w in lottery.items():
        require(
            w > 0 and len(row) == K and all(j - i >= GAP for i, j in pairwise(row)),
            "illegal schedule",
        )
        for i in row:
            appearances[i] += w
        if sum(x[i] for i in row) > 0:
            breaches += w
    require(
        appearances == dict.fromkeys(ids, K * scale) and sum(lottery.values()) == M * scale,
        "incorrect inclusion probabilities",
    )
    return scale, lottery, Fraction(breaches, scale)


def certificate(root):
    ids, x, t, s = inputs(root)
    hot = [i for i in ids if x[i] > 8 * t]
    cold = [i for i in ids if x[i] < -t]
    (edge,) = (i for i in ids if x[i] == -t)
    require(len(hot) == 31 and len(cold) == 72 and hot[21] == 404 and edge == 2, "wrong tails")
    weights, prices, nu = incidence(hot, cold, edge)
    lower = prove(ids, x, t, s, hot, cold, prices)
    scale, lottery, upper = construct(ids, x, hot, cold, edge, weights, prices, nu)
    require(upper == lower, "unresolved optimality gap")
    return dict(
        date=DAY,
        scale=scale,
        b=str(upper),
        prices=[[i, int(scale * w)] for i, w in sorted(prices.items())],
        rows=[[w, *row] for row, w in sorted(lottery.items())],
    )


def encode(packet):
    return (json.dumps(packet, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    packet = certificate(args.root)
    raw = encode(packet)
    args.output.write_bytes(gzip.compress(raw, mtime=0) if args.output.suffix == ".gz" else raw)
    print(DAY, packet["b"], "expected breaches per", M, "draws,", len(packet["rows"]), "rows")
