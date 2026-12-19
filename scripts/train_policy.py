"""Develop the fallback on 2023 only. Store weights only in the private cache."""

import argparse
import csv
from pathlib import Path
import sys
import time

import numpy as np

from fetch import SPLITS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.policy import read_tape, natural, robust


def train(cache, output):
    start = time.perf_counter()
    tapes = [read_tape(cache, d) for d in SPLITS["tune"]]
    initial = natural(tapes)
    policy, trace = robust(tapes, initial)
    print(f"Completed {len(trace)} iterations in {time.perf_counter() - start:.3f} s")
    np.savez(cache / "policy.npz", average=initial, guard=policy)
    with (output / "cuts.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=trace[0], lineterminator="\n")
        w.writeheader()
        w.writerows(trace)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    train(a.cache, a.output)
