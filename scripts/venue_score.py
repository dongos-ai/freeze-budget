"""Score unseen exchange sessions and attach measured service masks and execution costs."""

import argparse
import json
from pathlib import Path

import numpy as np
from src.archives import VENUES
from src.channel import MODES, missed
from src.venues import sessions, session, calibrated, table
from src.policy import FIRST, GAP, SCALE, VERTICES, EXPERTS, separate
from src.slots import verify, solve
from src.obligations import stale, economics
from src.envelope import COUNTS


def policies_for(out, venue):
    def load(v):
        a = json.loads((out / (v + "-fit.json")).read_text())
        return {name: np.array(w) for name, w in a["weights"].items()}

    other = next(v for v in VENUES if v != venue)
    return {**load(venue), **VERTICES, "transfer": load(other)["envelope"]}


def score(tape, w):
    loss = tape.loss(w)
    damage = loss - tape.fresh
    costs = np.rint(damage * SCALE).astype(np.int64)
    r = dict(uniform=float(loss.mean()), mean_damage=float(damage.mean()))
    for k in COUNTS:
        v, _, j, plan = separate(tape, w, k)
        delta = np.rint((loss - tape.experts[:, j]) * SCALE).astype(np.int64)
        if not verify(delta, tape.allowed, GAP, k, plan):
            raise ArithmeticError("regret certificate")
        witness = solve(costs, tape.allowed, GAP, k)
        if not verify(costs, tape.allowed, GAP, k, witness):
            raise ArithmeticError("damage certificate")
        r[f"regret_{k}"] = v
        r[f"expert_{k}"] = EXPERTS[j]
        r[f"damage_{k}"] = float(damage[witness.starts].mean())
        if k == 9:
            r["strikes"] = " ".join(map(str, plan.starts))
            r["price"] = plan.penalty
            r["integer_score"] = plan.value
            r["relaxed"] = plan.relaxed
            r["regret_clean"] = separate(tape, w, k, clean=True)[0]
    return r


def score_day(tape, aux, policies, masks):
    _, y, rate, bank, grid, marks = aux
    costs = economics(tape.day, bank, rate, grid, marks, policies)
    target = np.eye(3)[y[FIRST:-1]]
    rows = []
    for name, w in policies.items():
        row = dict(policy=name, **score(tape, w), **costs[name])
        for mode, mask in masks.items():
            p = stale(bank, rate, w, mask)
            if not np.allclose(p.sum(1), 1.0, atol=1e-12, rtol=0.0):
                raise ArithmeticError("invalid probabilities")
            loss = 0.5 * ((p - target) ** 2).sum(1)
            row[mode + "_miss"] = int(mask.sum())
            row[mode + "_brier"] = float(loss.mean())
            row[mode + "_miss_sum"] = float(loss[mask].sum())
        rows.append(row)
    return rows


def run(cache, out, source, splits):
    with np.load(source / "channel.npz") as z:
        all_masks = {
            (v, m): [missed(t, spec) for t in z[v + "_" + m]]
            for m, spec in MODES.items()
            for v in VENUES
        }
    for split in splits:
        results = []
        fresh = []
        for v in VENUES if split == "joint" else ["bybit"]:
            policies = policies_for(out, v)
            model, coef, offset = calibrated(cache, v)
            with model:
                for d in sessions(out, split, v):
                    tape, aux = session(cache, v, d, model, coef, offset)
                    # Match July session by day-of-month, a rule fixed without outcomes.
                    masks = {m: all_masks[v, m][int(d[-2:]) - 1] for m in MODES}
                    for r in score_day(tape, aux, policies, masks):
                        results.append(dict(venue=v, date=d, **r))
                    fresh.append(dict(venue=v, date=d, **tape.base))
                    print("scored", v, d, flush=True)
        table(out / f"daily_{split}.csv", results)
        table(out / f"fresh_{split}.csv", fresh)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--source", type=Path, default=Path("results/venues"))
    p.add_argument(
        "--splits", nargs="+", default=["joint", "forward"], choices=("joint", "forward")
    )
    a = p.parse_args()
    run(a.cache, a.out, a.source, a.splits)
