"""Reconcile the archived two-venue study offline. Standard library, Python 3.10+."""

import argparse
import ast
from collections import Counter
import csv
from datetime import date, timedelta
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import fmean, median
import struct
import sys
from zipfile import BadZipFile, ZipFile
import zlib

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "results" / "venues"
VENUES = ("binance", "bybit")
EXPERTS = ("carry", "rate", "ahead")
POLICIES = ("average", "guard", "envelope", "transfer", *EXPERTS)
BUDGETS = (1, 9, 45)
LIMITS = {**{f"damage_{k}": 0.0005 for k in BUDGETS}, "uniform": 0.0001}
SPLITS = {
    "train": ("2023-06-01", "2023-07-01"),
    "fit": ("2023-07-01", "2023-08-01"),
    "joint": ("2023-08-01", "2024-04-01"),
    "forward": ("2024-04-01", "2025-04-01"),
}
# Scheduled period, inclusive delivery deadline and injected pause, in ns.
WALL = {"wall": (500_000_000, 20_000_000, 0), "fault": (500_000_000, 20_000_000, 2_000_000_000)}
CHANNEL = {
    "paced": (250_000, 200_000, 0),
    "burst": (25_000, 20_000, 0),
    "paused": (250_000, 200_000, 1_000_000),
    "coalesced": (250_000, 200_000, 1_000_000),
}
SIGNED = (
    "regret_1",
    "regret_9",
    "regret_45",
    "damage_1",
    "damage_9",
    "damage_45",
    "uniform",
    "cost",
    *(f"{m}_brier" for m in CHANNEL),
)


def require(condition, label):
    if not condition:
        raise ValueError(label)


def near(value, reference, label, tol=2e-11):
    if not math.isclose(value, float(reference), rel_tol=1e-12, abs_tol=tol):
        raise ValueError(f"{label} computed {value}, recorded {reference}")


def load(path):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), f"{path.name} duplicate JSON field")
        return obj

    def number(text):
        value = float(text)
        require(math.isfinite(value), f"{path.name} nonfinite number")
        return value

    return json.loads(
        path.read_bytes(), object_pairs_hook=unique, parse_float=number, parse_constant=number
    )


def table(path, *keys):
    data = {}
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        names = reader.fieldnames
        require(names and len(set(names)) == len(names), f"{path.name} header")
        for row in reader:
            require(None not in row and None not in row.values(), f"{path.name} row width")
            key = tuple(row[k] for k in keys)
            require(key not in data, f"{path.name} duplicate {key}")
            data[key] = row
    return data


def calendar(split):
    start, end = map(date.fromisoformat, SPLITS[split])
    return [(start + timedelta(days=i)).isoformat() for i in range((end - start).days)]


def coverage(folder, split):
    dates = calendar(split)
    venues = ("bybit",) if split == "forward" else VENUES
    expected = {(v, d) for v in venues for d in dates}
    inputs = table(folder / f"inputs_{split}.csv", "venue", "date")
    quality = table(folder / f"coverage_{split}.csv", "venue", "date")
    require(inputs.keys() == quality.keys() == expected, f"{split} schedule")
    eligible = set()
    for pair, row in quality.items():
        digest = inputs[pair]["sha256"]
        if digest == "missing":
            require(row["status"] == "missing" and not row["valid"], f"{pair} missing input")
            continue
        require(re.fullmatch("[0-9a-f]{64}", digest), f"{pair} input digest")
        n = int(row["valid"])
        require(0 <= n <= 3600, f"{pair} count")
        ok = n >= 3528
        require(row["status"] == ("ok" if ok else "coverage"), f"{pair} 98% rule")
        if ok:
            require(int(row["updates"]) > 0, f"{pair} empty session")
            eligible.add(pair)
    if split in ("train", "fit"):
        require(eligible == expected, f"{split} incomplete")
    days = [d for d in dates if all((v, d) in eligible for v in venues)]
    require(len(days) >= {"joint": 200, "forward": 300}.get(split, 1), f"{split} coverage floor")
    return eligible, days


