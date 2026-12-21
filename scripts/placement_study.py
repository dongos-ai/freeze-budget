"""Compare laws chosen per policy, per tape, once, or the preceding day.

Only realized losses enter this post hoc sensitivity diagnostic. No policy,
cutoff or earlier inclusion decision is changed. See docs/PLACEMENT.md.
"""

import argparse
import csv
from datetime import date, timedelta
import json
from math import fsum
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.placement import extreme

BANDS = ((0, 101), (99, 101), (0, 110), (90, 110))
CHECKS = (100, 101, 105, 110, 125, 200)
LIMIT = 1e-4
TOL = 1e-12
POLICIES = ("guarded", "tilted")


def price(weights, values):
    return fsum(weights * values)


def mean(x):
    return fsum(x) / len(x)


def calculate(days, guarded, tilted, low, high):
    """One band. A weight vector is normalized by the number of stalls."""
    g, t = np.asarray(guarded), np.asarray(tilted)
    if (
        g.ndim != 2
        or t.shape != g.shape
        or not len(days)
        or len(g) != len(days)
        or list(days) != sorted(set(days))
        or not np.isfinite(g).all()
        or not np.isfinite(t).all()
    ):
        raise ValueError("expected complete chronologically paired losses")
    rows = []
    previous = yesterday = None

    def maximizing(x):
        return extreme(x, low, high)

    for day, a, b in zip(days, g, t, strict=True):
        current = date.fromisoformat(day)
        consecutive = previous is not None and current == previous + timedelta(days=1)
        # This pressure pattern is chosen solely from the preceding calendar date.
        lag_g = price(yesterday, a) if consecutive else None
        lag_t = price(yesterday, b) if consecutive else None
        wa, wb = maximizing(a), maximizing(b)
        gap = b - a
        lo = price(maximizing(-gap), gap)
        hi = price(maximizing(gap), gap)
        r = dict(
            date=day,
            low=low,
            high=high,
            max_guarded=price(wa, a),
            max_tilted=price(wb, b),
            tilted_at_guarded=price(wa, b),
            guarded_at_tilted=price(wb, a),
            min_common_difference=lo,
            max_common_difference=hi,
            prior_date=previous.isoformat() if consecutive else None,
            prior_guarded=lag_g,
            prior_tilted=lag_t,
        )
        # The difference of maxima lies between two attainable differences.
        values = [
            lo,
            r["tilted_at_guarded"] - r["max_guarded"],
            r["max_tilted"] - r["max_guarded"],
            r["max_tilted"] - r["guarded_at_tilted"],
            hi,
        ]
        if min(np.diff(values)) < -TOL:
            raise ArithmeticError("inconsistent stress prices")
        if consecutive:
            if lag_g > r["max_guarded"] + TOL or lag_t > r["max_tilted"] + TOL:
                raise ArithmeticError("lagged price above upper bound")
            if not lo - TOL <= lag_t - lag_g <= hi + TOL:
                raise ArithmeticError("lagged difference lies outside the same-law range")
        yesterday, previous = wa, current
        rows.append(r)

    def summarize(results, keys):
        return {
            k: dict(
                mean=mean([r[k] for r in results]),
                breaches=sum(r[k] > LIMIT for r in results),
            )
            for k in keys
        }

    prior = [r for r in rows if r["prior_date"]]
    summary = dict(
        sessions=len(rows),
        adjustable=summarize(
            rows, ["max_guarded", "max_tilted", "tilted_at_guarded", "guarded_at_tilted"]
        ),
        common=dict(
            mean_minimum=mean([r["min_common_difference"] for r in rows]),
            mean_maximum=mean([r["max_common_difference"] for r in rows]),
            contains_zero=sum(
                r["min_common_difference"] <= 0 <= r["max_common_difference"] for r in rows
            ),
            always_favors_tilted=sum(r["max_common_difference"] < 0 for r in rows),
            always_favors_guarded=sum(r["min_common_difference"] > 0 for r in rows),
        ),
        previous_day=dict(
            sessions=len(prior),
            prices=summarize(prior, ["prior_guarded", "prior_tilted", "max_guarded", "max_tilted"])
            if prior
            else {},
        ),
    )
    fixed = {}
    for name, losses in zip(POLICIES, (g, t), strict=True):
        avg = losses.mean(axis=0)
        law = maximizing(avg)
        prices = [price(law, loss) for loss in losses]
        if (
            abs(mean(prices) - price(law, avg)) > TOL
            or mean(prices) > summary["adjustable"]["max_" + name]["mean"] + TOL
        ):
            raise ArithmeticError("date-specific optimum cannot be worse than fixed")
        fixed[name] = dict(mean=mean(prices), breaches=sum(p > LIMIT for p in prices))
    avg_gap = (t - g).mean(axis=0)
    fixed["min_common_difference"] = price(maximizing(-avg_gap), avg_gap)
    fixed["max_common_difference"] = price(maximizing(avg_gap), avg_gap)
    if not (
        summary["common"]["mean_minimum"] - TOL
        <= fixed["min_common_difference"]
        <= fixed["max_common_difference"] + TOL
        <= summary["common"]["mean_maximum"] + 2 * TOL
    ):
        raise ArithmeticError("inconsistent fixed-law interval")
    summary["fixed"] = fixed
    return rows, summary


