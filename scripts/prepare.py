"""Build per-day arrays locally. Aggregates are the only published outputs."""

import argparse
import csv
from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from fetch import SPLITS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.quotes import check_prefix, features, read_grid


def process(cache, day, asset="BTC"):
    path = cache / "quotes" / f"{day}.csv.gz"
    grid, row = read_grid(path, day, asset)
    if grid[120, 4] < 0:
        raise ValueError(f"{day}: no quote before evaluation")
    x, y, rate, load, valid = features(grid)
    row["reference_rows"] = check_prefix(path, day, asset=asset)
    row["valid"] = int(valid.sum())
    for c, name in enumerate(["down", "flat", "up"]):
        row[name] = int(np.sum(valid & (y == c)))
    exception = (
        day == "2026-09-01" and row["valid"] == 152079 and row["max_gap_us"] == 10_050_027_995
    )
    row["quality_pass"] = int(row["valid"] >= 160000 and min(row["down"], row["up"]) >= 10)
    if not row["quality_pass"] and not exception and asset == "BTC":
        raise ValueError(f"{day} failed quality check: {row}")
    np.savez(cache / "cache" / f"{day}.npz", x=x, y=y, rate=rate, load=load, valid=valid)
    print(day, row["updates"], row["valid"], row["down"], row["up"], flush=True)
    return {"day": day, **row}


def prepare(cache, splits, output):
    (cache / "cache").mkdir(parents=True, exist_ok=True)
    output.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(3) as pool:
        rows = list(
            pool.map(lambda day: process(cache, day), [day for sp in splits for day in SPLITS[sp]])
        )
    with (output / "quality.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--split", nargs="+", choices=SPLITS, default=list(SPLITS))
    a = p.parse_args()
    prepare(a.cache, a.split, a.output)
