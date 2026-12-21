"""Check the loss reserve using Python 3.10+ and only its standard library."""

import argparse
import csv
from datetime import date, timedelta
import gzip
from itertools import islice
import json
from math import isclose, isfinite
from pathlib import Path
import re
from statistics import fmean
import sys
import zlib


ARCHIVE = Path(__file__).resolve().parent / "results" / "reserve"
DATES = tuple((date(2025, 10, 1) + timedelta(days=i)).isoformat() for i in range(365))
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
GUARDED = POLICIES[-4:]
METRICS = (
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
STARTS, GRID, STEPS = 3597, 10_000_000, 16_384
DEN = GRID * STEPS
SCALE = 8 * DEN**2
CREDIT = 99 * (SCALE // 1_000_000)
ROUNDING = 3.01e-7


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(x):
    require(type(x) in (int, float, str) and isfinite(float(x)), f"invalid number {x!r}")
    return float(x)


def near(actual, expected, field):
    require(
        isclose(number(actual), expected, rel_tol=2e-14, abs_tol=2e-13),
        f"{field} recorded {actual}, expected {expected}",
    )


def read_json(path):
    def unique(pairs):
        record = dict(pairs)
        require(len(record) == len(pairs), f"{path.name} has a duplicate JSON key")
        return record

    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf8") as f:
        return json.load(f, object_pairs_hook=unique, parse_float=number, parse_constant=number)


def records(path):
    with path.open(newline="", encoding="utf8") as stream:
        rows = csv.DictReader(stream)
        keys = rows.fieldnames
        require(keys and len(keys) == len(set(keys)), f"invalid {path.name} header")
        for row in rows:
            require(None not in row and None not in row.values(), f"malformed {path.name} row")
            yield row


def liability(pending, start, before, after, level):
    """Merge each class's exact charge with all earlier predictions of the same target."""
    book = pending.copy()
    predictions = []
    for slot, (a, b) in enumerate(zip(before, after, strict=True), start):
        p = tuple(STEPS * x for x in a)
        q = tuple((STEPS - level) * x + level * y for x, y in zip(a, b, strict=True))
        predictions.append((p, q))
        # Squared norm difference minus twice the change in the realized coordinate.
        shift = sum(y * y - x * x for x, y in zip(p, q, strict=True))
        previous = book.get(slot, (0, 0, 0))
        book[slot] = tuple(previous[c] + shift - 2 * DEN * (q[c] - p[c]) for c in range(3))
    return sum(map(max, book.values())), book, predictions


def certificate(day, data, paths, starts):
    """Decisions use integers only. Floats reconcile the published loss traces."""
    require(
        set(data) == {"date", "labels", "levels", "base", "target"}, f"{day} certificate fields"
    )
    require(data["date"] == day, f"{day} certificate date")
    y, levels = data["labels"], data["levels"]
    require(
        len(y) == starts + 3 and all(type(c) is int and 0 <= c < 3 for c in y),
        f"{day} incomplete or invalid labels",
    )
    require(
        starts > 0 and len(levels) == len(data["base"]) == len(data["target"]) == starts,
        f"{day} missing starts",
    )
    pending = {}
    paid = old_loss = new_loss = proposal_loss = 0
    realized = 0.0
    peak = -1.0
    for i, row in zip(range(starts), paths, strict=True):
        tag = f"{day} start {i}"
        level = levels[i]
        require(row["date"] == day and int(row["origin"]) == i, f"{tag} path alignment")
        require(
            type(level) is int and 0 <= level <= STEPS and level == int(row["level"]),
            f"{tag} level mismatch",
        )
        before, after = data["base"][i], data["target"][i]
        for forecast in (before, after):
            require(
                len(forecast) == 4
                and all(
                    len(p) == 3 and all(type(x) is int and x >= 0 for x in p) and sum(p) == GRID
                    for p in forecast
                ),
                f"{tag} invalid grid forecast",
            )
        if i >= 2:
            paid += pending.pop(i - 2)[y[i - 2]]
        limit = (i + 1) * CREDIT
        due, accepted, predictions = liability(pending, i, before, after, level)
        require(paid + due <= limit, f"{tag} unaffordable")
        # Level zero remains feasible after settlement. Convexity makes checking
        # the immediate successor sufficient for global maximality at this start.
        if level < STEPS:
            higher = liability(pending, i, before, after, level + 1)[0]
            require(paid + higher > limit, f"{tag} affordable successor")
        pending = accepted
        for field, value in (("settled", paid), ("reserved_total", paid + due), ("limit", limit)):
            near(row[field], value / SCALE, f"{tag} {field}")

        # Only after checking the decision, reveal the complete tape for scoring.
        # Recompute squared distances directly, independently of the class book.
        previous = new_loss - old_loss
        for slot, ((p, q), proposal) in enumerate(zip(predictions, after, strict=True), i):
            for c in range(3):
                truth = DEN * int(y[slot] == c)
                old_loss += (p[c] - truth) ** 2
                new_loss += (q[c] - truth) ** 2
                proposal_loss += (STEPS * proposal[c] - truth) ** 2
        exact = new_loss - old_loss
        require(
            exact == paid + sum(line[y[u]] for u, line in pending.items()) <= paid + due,
            f"{tag} inconsistent realized charge",
        )
        reported = number(row["realized"])
        # CSV excess compares to the original average. The bound applies to
        # the discrepancy for each individual start as well as the prefix.
        require(
            abs((exact - previous) / SCALE - (reported - realized)) <= ROUNDING,
            f"{tag} excessive baseline rounding discrepancy",
        )
        realized = reported
        mean = realized / (i + 1)
        near(row["posthoc_mean"], mean, f"{tag} posthoc_mean")
        require(mean <= 0.0001, f"{tag} original-baseline cap")
        peak = max(peak, mean)
    return dict(
        average=old_loss / (starts * SCALE),
        proposal=proposal_loss / (starts * SCALE),
        uniform=new_loss / (starts * SCALE),
        excess=realized / starts,
        max_prefix=peak,
        fraction=sum(levels) / (starts * STEPS),
        zero=levels.count(0),
        full=levels.count(STEPS),
    )


def daily(folder):
    checked = {DATES[i * (len(DATES) - 1) // 11] for i in range(12)}
    panel = {day: {} for day in DATES}
    for raw in records(folder / "reserve_days.csv"):
        day, name = raw["date"], raw["policy"]
        tag = f"{day} {name}"
        require(
            day in panel and name in POLICIES and name not in panel[day],
            f"unexpected or duplicate {tag}",
        )
        row = {k: number(raw[k]) for k in (*METRICS, "excess", "max_prefix", "rate_mix")}
        reserve = name in GUARDED
        require(
            0 <= row["uniform"] <= 1
            and 0 <= row["rate_mix"] <= 1
            and row["max_prefix"] + 2e-13 >= row["excess"],
            f"{tag} loss or mixing range",
        )
        row["verified"] = int(raw["verified"])
        require(row["verified"] == int(reserve and day in checked), f"{tag} verification schedule")
        if reserve:
            f = row["fraction"] = number(raw["fraction"])
            z = row["zero"] = int(raw["zero"])
            full = row["full"] = int(raw["full"])
            partial = STARTS - z - full
            units = round(f * STEPS * STARTS)
            require(
                min(z, full, partial) >= 0
                and full * STEPS + partial <= units <= (STARTS - z) * STEPS - partial
                and row["max_prefix"] <= 0.0001,
                f"{tag} level counts or cap",
            )
            near(f, units / (STEPS * STARTS), f"{tag} fraction")
        else:
            require(
                all(raw[k] == "" for k in ("fraction", "zero", "full")), f"{tag} unexpected levels"
            )
        panel[day][name] = row
    for day, items in panel.items():
        require(items.keys() == set(POLICIES), f"{day} missing policy")
        ref = items["average"]
        for name, row in items.items():
            near(row["excess"], row["uniform"] - ref["uniform"], f"{day} {name} excess")
            near(row["rate_mix"], ref["rate_mix"], f"{day} {name} rate_mix")
    return panel


def summary(data, panel):
    require(
        data["days"] == len(DATES)
        and data["starts_per_day"] == STARTS
        and data["means"].keys() == set(POLICIES)
        and data["accounts"].keys() == set(GUARDED),
        "summary coverage",
    )
    means = {}
    for name in POLICIES:
        rows = [panel[day][name] for day in DATES]
        means[name] = {key: fmean(r[key] for r in rows) for key in METRICS}
        for key, value in means[name].items():
            near(data["means"][name][key], value, f"{name} mean {key}")
        if name in GUARDED:
            acc = data["accounts"][name]
            near(acc["mean_level"], fmean(r["fraction"] for r in rows), f"{name} mean level")
            near(acc["maximum_mean_excess"], max(r["excess"] for r in rows), f"{name} excess")
            near(acc["maximum_prefix_excess"], max(r["max_prefix"] for r in rows), f"{name} peak")
            for key, col in (("checked", "verified"), ("zero", "zero"), ("full", "full")):
                require(acc[key] == sum(r[col] for r in rows), f"{name} {key}")
    effects = data["effects"]
    for key in METRICS:
        sign = -1 if key in ("trip", "uniform") or key.startswith("damage_") else 1
        delta = sign * (means["average"][key] - means["guarded"][key])
        near(effects[key]["mean"], delta, f"{key} effect")
    for name in set(POLICIES) - {"average", "guarded"}:
        near(
            effects["vs_" + name]["mean"],
            means[name]["regret_9"] - means["guarded"]["regret_9"],
            f"{name} regret contrast",
        )
    near(
        effects["overlap_gain"]["mean"],
        fmean(r["guarded"]["fraction"] - r["separate"]["fraction"] for r in panel.values()),
        "overlap gain",
    )
    reference = means["average"]["regret_9"]
    near(data["relative"], (reference - means["guarded"]["regret_9"]) / reference, "relative gain")
    highs = [number(effects[f"damage_{k}"]["hi14"]) for k in (1, 9, 45)]
    require(
        data["uniform_cap"] is True
        and data["material"] is (number(effects["regret_9"]["lo14"]) > 0.005)
        and data["all_damage_caps"] is (max(highs) < 0.0005),
        "decision flags",
    )


def recorded_counts(folder, panel, certificates):
    """Reconcile the full replay's records without claiming to replay every decision."""
    venues = folder.parent / "venues"
    inputs = records(venues / "inputs_reserve.csv")
    coverage = records(venues / "coverage_reserve.csv")
    ledger = records(folder / "verification.csv")
    accepted = rejected = 0
    for day, source, quality, row in zip(DATES, inputs, coverage, ledger, strict=True):
        require(
            all(r["date"] == day and r["venue"] == "bybit" for r in (source, quality))
            and re.fullmatch("[0-9a-f]{64}", source["sha256"]),
            f"{day} reserve input identity",
        )
        # All scheduled dates qualified. Four-slot starts need three
        # further outcomes beyond the last start, for 3,600 in total.
        slots = STARTS + 3
        require(
            quality["status"] == "ok"
            and 98 * slots <= 100 * int(quality["valid"]) <= 100 * slots
            and int(quality["updates"]) > 0
            and int(quality["snapshots"]) > 0
            and int(quality["first_ms"]) >= 0,
            f"{day} reserve coverage",
        )
        guarded = panel[day]["guarded"]
        require(
            row["date"] == day
            and row["accepted"] == str(STARTS)
            and row["successors"] == str(STARTS - guarded["full"])
            and row["certificate"] == str(int(day in certificates)),
            f"{day} verification ledger",
        )
        peak = number(row["max_prefix"])
        require(
            peak <= 0.0001 and abs(peak - guarded["max_prefix"]) <= 1e-12,
            f"{day} replay prefix maximum",
        )
        accepted += int(row["accepted"])
        rejected += int(row["successors"])
    return dict(recorded_prefixes=accepted, recorded_rejected_successors=rejected)


def verify(folder=ARCHIVE, *, check_ledger=False):
    panel = daily(folder)
    data = read_json(folder / "reserve.json")
    summary(data, panel)
    days = (DATES[0], DATES[len(DATES) // 2], DATES[-1])
    counts = recorded_counts(folder, panel, days) if check_ledger else {}
    root = folder / "certificates"
    require(
        {p.name for p in root.glob("*.json.gz")} == {d + ".json.gz" for d in days},
        "expected certificates for the first, middle and last days",
    )
    paths = records(folder / "reserve_paths.csv")
    for day in days:
        proof = read_json(root / (day + ".json.gz"))
        result = certificate(day, proof, islice(paths, STARTS), STARTS)
        for policy in ("average", "proposal"):
            require(
                abs(panel[day][policy]["uniform"] - result.pop(policy)) <= ROUNDING,
                f"{day} {policy} rounded endpoint loss",
            )
        for key, value in result.items():
            near(panel[day]["guarded"][key], value, f"{day} guarded {key}")
        del proof
    require(next(paths, None) is None, "extra path rows")
    return dict(
        days=len(DATES),
        policies=len(POLICIES),
        certificates=days,
        exact_prefixes=STARTS * len(days),
        relative_regret_gain=number(data["relative"]),
        uniform_cap=data["uniform_cap"],
        material=data["material"],
        all_damage_caps=data["all_damage_caps"],
        **counts,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, nargs="?", default=ARCHIVE, help="reserve folder with sibling venues/"
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = verify(args.folder, check_ledger=True)
        require(
            result["recorded_prefixes"] == 1_312_905
            and result["recorded_rejected_successors"] == 1_095_843,
            "changed all-date verification counts",
        )
    except (
        OSError,
        EOFError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        ArithmeticError,
        AttributeError,
        csv.Error,
        zlib.error,
    ) as exc:
        print(f"Verification failed | {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        print(f"Reconciled {result['days']} days and {result['policies']} policies.")
        print(
            f"Matched coverage and replay records for {result['recorded_prefixes']:,} prefixes "
            f"and {result['recorded_rejected_successors']:,} rejected successors."
        )
        print(
            f"Verified {result['exact_prefixes']:,} integer prefix decisions on {', '.join(result['certificates'])}."
        )
        print(f"Relative reduction in nine-stall regret was {result['relative_regret_gain']:.3%}.")
        print(
            "All damage caps passed."
            if result["all_damage_caps"]
            else "At least one damage cap failed."
        )
        print(
            "Uses supplied forecasts and interval endpoints. Unrounded baseline differences are bounded."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