def load(archive, data, split, against=None):
    """Check both tapes against the original counters and all six cap prices."""
    with (archive / f"coverage_{split}.csv").open(newline="") as f:
        days = [
            r["date"] for r in csv.DictReader(f) if r["venue"] == "bybit" and r["status"] == "ok"
        ]
    with (archive / f"{split}_days.csv").open(newline="") as f:
        daily = [r for r in csv.DictReader(f) if r["policy"] in POLICIES]
    keyed = {(r["date"], r["policy"]): r for r in daily}
    if len(keyed) != len(daily) or set(keyed) != {(d, k) for d in days for k in POLICIES}:
        raise ValueError("daily prices do not match the calendar")
    with np.load(data / f"{split}.npz", allow_pickle=False) as z:
        if sorted(z.files) != ["dates", *POLICIES] or z["dates"].tolist() != days:
            raise ValueError("incorrect archive keys or dates")
        if against:
            with np.load(against / f"{split}.npz", allow_pickle=False) as original:
                for k in z.files:
                    np.testing.assert_array_equal(original[k], z[k], strict=True)
        traces = [z[k] for k in POLICIES]
    for k, x in zip(POLICIES, traces, strict=True):
        if x.dtype != np.float64 or x.shape != (len(days), 3597) or not np.isfinite(x).all():
            raise ValueError("incomplete daily trace")
        for d, row in zip(days, x, strict=True):
            for cap in CHECKS:
                recorded = float(keyed[d, k][f"r{cap}"])
                if (
                    not np.isfinite(recorded)
                    or abs(price(extreme(row, 0, cap), row) - recorded) > TOL
                ):
                    raise ArithmeticError(f"disagrees with {split} {d} {k} at {cap}")
    # Prove index alignment on the independently published midpoint paths.
    with (archive / f"{split}_paths.csv").open(newline="") as f:
        middle = list(csv.DictReader(f))
    if [(r["date"], int(r["origin"])) for r in middle] != [
        (days[len(days) // 2], j) for j in range(3597)
    ]:
        raise ValueError("inconsistent midpoint labels")
    for k, x in zip(POLICIES, traces, strict=True):
        np.testing.assert_array_equal(x[len(days) // 2], [float(r[k]) for r in middle])
    return days, *traces


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path, help="tilt study with daily rows and midpoints")
    p.add_argument("traces", type=Path, help="daily per-start vectors")
    p.add_argument("out", type=Path)
    p.add_argument("--against", type=Path, help="also require exact source-trace reproduction")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for split in ("tilt", "bridge"):
        panel = load(a.archive, a.traces, split, a.against)
        rows, summary = [], {}
        for low, high in BANDS:
            key = f"{low}-{high}"
            obs, summary[key] = calculate(*panel, low, high)
            r = summary[key]
            print(
                split,
                key,
                r["adjustable"]["max_guarded"]["breaches"],
                "breaches,",
                r["common"]["contains_zero"],
                "unranked,",
                r["previous_day"]["sessions"],
                "lagged",
            )
            rows.extend(obs)
        with (a.out / f"{split}.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        (a.out / f"{split}.json").write_text(
            json.dumps(summary, allow_nan=False, indent=2) + "\n", encoding="utf8", newline="\n"
        )


if __name__ == "__main__":
    main()
