"""Reconcile delayed-label schedules with the recorded Ticket inputs.

Use --exact to prove every issued level. Daily regret signs use integer
prices before the per-date averages are converted to binary64.
"""

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import fmean
from struct import unpack

from scripts.late_bound import check
from scripts.ticket_prices import LEVELS, N, SCALE, _controls, _load, _losses, _row
from verify_reserve import number, read_json, records, require
from verify_ticket import PANELS, TAPES, check_identity, panel_dates, tape_digest

ROOT = Path(__file__).resolve().parent / "results"
ARMS = (("original", 0), ("one", 1), ("four", 4), ("blind", 0))
KEYS = (
    "date policy worst regret expert fraction zeros late changed higher "
    "worst_indices regret_indices"
).split()


def verify_day(day, tape, daily, stream, exact):
    base, target, truth, arms, payload = _load(tape)
    primary = arms[3]
    steps = [primary]
    for name, _ in ARMS[1:]:
        raw = stream.read(2 * N)
        require(len(raw) == 2 * N, f"{day} {name} truncated levels")
        levels = unpack(f"<{N}H", raw)
        require(max(levels) <= LEVELS, f"{day} {name} invalid level")
        steps.append(list(levels))
    controls, shift = _controls(payload)
    prices = _losses(base, target, truth, steps, controls[0], shift)
    original = None
    for (policy, delay), column, costs in zip(ARMS, steps, prices, strict=True):
        if exact:
            observed = truth if policy != "blind" else [-1] * len(truth)
            check(base, target, observed, column, 49, delay)
        expected = _row(policy, costs, controls, SCALE << shift, column)
        expected["changed"] = sum(a != b for a, b in zip(column, primary, strict=True))
        expected["higher"] = sum(a > b for a, b in zip(column, primary, strict=True))
        row = next(daily, None)
        require(
            row and list(row) == KEYS and row["date"] == day and row["policy"] == policy,
            "late row order",
        )
        require(expected.pop("breach") == 0, f"{day} {policy} broke schedule limit")
        worst = list(map(int, row["worst_indices"].split()))
        regret = list(map(int, row["regret_indices"].split()))
        expected.pop("check")(worst, regret)
        # The certified maximizing schedules and experts can differ. All four
        # arms have the same denominator for this day, even when the controls
        # require more bits on another date. Compare only within the day.
        expert = controls[expected["expert"]]
        total = sum(costs[i] - expert[i] for i in regret)
        if original is None:
            require(policy == "original", "missing original arm")
            original = total
        expected["_direction"] = (total > original) - (total < original)
        for key in ("worst", "regret", "fraction", "late"):
            require(number(row[key]) == expected[key], f"{day} {policy} {key}")
        for key in ("expert", "zeros", "changed", "higher"):
            require(row[key] == str(expected[key]), f"{day} {policy} {key}")
        yield expected


def _summary(rows):
    result = {k: fmean(v[k] for v in rows) for k in ("worst", "regret", "fraction", "late")}
    result.update({k: sum(v[k] for v in rows) for k in ("zeros", "changed", "higher")})
    result["starts"] = N * len(rows)
    result["max_worst"] = max(v["worst"] for v in rows)
    result["regret_down"] = sum(v["_direction"] < 0 for v in rows)
    result["regret_up"] = sum(v["_direction"] > 0 for v in rows)
    return result


def verify(root=ROOT, *, late=None, exact=False):
    root = Path(root)
    late = root / "late" if late is None else Path(late)
    result = {}
    for name in PANELS:
        folder = root / "ticket" / name
        check_identity(folder, read_json(folder / "bybit-fit.json"))
        days = panel_dates(folder, "tilt")
        require(bool(days), "empty settlement calendar")
        require(
            {p.name for p in (folder / "tapes").glob("*.npz")} == {d + ".npz" for d in days},
            "unexpected Ticket calendar",
        )
        require(tape_digest(folder, days) == TAPES[name], "changed Ticket forecast panel")
        full = {days[0], days[len(days) // 2], days[-1]}
        daily = records(late / name / "daily.csv")
        grouped = defaultdict(list)
        with gzip.open(late / name / "levels.u16.gz", "rb") as stream:
            for day in days:
                tape = folder / "tapes" / (day + ".npz")
                for item in verify_day(day, tape, daily, stream, exact or day in full):
                    grouped[item["policy"]].append(item)
            require(not stream.read(1) and next(daily, None) is None, "extra late data")
        result[name] = {policy: _summary(rows) for policy, rows in grouped.items()}
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, nargs="?", default=ROOT)
    p.add_argument("--late", type=Path)
    p.add_argument("--exact", action="store_true")
    a = p.parse_args()
    print(json.dumps(verify(a.root, late=a.late, exact=a.exact), allow_nan=False, indent=2))