def frozen(folder):
    docs = ROOT / "docs"
    files = {"docs/VENUES.md": docs / "VENUES.md"}
    files.update({f"results/venues/{v}-fit.json": folder / f"{v}-fit.json" for v in VENUES})
    lines = (docs / "VENUES.sha256").read_text(encoding="utf-8").splitlines()
    for line in lines:
        digest, name = line.split()
        require(name in files, f"unexpected frozen entry {name}")
        require(
            hashlib.sha256(files.pop(name).read_bytes()).hexdigest() == digest, f"{name} digest"
        )
    require(not files, "missing frozen digest")
    for v in VENUES:
        fit = load(folder / f"{v}-fit.json")
        require(fit["fit_dates"] == 31 and fit["venue"] == v, f"{v} fit")
        for policy in ("average", "guard", "envelope"):
            weights = fit["weights"][policy]
            require(len(weights) == 4, f"{v} age count")
            for w in weights:
                require(len(w) == 3 and min(w) >= 0, f"{v} invalid weight")
                near(sum(w), 1, f"{v} simplex")
        env = fit["envelope"]
        last = env["trace"][-1]
        near(last["upper"] - last["lower"], last["gap"], f"{v} calibration")
        require(0 <= last["gap"] <= 0.001, f"{v} calibration bound")
        for key, limit in LIMITS.items():
            require(env["score"][key] - env["base"][key] <= limit, f"{v} {key} calibration")


def offsets(archive, name, shape):
    """Accept only a bounded C-order little-endian int64 .npy array. No extraction."""
    info = archive.getinfo(name)
    size = math.prod(shape) * 8
    require(size < info.file_size <= size + 1024, f"{name} size")
    raw = archive.read(info)
    require(raw[:7] == b"\x93NUMPY\x01" and raw[7] == 0, f"{name} NPY version")
    header_end = 10 + int.from_bytes(raw[8:10], "little")
    require(header_end + size == len(raw), f"{name} length")
    schema = ast.literal_eval(raw[10:header_end].decode("ascii").strip())
    require(schema == {"descr": "<i8", "fortran_order": False, "shape": shape}, f"{name} layout")
    return struct.iter_unpack("<qqq", memoryview(raw)[header_end:])


def trace(records, mode, spec, n):
    """Rebuild run lengths within a session, including unsent packets."""
    period, deadline, pause = spec
    run = longest = tail = late = skipped = incidents = 0
    last = -1
    samples = ([], [], [], [])
    for i in range(n):
        start, done, end = next(records)
        if (start, done, end) == (-1, -1, -1):
            require(mode == "coalesced", f"{mode} unexpected skip")
            skipped += 1
        else:
            require(0 <= start <= done <= end and end + i * period >= last, f"{mode} packet order")
            require(mode != "coalesced" or start <= deadline, "expired request was sent")
            last = end + i * period
            samples[0].append(start)
            samples[1].append(done - start)
            samples[2].append(end - done)
            samples[3].append(end)
        if end < 0 or end > deadline:
            late += 1
            incidents += run == 0
            run += 1
            longest = max(longest, run)
            tail += run > 4
        else:
            run = 0
    return dict(
        slots=n,
        late=late,
        skipped=skipped,
        incidents=incidents,
        max_run=longest,
        after_four=tail,
        intentional=len(range(200, n, 400)) if pause else 0,
    ), samples


def percentiles(samples):
    for label, xs in zip(("start", "kernel", "delivery", "total"), samples, strict=True):
        xs.sort()
        require(xs, "empty timing population")
        for pct in (50, 95, 99, 100):
            yield f"{label}_p{pct}_ns", xs[math.ceil((pct / 100) * (len(xs) - 1))]


