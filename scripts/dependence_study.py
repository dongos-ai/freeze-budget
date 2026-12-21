"""Evaluate both constructions on all stored start-loss tapes. See docs/DEPENDENCE.md."""

import argparse
import csv
from math import fsum
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.coupling import construct, price, start_tail

EPS = 1e-14


def evaluate(x, starts, prior):
    ids, time, split = construct(x, starts)
    mean = fsum(x[ids]) / starts
    above, upper = start_tail(x[ids])
    ref = price(x, time)
    if max(abs(mean - ref.mean), abs(mean - prior)) > EPS or ref.excess > upper + EPS:
        raise ArithmeticError("mean or convexity check failed")
    s = price(x, split) if split is not None else None
    if s and max(abs(mean - s.mean), abs(s.excess - upper)) > EPS:
        raise ArithmeticError("split construction failed to attain its bound")
    return dict(
        starts=starts,
        mean=ref.mean,
        chronological=ref.excess,
        incidence=ref.incidence,
        upper=upper,
        separated=s.excess if s else None,
        separated_incidence=s.incidence if s else None,
        above=int(np.count_nonzero(above)),
        feasible=int(s is not None),
    )


def calculate(tilt, placement):
    for panel, days in (("tilt", 76), ("bridge", 119)):
        with (tilt / f"{panel}_days.csv").open(encoding="utf-8", newline="") as f:
            published = {
                (r["date"], r["policy"]): r
                for r in csv.DictReader(f)
                if r["policy"] in ("guarded", "tilted")
            }
        with np.load(placement / f"{panel}.npz", allow_pickle=False) as z:
            dates = z["dates"].tolist()
            if dates != sorted(set(dates)) or len(dates) != days or len(published) != 2 * days:
                raise ValueError("invalid calendar")
            for policy in ("guarded", "tilted"):
                data = z[policy]
                if data.dtype != np.float64 or data.shape != (days, 3597):
                    raise ValueError("invalid stored tapes")
                for starts, col in ((3597, "r100"), (3270, "r110")):
                    for date, x in zip(dates, data, strict=True):
                        row = evaluate(x, starts, float(published[date, policy][col]))
                        yield dict(split=panel, date=date, policy=policy, **row)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tilt", type=Path)
    p.add_argument("placement", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    rows = list(calculate(a.tilt, a.placement))
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "daily.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(
        "split policy starts eligible attained larger  mean chronological upper  P(time) P(split)"
    )
    groups = ("split", "policy", "starts")
    for key in sorted({tuple(r[k] for k in groups) for r in rows}):
        sub = [r for r in rows if tuple(r[k] for k in groups) == key]
        valid = [r for r in sub if r["feasible"]]
        higher = sum(r["separated"] > r["chronological"] + EPS for r in valid)
        print(*key, len(sub), len(valid), higher, end="  ")
        if not valid:
            print("-")
            continue
        for col in ("mean", "chronological", "upper", "incidence", "separated_incidence"):
            scale = 100 if "incidence" in col else 1e6
            print(f"{scale * fsum(r[col] for r in valid) / len(valid):.3f}", end=" ")
        print()


if __name__ == "__main__":
    main()
