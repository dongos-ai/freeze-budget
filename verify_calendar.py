"""Replay the original BTC calendar intervals and decision gates, offline.

Use python -S verify_calendar.py [results]. The daily policy scores and
eligibility ledgers are inputs. Rebuilding quotes and predictions belongs
to the full studies. Numerical sensitivity replays have separate records.
"""

import argparse
from pathlib import Path
from statistics import fmean

import verify_placement as placement
import verify_reserve as reserve
import verify_tilt as tilt
import verify_venues as venues
from scripts.calendar_replay import BLOCKS, REPS, intervals
from verify_reserve import number, read_json, records, require

ROOT = Path(__file__).resolve().parent / "results"


def _match(name, computed, archived):
    """Check all fields, including the lower and upper tail at each width."""
    require(computed.keys() == archived.keys(), f"{name} contrast names")
    for key, row in computed.items():
        actual = archived[key]
        require(row.keys() == actual.keys(), f"{name} {key} statistic names")
        for field, value in row.items():
            saved = actual[field]
            if type(value) is float:
                ok = type(saved) in (int, float) and abs(saved - value) < 1e-13
            else:
                ok = type(saved) is type(value) and saved == value
            require(ok, f"{name} {key} {field} recorded {saved}, replayed {value}")


def _flags(name, actual, expected):
    require(
        actual.keys() == expected.keys() and all(actual[k] is x for k, x in expected.items()),
        f"{name} decision mismatch",
    )


def _result(days, length, stats, checks, primary="regret_9"):
    main = stats[primary]
    return dict(
        days=len(days),
        length=length,
        contrasts=len(stats),
        mean=main["mean"],
        lo14=main["lo14"],
        hi14=main["hi14"],
        checks=checks,
    )


def _contrasts(specs, values):
    # Each specification is (minuend, subtrahend, daily metric). Compute
    # signed differences before resampling so each draw stays paired.
    return {
        name: [a - b for a, b in zip(values(left, key), values(right, key), strict=True)]
        for name, (left, right, key) in specs.items()
    }


def _venue_specs(fields):
    skip = set("venue date policy price integer_score strikes relaxed missing evaluable".split())
    specs = {}
    for key in fields:
        if key in skip or key.startswith("expert_") or key.endswith("_miss"):
            continue
        if key.startswith(("damage_", "trip")) or key in ("uniform", "mean_damage"):
            specs[key] = ("envelope", "average", key)
        else:
            specs[key] = ("average", "envelope", key)
    specs.update(
        guard_uniform=("guard", "average", "uniform"),
        guard_vs_envelope=("guard", "envelope", "regret_9"),
        transfer_vs_average=("average", "transfer", "regret_9"),
        transfer_vs_envelope=("transfer", "envelope", "regret_9"),
    )
    for k in venues.BUDGETS:
        specs[f"guard_gain_{k}"] = ("average", "guard", f"regret_{k}")
        specs[f"guard_damage_{k}"] = ("guard", "average", f"damage_{k}")
    return specs


def _venue_panel(folder, name, members, days, calendar, daily, report):
    # Average venues separately for each policy, then subtract. A paired
    # UTC date remains one sampling unit even for a single-venue contrast.
    def values(policy, key):
        return [fmean(number(daily[v, d, policy][key]) for v in members) for d in days]

    specs = _venue_specs(next(iter(daily.values())))
    series = _contrasts(specs, values)
    source = venues.table(folder / f"{name}_dates.csv", "date")
    require(list(source) == [(d,) for d in days] and report["days"] == len(days), f"{name} dates")
    for key in venues.SIGNED:
        for day, value in zip(days, series[key], strict=True):
            require(value == number(source[day,][key]), f"{name} {day} {key} signed daily score")
    stats = intervals(days, calendar[0], len(calendar), series)
    for k in venues.BUDGETS:
        key = f"regret_{k}"
        stats[key]["fraction"] = stats[key]["mean"] / fmean(values("average", key))
    _match(name, stats, report["effects"])
    passed = {key: stats[key]["hi14"] <= cap for key, cap in venues.LIMITS.items()}
    checks = dict(
        material=stats["regret_9"]["lo14"] > 0.005,
        economic=stats["cost"]["lo14"] > 0 and stats["cost"]["mean"] > 0.01,
    )
    _flags(name, report["passed"], passed)
    _flags(name, {k: report[k] for k in checks}, checks)
    return _result(days, len(calendar), stats, {**checks, **passed})