def timing(folder):
    misses = {}
    for name, modes, slots in (("wall", WALL, 256), ("channel", CHANNEL, 3600)):
        days = calendar("fit")[: 1 if name == "wall" else 31]
        rows = table(folder / f"{name}.csv", "venue", "date", "mode")
        summary = load(folder / f"{name}.json")
        names = {f"{v}_{m}" for v in VENUES for m in modes}
        require(
            summary.keys() == names and len(rows) == len(days) * len(names), f"{name} timing grid"
        )
        with ZipFile(folder / f"{name}.npz") as archive:
            require(
                sorted(archive.namelist()) == sorted(k + ".npy" for k in names), f"{name} members"
            )
            for v in VENUES:
                for m, spec in modes.items():
                    label = v + "_" + m
                    it = offsets(archive, label + ".npy", (len(days), slots, 3))
                    totals = Counter()
                    pooled = ([], [], [], [])
                    for day in days:
                        counts, samples = trace(it, m, spec, slots)
                        for dst, src in zip(pooled, samples, strict=True):
                            dst.extend(src)
                        row = rows[v, day, m]
                        for field, val in counts.items():
                            if field == "max_run":
                                totals[field] = max(totals[field], val)
                            else:
                                totals[field] += val
                        for key, val in {**counts, **dict(percentiles(samples))}.items():
                            require(int(row[key]) == val, f"{label} {day} {key}")
                        if name == "channel":
                            misses[v, day[-2:], m] = counts["late"]
                    totals.update(dict(percentiles(pooled)))
                    totals.update(
                        dict(zip(("period_ns", "deadline_ns", "pause_ns"), spec, strict=True))
                    )
                    require(dict(totals) == summary[label], f"{label} timing summary")
    return misses


def witness(row, label):
    starts = [int(x) for x in row["strikes"].split()]
    require(
        len(starts) == 9
        and 0 <= starts[0]
        and starts[-1] <= 3596
        and all(b - a >= 5 for a, b in zip(starts, starts[1:])),
        f"{label} schedule",
    )
    score, relaxed, price = (int(row[k]) for k in ("integer_score", "relaxed", "price"))
    require(relaxed >= 0 and score == relaxed + 9 * price, f"{label} dual equation")
    # Each of nine mean window scores is rounded to the nearest 1e-7.
    near(score / 90_000_000, float(row["regret_9"]), f"{label} integer score", 5.00001e-8)


def costs(row, label):
    valid, missing = row["evaluable"], row["missing"]
    require(
        valid.is_integer()
        and missing.is_integer()
        and missing >= 0
        and valid > 0
        and missing + valid == 64 * 9 * 4,
        f"{label} cost trials",
    )
    require(0 <= row["turnover"] <= 1, f"{label} turnover")
    near(row["turnover"] * valid, round(row["turnover"] * valid), f"{label} round-trip count")
    # Each signed two-leg cash difference has the form
    # base * (1 + fee * slip / 1e8) + slope * (fee + slip), with costs in bp.
    for key in ("cost", "trip"):
        base = row[key + "_0fee_0tenths"]
        slope = (row[key] - base * (1 + 2 * 0.1 / 1e8)) / 2.1
        for fee, tenths in ((1, 1), (5, 1), (2, 5)):
            slip = tenths / 10
            expected = base * (1 + fee * slip / 1e8) + slope * (fee + slip)
            name = f"{key}_{fee}fee_{tenths}tenths"
            near(expected, row[name], f"{label} {name}", 3e-9)


def sessions(folder, split, eligible, misses):
    fresh = table(folder / f"fresh_{split}.csv", "venue", "date")
    daily = table(folder / f"daily_{split}.csv", "venue", "date", "policy")
    require(fresh.keys() == eligible, f"{split} fresh eligibility")
    require(
        daily.keys() == {(*pair, p) for pair in eligible for p in POLICIES}, f"{split} policy grid"
    )
    tags = {
        "date",
        "venue",
        "policy",
        "strikes",
        "price",
        "integer_score",
        "relaxed",
        *(f"expert_{k}" for k in BUDGETS),
    }
    for pair in fresh:
        for key in fresh[pair].keys() - {"date", "venue"}:
            x = float(fresh[pair][key])
            require(0 <= x <= 1, f"{pair} fresh loss")
            fresh[pair][key] = x
    for (v, d, p), row in daily.items():
        label = f"{v} {d} {p}"
        witness(row, label)
        for k in BUDGETS:
            require(row[f"expert_{k}"] in EXPERTS, f"{label} invalid expert")
        for key in row.keys() - tags:
            x = float(row[key])
            require(math.isfinite(x), f"{label} nonfinite {key}")
            row[key] = x
        costs(row, label)
        base = daily[v, d, "average"]
        for key in ("evaluable", "missing"):
            near(row[key], base[key], f"{label} common cost screen")
        near(
            row["cost"] - row["vs_now"],
            float(base["cost"]) - float(base["vs_now"]),
            f"{label} immediate cost",
        )
        near(
            row["uniform"] - row["mean_damage"],
            float(base["uniform"]) - float(base["mean_damage"]),
            f"{label} fresh reference",
        )
        for mode in CHANNEL:
            n = misses[v, d[-2:], mode]
            require(row[mode + "_miss"] == n, f"{label} {mode} mask")

            # Healthy decisions must have identical loss across fallback policies.
            def healthy(r):
                return float(r[mode + "_brier"]) - float(r[mode + "_miss_sum"]) / 3600

            near(healthy(row), healthy(base), f"{label} {mode} healthy slots")
            require(-1e-12 <= healthy(row) <= 1 - n / 3600 + 1e-12, f"{label} {mode} loss range")
            fresh_loss = fresh[v, d]["fresh"]
            require(
                -1e-12 <= fresh_loss - healthy(row) <= n / 3600 + 1e-12,
                f"{label} {mode} fresh loss",
            )
            require(0 <= row[mode + "_miss_sum"] <= n + 1e-9, f"{label} {mode} missed loss")
    return daily, fresh, next(iter(daily.values())).keys() - tags


