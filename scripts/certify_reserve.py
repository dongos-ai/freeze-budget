"""Recheck the chosen policy on every prefix using direct integer distances.

The design required full checks of four variants on 12 dates. This subsequent
implementation check covers the primary variant on every date separately.
"""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.policy import FIRST
from src.reserve import (
    STEPS,
    blend,
    capped,
    predictions,
    protect,
    protect_tail,
    rate_fraction,
    score,
    verify,
)
from src.venues import calibrated, session, sessions, table


def save(directory, obj):
    """Distribute derived simplex endpoints and outcomes. No quote records."""
    directory.mkdir(exist_ok=True, parents=True)
    data = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()
    stream = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0, compresslevel=6) as f:
        f.write(data)
    (directory / (obj["date"] + ".json.gz")).write_bytes(stream.getvalue())


def check(cache, venues, out):
    days = sessions(venues, "reserve", "bybit")
    with (out / "reserve_days.csv").open() as f:
        results = {r["date"]: r for r in csv.DictReader(f) if r["policy"] == "guarded"}
    if set(days) != set(results) or len(days) < 300:
        raise ValueError("incomplete results")
    weight = np.asarray(json.loads((venues / "bybit-fit.json").read_text())["weights"]["average"])
    model, coef, offset = calibrated(cache, "bybit")
    checks = []
    with model:
        for i, day in enumerate(days):
            _, (_, y, rate, bank, _, _) = session(cache, "bybit", day, model, coef, offset)
            actions = predictions(bank, rate)
            ref = blend(actions, weight)
            labels = y[FIRST:-1]
            shift = actions[:, :, 1]
            alpha = rate_fraction(ref, shift, labels)[:, None, None]
            target = protect_tail(ref, capped(actions, ref + alpha * (shift - ref), 0.20), 0.50)
            policy = protect(ref, target, labels)
            # Compute distances with unbounded Python integers. Compare each
            # accepted point AND its successor to check both sides of the cut.
            if not verify(policy, labels):
                raise ArithmeticError(f"failed direct test on {day}")
            loss = score(policy.forecast, labels)
            excess = loss - score(ref, labels)
            prefix = excess.cumsum() / np.arange(1, len(excess) + 1)
            sums = dict(
                uniform=loss.mean(),
                excess=excess.mean(),
                max_prefix=prefix.max(),
                fraction=policy.steps.mean() / STEPS,
                zero=np.sum(policy.steps == 0),
                full=np.sum(policy.steps == STEPS),
            )
            if prefix.max() > 0.0001 or any(
                abs(float(results[day][k]) - v) > 1e-12 for k, v in sums.items()
            ):
                raise ArithmeticError("fresh predictions differ from archived study")
            keep = i in (0, len(days) // 2, len(days) - 1)
            if keep:
                save(
                    out / "certificates",
                    dict(
                        date=day,
                        labels=labels.tolist(),
                        base=policy.base.tolist(),
                        target=policy.target.tolist(),
                        levels=policy.steps.tolist(),
                    ),
                )
            checks.append(
                dict(
                    date=day,
                    accepted=len(prefix),
                    successors=len(prefix) - int(sums["full"]),
                    max_prefix=float(prefix.max()),
                    certificate=int(keep),
                )
            )
            if i % 25 == 0:
                print("verified", i, day, flush=True)
    table(out / "verification.csv", checks)
    print(
        "accepted",
        sum(r["accepted"] for r in checks),
        "rejected successors",
        sum(r["successors"] for r in checks),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("venues", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    check(a.cache, a.venues, a.out)
