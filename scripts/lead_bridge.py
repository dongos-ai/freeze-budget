"""Post-study decomposition of issued R49 scores and their reference experts.

python -B -S scripts/lead_bridge.py results --json

Every difference is early minus ordinary. A day's uniform score gives every
start and age equal mass. Center within that day, then average days equally.
The age-specific calculations recenter within each date and age separately.
Only the total loss must equal the average of the four age-specific losses.

Regret uses one expert on an entire schedule. Maximize separately each day
before averaging. Switching expert sets does not alter the issued forecasts.
This diagnostic conditions on the archived fits, observations and levels.
"""

import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import verify_lead as lead  # noqa: E402
from scripts.ticket_prices import (  # noqa: E402
    AGES,
    GAP,
    GRID,
    K,
    LEVELS,
    SCALE,
    _controls,
    _load,
    _optimum,
)
from verify_reserve import number, records, require  # noqa: E402

DEN = GRID * LEVELS
EXPERTS = ("carry", "rate", "ahead")
GROUPS = ("overall", *(f"age_{h}" for h in range(AGES)))
TERMS = ("bias", "spread", "minus_covariance", "loss")
SETS = ("own", "ordinary", "early", "union")


def _center(totals):
    """Integer sufficient statistics for half the mean squared probability error."""
    # P = sum(DEN*p), Y = sum(y), Q = sum(||DEN*p||²), H = sum(DEN*p · y).
    # Put all terms over 2*(n*DEN)². The one-hot norm is one on every row.
    p, y = totals[:3], totals[3:6]
    squares, hits = totals[6:]
    n = sum(y)
    require(n > 0 and sum(p) == n * DEN, "invalid probability total")
    bias = sum((a - DEN * b) ** 2 for a, b in zip(p, y))
    spread = n * squares - sum(a * a for a in p)
    minus_cov = 2 * DEN * (sum(a * b for a, b in zip(p, y)) - n * hits)
    noise = DEN**2 * (n * n - sum(b * b for b in y))
    loss = n * (squares - 2 * DEN * hits + n * DEN**2)
    require(loss == bias + spread + minus_cov + noise, "half-Brier identity")
    return {
        key: Fraction(value, 2 * (n * DEN) ** 2)
        for key, value in zip((*TERMS, "noise"), (bias, spread, minus_cov, loss, noise))
    }


def moments(base, target, labels, levels):
    """Compute all four age blocks in one pass over the issued integer forecasts."""
    require(len(labels) == len(base) + AGES - 1, "outcome axis")
    rows = [[0] * 8 for _ in range(AGES)]
    for i, (a, b, k) in enumerate(zip(base, target, levels, strict=True)):
        require(len(a) == len(b) == AGES and 0 <= k <= LEVELS, "issued row")
        for h, stats in enumerate(rows):
            obs = labels[i + h]
            require(0 <= obs < 3, "outcome class")
            stats[3 + obs] += 1
            for c in range(3):
                numerator = (LEVELS - k) * a[h][c] + k * b[h][c]
                stats[c] += numerator
                stats[6] += numerator * numerator
                if c == obs:
                    stats[7] += numerator
    pooled = [sum(col) for col in zip(*rows)]
    parts = {key: _center(t) for key, t in zip(GROUPS, (pooled, *rows), strict=True)}
    require(
        AGES * parts["overall"]["loss"] == sum(parts[g]["loss"] for g in GROUPS[1:]),
        "age totals",
    )
    return parts


def benchmarks(losses, references, unit):
    """Returns (exact regret, winning expert ID) for each set and each path.

    IDs 0..2 are the ordinary experts, 3..5 early. An exact tie goes to
    the first clock, then Carry, Rate, Ahead in that order.
    """
    require(
        len(losses) == len(references) == 2
        and len(losses[0]) == len(losses[1]) >= 1 + GAP * (K - 1)
        and all(len(group) == 3 for group in references)
        and unit > 0,
        "incomplete comparison",
    )
    results = {key: [] for key in SETS}
    for path, issued in enumerate(losses):
        prices = [_optimum(lead.difference(issued, ref)) for group in references for ref in group]
        ordinary, early = [max(ids, key=prices.__getitem__) for ids in (range(3), range(3, 6))]
        union = ordinary if prices[ordinary] >= prices[early] else early
        own = (ordinary, early)[path]
        for key, index in zip(SETS, (own, ordinary, early, union), strict=True):
            results[key].append((Fraction(prices[index], K * unit), index))
    return results


