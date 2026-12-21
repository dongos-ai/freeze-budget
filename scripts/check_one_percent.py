"""Certify the 1.01x stress law on both deposited midpoint tapes, using only Python."""

import argparse
from bisect import bisect_right
import csv
from dataclasses import dataclass
from math import gcd, isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "results" / "tilt"
N, K, GAP = 3597, 9, 5
POLICIES = ("guarded", "tilted")


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Certificate:
    offsets: int
    blocks: int
    minimum_gap: int
    max_inclusions: int
    expected: float
    peak: float
    peak_offset: int
    peak_starts: tuple[int, ...]


def runs(mass, period):
    """Compress identical schedules across consecutive offsets without sampling.

    Start i owns a half-open interval of length mass[i]. A ticket s + j*period
    can change owner only when s crosses an interval end modulo period. Check
    both ends of every integer run. Monotonicity settles all offsets between.
    """
    ends = []
    total = 0
    for count in mass:
        total += count
        ends.append(total)
    require(total == period * K, "wrong ticket total")
    cuts = sorted({end % period for end in ends} | {0, period})

    def schedule(shift):
        return tuple(bisect_right(ends, shift + j * period) for j in range(K))

    for lo, hi in zip(cuts, cuts[1:]):
        row = schedule(lo)
        require(row == schedule(hi - 1), "interval crosses an assignment boundary")
        yield lo, hi, row


def certify(values, recorded):
    """Compare an exact schedule price and the CSV's binary64 tail calculation."""
    require(len(values) == N and all(abs(x) <= 1 for x in values), "invalid excess tape")
    require(isfinite(recorded), "invalid r101")
    order = sorted(range(N), key=lambda i: -values[i])  # Stable ties favor earlier starts.
    whole, remainder = divmod(100 * N, 101)
    divisor = gcd(100 * N, 101 * K, remainder * K)
    period, full, part = (v // divisor for v in (100 * N, 101 * K, remainder * K))
    mass = [0] * N
    for i in order[:whole]:
        mass[i] = full
    mass[order[whole]] = part
    require(
        (period, full, part) == (119900, 303, 117)
        and (mass.count(full), mass.count(part), mass.count(0)) == (3561, 1, 35),
        "wrong marginal profile",
    )

    # Every binary64 denominator is a power of two. Count all repeated visits
    # in exact integer units, independently of the study's floating-point sums.
    pairs = [x.as_integer_ratio() for x in values]
    scale = max(d for _, d in pairs)
    ticks = [a * (scale // d) for a, d in pairs]
    counts = [0] * N
    total = covered = blocks = 0
    gap = N
    peak = -K * scale - 1
    for lo, hi, row in runs(mass, period):
        require(lo == covered and lo < hi <= period, "missing or repeated offsets")
        require(len(row) == K and row[0] >= 0 and row[-1] < N, "invalid start count or range")
        gap = min(gap, *(j - i for i, j in zip(row, row[1:])))
        require(gap >= GAP, "stalls lack a live refresh")
        charge = sum(ticks[i] for i in row)
        if charge > peak:
            peak, shift, starts = charge, lo, row
        for i in row:
            counts[i] += hi - lo
        total += charge * (hi - lo)
        covered = hi
        blocks += 1

    require(covered == period and sum(counts) == K * period, "incomplete offset coverage")
    require(counts == mass, "per-start inclusion mismatch")
    require(max(counts) * 100 * N == period * K * 101, "peak inclusion misses the cap")
    tail = 101 * sum(ticks[i] for i in order[:whole]) + remainder * ticks[order[whole]]
    require(total * 100 * N == tail * K * period, "schedule mean differs from sharp bound")
    expected = total / (scale * K * period)
    require(peak * period >= total, "peak below mean")

    # Also reproduce the deposited sequential sum exactly. Python's sum()
    # on floats can use compensation, unlike the original cumulative sum.
    running = 0.0
    for i in order[:whole]:
        running += values[i]
    replay = (101 * running + remainder * values[order[whole]]) / (100 * N)
    require(replay == recorded and abs(expected - recorded) < 1e-13, "r101 mismatch")
    return Certificate(
        period, blocks, gap, max(counts), expected, peak / (K * scale), shift, starts
    )


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def check(root, split):
    daily = read(root / f"{split}_days.csv")
    days = sorted({r["date"] for r in daily})
    require(days, f"{split} has no dates")
    day = days[len(days) // 2]
    rows = read(root / f"{split}_paths.csv")
    require(
        len(rows) == N
        and all(r["date"] == day and r["origin"] == str(i) for i, r in enumerate(rows)),
        f"{split} dates or origins out of order",
    )
    result = {}
    for name in POLICIES:
        match = [r for r in daily if r["date"] == day and r["policy"] == name]
        require(len(match) == 1, f"{split} {name} missing or duplicate daily row")
        try:
            result[name] = certify([float(r[name]) for r in rows], float(match[0]["r101"]))
        except ValueError as exc:
            raise ValueError(f"{split} {day} {name} {exc}") from exc
    return day, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=ROOT, help="directory containing the tilt CSVs"
    )
    args = parser.parse_args()
    try:
        checked = [check(args.root, split) for split in ("tilt", "bridge")]
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        parser.exit(1, f"1.01x verification failed: {exc}\n")

    print("1.01x | 119,900 equal offsets x 9 stalls | 1,079,100 inclusions per tape and policy")
    print("3,561 starts appear 303 times each (cap), one appears 117 times and 35 never appear.")
    print("Mean and peak excess vs Average in millionths of half-Brier per missed decision")
    for day, results in checked:
        for name, c in results.items():
            print(
                f"{day} {name:7}  mean {c.expected * 1e6:10.6f}  peak {c.peak * 1e6:12.6f}"
                f" at offset {c.peak_offset:6}  min gap {c.minimum_gap}  runs {c.blocks}"
            )
    print("Peak is within this constructed law. These two tapes do not measure live outages.")


if __name__ == "__main__":
    main()
