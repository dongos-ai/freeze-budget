"""Certify the price of using one outage lottery under two loss conventions.

Run python -S verify_common.py [results] [--json]. All prices are expected
positive parts in raw half-Brier units per missed forecast. The proof uses
the deposited losses. It does not fit a model or search for a lottery.
"""

import argparse
import csv
from fractions import Fraction
import gzip
from itertools import pairwise
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import NamedTuple

from scripts.cent_archive import restore
from verify_breach import forced_ids
from verify_dependence import SCALE, _charge
from verify_lower import COLUMNS, GAP, K, M
from verify_placement import ROOT, inputs, rank, tapes
from verify_reserve import read_json, records, require

DAY, H = "2026-10-14", 222


class Price(NamedTuple):
    overrun: Fraction
    breaches: int


def probability(raw):
    require(
        type(raw) is str and len(raw) <= 1024 and re.fullmatch(r"[0-9]+(?:/[1-9][0-9]*)?", raw),
        "expected a rational probability",
    )
    value = Fraction(raw)
    require(0 <= value <= 1 and str(value) == raw, "noncanonical or invalid probability")
    return value


def companion(ticks, h, k=K):
    """A lower bound for every law with inclusion probability k/m per start.

    Count only tickets touching the top h. Their positive parts dominate
    their signed totals. All h high starts contribute with probability k/m.
    At most (k-1)h other slots in units of k/m can be occupied, and each
    outside start supplies at most one unit. Fill those places with the
    cheapest negative charges. Dividing by k leaves a denominator of m.
    """
    ordered = sorted(ticks.values(), reverse=True)
    require(1 <= h and 2 <= k and h * k <= len(ordered), "invalid companion count")
    head = sum(ordered[:h])
    tail = sum(min(0, x) for x in ordered[-(k - 1) * h :])
    return Fraction(max(0, head + tail), len(ordered) * SCALE)


def price(rows, a, b, k=K, gap=GAP):
    """Check multiplicities and evaluate identical tickets on both exact grids."""
    m = len(a)
    require(a.keys() == b.keys() and k <= m, "unequal lottery support")
    require(type(rows) is list and 0 < len(rows) <= m, "lottery size")
    frequency = dict.fromkeys(a, 0)
    mass = 0
    total, breaches = [0, 0], [0, 0]
    for row in rows:
        require(
            type(row) is list and len(row) == k + 1 and all(type(x) is int for x in row),
            "integer ticket",
        )
        weight, *ids = row
        require(1 <= weight <= k, "ticket multiplicity")
        require(all(j - i >= gap for i, j in pairwise(ids)), "ticket order or gap")
        mass += weight
        for i in ids:
            require(i in frequency, "unretained start")
            frequency[i] += weight
        for j, ticks in enumerate((a, b)):
            subtotal = sum(ticks[i] for i in ids)
            if subtotal > 0:
                total[j] += weight * subtotal
                breaches[j] += weight
    require(mass == m and all(v == k for v in frequency.values()), "wrong inclusion counts")
    return tuple(Price(Fraction(total[j], k * m * SCALE), breaches[j]) for j in range(2))


def certify(a, b, h, weight, mix, laws, k=K):
    """Match a bound for arbitrary laws with one feasible rational mixture."""
    require(0 <= weight <= 1 and 0 <= mix <= 1, "mixing probabilities")
    minima = companion(a, h, k), companion(b, h, k)
    require(
        (laws["original"][0].overrun, laws["cents"][1].overrun) == minima,
        "single-tape minima not attained",
    )
    # For every common law, max of the two regrets dominates their weighted
    # mean. Rowwise convexity moves the weighted sum inside positive part.
    # The companion bound then applies to this combined signed-loss tape.
    # Keep the weight denominator outside the sort and all ticket sums.
    p, q = weight.numerator, weight.denominator
    blended = {i: p * x + (q - p) * b[i] for i, x in a.items()}
    bound = companion(blended, h, k) / q - weight * minima[0] - (1 - weight) * minima[1]
    require(bound > 0, "no positive common-law lower bound")
    # A lottery over the two submitted laws mixes their *prices*. Taking
    # positive parts after mixing their outcomes would relax the problem.
    common = tuple(
        mix * x.overrun + (1 - mix) * y.overrun
        for x, y in zip(laws["left"], laws["right"], strict=True)
    )
    require(
        common[0] - minima[0] == common[1] - minima[1] == bound,
        "mixture does not attain the common-law bound on both tapes",
    )
    return minima, common, bound


