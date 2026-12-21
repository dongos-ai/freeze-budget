"""The adaptive follow-up, kept out of the original venue study."""

import argparse
import json
from pathlib import Path

import numpy as np
from src.policy import FIRST, L, GAP, SCALE
from src.envelope import COUNTS
from src.venues import calibrated, session, sessions, table
from src.slots import solve, verify
from src.reserve import (
    predictions,
    blend,
    minimax,
    capped,
    protect_tail,
    protect,
    rate_fraction,
    score,
    STEPS,
    verify as verify_account,
)
from src.obligations import placements, quotes_at, cash
from scripts.venue_stats import intervals


# Keep the study's original column order for deterministic reductions and JSON.
POLICIES = (
    "average",
    "guard",
    "envelope",
    "rate",
    "rolling",
    "minimax",
    "proposal",
    "fixed",
    "guarded",
    "separate",
    "no_tail",
    "guarded_envelope",
)


def largest(x, tape, k):
    v = np.rint(x * SCALE).astype(np.int64)
    p = solve(v, tape.allowed, GAP, k)
    if not verify(v, tape.allowed, GAP, k, p):
        raise ArithmeticError("invalid worst-case schedule")
    return float(x[p.starts].mean())


def one_day(cache, model, coef, offset, day, weights, checked, record):
    t, (_, y, rate, bank, grid, marks) = session(cache, "bybit", day, model, coef, offset)
    z = predictions(bank, rate)
    base = blend(z, weights["average"])
    freq = z[:, :, 1]
    labels = y[FIRST:-1]
    gain = rate_fraction(base, freq, labels)[:, None, None]
    preferred = base + gain * (freq - base)
    center = minimax(z)
    first = capped(z, preferred, 0.20)
    target = protect_tail(base, first, 0.50)
    env = blend(z, weights["envelope"])
    fallback = protect(base, target, labels)
    variants = dict(
        guarded=fallback,
        separate=protect(base, target, labels, shared=False),
        no_tail=protect(base, first, labels),
        guarded_envelope=protect(base, env, labels),
    )
    if checked:
        for name, proof in variants.items():
            if not verify_account(proof, labels, shared=name != "separate"):
                raise ArithmeticError("rejected reserve proof")
    items = dict(
        average=base,
        guard=blend(z, weights["guard"]),
        envelope=env,
        rate=freq,
        rolling=preferred,
        minimax=center,
        proposal=target,
        fixed=base + 0.25 * (target - base),
        **{k: v.forecast for k, v in variants.items()},
    )
    ref = score(base, labels)
    np.testing.assert_allclose(ref, t.loss(weights["average"]), rtol=0, atol=1e-12)
    starts = placements(day)
    idx = (FIRST + starts[:, None] + np.arange(L)).ravel()
    quotes = quotes_at(grid, marks, idx, 100)
    out = []
    history = []
    for name, p in items.items():
        loss = score(p, labels)
        excess = loss - ref
        prefix = excess.cumsum() / np.arange(1, len(excess) + 1)
        if name in variants and np.max(prefix) > 0.0001:
            raise ArithmeticError("violated prefix guarantee")
        diff = (p[starts, :, 2] - p[starts, :, 0]).ravel()
        marks_ = cash(diff, quotes)
        s = variants[name].steps if name in variants else None
        row = dict(
            date=day,
            policy=name,
            uniform=float(loss.mean()),
            excess=float(excess.mean()),
            max_prefix=float(prefix.max()),
            cost=marks_["cost"],
            trip=marks_["trip"],
            fraction=float(s.mean() / STEPS) if s is not None else "",
            zero=int((s == 0).sum()) if s is not None else "",
            full=int((s == STEPS).sum()) if s is not None else "",
            rate_mix=float(gain.mean()),
            verified=int(checked and s is not None),
        )
        for k in COUNTS:
            row[f"regret_{k}"] = max(largest(loss - e, t, k) for e in t.experts.T)
            row[f"damage_{k}"] = largest(loss - t.fresh, t, k)
        out.append(row)
        if record and name == "guarded":
            for i, (step, (paid, upper)) in enumerate(zip(s, fallback.accounts, strict=True)):
                history.append(
                    dict(
                        date=day,
                        origin=i,
                        level=int(step),
                        settled=float(paid),
                        reserved_total=float(upper),
                        limit=(i + 1) * 0.000099,
                        realized=float(prefix[i] * (i + 1)),
                        posthoc_mean=float(prefix[i]),
                    )
                )
    return out, history