def effects(series, days, recorded, label):
    """Recompute calendar deletion diagnostics. Use the archived interval endpoints."""
    avg = fmean(series)
    by_month = Counter()
    sizes = Counter()
    for d, x in zip(days, series, strict=True):
        by_month[d[:7]] += x
        sizes[d[:7]] += 1
    n = len(days)
    without = [(avg * n - by_month[m]) / (n - sizes[m]) for m in by_month]
    low, high = min(series), max(series)
    vals = dict(
        mean=avg,
        median=median(series),
        minimum=low,
        maximum=high,
        loo_min=(avg * n - high) / (n - 1),
        loo_max=(avg * n - low) / (n - 1),
        lom_min=min(without),
        lom_max=max(without),
    )
    for key, x in vals.items():
        near(x, recorded[key], label + " " + key)
    for key, x in dict(
        min_date=days[series.index(low)],
        max_date=days[series.index(high)],
        positive=sum(x > 0 for x in series),
        negative=sum(x < 0 for x in series),
    ).items():
        require(recorded[key] == x, label + " " + key)
    for block in (7, 14, 28):
        lo, hi = recorded[f"lo{block}"], recorded[f"hi{block}"]
        require(low - 1e-12 <= lo <= hi <= high + 1e-12, f"{label} invalid {block}-day interval")
    return vals


