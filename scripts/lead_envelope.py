"""Check whether a change in R49 regret could use a common benchmark.

python -B -S scripts/lead_envelope.py results --json

Fix one day, the two realized loss paths and the feasible schedules. Let
d(S) be the early minus ordinary loss on S. With the same expert set on
both sides, the ordinary maximizing (expert, S) is available to the early
maximizer. Subtracting cancels that expert's loss. Reverse the argument
at any early maximizer. This proves, including ties,

    min d <= max d(ordinary maximizers) <= early regret - ordinary regret
          <= min d(early maximizers) <= max d.

The outer bounds apply even to an unknown shared set chosen separately on
each date. They are sharp for arbitrary hindsight loss vectors. A single
reference r = (1-t)*early_loss + t*ordinary_loss gives the change
(1-t)*min d + t*max d for 0 <= t <= 1. That construction uses outcomes.
Membership alone cannot establish a feasible real-time explanation.
The inner bounds apply to one specific shared set.
"""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import NamedTuple

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import verify_cross as cross  # noqa: E402
from verify_reserve import number, records, require  # noqa: E402

K, GAP = 9, 5
SETS = {"ordinary": range(3), "early": range(3, 6), "union": range(6)}
EXPERTS = ("Carry", "Rate", "Ahead")


def maximize(values):
    """A ticket has starts 5*j + t[j] with nondecreasing slack t[j].

    At each rank store the best prefix subject to its last slack being
    at most t. A strict record marks a new last choice, even for all-negative
    prices. Trace the last record no later than the next chosen slack.
    """
    width = len(values) - GAP * (K - 1)
    require(width > 0, "no feasible nine-start schedule")
    prev = [0] * width
    marks = []
    for j in range(K):
        offset = j * GAP
        record = bytearray(width)
        best = prev[0] + values[offset]
        record[0] = 1
        row = [best] * width
        for t in range(1, width):
            candidate = prev[t] + values[offset + t]
            if candidate > best:
                best = candidate
                record[t] = 1
            row[t] = best
        prev = row
        marks.append(record)
    t = width - 1
    ids = [0] * K
    for j in reversed(range(K)):
        t = marks[j].rfind(b"\x01", 0, t + 1)
        ids[j] = j * GAP + t
    require(sum(values[i] for i in ids) == prev[-1], "slack traceback")
    return prev[-1], ids


class Winner(NamedTuple):
    expert: int
    regret: int
    change: int
    ids: list


def day(issued, experts, unit):
    """Compute unnormalized integer bounds. Divide all by 9*unit for mean loss."""
    require(len(issued) == 2 and len(experts) == 6 and unit > 0, "benchmark inventory")
    diff = cross.difference(issued[1], issued[0])
    high, hi_ids = maximize(diff)
    negated, lo_ids = maximize([-v for v in diff])
    low = -negated
    # One integer step of regret dominates the entire secondary range.
    # Thus even a one-tick difference wins before any tie sharpening.
    radix = high - low + 1
    scores = []
    for path, sign in zip(issued, (1, -1), strict=True):
        winners = []
        for e, ref in enumerate(experts):
            prices = cross.difference(path, ref)
            encoded = [v * radix + sign * d for v, d in zip(prices, diff, strict=True)]
            _, ids = maximize(encoded)
            winners.append(Winner(e, sum(prices[i] for i in ids), sum(diff[i] for i in ids), ids))
        scores.append(winners)
    sets = {}
    for name, indices in SETS.items():
        ordinary = max((scores[0][i] for i in indices), key=lambda w: (w.regret, w.change))
        early = max((scores[1][i] for i in indices), key=lambda w: (w.regret, -w.change))
        change = early.regret - ordinary.regret
        require(low <= ordinary.change <= change <= early.change <= high, "shared regret bounds")
        sets[name] = dict(
            lower=ordinary.change, delta=change, upper=early.change, ordinary=ordinary, early=early
        )
    own = sets["early"]["early"].regret - sets["ordinary"]["ordinary"].regret
    return dict(
        unit=K * unit,
        low=low,
        high=high,
        low_ids=lo_ids,
        high_ids=hi_ids,
        own=own,
        sets=sets,
        prices=[[w.regret for w in path] for path in scores],
    )


def _show(value):
    return dict(exact=str(value), millionths=float(value * 10**6))


