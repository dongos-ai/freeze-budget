"""Make aligned features and counterfactual execution marks, one session at a time."""

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from src.books import prepare, BadSession
from src.archives import filename, SPLITS


def job(arg):
    cache, row, reuse = arg
    ex, day = row["venue"], row["date"]
    path = cache / "grids" / ex / (day + ".npz")
    if row["sha256"] == "missing":
        return dict(venue=ex, date=day, status="missing")
    if reuse and path.exists():
        with np.load(path) as data:
            if str(data["sha256"]) == row["sha256"]:
                return json.loads(str(data["info"]))
    try:
        grid, marks, info = prepare(ex, day, filename(cache, ex, day))
    except BadSession as err:
        return dict(venue=ex, date=day, status=str(err))
    info.update(venue=ex, date=day)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, grid=grid, marks=marks, info=json.dumps(info), sha256=row["sha256"])
    return info


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("splits", nargs="+", choices=list(SPLITS))
    p.add_argument("--workers", type=int, default=2, choices=range(1, 5))
    p.add_argument("--reuse", action="store_true")
    a = p.parse_args()
    with ProcessPoolExecutor(a.workers) as pool:
        for split in a.splits:
            with (a.out / f"inputs_{split}.csv").open() as f:
                tasks = [(a.cache, row, a.reuse) for row in csv.DictReader(f)]
            results = []
            for row in pool.map(job, tasks):
                print(row["venue"], row["date"], row["status"], flush=True)
                results.append(row)
            keys = ["venue", "date", "status"]
            keys += sorted(set().union(*results) - set(keys))
            with (a.out / f"coverage_{split}.csv").open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
                writer.writeheader()
                writer.writerows(results)


if __name__ == "__main__":
    main()