def archived(path):
    """Expand just the requested date of the earlier equal-ticket archive."""
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        require(tuple(next(reader, ())) == COLUMNS, "old ticket header")
        rows = []
        for row in reader:
            if row and row[0] == DAY:
                require(len(row) == K + 2 and row[1] == str(len(rows)), "old ticket order")
                rows.append([1, *map(int, row[2:])])
    require(len(rows) == M, "old ticket count")
    return rows


def changed(root, trial):
    """Only the Tilted series is at issue here. Compare both full calendars."""
    affected = []
    for split in ("tilt", "bridge"):
        days, _ = inputs(root / "tilt", split)
        path = f"placement/{split}.npz"
        before, after = (tapes(folder / path, days)[1] for folder in (root, trial))
        for day, a, b in zip(days, before, after, strict=True):
            if a != b:
                affected.append((split, day, a, b))
    require([x[:2] for x in affected] == [("tilt", DAY)], "changed Tilted dates")
    _, _, a, b = affected[0]
    differences = {i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y}
    require(len(differences) == 295, "changed start count")
    order, revised = rank(a)[:M], rank(b)[:M]
    require(set(order) == set(revised), "retained set changed")
    require(set(order[:H]) == set(revised[:H]), "high set changed")
    n = (K - 1) * H
    replacements = len(set(order[-n:]) - set(revised[-n:]))
    require(replacements == 8, "companion replacements")
    report = dict(
        changed_starts=len(differences), changed_retained=len(differences.intersection(order)),
        support=M, high=H, companion_slots=n, replacements=replacements,
    )
    return {i: _charge(a[i]) for i in order}, {i: _charge(b[i]) for i in revised}, report


def verify(root=ROOT):
    root = Path(root)
    packet = read_json(root / "midpoint/common.json.gz")
    require(
        type(packet) is dict
        and set(packet) == {"date", "h", "weight", "mix", "cents", "left", "right"}
        and packet["date"] == DAY and type(packet["h"]) is int and packet["h"] == H,
        "common certificate identity",
    )
    weight, mix = probability(packet["weight"]), probability(packet["mix"])
    with TemporaryDirectory() as tmp:
        trial = Path(tmp) / "cents"
        restore(root, root / "midpoint/cents.zip", "cents", trial)
        a, b, counts = changed(root, trial)

    laws = {name: price(packet[name], a, b) for name in ("cents", "left", "right")}
    laws["original"] = price(archived(root / "lower/tickets.csv.gz"), a, b)
    minima, common, value = certify(a, b, H, weight, mix, laws)
    require(
        laws["original"][1].overrun > minima[1] and laws["cents"][0].overrun > minima[0],
        "individual overrun witnesses transfer",
    )
    lower = [row for row in records(root / "lower/daily.csv") if row["date"] == DAY]
    require(
        len(lower) == 1 and lower[0]["exact"] == "1"
        and float(lower[0]["lower"]) == float(lower[0]["feasible"]) == float(minima[0])
        and lower[0]["breaches"] == str(laws["original"][0].breaches),
        "old overrun comparison",
    )
    for name, expected in (("original", (1998, 2007)), ("cents", (2016, 1998))):
        require(tuple(v.breaches for v in laws[name]) == expected, "overrun witness breaches")

    # A single forced ID gives probability >= K/M under *any* lottery.
    # The old frequency witness still attains this bound on both tapes.
    forced = forced_ids(a)
    require(forced == forced_ids(b) == {3253, 3564}, "changed forced starts")
    laws["frequency"] = price(archived(root / "breach/tickets.csv.gz"), a, b)
    require(all(v.breaches == K for v in laws["frequency"]), "frequency optimum not attained")
    return dict(
        date=DAY, **counts, weight=weight, mix=mix, minima=minima, common=common, value=value,
        forced=sorted(forced), minimum_frequency=Fraction(K, M),
        prices={name: [p._asdict() for p in pair] for name, pair in laws.items()},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    summary = verify(args.root)
    if args.json:
        print(json.dumps(summary, indent=2, default=str))
        return
    print(
        f"Tilted {DAY} | {summary['changed_starts']} changed starts, {M} retained,"
        f" {summary['replacements']} companion replacements."
    )
    print("Expected overruns in millionths per miss, with breach counts out of 3,270.")
    print("Law                Original                 Cents")
    for name, pair in summary["prices"].items():
        parts = [f"{float(p['overrun'] * 10**6):.12f} ({p['breaches']:4d})" for p in pair]
        print(f"{name:10} " + "  ".join(parts))
    print(f"Sharp common penalty {float(summary['value'] * 10**6):.12g} millionths per miss.")
    print(f"Both minimum breach probabilities remain {K}/{M}.")


if __name__ == "__main__":
    main()
