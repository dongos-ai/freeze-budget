"""Second-instrument test of the budget-dependence hypothesis in REPLICATION.md."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fetch import ROOT, SPLITS, fetch
from prepare import process
from forecast import forecast
from evaluate import table
from src.policy import read_tape, natural, robust, separate
from src.stress import interval

import numpy as np


def study(cache, output):
    output.mkdir(exist_ok=True, parents=True)
    (cache / "cache").mkdir(exist_ok=True, parents=True)
    fetch(cache, list(SPLITS), ROOT / "docs" / "eth.csv", "ETH")
    days = [d for split in SPLITS.values() for d in split if d <= "2026-08-01"]
    with ThreadPoolExecutor(3) as pool:
        quality = list(pool.map(lambda day: process(cache, day, "ETH"), days))
    table(output / "quality.csv", quality)
    good = [r["day"] for r in quality if r["quality_pass"] and r["day"] in SPLITS["test"]]
    if len(good) < 24:
        raise ValueError("insufficient test coverage")
    forecast(cache, output, ["tune", "test"], {**SPLITS, "test": good})
    tapes = [read_tape(cache, d) for d in SPLITS["tune"]]
    baseline = natural(tapes)
    policies = {"average": baseline}
    for k in (432, 2160):
        policies[str(k)], log = robust(tapes, baseline, k=k)
        table(output / f"cuts_{k}.csv", log)
    del tapes

    def one(day):
        tape = read_tape(cache, day)
        return {
            "day": day,
            **{
                f"fit_{method}_test_{k}": separate(tape, w, k=k)[0]
                for k in (432, 2160)
                for method, w in policies.items()
            },
        }

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(one, good))
    table(output / "daily.csv", results)

    def contrast(a, b, k):
        return interval(
            np.array([r[f"fit_{a}_test_{k}"] - r[f"fit_{b}_test_{k}"] for r in results])
        )

    summary = {
        "primary": contrast(432, 2160, 2160),
        "reverse": contrast(2160, 432, 432),
        "one_at_five_vs_average": contrast("average", 432, 2160),
        "one_at_one_vs_average": contrast("average", 432, 432),
        "five_at_five_vs_average": contrast("average", 2160, 2160),
    }
    summary["supported"] = summary["primary"]["lo"] > 0.001
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(summary["primary"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    study(a.cache, a.output)
