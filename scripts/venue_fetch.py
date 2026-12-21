"""Acquire and verify the requested split in a bounded number of workers."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from src.archives import dates, ensure, SPLITS


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("splits", nargs="+", choices=list(SPLITS))
    p.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    p.add_argument("--record", action="store_true", help="create a new manifest, only for research")
    p.add_argument("--offline", action="store_true")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for split in a.splits:
        fname = f"inputs_{split}.csv"
        target = a.out / fname
        locked = {}
        if not a.record:
            group = "tilt" if split in ("tilt", "bridge") else "venues"
            with (Path("results") / group / fname).open() as f:
                locked = {(x["venue"], x["date"]): x["sha256"] for x in csv.DictReader(f)}
            if set(locked) != set(dates(split)):
                raise ValueError("invalid manifest")

        def get(pair):
            ex, day = pair
            digest = locked.get(pair)
            if digest != "missing":
                digest = ensure(a.cache, ex, day, digest, a.offline)
            print(ex, day, digest[:9], flush=True)
            return ex, day, digest

        with ThreadPoolExecutor(a.workers) as pool:
            rows = list(pool.map(get, dates(split)))
        with target.open("w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(("venue", "date", "sha256"))
            writer.writerows(rows)


if __name__ == "__main__":
    main()
