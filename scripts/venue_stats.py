"""Calendar-clustered inference. A missing UTC date contributes zero weight."""

import argparse
import csv
import datetime as dt
import json
from pathlib import Path
import numpy as np

from src.archives import SPLITS, VENUES
from src.venues import table
from src.envelope import COUNTS, LIMITS


def calendar_weights(days, split, block, reps=10000):
    start, stop = map(dt.date.fromisoformat, SPLITS[split])
    n = (stop - start).days + 1
    offsets = np.array([(dt.date.fromisoformat(d) - start).days for d in days])
    if (
        not len(offsets)
        or min(offsets) < 0
        or max(offsets) >= n
        or not np.all(np.diff(offsets) > 0)
    ):
        raise ValueError("invalid calendar")
    draws = np.random.default_rng(917030).integers(n, size=(reps, (n + block - 1) // block))
    indices = ((draws[:, :, None] + np.arange(block)) % n).reshape(reps, -1)[:, :n]
    counts = np.bincount((indices + np.arange(reps)[:, None] * n).ravel(), minlength=reps * n)
    w = counts.reshape(reps, n)[:, offsets].astype(float)
    if not np.all(w.sum(1) > 0):
        raise ArithmeticError("empty resample")
    return w / w.sum(1, keepdims=True)


def intervals(days, split, series):
    x = np.array(list(series.values()), dtype=float).T
    if not np.isfinite(x).all() or len(x) != len(days):
        raise ValueError("bad daily averages")
    out = {}
    months = np.array([d[:7] for d in days])
    loo = (x.sum(0) - x) / (len(x) - 1)
    lom = np.array([x[months != m].mean(0) for m in np.unique(months)])
    for j, key in enumerate(series):
        y = x[:, j]
        out[key] = dict(
            mean=float(y.mean()),
            median=float(np.median(y)),
            positive=int((y > 0).sum()),
            negative=int((y < 0).sum()),
            minimum=float(y.min()),
            min_date=days[int(y.argmin())],
            maximum=float(y.max()),
            max_date=days[int(y.argmax())],
            loo_min=float(loo[:, j].min()),
            loo_max=float(loo[:, j].max()),
            lom_min=float(lom[:, j].min()),
            lom_max=float(lom[:, j].max()),
        )
    for block in (7, 14, 28):
        avg = calendar_weights(days, split, block) @ x
        ci = np.quantile(avg, [0.025, 0.975], axis=0)
        for key, (lo, hi) in zip(series, ci.T, strict=True):
            out[key][f"lo{block}"] = float(lo)
            out[key][f"hi{block}"] = float(hi)
    return out


def panel(out, split, venues, days, name, daily, fresh):
    def metric(policy, key):
        return np.array([[float(daily[v, d, policy][key]) for v in venues] for d in days]).mean(1)

    policies = list(dict.fromkeys(key[2] for key in daily))
    metrics = [
        k
        for k in next(iter(daily.values()))
        if not k.startswith("expert_")
        and k not in ("venue", "date", "policy", "strikes", "price", "integer_score", "relaxed")
    ]
    means = {p: {k: float(metric(p, k).mean()) for k in metrics} for p in policies}
    ref = {
        key: float(np.mean([float(fresh[v, d][key]) for v in venues for d in days]))
        for key in next(iter(fresh.values()))
        if key not in ("venue", "date")
    }
    series = {}
    for key in metrics:
        if key in ("missing", "evaluable") or key.endswith("_miss"):
            continue
        # Positive = a gain on regret, execution costs, service loss and returns.
        # Absolute damage and uniform loss are constraints and use positive = excess.
        orientation = (
            1 if key.startswith(("damage_", "trip")) or key in ("uniform", "mean_damage") else -1
        )
        series[key] = orientation * (metric("envelope", key) - metric("average", key))
    series["guard_vs_envelope"] = metric("guard", "regret_9") - metric("envelope", "regret_9")
    series["transfer_vs_envelope"] = metric("transfer", "regret_9") - metric("envelope", "regret_9")
    series["transfer_vs_average"] = metric("average", "regret_9") - metric("transfer", "regret_9")
    for k in COUNTS:
        series[f"guard_gain_{k}"] = metric("average", f"regret_{k}") - metric(
            "guard", f"regret_{k}"
        )
        series[f"guard_damage_{k}"] = metric("guard", f"damage_{k}") - metric(
            "average", f"damage_{k}"
        )
    series["guard_uniform"] = metric("guard", "uniform") - metric("average", "uniform")
    effects = intervals(days, split, series)
    for key in ["regret_9", "regret_1", "regret_45"]:
        effects[key]["fraction"] = effects[key]["mean"] / means["average"][key]
    table(
        out / (name + "_dates.csv"),
        [
            dict(
                date=d,
                **{
                    k: float(series[k][i])
                    for k in (
                        "regret_1",
                        "regret_9",
                        "regret_45",
                        "damage_1",
                        "damage_9",
                        "damage_45",
                        "uniform",
                        "cost",
                        "paced_brier",
                        "burst_brier",
                        "paused_brier",
                        "coalesced_brier",
                    )
                },
            )
            for i, d in enumerate(days)
        ],
    )
    return dict(
        days=len(days),
        means=means,
        baseline=ref,
        effects=effects,
        passed={k: effects[k]["hi14"] <= m for k, m in LIMITS.items()},
        material=effects["regret_9"]["lo14"] > 0.005,
        economic=effects["cost"]["lo14"] > 0 and effects["cost"]["mean"] > 0.01,
    )


def read(path, keys):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    data = {tuple(r[k] for k in keys): r for r in rows}
    if len(data) != len(rows):
        raise ValueError("duplicate records")
    return data


def run(out):
    result = {}
    for split in ("joint", "forward"):
        daily = read(out / f"daily_{split}.csv", ("venue", "date", "policy"))
        fresh = read(out / f"fresh_{split}.csv", ("venue", "date"))
        venues = VENUES if split == "joint" else ("bybit",)
        days = sorted(set.intersection(*[{d for v, d in fresh if v == x} for x in venues]))
        if len(days) < (200 if split == "joint" else 300):
            raise ValueError("protocol minimum coverage failed")
        result[split] = panel(out, split, venues, days, split, daily, fresh)
        if split == "joint":
            for v in venues:
                result[v] = panel(out, split, [v], days, v, daily, fresh)
    result["supports_regret"] = all(result[s]["material"] for s in ("joint", "forward")) and all(
        result[v]["effects"]["regret_9"]["mean"] > 0 for v in VENUES
    )
    result["clears_deployment"] = result["supports_regret"] and all(
        all(result[s]["passed"].values()) for s in ("joint", "forward")
    )
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    for s in ("joint", "forward"):
        r = result[s]
        print(s, r["days"], r["effects"]["regret_9"], r["passed"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    run(p.parse_args().out)
