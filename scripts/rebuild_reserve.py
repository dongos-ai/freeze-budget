"""Reconstruct aggregate prefix diagnostics and clustered statistics offline."""

import argparse
import csv
import math
from pathlib import Path
import json

from scripts.reserve_study import summarize
from src.venues import sessions


def rebuild(archive, out, split):
    # Deriving dates from the result rows would hide a missing day across all policies.
    days = sessions(archive.parent / "venues", split, "bybit")
    if len(days) < (300 if split == "reserve" else 8):
        raise ValueError("insufficient coverage")
    records = []
    with (archive / (split + "_days.csv")).open() as f:
        for r in csv.DictReader(f):
            for k, x in r.items():
                if k in ("policy", "date") or x == "":
                    continue
                r[k] = int(x) if k in ("zero", "full", "verified") else float(x)
                if not math.isfinite(r[k]):
                    raise ValueError("nonfinite statistic")
            records.append(r)
    summary = summarize(records, days, split)
    ref = {r["date"]: r["uniform"] for r in records if r["policy"] == "average"}
    for r in records:
        if abs(r["uniform"] - ref[r["date"]] - r["excess"]) > 1e-12:
            raise ArithmeticError("bad baseline")
        if r["fraction"] != "" and not (
            0 <= r["fraction"] <= 1 and r["excess"] <= r["max_prefix"] + 1e-12 <= 0.0001 + 1e-12
        ):
            raise ArithmeticError("bad reserve")
    paths = {}
    with (archive / (split + "_paths.csv")).open() as f:
        for r in csv.DictReader(f):
            count = paths.get(r["date"], 0)
            if (
                int(r["origin"]) != count
                or not 0 <= int(r["level"]) <= 16384
                or not math.isclose(float(r["limit"]), (count + 1) * 0.000099, rel_tol=1e-10)
                or not float(r["reserved_total"]) <= float(r["limit"]) + 1e-12
                or not float(r["posthoc_mean"]) <= 0.0001
            ):
                raise ArithmeticError("invalid sample path")
            paths[r["date"]] = count + 1
    if paths.keys() != {days[0], days[len(days) // 2], days[-1]} or set(paths.values()) != {3597}:
        raise ValueError("truncated paths")
    (out / (split + ".json")).write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    for split in ("pilot", "reserve"):
        rebuild(a.archive, a.out, split)