def panel(folder, name, venues, days, sources, report):
    daily, fresh, keys = sources
    dates = table(folder / f"{name}_dates.csv", "date")
    require(
        list(dates) == [(d,) for d in days] and report["days"] == len(days),
        f"{name} retained dates",
    )
    for key in next(iter(fresh.values())).keys() - {"venue", "date"}:
        near(
            fmean(fresh[v, d][key] for d in days for v in venues),
            report["baseline"][key],
            f"{name} {key}",
        )
    require(report["means"].keys() == set(POLICIES), f"{name} policies")
    values = {}
    for p in POLICIES:
        require(report["means"][p].keys() == keys, f"{name} {p} metrics")
        for key in keys:
            if len(venues) == 2:
                vector = [
                    (daily["binance", d, p][key] + daily["bybit", d, p][key]) / 2 for d in days
                ]
            else:
                vector = [daily[venues[0], d, p][key] for d in days]
            near(fmean(vector), report["means"][p][key], f"{name} {p} {key}")
            values[p, key] = vector

    def contrast(a, b, key):
        return [x - y for x, y in zip(values[a, key], values[b, key], strict=True)]

    series = {}
    for key in keys:
        if key in ("missing", "evaluable") or key.endswith("_miss"):
            continue
        if key.startswith(("damage_", "trip")) or key in ("uniform", "mean_damage"):
            series[key] = contrast("envelope", "average", key)
        else:
            series[key] = contrast("average", "envelope", key)
    for k in BUDGETS:
        series[f"guard_gain_{k}"] = contrast("average", "guard", f"regret_{k}")
        series[f"guard_damage_{k}"] = contrast("guard", "average", f"damage_{k}")
    series["guard_uniform"] = contrast("guard", "average", "uniform")
    series["guard_vs_envelope"] = contrast("guard", "envelope", "regret_9")
    series["transfer_vs_average"] = contrast("average", "transfer", "regret_9")
    series["transfer_vs_envelope"] = contrast("transfer", "envelope", "regret_9")
    stats = report["effects"]
    require(series.keys() == stats.keys(), f"{name} contrasts")
    for key in SIGNED:
        for d, x in zip(days, series[key], strict=True):
            near(x, dates[d,][key], f"{name} {d} {key}")
    checks = {key: effects(x, days, stats[key], f"{name} {key}") for key, x in series.items()}
    for k in BUDGETS:
        key = f"regret_{k}"
        ratio = fmean(series[key]) / fmean(values["average", key])
        near(ratio, stats[key]["fraction"], f"{name} {key} fraction")
    verdict = {key: stats[key]["hi14"] <= margin for key, margin in LIMITS.items()}
    regret = series["regret_9"]
    material = stats["regret_9"]["lo14"] > 0.005
    timing = fmean(series["cost"])
    economic = timing > 0.01 and stats["cost"]["lo14"] > 0
    require(
        report["passed"].keys() == verdict.keys()
        and all(report["passed"][key] is value for key, value in verdict.items())
        and report["material"] is material
        and report["economic"] is economic,
        f"{name} thresholds",
    )
    primary = checks["regret_9"]
    return dict(
        dates=len(days),
        mean=primary["mean"],
        fraction=primary["mean"] / fmean(values["average", "regret_9"]),
        improved=sum(x > 0 for x in regret),
        worst_date=days[regret.index(min(regret))],
        worst_gain=min(regret),
        leave_one_date=[primary["loo_min"], primary["loo_max"]],
        leave_one_month=[primary["lom_min"], primary["lom_max"]],
        archived_interval=[stats["regret_9"]["lo14"], stats["regret_9"]["hi14"]],
        timing_bp=timing,
        economic=economic,
        material=material,
        failed=[key for key, passed in verdict.items() if not passed],
    )


