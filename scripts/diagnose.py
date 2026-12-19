"""Separate changes in forecast depth from changes in which rows get each depth."""

import argparse
import csv
import json
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deadlines import BUDGETS, DAYS, STAGES, MODES, write
from fetch import SPLITS
from forecast import fit
from src.policy import FIRST

NAMES = ("fallback", "stage10", "stage25", "stage50", "full")


def constant(cache, day, model):
    with np.load(cache / "cache" / f"{day}.npz") as data:
        x, y, ready = (data[f][FIRST:-1] for f in ("x", "y", "rate"))
    target = np.eye(3)[y]

    def loss(p):
        return float((0.5 * ((p - target) ** 2).sum(axis=1)).mean())

    stages = [ready]
    for i, p in enumerate(model.staged_predict_proba(x), start=1):
        if i in STAGES:
            stages.append(p)
    with np.load(cache / "scores" / f"{day}.npz") as data:
        if not np.allclose(stages[-1], data["bank"][FIRST:-1, 0], atol=1e-12, rtol=0):
            raise ArithmeticError("unlimited predictions do not match")
    return dict(day=day, rows=len(x), **dict(zip(NAMES, map(loss, stages), strict=True)))


def decompose(measured, constant):
    counts = np.asarray([int(measured[k]) for k in NAMES], np.int64)
    n = int(measured["rows"])
    if counts.min() < 0 or n != counts.sum() or n != constant["rows"]:
        raise ValueError("wrong number of forecasts")
    mix = float(np.dot(counts, [constant[k] for k in NAMES]) / n)
    observed = float(measured["loss"])
    full = constant["full"]
    assignment = observed - mix
    composition = mix - full
    if not abs(observed - full - assignment - composition) < 1e-12:
        raise ArithmeticError("decomposition failed")
    return dict(
        day=constant["day"],
        mode=measured["mode"],
        deadline_us=float(measured["deadline_us"]),
        observed=observed,
        mix=mix,
        full_loss=full,
        composition=composition,
        assignment=assignment,
        total=observed - full,
    )


def summarize(constants, measured, dest):
    tables = {r["day"]: r for r in constants}
    if len(tables) != len(SPLITS["tune"]) + len(DAYS):
        raise ValueError("missing stage observations")
    bydate = [decompose(r, tables[r["day"]]) for r in measured]
    rows = []
    for mode in MODES:
        for us in BUDGETS:
            sub = [r for r in bydate if r["mode"] == mode and r["deadline_us"] == us]
            if sorted(r["day"] for r in sub) != list(DAYS):
                raise ValueError("incomplete timing trace")
            avg = {
                k: float(np.mean([r[k] for r in sub]))
                for k in [
                    "observed",
                    "mix",
                    "full_loss",
                    "composition",
                    "assignment",
                    "total",
                ]
            }
            rows.append(
                dict(
                    mode=mode,
                    deadline_us=us,
                    **avg,
                    improved=sum(r["total"] < 0 for r in sub),
                )
            )
    write(dest / "decomposition_daily.csv", bydate)
    write(dest / "decomposition.csv", rows)
    info = {}
    for year, days in [("calibration_2023", SPLITS["tune"]), ("workload_2025", DAYS)]:
        info[year] = {name: float(np.mean([tables[d][name] for d in days])) for name in NAMES}
    selected = min(NAMES[1:], key=info["calibration_2023"].get)
    info["retrospective_selection"] = selected
    info["selected_better_than_full_days"] = sum(
        tables[d][selected] < tables[d]["full"] for d in DAYS
    )
    (dest / "stages.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n")


def run(cache, dest):
    _, models = fit(cache)
    rows = []
    for day in (*SPLITS["tune"], *DAYS):
        rows.append(constant(cache, day, models[0]))
        print(day, "scored every stage", flush=True)
    write(dest / "stages.csv", rows)
    with (dest / "deadline_daily.csv").open() as f:
        summarize(rows, list(csv.DictReader(f)), dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.cache, args.out)