def _day(ticket, path, digest):
    base, proposal, y, _, original = _load(ticket)
    raw = lead.packet(path, digest)
    early = lead.restore(raw["early"])
    inputs = (
        (base[1:], lead.restore(raw["ordinary"], proposal[1:])),
        (early, lead.restore(raw["change"], early)),
    )
    # Discard the first row of four original binary64 losses. One common
    # integer scale prices both paths and all six comparator columns.
    controls, shift = _controls(original[32:] + raw["controls"])
    steps = zip(*iter_unpack("<2H", raw["levels"]), strict=True)
    labels, unit = y[1:], SCALE << shift
    parts, losses, experts = [], [], []
    for clock, ((a, b), levels) in enumerate(zip(inputs, steps, strict=True)):
        first = clock * lead.N
        peers = [col[first : first + lead.N] for col in controls]
        issued = lead.reprice(a, b, labels, levels, peers[0], shift)
        terms = moments(a, b, labels, levels)
        require(terms["overall"]["loss"] == Fraction(sum(issued), lead.N * unit), "issued price")
        losses.append(issued)
        experts.append(peers[1:])
        parts.append(terms)
    return parts, benchmarks(losses, experts, unit)


def _display(x):
    """Keep the rational in original loss units and label the decimal scale."""
    return dict(exact=str(x), millionths=float(x * 10**6))


def _mean(series):
    return sum(series.values(), Fraction()) / len(series)


def _contrast(series):
    def endpoint(which):
        day = which(series, key=series.get)
        return dict(date=day, **_display(series[day]))

    return dict(
        mean=_display(_mean(series)),
        min=endpoint(min),
        max=endpoint(max),
        negative=sum(v < 0 for v in series.values()),
        zero=sum(v == 0 for v in series.values()),
        positive=sum(v > 0 for v in series.values()),
    )


def _decomposition(parts, group):
    result = {clock: {} for clock in lead.CLOCKS}
    changes = {}
    for term in (*TERMS, "noise"):
        levels = [{d: row[i][group][term] for d, row in parts.items()} for i in range(2)]
        for clock, values in zip(lead.CLOCKS, levels, strict=True):
            result[clock][term] = _display(_mean(values))
        delta = {d: levels[1][d] - levels[0][d] for d in parts}
        if term == "noise":
            require(not any(delta.values()), "label distribution differs")
        else:
            changes[term] = _contrast(delta)
    result["delta"] = changes
    return result