def _example(date, row):
    def show(x):
        return _show(Fraction(x, row["unit"]))

    def ticket(w):
        clock = cross.CLOCKS[w.expert // 3]
        return dict(
            expert=clock + " " + EXPERTS[w.expert % 3],
            ids=w.ids,
            regret=show(w.regret),
            loss_change=show(w.change),
        )

    return dict(
        date=date,
        own=show(row["own"]),
        low=show(row["low"]),
        low_ids=row["low_ids"],
        high=show(row["high"]),
        high_ids=row["high_ids"],
        sets={
            name: dict(
                delta=show(pair["delta"]),
                ordinary=ticket(pair["ordinary"]),
                early=ticket(pair["early"]),
            )
            for name, pair in row["sets"].items()
        },
    )


def summarize(rows):
    """Average days equally. Report both distance of means and mean daily distance."""
    require(rows, "no dates")

    def series(fn):
        return [Fraction(fn(row), row["unit"]) for row in rows.values()]

    def mean(values):
        return sum(values) / len(rows)

    def stats(values):
        return dict(
            mean=_show(mean(values)),
            negative=sum(x < 0 for x in values),
            zero=values.count(0),
            positive=sum(x > 0 for x in values),
        )

    low, high, own = (series(lambda r: r[k]) for k in ("low", "high", "own"))
    below = [q - a for q, a in zip(own, low, strict=True)]
    above = [q - b for q, b in zip(own, high, strict=True)]
    outside = [min(x, 0) + max(y, 0) for x, y in zip(below, above, strict=True)]
    # Select the largest absolute violation, or the closest boundary if none.
    index = max(range(len(rows)), key=lambda i: max(-below[i], above[i]))
    date = list(rows)[index]
    sets = {}
    for name in SETS:
        a, q, b = (series(lambda r: r["sets"][name][k]) for k in ("lower", "delta", "upper"))
        sets[name] = dict(
            lower=stats(a),
            delta=stats(q),
            upper=stats(b),
            tighter_lower=sum(x > y for x, y in zip(a, low, strict=True)),
            tighter_upper=sum(x < y for x, y in zip(b, high, strict=True)),
        )
    return dict(
        dates=len(rows),
        low=stats(low),
        high=stats(high),
        own=stats(own),
        own_minus_low=stats(below),
        own_minus_high=stats(above),
        below=sum(x < 0 for x in outside),
        above=sum(x > 0 for x in outside),
        impossible=sum(x != 0 for x in outside),
        signed_distance=stats(outside),
        mean_absolute_distance=_show(mean(map(abs, outside))),
        panel_signed_distance=_show(min(mean(below), 0) + max(mean(above), 0)),
        sets=sets,
        example=_example(date, rows[date]),
    )


def run(root=cross.ROOT, *, folder=None):
    root = Path(root)
    folder = Path(folder) if folder else root / "lead"
    witnesses = cross.ledger(folder / "schedules.json.gz")
    report = {}
    for asset in cross.PANELS:
        source, path = root / "ticket" / asset, folder / asset
        dates = cross.panel_dates(source, "tilt")
        require(
            len(dates) == 76 and cross.tape_digest(source, dates) == cross.TAPES[asset],
            "Ticket input mismatch",
        )
        digest = sha256()
        for name in ("fit.json", "probes.csv"):
            digest.update((path / name).read_bytes())
        paired = (r for r in records(path / "common.csv") if r["policy"] == "r49")
        rows = {}
        for date, saved, old in zip(dates, witnesses[asset], paired, strict=True):
            tape = Path("tapes") / (date + ".npz")
            row = day(*cross.decode(source / tape, path / tape, digest))
            require(
                date == saved["date"] == old["date"]
                and saved["unit"] == str(row["unit"])
                and all(number(old[k]) == row[k] / row["unit"] for k in ("low", "high")),
                "common-schedule extrema or units",
            )
            for clock, prices in zip(cross.CLOCKS, row["prices"], strict=True):
                require(
                    len(saved[clock]) == 6
                    and all(
                        witness["expert"] == i and witness["price"] == str(prices[i])
                        for i, witness in enumerate(saved[clock])
                    ),
                    "expert price mismatch",
                )
            rows[date] = row
        require(digest.hexdigest() == cross.RECEIPTS[asset], "lead input mismatch")
        report[asset] = summarize(rows)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=cross.ROOT)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = run(args.root, folder=args.folder)
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        print("Early minus ordinary in millionths of half-Brier per miss")
        for asset, r in result.items():
            print(asset, r["impossible"], "impossible,", r["below"], "below,", r["above"], "above")
            print(
                "Mean own, lower and upper",
                *(f"{r[k]['mean']['millionths']:+.4f}" for k in ("own", "low", "high")),
            )
            print("Largest violation or nearest boundary", r["example"]["date"])
