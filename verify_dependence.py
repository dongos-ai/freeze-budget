"""Reprice the two joint laws on archived placement tapes. Python 3.10+, offline.

This verifies the conditional distributions and summaries on supplied losses.
It cannot authenticate forecasts, identify a live outage law or revise a gate.
"""

import argparse
import csv
from fractions import Fraction
from math import gcd
from pathlib import Path
from statistics import fmean
from zipfile import BadZipFile
import zlib

from verify_placement import COUNTS, POLICIES, ROOT, check_caps, check_midpoint, inputs, rank, tapes
from verify_reserve import number, records, require
from verify_tilt import N

K, GAP = 9, 5
LIMIT, TOL = Fraction(1, 10_000), 1e-14
# All finite binary64 inputs are multiples of 2**-1074. Use a fixed grid
# here, independent of the calculator's data-dependent denominator.
UNIT = 1 << 1074
SCALE = LIMIT.denominator * UNIT
CAPS = {N: "r100", 3270: "r110"}
FIELDS = (
    "split",
    "date",
    "policy",
    "starts",
    "mean",
    "chronological",
    "incidence",
    "upper",
    "separated",
    "separated_incidence",
    "above",
    "feasible",
)


def legal(ids):
    """Exact spacing test for one sorted list of distinct starts, including empty.

    A run of c starts within five time slots owns 9c consecutive tickets.
    For some offset two tickets collide iff 9c exceeds the offset period m.
    So every floor(m/9)+1 consecutive starts must span at least five slots.
    """
    width = len(ids) // K
    return width >= GAP or all(ids[i + width] - ids[i] >= GAP for i in range(len(ids) - width))


def _charge(value):
    a, b = float(value).as_integer_ratio()
    # b is a power of two, so UNIT/b is 2**(1075 - b.bit_length()).
    return (LIMIT.denominator * a - b) << (1075 - b.bit_length())


def chronological(values):
    return _chronological([_charge(x) for x in values])


def _chronological(charges):
    """Bucket start tickets by offset and count their multiplicities exactly."""
    # Divide all integer lengths by the common divisor. Each remaining offset
    # stands for exactly g original offsets. Each start owns K/g tickets.
    g = gcd(len(charges), K)
    period = len(charges) // g
    tickets = [x for x in charges for _ in range(K // g)]
    positive_sum = breaches = 0
    mixed = False
    for j in range(period):
        batch = tickets[j::period]
        excess = sum(batch)
        if excess > 0:
            positive_sum += excess
            breaches += 1
        # Strict Jensen gap iff some schedule straddles the kink.
        if not mixed:
            mixed = min(batch) < 0 < max(batch)
    return positive_sum / (K * period * SCALE), breaches / period, mixed


def cell(path, ids):
    """Recover separated prices from contributions without enumerating that law."""
    require(ids and legal(ids), "invalid chronological support")
    charges = [_charge(path[i]) for i in ids]
    high = [i for i, x in zip(ids, charges) if x > 0]
    low = [i for i, x in zip(ids, charges) if x <= 0]
    feasible = legal(high) and legal(low)
    cost, chance, mixed = _chronological(charges)
    # Each included start has normalized weight 1/m. In the high group,
    # positive part is linear. The other group contributes exactly zero.
    raw = sum(charges)
    denominator = len(ids) * SCALE
    upper = sum(x for x in charges if x > 0) / denominator
    mean = (raw + len(ids) * UNIT) / denominator
    require(max(0, raw) / denominator <= cost <= upper, "Jensen bounds")
    return dict(
        mean=mean,
        chronological=cost,
        incidence=chance,
        upper=upper,
        separated=upper if feasible else None,
        separated_incidence=len(high) / len(ids) if feasible else None,
        above=len(high),
        feasible=int(feasible),
    ), feasible and mixed


def index_rows(rows, calendars):
    keys = [
        (s, d, p, str(n))
        for s, days in calendars.items()
        for p in POLICIES
        for n in CAPS
        for d in days
    ]
    require(len(rows) == len(keys), "wrong number of dependence rows")
    for r, key in zip(rows, keys, strict=True):
        require(
            tuple(r) == FIELDS and tuple(r[k] for k in FIELDS[:4]) == key,
            f"wrong columns or identity at {key}",
        )
    return dict(zip(keys, rows, strict=True))


def compare(row, expected, label):
    for k, value in expected.items():
        if value is None:
            ok = row[k] == ""
        elif type(value) is int:
            ok = row[k] == str(value)
        else:
            actual = number(row[k])
            ok = abs(actual - value) <= TOL and (-1 if k == "mean" else 0) <= actual <= 1
        require(ok, f"{label} {k} expected {value}, found {row[k]}")


def verify(root=ROOT):
    root = Path(root)
    panels = {s: inputs(root / "tilt", s) for s in COUNTS}
    table = index_rows(
        list(records(root / "dependence/daily.csv")), {s: d for s, (d, _) in panels.items()}
    )
    results = {}
    for split, (days, by) in panels.items():
        losses = tapes(root / "placement" / f"{split}.npz", days)
        check_midpoint(list(records(root / "tilt" / f"{split}_paths.csv")), days, losses)
        for policy, series in zip(POLICIES, losses, strict=True):
            for d, path in zip(days, series, strict=True):
                order = rank(path)
                original = by[d, policy]
                check_caps(path, order, original, f"{split} {d} {policy}")
                for n, cap in CAPS.items():
                    key = (split, d, policy, str(n))
                    ids = range(N) if n == N else sorted(order[:n])
                    result, strict = cell(path, ids)
                    require(abs(result["mean"] - original[cap]) <= TOL, f"{key} original mean")
                    compare(table[key], result, key)
                    results.setdefault((split, policy, n), {})[d] = (result, strict)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="?", type=Path, default=ROOT)
    try:
        results = verify(parser.parse_args().results)
    except (
        ValueError,
        TypeError,
        ArithmeticError,
        OSError,
        KeyError,
        SyntaxError,
        BadZipFile,
        RuntimeError,
        zlib.error,
        csv.Error,
    ) as exc:
        parser.exit(1, f"Dependence verification failed: {exc}\n")
    print("Feasible dates only. Expected excess in millionths, then breach probability.")
    for (split, p, n), days in results.items():
        kept = [r for r, _ in days.values() if r["feasible"]]
        strict = sum(flag for _, flag in days.values())
        label = f"{split:6} {p:7} {n}  {len(kept)}/{len(days)} feasible  {strict} strict"
        if kept:
            a, b, x, y = (
                fmean(r[k] for r in kept)
                for k in ("chronological", "separated", "incidence", "separated_incidence")
            )
            label += f"  {a * 1e6:.3f} -> {b * 1e6:.3f}  {x:.2%} -> {y:.2%}"
        print(label)
    print("Historical stress only. Bridge coverage still failed. No observed outage frequencies.")


if __name__ == "__main__":
    main()