def _regrets(prices, loss_change):
    result = {}
    own = {d: r["own"][1][0] - r["own"][0][0] for d, r in prices.items()}
    for key in SETS:
        wins = [{d: r[key][i][1] for d, r in prices.items()} for i in range(2)]
        values = [{d: r[key][i][0] for d, r in prices.items()} for i in range(2)]
        delta = {d: values[1][d] - values[0][d] for d in prices}
        summary = dict(
            delta=_contrast(delta),
            changed_family=sum(wins[0][d] % 3 != wins[1][d] % 3 for d in prices),
            changed_clock=sum(wins[0][d] // 3 != wins[1][d] // 3 for d in prices),
            opposite_to_own=sum(delta[d] * own[d] < 0 for d in prices),
            opposite_to_loss=sum(delta[d] * loss_change[d] < 0 for d in prices),
            mean_reverses_own=_mean(delta) * _mean(own) < 0,
            mean_reverses_loss=_mean(delta) * _mean(loss_change) < 0,
        )
        for i, clock in enumerate(lead.CLOCKS):
            counts = Counter(lead.CLOCKS[j // 3] + "." + EXPERTS[j % 3] for j in wins[i].values())
            summary[clock] = dict(
                mean=_display(_mean(values[i])),
                winners=dict(sorted(counts.items())),
                changed_from_own=sum(wins[i][d] != prices[d]["own"][i][1] for d in prices),
            )
        result[key] = summary
    # Horizontal moves in the two-by-two table hold the forecast path fixed.
    # Add either one to the corresponding fixed-set path difference to recover
    # the own-clock change. No attribution of causal effects is implied.
    result["early_experts_minus_ordinary"] = {
        clock: _contrast({d: r["early"][i][0] - r["ordinary"][i][0] for d, r in prices.items()})
        for i, clock in enumerate(lead.CLOCKS)
    }
    return result


def summarize(parts, prices):
    require(parts and parts.keys() == prices.keys(), "unpaired dates")
    loss = {d: row[1]["overall"]["loss"] - row[0]["overall"]["loss"] for d, row in parts.items()}
    return dict(
        dates=len(parts),
        brier={group: _decomposition(parts, group) for group in GROUPS},
        regret=_regrets(prices, loss),
    )


def instrument(root, folder):
    symbol = folder.name
    ticket = root / "ticket" / symbol
    days = lead.panel_dates(ticket, "tilt")
    require(
        len(days) == 76 and lead.tape_digest(ticket, days) == lead.TAPES[symbol], "ticket tapes"
    )
    require(sorted(p.stem for p in (folder / "tapes").glob("*.npz")) == days, "lead calendar")
    digest = sha256()
    for name in ("fit.json", "probes.csv"):
        digest.update((folder / name).read_bytes())
    daily = (r for r in records(folder / "daily.csv") if r["policy"] == "r49")
    common = (r for r in records(folder / "common.csv") if r["policy"] == "r49")
    parts, prices = {}, {}
    for day in days:
        path = Path("tapes") / (day + ".npz")
        parts[day], prices[day] = _day(ticket / path, folder / path, digest)
        losses = [v["overall"]["loss"] for v in parts[day]]
        for i, clock in enumerate(lead.CLOCKS):
            row = next(daily, None)
            regret, winner = prices[day]["own"][i]
            require(
                row
                and (row["date"], row["clock"]) == (day, clock)
                and row["expert"] == str(1 + winner % 3)
                and number(row["mean"]) == float(losses[i])
                and number(row["regret"]) == float(regret),
                day + " R49 ledger mismatch",
            )
        pair = next(common, None)
        require(
            pair and pair["date"] == day and number(pair["mean"]) == float(losses[1] - losses[0]),
            day + " R49 uniform mean mismatch",
        )
    require(next(daily, None) is None and next(common, None) is None, "extra R49 prices")
    require(digest.hexdigest() == lead.RECEIPTS[symbol], "lead receipts changed")
    return summarize(parts, prices)


def run(root=lead.ROOT, *, folder=None):
    root = Path(root)
    folder = Path(folder) if folder else root / "lead"
    return {asset: instrument(root, folder / asset) for asset in lead.PANELS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=lead.ROOT)
    parser.add_argument("--folder", type=Path, help="alternate lead folder containing both assets")
    parser.add_argument(
        "--json", action="store_true", help="include exact fractions and all counts"
    )
    args = parser.parse_args()
    report = run(args.root, folder=args.folder)
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
        return
    print("R49 early minus ordinary in millionths of half-Brier. Dates equally weighted.")
    for symbol, panel in report.items():
        print(symbol, panel["dates"], "dates")
        print("day-centered   bias       spread     -covariance   loss       negative / positive")
        for group, terms in panel["brier"].items():
            delta = terms["delta"]
            values = " ".join(f"{delta[t]['mean']['millionths']:+11.5f}" for t in TERMS)
            print(
                f"{group:10s} {values}  {delta['loss']['negative']} / {delta['loss']['positive']}"
            )
        print("experts       ordinary       early       change     reversals vs own")
        for key in SETS:
            r = panel["regret"][key]
            a, b = [r[clock]["mean"]["millionths"] for clock in lead.CLOCKS]
            delta = r["delta"]["mean"]["millionths"]
            print(f"{key:10s} {a:12.5f} {b:12.5f} {delta:+12.5f}   {r['opposite_to_own']}")


if __name__ == "__main__":
    main()