def _envelope(folder):
    report = read_json(folder / "summary.json")
    out = {}
    for split, count in (("joint", 213), ("forward", 365)):
        eligible, days = venues.coverage(folder, split)
        calendar = venues.calendar(split)
        require(len(days) == count, f"{split} retained dates")
        daily = venues.table(folder / f"daily_{split}.csv", "venue", "date", "policy")
        require(
            daily.keys() == {(*pair, p) for pair in eligible for p in venues.POLICIES},
            f"{split} policy coverage",
        )
        groups = {"forward": ("bybit",)}
        if split == "joint":
            groups = {"joint": venues.VENUES, "binance": ("binance",), "bybit": ("bybit",)}
        for name, members in groups.items():
            out[name] = _venue_panel(folder, name, members, days, calendar, daily, report[name])
    main = ("joint", "forward")
    supported = all(out[s]["checks"]["material"] for s in main) and all(
        out[v]["mean"] > 0 for v in venues.VENUES
    )
    deployed = supported and all(out[s]["checks"][k] for s in main for k in venues.LIMITS)
    require(
        report["supports_regret"] is supported and report["clears_deployment"] is deployed,
        "Envelope decision mismatch",
    )
    out["joint"]["checks"].update(supports_regret=supported, clears_deployment=deployed)
    return out


def _guarded(root):
    days = reserve.DATES
    ledger = records(root / "venues/coverage_reserve.csv")
    calendar = [(x["venue"], x["date"], x["status"]) for x in ledger]
    require(calendar == [("bybit", d, "ok") for d in days], "reserve calendar")
    by = reserve.daily(root / "reserve")
    report = read_json(root / "reserve/reserve.json")
    reserve.summary(report, by)
    specs = {}
    for key in reserve.METRICS:
        if key.startswith("damage_") or key in ("uniform", "trip"):
            specs[key] = ("guarded", "average", key)
        else:
            specs[key] = ("average", "guarded", key)
    for policy in reserve.POLICIES:
        if policy not in ("average", "guarded"):
            specs["vs_" + policy] = (policy, "guarded", "regret_9")
    specs["overlap_gain"] = ("guarded", "separate", "fraction")
    series = _contrasts(specs, lambda policy, k: [by[d][policy][k] for d in days])
    stats = intervals(days, days[0], len(days), series)
    _match("reserve", stats, report["effects"])
    checks = dict(
        material=stats["regret_9"]["lo14"] > 0.005,
        all_damage_caps=all(stats[k]["hi14"] < 0.0005 for k in tilt.DAMAGE),
        uniform_cap=all(by[d]["guarded"]["max_prefix"] <= 0.0001 for d in days),
    )
    _flags("reserve", {k: report[k] for k in checks}, checks)
    return _result(days, len(days), stats, checks)


def _tilted(folder, split):
    start, length, minimum = tilt.CALENDARS[split]
    days, by = placement.inputs(folder, split)
    report = read_json(folder / f"{split}.json")
    specs = dict(
        extra_regret=("tilted", "guarded", "regret_9"),
        lower_tilted_loss=("guarded", "tilted", "r110"),
        shared_fraction_gain=("tilted", "separate", "fraction"),
    )
    for policy in ("guarded", "separate", "tilted"):
        specs[f"{policy}_regret_saved"] = ("average", policy, "regret_9")
        for key in tilt.DAMAGE:
            specs[f"{policy}_{key}"] = (policy, "average", key)
    series = _contrasts(specs, lambda policy, k: [by[d, policy][k] for d in days])
    stats = intervals(days, start.isoformat(), length, series)
    _match(split, stats, report["paired"])
    reg = stats["tilted_regret_saved"]
    checks = dict(
        coverage=len(days) >= minimum,
        original_fragile=5 * sum(by[d, "guarded"]["r110"] > 0.0001 for d in days) >= len(days),
        protection=all(by[d, "tilted"]["max_prefix"] <= 0.0001 for d in days),
        regret=reg["lo14"] > 0.005 if split == "tilt" else reg["mean"] > 0,
        damage=all(stats["tilted_" + k]["hi14"] < 0.0005 for k in tilt.DAMAGE),
    )
    _flags(split, report["checks"], checks)
    return _result(days, length, stats, checks, primary="tilted_regret_saved")


def verify(root=ROOT):
    root = Path(root)
    result = _envelope(root / "venues")
    result["reserve"] = _guarded(root)
    for split in tilt.CALENDARS:
        result[split] = _tilted(root / "tilt", split)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=ROOT, type=Path)
    results = verify(parser.parse_args().root)
    count = sum(x["contrasts"] for x in results.values())
    print(
        f"Matched {count * len(BLOCKS)} intervals and decision flags "
        f"using {REPS:,} draws per width."
    )
    for name, row in results.items():
        print(
            f"{name} {row['days']}/{row['length']} dates, mean nine-stall regret saved "
            f"{row['mean']:.7f}, 14-day interval [{row['lo14']:.7f}, {row['hi14']:.7f}]"
        )
    print("Envelope deployment", results["joint"]["checks"]["clears_deployment"])
    print("Guarded clears all damage caps", results["reserve"]["checks"]["all_damage_caps"])
    for split in tilt.CALENDARS:
        print(split, results[split]["checks"])


if __name__ == "__main__":
    main()
