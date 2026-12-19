"""No installation, network, raw quotes or fitted models. Works on Python 3.10+."""

import csv
import sys
import itertools
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent


def audit(days_file, quality_file):
    with quality_file.open() as f:
        keep = {row["day"] for row in csv.DictReader(f) if int(row["quality_pass"])}
    by_day = {}
    with days_file.open() as f:
        for row in csv.DictReader(f):
            if row["day"] in keep:
                by_day.setdefault(row["day"], {})[row["policy"]] = row

    def diff(metric, a, b):
        return [float(d[a][metric]) - float(d[b][metric]) for d in by_day.values()]

    return (
        len(by_day),
        diff("regret", "average", "guard"),
        diff("random", "guard", "average"),
    )


def run():
    # A fixture with competing starts. A greedy pick of 9 rules out both 5s.
    w = [5, 9, 5, 0, -3, -1, -2]
    valid = [p for p in itertools.combinations(range(len(w)), 2) if p[1] - p[0] >= 2]
    scores = {p: sum(w[i] for i in p) for p in valid}
    best = max(scores, key=scores.get)
    print("SYNTHETIC | Same budget, different placement")
    print(f"Two separated starts. Costs {w}")
    print(
        f"Among {len(scores)} legal choices the range is {min(scores.values())} to {scores[best]}."
    )
    print(f"Best pair {best}. A greedy choice starting at 1 misses it.")
    if sys.platform.startswith("linux") and (HERE / "build" / "slots.so").exists():
        try:
            import numpy as np
            from src.slots import solve, verify
        except ImportError:
            print("Skipping optional compiled cross-check.")
        else:
            ok = np.ones(len(w), dtype=bool)
            plan = solve(w, ok, 2, 2)
            if not verify(w, ok, 2, 2, plan) or plan.value != scores[best]:
                raise ArithmeticError("cross-check failed")
            print(
                f"C++ witness {plan.starts.tolist()} | bound {plan.relaxed} + 2 x {plan.penalty} = {plan.value}"
            )
    print("\nRECORDED QUOTES + SIMULATED PUBLICATION STALLS | Daily aggregate check")
    n, gains, costs = audit(HERE / "results" / "daily.csv", HERE / "results" / "quality.csv")
    print(
        f"{n} qualifying dates | {sum(g > 0 for g in gains)} lower worst regrets for the robust blend"
    )
    print(f"Mean reduction in worst regret per missed decision {mean(gains):+.6f}")
    print(f"Mean cost on random stalls per missed decision    {mean(costs):+.6f}")
    print("The worst placements use hindsight. See docs/REPORT.md for uncertainty and gaps.")


if __name__ == "__main__":
    run()
