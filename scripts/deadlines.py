"""Measure availability of current and multi-horizon forecasts in C++ on historical features."""

import argparse
import csv
import json
from pathlib import Path
import platform
import resource
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.forest import Forest, MODES, STAGES, by_deadline, export
from src.policy import FIRST
from forecast import fit

BUDGETS = (0, 0.5, 1, 2, 3, 5, 8, 12, 20, 40, 80, 500)
BLOCK = 2048
DAYS = tuple(f"2025-{i:02}-01" for i in range(1, 13))


def write(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def differences(left, right):
    if left.shape != right.shape:
        raise ValueError("mismatched probability shape")
    delta = float(np.max(np.abs(left - right)))
    if not delta <= 1e-10:
        raise ArithmeticError(f"native inference differs by {delta}")
    return delta


def measure_day(cache, day, model, ref, rng, blocks):
    with np.load(cache / "cache" / f"{day}.npz") as data:
        x, y, ready = (data[f][FIRST:-1] for f in ("x", "y", "rate"))
    with np.load(cache / "scores" / f"{day}.npz") as saved:
        bank = saved["bank"][FIRST:-1]
    n = len(x)
    subset = np.linspace(0, n - 1, 1024, dtype=int)
    early = np.stack(
        [p for i, p in enumerate(ref.staged_predict_proba(x[subset]), 1) if i in STAGES[:-1]],
        axis=1,
    )
    # All methods compute the same five endpoints. The current score of the staged
    # method may additionally use three provisional estimates on the way there.
    results = {m: (np.empty((n, 8, 3)), np.empty((n, 5), np.int64)) for m in MODES}
    for mode in MODES:
        model.score(x[:512], mode)
    for start in range(0, n, BLOCK):
        take = slice(start, min(start + BLOCK, n))
        for slot, j in enumerate(rng.permutation(len(MODES))):
            mode = MODES[j]
            p, t = model.score(x[take], mode)
            results[mode][0][take] = p
            results[mode][1][take] = t
            current = t[:, 3]
            complete = t[:, 4]
            blocks.append(
                dict(
                    day=day,
                    block=start // BLOCK,
                    order=slot,
                    mode=mode,
                    rows=len(t),
                    current_ns=int(current.sum()),
                    complete_ns=int(complete.sum()),
                    current_p50_ns=float(np.median(current)),
                    current_p99_ns=float(np.quantile(current, 0.99)),
                    complete_p50_ns=float(np.median(complete)),
                    complete_p99_ns=float(np.quantile(complete, 0.99)),
                )
            )
    full_loss = float((0.5 * ((bank[:, 0] - np.eye(3)[y]) ** 2).sum(axis=1)).mean())
    timing = []
    losses = []
    for mode, (p, t) in results.items():
        delta = differences(p[:, 3:], bank)
        if mode == "progressive":
            delta = max(delta, differences(p[subset, :3], early))
        first = t[:, 0] if mode == "progressive" else t[:, 3]
        timing.append(
            dict(
                day=day,
                mode=mode,
                rows=n,
                max_probability_error=delta,
                provisional_rows_checked=len(subset) if mode == "progressive" else 0,
                initial_p50_ns=float(np.median(first)),
                initial_p99_ns=float(np.quantile(first, 0.99)),
                current_p50_ns=float(np.median(t[:, 3])),
                current_p99_ns=float(np.quantile(t[:, 3], 0.99)),
                complete_p50_ns=float(np.median(t[:, 4])),
                complete_p99_ns=float(np.quantile(t[:, 4], 0.99)),
                complete_total_ns=int(t[:, 4].sum()),
                unlimited_loss=full_loss,
            )
        )
        for row in by_deadline(p, t, ready, y, BUDGETS):
            if sum(row[k] for k in ("fallback", "stage10", "stage25", "stage50", "full")) != n:
                raise ArithmeticError("unscored requests")
            losses.append(dict(day=day, mode=mode, rows=n, **row))
    return losses, timing


def run(cache, dest):
    dest.mkdir(exist_ok=True, parents=True)
    start = time.perf_counter()
    _, ensemble = fit(cache)
    rng = np.random.default_rng(1651)
    nodes, roots, biases = export(ensemble)
    blocks = []
    timing = []
    losses = []
    with Forest(nodes, roots, biases) as model:
        for day in DAYS:
            rows, t = measure_day(cache, day, model, ensemble[0], rng, blocks)
            losses.extend(rows)
            timing.extend(t)
            print(
                day,
                "maximum discrepancy",
                max(r["max_probability_error"] for r in t),
                "elapsed",
                round(time.perf_counter() - start, 1),
                flush=True,
            )
    write(dest / "service_blocks.csv", blocks)
    write(dest / "service_daily.csv", timing)
    write(dest / "deadline_daily.csv", losses)
    summary = []
    modes = {}
    for m in MODES:
        cohort = [r for r in timing if r["mode"] == m]
        aggregate = {
            key: float(np.median([r[key] for r in cohort]))
            for key in (
                "initial_p50_ns",
                "initial_p99_ns",
                "current_p50_ns",
                "current_p99_ns",
                "complete_p50_ns",
                "complete_p99_ns",
            )
        }
        aggregate["bundles_per_timed_second"] = (
            1e9 * sum(r["rows"] for r in cohort) / sum(r["complete_total_ns"] for r in cohort)
        )
        modes[m] = aggregate
        for us in BUDGETS:
            cohort_loss = [r for r in losses if r["mode"] == m and r["deadline_us"] == us]
            fractions = {
                k: float(np.mean([r[k] / r["rows"] for r in cohort_loss]))
                for k in ("fallback", "stage10", "stage25", "stage50", "full")
            }
            summary.append(
                dict(
                    mode=m,
                    deadline_us=us,
                    loss=float(np.mean([r["loss"] for r in cohort_loss])),
                    **fractions,
                )
            )
    write(dest / "deadlines.csv", summary)
    info = dict(
        days=len(DAYS),
        rows_per_mode=sum(r["rows"] for r in timing if r["mode"] == MODES[0]),
        provisional_examples=sum(r["provisional_rows_checked"] for r in timing),
        max_probability_error=max(r["max_probability_error"] for r in timing),
        unlimited_loss=float(np.mean([r["unlimited_loss"] for r in timing])),
        nodes=len(nodes),
        trees=len(roots),
        chunk=BLOCK,
        seed=1651,
        mode_summary=modes,
        compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
        cpu=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        platform=platform.platform(),
        process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        elapsed_s=time.perf_counter() - start,
    )
    (dest / "service.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    run(args.cache, args.dest)
