"""Check the clock comparison from integer losses and explicit nine-start schedules.

The clock-matched benchmark is asymmetric. The ordinary-only, early-only
and pooled controls each offer the same expert set to both forecasters.
None of the comparisons changes either issued probability vector.
"""

import argparse
from fractions import Fraction
import gzip
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
from struct import iter_unpack

from scripts.ticket_prices import SCALE, _controls, _load, _optimum
from verify_lead import CLOCKS, N, RECEIPTS, ROOT, difference, packet, reprice, restore
from verify_reserve import number, records, require
from verify_ticket import PANELS, TAPES, panel_dates, tape_digest

SCENARIOS = {
    "own": ((0, 1, 2), (3, 4, 5)),
    "ordinary": ((0, 1, 2),) * 2,
    "early": ((3, 4, 5),) * 2,
    "union": (tuple(range(6)),) * 2,
}


def ledger(path):
    with gzip.open(path, "rb") as stream:
        raw = stream.read(2_000_001)
    require(len(raw) <= 2_000_000, "oversized schedule ledger")

    def unique(pairs):
        record = dict(pairs)
        require(len(record) == len(pairs), "duplicate schedule key")
        return record

    result = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
    require(type(result) is dict and set(result) == set(PANELS), "incorrect panels")
    return result


def witness(row, k, price, unit):
    require(
        type(row) is dict
        and set(row) == {"expert", "value", "price", "ids"}
        and type(row["expert"]) is int
        and row["expert"] == k,
        "expert identity",
    )
    ids = row["ids"]
    require(
        type(ids) is list
        and len(ids) == 9
        and all(type(i) is int and 0 <= i < len(price) for i in ids)
        and all(b - a >= 5 for a, b in pairwise(ids)),
        "illegal common comparator schedule",
    )
    actual = sum(price[i] for i in ids)
    require(
        str(actual) == row["price"]
        and type(row["value"]) is float
        and row["value"] == actual / unit,
        "incorrect schedule bill",
    )
    require(actual == _optimum(price), "schedule below maximum")
    return actual


def choose(costs, scenario):
    ids = SCENARIOS[scenario]
    first, second = [
        max(eligible, key=price.__getitem__) for eligible, price in zip(ids, costs, strict=True)
    ]
    return (first, second), costs[1][second] - costs[0][first]


def decode(ticket, path, digest):
    base, target, labels, _, original = _load(ticket)
    data = packet(path, digest)
    early = restore(data["early"])
    clocks = (
        (base[1:], restore(data["ordinary"], target[1:])),
        (early, restore(data["change"], early)),
    )
    controls, shift = _controls(original[32:] + data["controls"])
    issued = []
    refs = []
    steps = zip(*iter_unpack("<2H", data["levels"]), strict=True)
    for k, ((a, b), col) in enumerate(zip(clocks, steps, strict=True)):
        peers = [row[k * N : k * N + N] for row in controls]
        issued.append(reprice(a, b, labels[1:], col, peers[0], shift))
        refs.extend(peers[1:])
    return issued, refs, SCALE << shift


def verify(root=ROOT, *, folder=None, details=False):
    root = Path(root)
    folder = Path(folder) if folder else root / "lead"
    data = ledger(folder / "schedules.json.gz")
    report = {}
    for symbol in PANELS:
        source = root / "ticket" / symbol
        lead = folder / symbol
        days = panel_dates(source, "tilt")
        require(tape_digest(source, days) == TAPES[symbol], "Ticket source mismatch")
        digest = sha256()
        for f in ("fit.json", "probes.csv"):
            digest.update((lead / f).read_bytes())
        daily = (r for r in records(lead / "daily.csv") if r["policy"] == "r49")
        totals = {key: [] for key in SCENARIOS}
        cases = []
        for d, row in zip(days, data[symbol], strict=True):
            require(
                type(row) is dict and set(row) == {"date", "unit", *CLOCKS} and row["date"] == d,
                "incomplete or misdated clock comparison",
            )
            path = Path("tapes") / (d + ".npz")
            issued, peers, unit = decode(source / path, lead / path, digest)
            require(row["unit"] == str(9 * unit), "comparison denominator")
            prices = []
            arms = []
            for k, clock in enumerate(CLOCKS):
                price = []
                display = []
                require(type(row[clock]) is list and len(row[clock]) == 6, "missing expert witness")
                for t, candidate in enumerate(row[clock]):
                    objective = difference(issued[k], peers[t])
                    exact = witness(candidate, t, objective, 9 * unit)
                    price.append(exact)
                    if details:
                        # Both policies on each selected schedule help distinguish
                        # a change of benchmark from a change of outage.
                        receipt = [
                            [i, issued[0][i] / unit, issued[1][i] / unit, peers[t][i] / unit]
                            for i in candidate["ids"]
                        ]
                        display.append([exact / (9 * unit), receipt])
                old = next(daily, None)
                own = max(SCENARIOS["own"][k], key=price.__getitem__)
                require(
                    old
                    and (old["date"], old["clock"]) == (d, clock)
                    and number(old["regret"]) == price[own] / (9 * unit)
                    and int(old["expert"]) == own % 3 + 1
                    and number(old["mean"]) == sum(issued[k]) / (N * unit),
                    "different clock-relative regret",
                )
                prices.append(price)
                arms.append(display)
            chosen = {}
            for key in SCENARIOS:
                ids, delta = choose(prices, key)
                totals[key].append(Fraction(delta, 9 * unit))
                chosen[key] = [*ids, delta / (9 * unit)]
            if details:
                cases.append(
                    dict(
                        date=d,
                        arms=arms,
                        chosen=chosen,
                        loss=(sum(issued[1]) - sum(issued[0])) / (N * unit),
                    )
                )
        require(
            next(daily, None) is None and digest.hexdigest() == RECEIPTS[symbol],
            "changed paired data",
        )
        summary = {}
        for key, deltas in totals.items():
            reversals = [
                day
                for day, own, other in zip(days, totals["own"], deltas, strict=True)
                if own * other < 0
            ]
            summary[key] = dict(
                early_lower=sum(v < 0 for v in deltas),
                ties=deltas.count(0),
                mean=float(sum(deltas) / len(deltas)),
                reversed=len(reversals),
                exceptions=[d for d in days if d not in reversals],
            )
        report[symbol] = dict(summary=summary, dates=len(days), witnesses=len(days) * 12)
        if details:
            report[symbol]["cases"] = cases
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, nargs="?", default=ROOT)
    p.add_argument("--folder", type=Path)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    result = verify(args.root, folder=args.folder)
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        for symbol, item in result.items():
            print(symbol, item["witnesses"], "expert witnesses")
            for key, scenario in item["summary"].items():
                print(
                    key,
                    scenario["early_lower"],
                    "early wins,",
                    scenario["reversed"],
                    "reversals vs own experts, mean difference",
                    scenario["mean"],
                )
