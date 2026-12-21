"""Search all forward Tilted tapes for exact lower endpoints at fixed marginals."""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
import sys
from statistics import fmean

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.joint_certificate import (
    K,
    M,
    N,
    inspect,
    require,
    signed_ticks,
    systematic,
)
from scripts.lower_certificates import construct, lower_bound, prices
from scripts.joint_certificate import bounds


def solve(losses):
    ticks, scale = signed_ticks(losses)
    ranked = sorted(range(len(losses)), key=lambda i: (-ticks[i], i))[:M]
    support = set(ranked)
    lo = lower_bound(ticks, ranked)
    hi = sum(max(ticks[i], 0) for i in ranked)
    chrono = systematic(sorted(ranked))
    reference = inspect(chrono, support, ticks)
    rows = construct(ticks, ranked)
    if rows is None:
        rows = chrono
    value = inspect(rows, support, ticks)
    require(0 <= K * lo <= value.overrun <= reference.overrun <= K * hi, "wrong bound ordering")
    unit = M * scale
    proof = prices(ticks, ranked)
    extra = None
    if proof is not None:
        y, t, p = proof
        require(sum(y.values()) == lo and support == y.keys(), "unexpected dual support or price")
        h = bounds(ticks, ranked, K)[2]
        extra = dict(top=h, t=t, p=p, scale=scale, prices=[y[i] for i in ranked])
    return (
        rows,
        extra,
        dict(
            lower=lo / unit,
            feasible=value.overrun / (K * unit),
            chronological=reference.overrun / (K * unit),
            upper=hi / unit,
            exact=int(K * lo == value.overrun),
            breaches=value.breaches,
        ),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tape", type=Path, help="tilt.npz from the placement study")
    p.add_argument("out", type=Path)
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with np.load(args.tape, allow_pickle=False) as panel:
        days = panel["dates"].tolist()
        values = panel["tilted"]
        require(
            values.shape == (76, N) and np.all(np.abs(values) <= 1) and len(set(days)) == 76,
            "wrong forward panel",
        )
    summary = []
    duals = {}
    with (
        (args.out / "tickets.csv.gz").open("wb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as archive,
        io.TextIOWrapper(archive, newline="", encoding="ascii") as output,
    ):
        grid = csv.writer(output, lineterminator="\n")
        grid.writerow(["date", "ticket", *(f"start_{j}" for j in range(K))])
        for day, values_today in zip(days, values, strict=True):
            rows, extra, result = solve(values_today.tolist())
            if extra is not None:
                duals[day] = extra
            grid.writerows((day, t, *x) for t, x in enumerate(rows))
            summary.append(dict(date=day, **result))
            print(
                day,
                "matched" if result["exact"] else "gap",
                *[f"{1e6 * result[key]:.6f}" for key in ("lower", "feasible", "upper")],
                flush=True,
            )
    (args.out / "duals.json").write_text(
        json.dumps(duals, indent=2) + "\n", encoding="ascii", newline="\n"
    )
    with (args.out / "daily.csv").open("w", encoding="ascii", newline="") as f:
        writer = csv.DictWriter(f, summary[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(summary)
    print(f"Sharp minima on {sum(r['exact'] for r in summary)}/{len(days)} dates.")
    for key in ("lower", "feasible", "chronological", "upper"):
        print(key, f"{1e6 * fmean(r[key] for r in summary):.8f}")


if __name__ == "__main__":
    main()