def flow(folder, days, daily):
    rows = table(folder / "flow.csv", "venue", "date", "k")
    chosen = [days[i * (len(days) - 1) // 11] for i in range(12)]
    require(
        rows.keys() == {(v, d, str(k)) for v in VENUES for d in chosen for k in BUDGETS},
        "flow grid",
    )
    changed = 0
    for (v, d, k), t in rows.items():
        k = int(k)
        score = int(t["flow"])
        label = f"flow {v} {d} k={k}"
        require(score == int(t["cpp"]) and min(int(t["cpp_ns"]), int(t["flow_ns"])) > 0, label)
        row = daily[v, d, "envelope"]
        # The k=9 maximizing expert stays fixed in all three independent solves.
        require(score <= int(row["relaxed"]) + k * int(row["price"]), label + " price upper bound")
        # A fixed expert cannot yield more regret than maximizing over all experts.
        require(-1 <= score / (k * 1e7) <= row[f"regret_{k}"] + 5.00001e-8, label + " fixed expert")
        if row[f"expert_{k}"] == row["expert_9"]:
            near(score / (k * 1e7), row[f"regret_{k}"], label + " rounded score", 5.00001e-8)
        if k == 9:
            cap = int(t["capped"])
            # Nine signed differences of half-Brier losses lie in [-9, 9] before scaling.
            require(
                int(row["integer_score"]) == score and -90_000_000 <= cap <= score, label + " cap"
            )
            buckets = Counter(int(x) // 600 for x in row["strikes"].split())
            require(
                max(buckets.values()) > 2 or cap == score, label + " cap excludes feasible witness"
            )
            changed += cap < score
        else:
            require(not t["capped"], label + " unexpected cap")
    return dict(cases=len(rows), capped=2 * len(chosen), tightened=changed)


def verify(folder=ARCHIVE, selected=None):
    frozen(folder)
    coverage(folder, "train")
    coverage(folder, "fit")
    misses = timing(folder)
    summary = load(folder / "summary.json")
    output = {"panels": {}, "schedules": 0}
    panels = output["panels"]
    for split in ("joint", "forward"):
        eligible, days = coverage(folder, split)
        sources = sessions(folder, split, eligible, misses)
        daily = sources[0]
        output["schedules"] += len(daily)
        groups = (
            {"joint": VENUES, "binance": ("binance",), "bybit": ("bybit",)}
            if split == "joint"
            else {"forward": ("bybit",)}
        )
        if split == "joint":
            output["flow"] = flow(folder, days, daily)
        for name, members in groups.items():
            panels[name] = panel(folder, name, members, days, sources, summary[name])
        if selected in days:
            output["detail"] = []
            for venue in groups[split]:
                for policy in ("average", "envelope", "guard"):
                    r = daily[venue, selected, policy]
                    output["detail"].append(
                        dict(
                            venue=venue,
                            date=selected,
                            policy=policy,
                            regret_9=r["regret_9"],
                            expert=r["expert_9"],
                            starts=list(map(int, r["strikes"].split())),
                            score=int(r["integer_score"]),
                            price=int(r["price"]),
                            relaxed=int(r["relaxed"]),
                        )
                    )
    require(selected is None or "detail" in output, "choose an eligible paired or later date")
    tests = [panels["joint"], panels["forward"]]
    supports = all(p["material"] for p in tests) and all(panels[v]["mean"] > 0 for v in VENUES)
    deploy = supports and all(not p["failed"] for p in tests)
    require(
        summary["supports_regret"] is supports and summary["clears_deployment"] is deploy,
        "overall decision",
    )
    output.update(supports_regret=supports, clears_deployment=deploy)
    return output


def show(result):
    print("Envelope vs Average | nine stalls | positive means lower regret")
    for name in ("joint", "forward"):
        p = result["panels"][name]
        sample = "Paired" if name == "joint" else "Later Bybit"
        print(
            f"{sample:12} {p['mean']:+.6f} per miss ({p['fraction']:+.2%}), "
            f"{p['improved']}/{p['dates']} dates improved"
        )
        lo, hi = p["archived_interval"]
        print(f"  Archived 95% interval [{lo:+.6f}, {hi:+.6f}]")
        print(
            f"  Worst {p['worst_date']} ({p['worst_gain']:+.6f}). "
            f"Timing benefit {p['timing_bp']:+.6f} bp per affected obligation."
        )
        print("  Failed loss limits | " + (", ".join(p["failed"]) or "none"))
    f = result["flow"]
    print(
        f"Checked {result['schedules']:,} schedule equations, {f['cases']} solver pairs "
        f"({f['tightened']}/{f['capped']} caps tightened), and raw packet timings."
    )
    economic = all(result["panels"][s]["economic"] for s in ("joint", "forward"))
    print(
        "Regret "
        + ("passes" if result["supports_regret"] else "fails")
        + " | Deployment "
        + ("passes" if result["clears_deployment"] else "fails")
        + " | Timing benefit "
        + ("passes" if economic else "fails")
    )
    for r in result.get("detail", []):
        print(
            f"{r['date']} {r['venue']} {r['policy']} {r['regret_9']:.6f} vs {r['expert']} "
            f"| {r['relaxed']} + 9 * {r['price']} = {r['score']} | starts {r['starts']}"
        )
    print(
        "Uses archived confidence limits. Quote replay and full optimality proofs require the source data."
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, nargs="?", default=ARCHIVE, help="venue results directory"
    )
    parser.add_argument(
        "--date", metavar="YYYY-MM-DD", help="show nine-stall witnesses for a retained UTC date"
    )
    parser.add_argument("--json", action="store_true", help="print a machine-readable receipt")
    args = parser.parse_args(argv)
    try:
        result = verify(args.folder, args.date)
        # The general checks allow any qualifying sample. Reconcile the
        # published sample and the reported effect of bucket caps as well.
        panels = result["panels"]
        require(
            panels["joint"]["dates"] == 213
            and panels["forward"]["dates"] == 365
            and result["schedules"] == 5754,
            "changed venue coverage or schedule count",
        )
        require(
            result["flow"] == {"cases": 72, "capped": 24, "tightened": 22},
            "changed flow comparison counts",
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        BadZipFile,
        zlib.error,
        ArithmeticError,
        StopIteration,
        SyntaxError,
        AttributeError,
        RuntimeError,
        struct.error,
        csv.Error,
    ) as exc:
        print(f"Verification failed | {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        show(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
