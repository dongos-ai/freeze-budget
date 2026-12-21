"""Two unpooled calendars for the 10% marginal tilt. No use of future labels in selection."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.certify_reserve import save
from scripts.reserve_study import largest
from scripts.venue_stats import intervals
from src.policy import FIRST
from src.reserve import (
    blend,
    capped,
    predictions,
    protect,
    protect_tail,
    rate_fraction,
    score,
    STEPS,
    GRID,
)
from src.tilt import bounds, prefix_risks, protect_tilt, schedules
from src.venues import calibrated, session, sessions, table
from verify_tilt import COLUMNS, POLICIES, replay, witness

SPLITS = {"tilt": 60, "bridge": 120}


def one_day(cache, model, coef, offset, day, weight, inspect, *, excesses=None):
    tape, (_, y, rate, bank, _, _) = session(cache, "bybit", day, model, coef, offset)
    if len(tape.allowed) != 3597 or not np.all(tape.allowed):
        raise ValueError("incomplete set of legal starts")
    actions = predictions(bank, rate)
    base = blend(actions, weight)
    labels = y[FIRST:-1]
    freq = actions[:, :, 1]
    gain = rate_fraction(base, freq, labels)[:, None, None]
    target = protect_tail(base, capped(actions, base + gain * (freq - base), 0.20), 0.50)
    accounts = dict(
        guarded=protect(base, target, labels),
        separate=protect_tilt(base, target, labels, False),
        tilted=protect_tilt(base, target, labels),
    )
    candidates = dict(
        average=base,
        proposal=target,
        fixed=base + 0.25 * (target - base),
        **{k: v.forecast for k, v in accounts.items()},
    )
    if tuple(candidates) != POLICIES:
        raise ArithmeticError("wrong study arms")
    ref = score(base, labels)
    np.testing.assert_allclose(ref, tape.loss(weight), rtol=0, atol=1e-12)
    rounded = score(accounts["tilted"].base / GRID, labels)
    rows = []
    for name, p in candidates.items():
        loss = score(p, labels)
        excess = loss - ref
        if excesses is not None and name in ("guarded", "tilted"):
            excesses[name].append(excess)
        values = bounds(excess)
        largest_prefix = float(prefix_risks(excess).max())
        if name in ("separate", "tilted") and largest_prefix > 0.0001:
            raise ArithmeticError("realized prefix limit failed")
        if name == "guarded" and (excess.cumsum() / np.arange(1, len(excess) + 1)).max() > 0.0001:
            raise ArithmeticError("original uniform limit failed")
        law = schedules(excess)
        if law.shape != (1090, 9) or abs(float(excess[law].mean()) - values[3]) > 1e-12:
            raise ArithmeticError("probability law does not attain worst tilted loss")
        row = dict(
            date=day,
            policy=name,
            **dict(zip(COLUMNS, values, strict=True)),
            max_prefix=largest_prefix,
            rounded_r110=bounds(loss - rounded, [(11, 10)])[0],
            worst9=largest(excess, tape, 9),
            regret_9=max(largest(loss - e, tape, 9) for e in tape.experts.T),
            fraction=float(accounts[name].steps.mean() / STEPS) if name in accounts else "",
        )
        for k in (1, 9, 45):
            row[f"damage_{k}"] = largest(loss - tape.fresh, tape, k)
        rows.append(row)
    cert = None
    checks = []
    if inspect:
        for name in ("separate", "tilted"):
            acc = accounts[name]
            check = dict(
                date=day,
                labels=labels.tolist(),
                base=acc.base.tolist(),
                target=acc.target.tolist(),
                levels=acc.steps.tolist(),
            )
            reviewed, excess = replay(check, shared=name == "tilted")
            for j, a, b in reviewed:
                np.testing.assert_allclose([a, b], acc.accounts[j], rtol=1e-12, atol=1e-15)
                checks.append(
                    dict(
                        date=day,
                        policy=name,
                        origin=j,
                        level=int(acc.steps[j]),
                        accepted=a,
                        successor=b,
                    )
                )
            price = witness(excess)
            if abs(price - next(r["rounded_r110"] for r in rows if r["policy"] == name)) > 1e-12:
                raise ArithmeticError("independent integer price mismatch")
            if name == "tilted":
                cert = check
    trace = []
    if inspect:
        paths = {k: score(accounts[k].forecast, labels) - ref for k in ("guarded", "tilted")}
        trace = [
            dict(date=day, origin=i, guarded=float(a), tilted=float(b))
            for i, (a, b) in enumerate(zip(paths["guarded"], paths["tilted"], strict=True))
        ]
    return rows, checks, cert, trace


def summarize(rows, days, split):
    if (
        not days
        or days != sorted(set(days))
        or [(x["date"], x["policy"]) for x in rows]
        != [(d, name) for d in days for name in POLICIES]
    ):
        raise ValueError("incomplete or duplicated panel")

    def values(name, key):
        result = np.array([float(x[key]) for x in rows if x["policy"] == name])
        if not np.isfinite(result).all():
            raise ValueError("invalid score")
        return result

    metrics = (*COLUMNS, "max_prefix", "worst9", "regret_9", "damage_1", "damage_9", "damage_45")
    means = {name: {k: float(values(name, k).mean()) for k in metrics} for name in POLICIES}
    for name in ("guarded", "separate", "tilted"):
        means[name]["fraction"] = float(values(name, "fraction").mean())
    breaches = {
        name: {k: int((values(name, k) > 0.0001).sum()) for k in (*COLUMNS, "max_prefix")}
        for name in POLICIES
    }
    pairs = {}
    for name in ("guarded", "separate", "tilted"):
        pairs[name + "_regret_saved"] = values("average", "regret_9") - values(name, "regret_9")
        for k in (1, 9, 45):
            key = f"damage_{k}"
            pairs[f"{name}_{key}"] = values(name, key) - values("average", key)
    pairs["extra_regret"] = values("tilted", "regret_9") - values("guarded", "regret_9")
    pairs["lower_tilted_loss"] = values("guarded", "r110") - values("tilted", "r110")
    pairs["shared_fraction_gain"] = values("tilted", "fraction") - values("separate", "fraction")
    ci = intervals(days, split, pairs)
    reg = ci["tilted_regret_saved"]
    decisions = dict(
        coverage=len(days) >= SPLITS[split],
        original_fragile=5 * breaches["guarded"]["r110"] >= len(days),
        protection=breaches["tilted"]["max_prefix"] == 0,
        regret=reg["lo14"] > 0.005 if split == "tilt" else reg["mean"] > 0,
        damage=all(ci[f"tilted_damage_{k}"]["hi14"] < 0.0005 for k in (1, 9, 45)),
    )
    return dict(
        split=split, sessions=len(days), means=means, breaches=breaches, paired=ci, checks=decisions
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("venues", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--split", choices=tuple(SPLITS))
    p.add_argument(
        "--traces", type=Path, help="also export per-start excesses for the placement diagnostic"
    )
    p.add_argument(
        "--daily-only",
        action="store_true",
        help="rebuild summaries from the deposited daily tables",
    )
    a = p.parse_args()
    if a.traces and a.daily_only:
        p.error("per-start excesses require the input tape")
    a.out.mkdir(parents=True, exist_ok=True)
    for split in [a.split] if a.split else SPLITS:
        daily = a.out / f"{split}_days.csv"
        days = sessions(a.out, split, "bybit")
        if a.daily_only:
            with daily.open(newline="") as f:
                rows = list(csv.DictReader(f))
        else:
            weight = np.asarray(
                json.loads((a.venues / "bybit-fit.json").read_text())["weights"]["average"]
            )
            model, coef, offset = calibrated(a.cache, "bybit")
            rows, checks = [], []
            paths = dict(guarded=[], tilted=[]) if a.traces else None
            with model:
                for i, day in enumerate(days):
                    inspect = i in {0, len(days) // 2, len(days) - 1}
                    result, audit, cert, trace = one_day(
                        a.cache, model, coef, offset, day, weight, inspect, excesses=paths
                    )
                    rows.extend(result)
                    checks.extend(audit)
                    if i == len(days) // 2:
                        table(a.out / f"{split}_paths.csv", trace)
                        folder = a.out / "certificates"
                        save(folder, cert)
                        (folder / (day + ".json.gz")).replace(folder / (split + ".json.gz"))
                    if i % 20 == 0:
                        print(split, i, day, flush=True)
            table(daily, rows)
            table(a.out / f"{split}_cuts.csv", checks)
            if paths is not None:
                a.traces.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(a.traces / f"{split}.npz", dates=np.asarray(days), **paths)
        s = summarize(rows, days, split)
        (a.out / f"{split}.json").write_text(
            json.dumps(s, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n"
        )
        print(split, s["checks"], flush=True)


if __name__ == "__main__":
    main()
