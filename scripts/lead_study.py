"""Replay a forecast with the complete input clock shifted one bin earlier.

The collected files contain no prices or quotes. The ordinary base, truth
and ordinary unrounded control losses come from the existing Ticket tapes.
The proposal changes even on the ordinary clock because the recent-history
window is restarted after dropping one start.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.lead_fit import FIRST, N, train
from scripts.ticket_inputs import ASSETS, preflight
from scripts.ticket_study import charged, integer_controls, schedule
from src.late import protect_late
from src.reserve import SCALE, STEPS
from src.venues import sessions, table
from verify_reserve import require

CUTS = (7, 1801, N - 2)
CLOCKS = ("ordinary", "early")


def rewrite(grid, end):
    """Alter the first unseen label, then freeze the synthetic suffix.

    Increase the book by seven cents unless the next move was already up.
    Zero the later activity after the jump. Leave coordinates through end
    completely untouched. These are dependency tests, not measured quotes.
    """
    if not 0 <= end < len(grid) - 1:
        raise ValueError("invalid injection point")
    out = grid.copy()
    ticks = np.rint(100 * grid[end : end + 2, 1:3]).astype(np.int64)
    step = -7 if ticks[1].sum() > ticks[0].sum() else 7
    out[end + 1 :] = grid[end]
    out[end + 1 :, 1:3] = (ticks[0] + step) / 100
    out[end + 1 :, 4:] = 0
    out[end + 1, 5:] = [1, abs(step) / 100]
    return out


def checked(grid, predict, lead):
    base, proposal, labels, controls = predict(grid, lead)
    account = protect_late(base, proposal, labels, 49, lead)
    changed = []
    for cut in CUTS:
        end = FIRST + cut - 1 - lead
        future = rewrite(grid, end)
        other, alternative, y, _ = predict(future, lead)
        altered = protect_late(other, alternative, y, 49, lead)
        # A class indexed by absolute slot k uses books k and k+1.
        first = end - FIRST
        require(
            np.array_equal(labels[:first], y[:first]) and labels[first] != y[first],
            "future perturbation missed its target label",
        )
        for a, b in ((base, other), (proposal, alternative), (account.steps, altered.steps)):
            require(
                np.array_equal(a[: cut + 1], b[: cut + 1]),
                "future input reached an earlier decision",
            )
        changed.append(
            dict(
                cut=cut,
                end=end,
                first=first,
                base=int(np.any(base[cut + 1] != other[cut + 1])),
                proposal=int(np.any(proposal[cut + 1] != alternative[cut + 1])),
                level=int(account.steps[cut + 1] != altered.steps[cut + 1]),
            )
        )
    return account, labels, controls, changed


def ids(seq):
    return " ".join(map(str, seq))


def quote(day, clock, loss, controls, unit, steps):
    """Record a worst schedule for each benchmark using integer objectives."""
    policy = "r49" if steps is not None else "average"
    choices = [schedule([a - b for a, b in zip(loss, ref, strict=True)]) for ref in controls]
    expert = max(range(1, 4), key=lambda i: choices[i][0])
    damage, first = choices[0]
    regret, second = choices[expert]
    require(damage * 10_000 <= 9 * unit, "unprotected schedule")
    return dict(
        date=day,
        clock=clock,
        policy=policy,
        mean=sum(loss) / (N * unit),
        worst=damage / (9 * unit),
        regret=regret / (9 * unit),
        expert=expert,
        fraction=float(steps.mean() / STEPS) if steps is not None else 0.0,
        worst_indices=ids(first),
        regret_indices=ids(second),
    )


def compare(day, policy, ordinary, early, unit):
    delta = [b - a for a, b in zip(ordinary, early, strict=True)]
    hi, a = schedule(delta)
    negative, b = schedule([-x for x in delta])
    return dict(
        date=day,
        policy=policy,
        mean=sum(delta) / (N * unit),
        low=-negative / (9 * unit),
        high=hi / (9 * unit),
        low_indices=ids(b),
        high_indices=ids(a),
    )


def evaluate(stage, folder, out, day, predict):
    with np.load(stage / "grids" / "bybit" / f"{day}.npz", allow_pickle=False) as z:
        grid = z["grid"]
    ordinary, y, regular, checks0 = checked(grid, predict, 0)
    early, truth, shifted, checks1 = checked(grid, predict, 1)
    np.testing.assert_array_equal(y, truth)
    with np.load(folder / "tapes" / f"{day}.npz", allow_pickle=False) as old:
        np.testing.assert_array_equal(y, old["labels"][1:])
        np.testing.assert_array_equal(ordinary.base, old["base"][1:])
        np.testing.assert_array_equal(regular, old["controls"][1:])
        correction = ordinary.target - old["target"][1:]
    # A simplex is determined by its first two coordinates. Store 32-bit
    # differences where possible. The independent reader restores all sums.
    with (out / "tapes" / f"{day}.npz").open("xb") as stream:
        np.savez_compressed(
            stream,
            ordinary=np.ascontiguousarray(correction[:, :, :2], dtype="<i4"),
            early=np.ascontiguousarray(early.base[:, :, :2], dtype="<i4"),
            change=np.ascontiguousarray((early.target - early.base)[:, :, :2], dtype="<i4"),
            controls=np.ascontiguousarray(shifted, dtype="<f8"),
            levels=np.column_stack((ordinary.steps, early.steps)).astype("<u2"),
        )
    controls, d = integer_controls(np.column_stack((regular, shifted)))
    unit = d * SCALE
    baselines = [controls[0], controls[4]]
    actual = [[v * d for v in charged(account, y)] for account in (ordinary, early)]
    rows = []
    probes = []
    for k, (clock, account, checks) in enumerate(
        zip(CLOCKS, (ordinary, early), (checks0, checks1), strict=True)
    ):
        peers = controls[4 * k : 4 * k + 4]
        rows.extend(
            [
                quote(day, clock, baselines[k], peers, unit, None),
                quote(day, clock, actual[k], peers, unit, account.steps),
            ]
        )
        probes.extend(dict(date=day, clock=clock, **entry) for entry in checks)
    paired = [compare(day, "average", *baselines, unit), compare(day, "r49", *actual, unit)]
    return rows, paired, probes


def run(stage, root, out, symbol):
    folder = root / "ticket" / symbol
    if out.resolve().is_relative_to(root.resolve()):
        raise ValueError("write outside source results")
    preflight(stage, folder, symbol)
    days = sessions(folder, "tilt", "bybit")
    require(len(days) == 76, "expected both complete Ticket calendars")
    out = out / symbol
    (out / "tapes").mkdir(parents=True, exist_ok=False)
    with train(stage, folder) as (predict, info):
        (out / "fit.json").write_text(
            json.dumps(info, sort_keys=True, indent=2, allow_nan=False) + "\n",
            encoding="ascii",
            newline="\n",
        )
        print(symbol, "trained", info["1"]["train_rows"], "early examples", flush=True)
        daily, paired, checks = [], [], []
        for day in days:
            measured, together, probes = evaluate(stage, folder, out, day, predict)
            daily.extend(measured)
            paired.extend(together)
            checks.extend(probes)
            print(symbol, day, "both clocks agree on targets", flush=True)
        table(out / "daily.csv", daily)
        table(out / "common.csv", paired)
        table(out / "probes.csv", checks)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("asset", choices=ASSETS)
    p.add_argument("stage", type=Path)
    p.add_argument("results", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    run(a.stage, a.results, a.out, a.asset)
