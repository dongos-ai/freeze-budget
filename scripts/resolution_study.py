"""Construct fixed-resolution outage lotteries, trying composition before search.

Earlier lower bounds are inputs to the search. verify_resolution.py separately
checks those proofs and every resulting integer-weighted schedule.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
import gzip
import json
from math import ceil
from pathlib import Path

from scripts.joint_certificate import K, M, signed_ticks
from scripts.resolution_table import build
from verify_placement import tapes
from verify_reserve import records


WIDTH = 32
OCT4 = Fraction(115502051653061281, 5279462573028040)


def series(ticks, ranked, h, base, lower, width, proposal=build):
    """Ascending widths guarantee that table references form a directed acyclic graph."""
    if base != ceil(lower):
        raise ValueError("base optimum differs from ceiling")
    counts = [0, base]
    output = []
    for q in range(2, width + 1):
        need = ceil(q * lower)
        now, split = min((counts[i] + counts[q - i], i) for i in range(1, q // 2 + 1))
        parts, rows = [split, q - split], []
        if now < need:
            raise ArithmeticError("composition below price")
        if now > need:
            law = proposal(ticks, ranked, h, q, need)
            if law is not None:
                rows = [[law[t], *t] for t in sorted(law)]
                parts, now = [], need
        output.append(dict(q=q, breaches=now, parts=parts, rows=rows))
        counts.append(now)
    return output


def _make(job):
    previous, lower, tape = job
    day = previous["date"]
    ticks, scale = signed_ticks(tape)
    ranked = sorted(range(len(ticks)), key=lambda i: (-ticks[i], i))[:M]
    h = sum(ticks[i] > (K - 1) * Fraction(previous["price"]) * scale for i in ranked)
    print(day, "start", h, "hot IDs", flush=True)
    entries = series(ticks, ranked, h, int(previous["breaches"]), lower, WIDTH)
    direct = [r["q"] for r in entries if r["rows"]]
    open_widths = [r["q"] for r in entries if r["breaches"] > ceil(lower * r["q"])]
    print(day, "direct", direct, "open", open_widths, flush=True)
    return day, entries


def tasks(root):
    old = list(records(root / "breach/daily.csv"))
    dates = [r["date"] for r in old]
    earlier = {r["date"]: Fraction(r["lower"]) for r in records(root / "fractional/daily.csv")}
    if set(earlier) != {r["date"] for r in old if r["exact"] == "0"} or len(earlier) != 8:
        raise ValueError("expected original exceptions")
    earlier["2026-10-04"] = OCT4
    _, paths = tapes(root / "placement/tilt.npz", dates)
    return [
        (r, earlier[r["date"]], path)
        for r, path in zip(old, paths, strict=True)
        if r["date"] in earlier
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    jobs = tasks(args.root)
    if args.workers == 1:
        days = dict(map(_make, jobs))
    else:
        with ProcessPoolExecutor(args.workers) as pool:
            days = dict(pool.map(_make, jobs))
    data = json.dumps(days, sort_keys=True, separators=(",", ":"), allow_nan=False)
    with args.output.open("xb") as f:
        with gzip.GzipFile(fileobj=f, mode="wb", filename="", mtime=0) as gz:
            gz.write(data.encode("ascii"))


if __name__ == "__main__":
    main()
