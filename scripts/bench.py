"""Paired service-time benchmark of mathematical scheduling kernels, not order latency."""

import argparse
import csv
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import scipy
import sklearn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.policy import K, GAP, SCALE, read_tape
from src.slots import solve, verify

DAY = "2025-01-01"


def describe(x, n):
    return {
        "p50_ms": float(np.median(x)),
        "p99_ms": float(np.quantile(x, 0.99)),
        "jobs_per_sec": float(1000 / np.mean(x)),
        "starts_per_sec": float(n * 1000 / np.mean(x)),
    }


def system():
    name = next(
        line.split(":", 1)[1].strip()
        for line in Path("/proc/cpuinfo").read_text().splitlines()
        if line.startswith("model name")
    )
    return {
        "cpu": name,
        "affinity_count": len(os.sched_getaffinity(0)),
        "os": platform.platform(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "sklearn": sklearn.__version__,
        "compiler": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
        "flags": "-std=c++20 -O3 -DNDEBUG",
        "seed": 156,
        "day": DAY,
    }


def bench(cache, output, reps=121):
    tape = read_tape(cache, DAY)
    with np.load(cache / "policy.npz") as policies:
        cost = tape.loss(policies["guard"]) - tape.experts[:, 0]
    w = np.rint(cost * SCALE).astype(np.int64)
    mask = tape.allowed
    n = len(w)
    del tape
    report = system()
    report.update(
        {
            "reps": reps,
            "eligible_starts": n,
            "k": K,
            "warmups": 4,
            "weights_sha256": hashlib.sha256(w.tobytes()).hexdigest(),
        }
    )
    # Reference is value only. The optimized method must return a witness too.
    fn = {"dp": lambda: solve(w, mask, GAP, K, slow=True), "price": lambda: solve(w, mask, GAP, K)}
    for _ in range(4):
        truth = fn["dp"]()
        check = fn["price"]()
        if truth != check.value or not verify(w, mask, GAP, K, check):
            raise ArithmeticError("solver mismatch")
    rng = np.random.default_rng(156)
    raw = []
    for rep in range(reps):
        for order, key in enumerate(rng.permutation(["dp", "price"])):
            start = time.perf_counter_ns()
            val = fn[key]()
            ns = time.perf_counter_ns() - start
            if (val if key == "dp" else val.value) != truth:
                raise ArithmeticError("changed result")
            raw.append({"pair": rep, "order": order, "kernel": key, "ns": ns})
    elapsed = {name: np.array([v["ns"] for v in raw if v["kernel"] == name]) / 1e6 for name in fn}
    report.update({name: describe(x, n) for name, x in elapsed.items()})
    ratio = elapsed["dp"] / elapsed["price"]
    report.update(
        {
            "paired_median_ratio": float(np.median(ratio)),
            "median_ratio_interval": np.quantile(
                np.median(rng.choice(ratio, (10000, reps)), axis=1), [0.025, 0.975]
            ).tolist(),
            "dp_cells": n * K,
            "price_cells": n * (check.passes + 1),
            "principal_dp_workspace_bytes": 16 * (n + 1),
            "principal_price_workspace_bytes": 16 * (n + 1) + 16 * GAP,
            "whole_process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        }
    )
    with (output / "timings.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=raw[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(raw)
    (output / "machine.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"paired median ratio {report['paired_median_ratio']:.2f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    bench(a.cache, a.output)
