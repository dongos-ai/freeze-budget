"""Sharp expected overrun interval on the recorded 8 November 2026 tape.

No dependencies or optimizer. Project the stored binary64 losses onto one
common integer grid containing the exact decimal limit. Each witness is a
uniform lottery over M schedules. See docs/DEPENDENCE-RESULTS.md for proof.
"""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, lcm
from pathlib import Path

N, M, K, GAP = 3597, 3270, 9, 5
DATE = "2026-11-08"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def signed_ticks(values):
    """Exact integer numerator of each stored excess minus 1/10,000."""
    pairs = [v.as_integer_ratio() for v in values]
    scale = lcm(10_000, *(b for _, b in pairs))
    return [a * (scale // b) - scale // 10_000 for a, b in pairs], scale


def bounds(ticks, support, count):
    """Bounds in units of 1/(len(support)*scale), and the size of a witness.

    On the event that any of the h largest positive starts occurs, we
    can have at most count-1 other starts per such selection. Charge the
    most negative contributions to those companion slots first. The
    resulting lower bound holds for any dependence, even without spacing.
    """
    neg = sorted(ticks[i] for i in support if ticks[i] < 0)
    pos = sorted((ticks[i] for i in support if ticks[i] > 0), reverse=True)
    total = sum(ticks[i] for i in support)
    best, h = max(total, 0), 0
    running = 0
    for j, v in enumerate(pos, start=1):
        k = count - 1
        running += v + sum(neg[k * (j - 1) : k * j])
        if running > best:
            best, h = running, j
    return best, sum(pos), h


def systematic(ids):
    """Integer offsets on the indicated list, with repeats left in place."""
    m = len(ids)
    return [tuple(ids[(i + j * m) // K] for j in range(K)) for i in range(m)]


def minimum(ranked, ticks, h):
    """A constructive witness on this one tape. Success is checked, not assumed."""
    high = [i for i in ranked if ticks[i] > 0]
    cold = [i for i in reversed(ranked) if ticks[i] <= 0]
    require(0 < h < len(high) and (K - 1) * len(high) < len(cold), "unexpected support")

    # Give each of the h high starts one time-interleaved column of the
    # 8h most negative starts. The certificate checks separation afterward.
    companions = sorted(cold[: (K - 1) * h])
    rows = [tuple(sorted([x, *companions[j::h]])) for j, x in enumerate(high[:h])]
    rest = cold[(K - 1) * h :]
    for x in high[h:]:
        # Offset each smaller positive with the lowest remaining compatible
        # starts. Greedy can fail on other tapes. Only equality proves optimality.
        row = [x]
        while len(row) < K:
            j = next((j for j, i in enumerate(rest) if all(abs(i - r) >= GAP for r in row)), None)
            require(j is not None, "no available companion")
            row.append(rest.pop(j))
        rows.append(tuple(sorted(row)))
    # A fixed row needs K copies. For the remainder the systematic rule
    # already repeats each retained start K times.
    return rows * K + systematic(sorted(rest))


@dataclass(frozen=True)
class Totals:
    overrun: int
    breaches: int
    signed: int


def inspect(rows, support, ticks):
    """Return integer totals, after validating the complete lottery."""
    require(len(rows) == len(support), "incorrect number of tickets")
    counts = Counter()
    overrun = breaches = signed = 0
    for row in rows:
        require(
            len(row) == K and all(b - a >= GAP for a, b in zip(row, row[1:])),
            "invalid size or spacing",
        )
        require(all(i in support for i in row), "excluded start")
        counts.update(row)
        gain = sum(ticks[i] for i in row)
        signed += gain
        overrun += max(0, gain)
        breaches += gain > 0
    require(all(counts[i] == K for i in support), "incorrect marginals")
    require(signed == K * sum(ticks[i] for i in support), "mean mismatch")
    return Totals(overrun, breaches, signed)


def certificate(tilt):
    with (tilt / "tilt_paths.csv").open(encoding="utf-8", newline="") as f:
        tape = list(csv.DictReader(f))
    require(
        [(r["date"], int(r["origin"])) for r in tape] == [(DATE, i) for i in range(N)],
        "wrong date or order",
    )
    losses = [float(r["tilted"]) for r in tape]
    require(all(isfinite(x) and abs(x) <= 1 for x in losses), "invalid half-Brier difference")
    ticks, _ = signed_ticks(losses)
    ranked = sorted(range(N), key=lambda i: (-ticks[i], i))[:M]
    ids = sorted(ranked)
    support = set(ids)
    low, high, h = bounds(ticks, support, K)
    laws = dict(
        minimum=minimum(ranked, ticks, h),
        chronological=systematic(ids),
        maximum=systematic([i for i in ids if ticks[i] > 0])
        + systematic([i for i in ids if ticks[i] <= 0]),
    )
    totals = {key: inspect(r, support, ticks) for key, r in laws.items()}
    require(totals["minimum"].overrun == K * low, "lower bound not attained")
    require(totals["maximum"].overrun == K * high, "upper bound not attained")
    require(K * low < totals["chronological"].overrun < K * high, "expected strict interior")
    return losses, laws


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tilt", type=Path, default=Path("results/tilt"), nargs="?")
    losses, laws = certificate(p.parse_args().tilt)
    ticks, scale = signed_ticks(losses)
    support = set(i for row in laws["minimum"] for i in row)
    low, high, h = bounds(ticks, support, K)
    print(f"{DATE}  Tilted  {M} starts each appearing on {K} of {M} tickets")
    print(f"Lower witness uses {h} large starts and {(K - 1) * h} companions.")
    print("Law               Mean       Overrun        Breaches   (loss in millionths)")
    for key, rows in laws.items():
        total = inspect(rows, support, ticks)
        unit = Fraction(1_000_000, K * M * scale)
        mean = 100 + total.signed * unit
        print(
            f"{key:14s} {float(mean):10.6f} {float(total.overrun * unit):12.6f}"
            f"       {total.breaches:4}/{M}"
        )
    print("Both exact bounds attained. Incidence was not optimized.")


if __name__ == "__main__":
    main()
