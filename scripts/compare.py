"""Distinguish exact replay from conclusions stable within numerical tolerance."""

import argparse
import csv
from pathlib import Path
import hashlib
import json
import math

CORE = ("quality.csv", "cuts.csv", "daily.csv", "fresh.csv", "summary.json", "including_gap.json")


def compare(a, b):
    matched = True
    diff = 0.0
    for key in CORE:
        p, q = a / key, b / key
        raw, other = p.read_bytes(), q.read_bytes()
        digest = hashlib.sha256(other).hexdigest()
        print(f"{key} {digest} {'exact' if raw == other else 'different bytes'}")
        if raw == other:
            continue
        matched = False
        if key in ("quality.csv",):
            raise AssertionError("quote coverage differs")
        if key in ("daily.csv", "fresh.csv"):
            left, right = [list(csv.DictReader(f.read_text().splitlines())) for f in (p, q)]
            for expected, observed in zip(left, right, strict=True):
                for k in expected:
                    if k in ("day", "policy", "comparator"):
                        if expected[k] != observed[k]:
                            raise AssertionError(f"{key} {expected['day']} changed {k}")
                    else:
                        delta = abs(float(expected[k]) - float(observed[k]))
                        if not math.isfinite(delta):
                            raise ValueError("nonfinite")
                        diff = max(diff, delta)
    for name in ("summary.json", "including_gap.json"):
        data = [json.loads((d / name).read_bytes()) for d in (a, b)]
        if data[0]["supported"] != data[1]["supported"]:
            raise AssertionError("joint decision changed")
    if diff > 1e-6:
        raise AssertionError(f"max daily difference {diff:.4g} exceeds 1e-6")
    if not matched:
        print(f"Inspect changed files. Decisions agree, largest daily delta {diff:.4g}.")
    else:
        print("Exact replay of the six deterministic tables. Timings excluded.")
    return matched


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("expected", type=Path)
    p.add_argument("rerun", type=Path)
    args = p.parse_args()
    compare(args.expected, args.rerun)
