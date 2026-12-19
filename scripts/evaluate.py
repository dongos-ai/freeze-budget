"""Write one row per day and policy. Never export quote tapes or trained weights."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np

from fetch import SPLITS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.policy import L, VERTICES, read_tape
from src.stress import score_day, summarize


def table(file, rows):
    with file.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def evaluate(cache, output, split):
    with np.load(cache / "policy.npz") as blend:
        policies = {**VERTICES, "equal": np.full((L, 3), 1 / 3), **blend}

    def run(day):
        tape = read_tape(cache, day)
        rows = score_day(tape, policies)
        print(day, "verified", flush=True)
        return rows, {"day": day, **tape.base}

    with ThreadPoolExecutor(3) as pool:
        batches = list(pool.map(run, SPLITS[split]))
    rows = [r for rr, _ in batches for r in rr]
    fresh = [b for _, b in batches]
    if split == "test":
        with (output / "quality.csv").open() as f:
            days = {r["day"] for r in csv.DictReader(f) if r["quality_pass"] == "1"}
        if set(SPLITS["test"]) - days != {"2026-09-01"}:
            raise ValueError("Unexpected quality result. See AMENDMENT.md.")
        a = summarize(rows, fresh)
        (output / "including_gap.json").write_text(json.dumps(a, indent=2, allow_nan=False) + "\n")
        report = summarize(
            [r for r in rows if r["day"] in days], [r for r in fresh if r["day"] in days]
        )
    else:
        report = summarize(rows, fresh)
    table(output / "daily.csv", rows)
    table(output / "fresh.csv", fresh)
    (output / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(report["effects"]["primary"], report["effects"]["cost"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--split", choices=("tune", "test"), default="test")
    a = p.parse_args()
    evaluate(a.cache, a.output, a.split)