def ordered_panel(rows, days):
    """Join each policy to the same retained UTC dates before calculating differences."""
    if not days or list(days) != sorted(set(days)):
        raise ValueError("expected distinct chronological dates")
    expected = set(days)
    by = {name: {} for name in POLICIES}
    for row in rows:
        name, day = row["policy"], row["date"]
        if name not in by or day not in expected:
            raise ValueError(f"unexpected reserve row {name} {day}")
        if day in by[name]:
            raise ValueError(f"duplicate reserve row {name} {day}")
        by[name][day] = row
    for name, records in by.items():
        if missing := expected - records.keys():
            raise ValueError(f"missing reserve row {name} {min(missing)}")
    return {name: [records[day] for day in days] for name, records in by.items()}


def summarize(rows, days, split):
    by = ordered_panel(rows, days)
    selected = (
        "uniform",
        "cost",
        "trip",
        "regret_1",
        "regret_9",
        "regret_45",
        "damage_1",
        "damage_9",
        "damage_45",
    )
    series = {
        name: {key: np.array([r[key] for r in data]) for key in selected}
        for name, data in by.items()
    }
    costs = {p: {k: float(v.mean()) for k, v in stats.items()} for p, stats in series.items()}
    comp = {}
    for key in selected:
        direction = -1 if key.startswith("damage_") or key in ("trip", "uniform") else 1
        comp[key] = direction * (series["average"][key] - series["guarded"][key])
    for name in by:
        if name not in ("average", "guarded"):
            comp["vs_" + name] = series[name]["regret_9"] - series["guarded"]["regret_9"]
    accounts = {}
    for name, data in by.items():
        if data[0]["fraction"] == "":
            continue
        accounts[name] = dict(
            mean_level=float(np.mean([r["fraction"] for r in data])),
            maximum_mean_excess=max(r["excess"] for r in data),
            maximum_prefix_excess=max(r["max_prefix"] for r in data),
            checked=sum(r["verified"] for r in data),
            zero=sum(r["zero"] for r in data),
            full=sum(r["full"] for r in data),
        )
    comp["overlap_gain"] = np.array([r["fraction"] for r in by["guarded"]]) - np.array(
        [r["fraction"] for r in by["separate"]]
    )
    result = dict(days=len(days), starts_per_day=3597, means=costs, accounts=accounts)
    if split == "reserve":
        estimates = intervals(days, split, comp)
        result.update(
            effects=estimates,
            material=estimates["regret_9"]["lo14"] > 0.005,
            all_damage_caps=all(estimates[f"damage_{k}"]["hi14"] < 0.0005 for k in COUNTS),
            uniform_cap=accounts["guarded"]["maximum_prefix_excess"] <= 0.0001,
            relative=estimates["regret_9"]["mean"] / costs["average"]["regret_9"],
        )
    return result


def run(cache, venue_data, out, split):
    out.mkdir(parents=True, exist_ok=True)
    days = sessions(venue_data, split, "bybit")
    if len(days) < (300 if split == "reserve" else 8):
        raise ValueError("insufficient coverage")
    weights = {
        k: np.asarray(v)
        for k, v in json.loads((venue_data / "bybit-fit.json").read_text())["weights"].items()
    }
    model, coef, offset = calibrated(cache, "bybit")
    checked = set(np.linspace(0, len(days) - 1, 12, dtype=int))
    records = []
    traces = []
    with model:
        for i, day in enumerate(days):
            data, hist = one_day(
                cache,
                model,
                coef,
                offset,
                day,
                weights,
                i in checked,
                i in (0, len(days) // 2, len(days) - 1),
            )
            records.extend(data)
            traces.extend(hist)
            if i % 10 == 0:
                print("accounted", i, day, flush=True)
    summary = summarize(records, days, split)
    table(out / (split + "_days.csv"), records)
    table(out / (split + "_paths.csv"), traces)
    (out / (split + ".json")).write_text(json.dumps(summary, indent=2) + "\n")
    print(
        split,
        summary["days"],
        summary["accounts"]["guarded"],
        summary.get("relative"),
        summary.get("material"),
        summary.get("all_damage_caps"),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("venue_data", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--split", choices=["pilot", "reserve"], default="reserve")
    a = p.parse_args()
    run(a.cache, a.venue_data, a.out, a.split)
