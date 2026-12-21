"""Independently recompute public result arithmetic without NumPy, a compiler or raw quotes."""

from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parent


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def near(x, y):
    check(math.isclose(float(x), float(y), rel_tol=1e-10, abs_tol=1e-12), f"{x} != {y}")


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read(path):
    return json.loads(path.read_bytes())


def protocols():
    for spec in (ROOT / "docs").glob("*.sha256"):
        records = spec.read_text().strip().splitlines()
        check(bool(records), spec.name)
        for row in records:
            digest, name = row.split()
            check(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name)


def effect(series, stats):
    near(mean(series), stats["mean"])
    check(
        len(series) == stats["days"] and sum(x > 0 for x in series) == stats["positive"],
        "wrong day count",
    )
    sub = [mean(series[:i] + series[i + 1 :]) for i in range(len(series))]
    near(min(sub), stats["loo_min"])
    near(max(sub), stats["loo_max"])


def market(folder):
    quality = rows(folder / "quality.csv")
    check(len(quality) == 57, "missing BTC source")
    for row in quality:
        ok = int(row["valid"]) >= 160000 and min(int(row["down"]), int(row["up"])) >= 10
        check(ok == bool(int(row["quality_pass"])), "quality flag")
    filtered = {r["day"] for r in quality if int(r["quality_pass"]) and r["day"] >= "2024"}
    check(len(filtered) == 32 and "2026-09-01" not in filtered, "unexpected coverage")
    daily = rows(folder / "daily.csv")
    table = {(r["day"], r["policy"]): r for r in daily}
    check(len(table) == len(daily) == 33 * 6, "duplicate or absent day")
    check(all(r["certificate_checked"] == "1" for r in daily), "unchecked schedule")
    for include, filename in ((False, "summary.json"), (True, "including_gap.json")):
        report = read(folder / filename)
        days = sorted(filtered | ({"2026-09-01"} if include else set()))
        for policy, metrics in report["policy_means"].items():
            for k, v in metrics.items():
                near(mean(float(table[d, policy][k]) for d in days), v)
        for metric, x, y, key in (
            ("primary", "average", "guard", "regret"),
            ("cost", "guard", "average", "random"),
            ("pressure_cost", "guard", "average", "pressure"),
            ("regret_2160", "average", "guard", "regret_2160"),
            ("regret_43", "average", "guard", "regret_43"),
            ("vs_equal", "equal", "guard", "regret"),
        ):
            effect(
                [float(table[d, x][key]) - float(table[d, y][key]) for d in days],
                report["effects"][metric],
            )
        answer = (
            report["effects"]["primary"]["lo"] > 0.005 and report["effects"]["cost"]["hi"] < 0.0005
        )
        check(answer == report["supported"], "wrong joint decision")
    eth = rows(folder / "eth/daily.csv")
    stats = read(folder / "eth/summary.json")
    check(len(eth) == 32 and {r["day"] for r in eth} == filtered, "ETH dates")
    for name, x, y, k in (
        ("primary", 432, 2160, 2160),
        ("reverse", 2160, 432, 432),
        ("one_at_one_vs_average", "average", 432, 432),
        ("one_at_five_vs_average", "average", 432, 2160),
        ("five_at_five_vs_average", "average", 2160, 2160),
    ):
        effect(
            [float(r[f"fit_{x}_test_{k}"]) - float(r[f"fit_{y}_test_{k}"]) for r in eth],
            stats[name],
        )
    check(stats["supported"] == (stats["primary"]["lo"] > 0.001), "ETH rule")
    for trace in ("cuts.csv", "eth/cuts_432.csv", "eth/cuts_2160.csv"):
        cuts = rows(folder / trace)
        for r in cuts:
            near(float(r["upper"]) - float(r["lower"]), r["gap"])
            check(float(r["gap"]) >= -1e-8, "inverted bounds")
        check(float(cuts[-1]["gap"]) <= 0.00025, "calibration gap")
    print("BTC, coverage amendment, ETH, paired daily effects and training gaps agree.")


def timing(folder):
    report = read(folder / "machine.json")
    pairs = defaultdict(dict)
    raw = rows(folder / "timings.csv")
    for r in raw:
        pairs[r["pair"]][r["kernel"]] = int(r["ns"])
    check(len(pairs) * 2 == len(raw) == 2 * report["reps"], "missing timing pair")
    near(
        median(z["dp"] / z["price"] for z in pairs.values()),
        report["paired_median_ratio"],
    )
    for method in ("dp", "price"):
        samples = [z[method] for z in pairs.values()]
        near(median(samples) / 1e6, report[method]["p50_ms"])
        near(1e9 / mean(samples), report[method]["jobs_per_sec"])
    info = read(folder / "service.json")
    grouped = defaultdict(list)
    blocks = rows(folder / "service_blocks.csv")
    for r in blocks:
        grouped[r["mode"], r["day"]].append(r)
    timing = rows(folder / "service_daily.csv")
    check(len(timing) == len(grouped) == 36, "wrong timing grid")
    for r in timing:
        chunk = grouped[r["mode"], r["day"]]
        check(sum(int(b["rows"]) for b in chunk) == int(r["rows"]), "service coverage")
        check(
            sum(int(b["complete_ns"]) for b in chunk) == int(r["complete_total_ns"]),
            "service time",
        )
        check(float(r["max_probability_error"]) <= 1e-10, "forecast errors")
    for mode, stats in info["mode_summary"].items():
        group = [r for r in timing if r["mode"] == mode]
        count = sum(int(r["rows"]) for r in group)
        check(count == info["rows_per_mode"], "requests per mode")
        for key in stats:
            if key == "bundles_per_timed_second":
                near(
                    count * 1e9 / sum(int(r["complete_total_ns"]) for r in group),
                    stats[key],
                )
            else:
                near(median(float(r[key]) for r in group), stats[key])
    print("Paired solver measurements and service throughput agree with the raw timing tables.")


def budgets(folder):
    stage = {r["day"]: r for r in rows(folder / "stages.csv")}
    names = ("fallback", "stage10", "stage25", "stage50", "full")
    mix = defaultdict(list)
    for r in rows(folder / "deadline_daily.csv"):
        day, mode, us = r["day"], r["mode"], float(r["deadline_us"])
        weights = [int(r[k]) for k in names]
        check(
            min(weights) >= 0 and sum(weights) == int(r["rows"]) == int(stage[day]["rows"]),
            "missing decision",
        )
        expected = sum(int(r[k]) * float(stage[day][k]) for k in names) / sum(weights)
        mix[mode, us].append((day, float(r["loss"]), expected, float(stage[day]["full"])))
    curves = rows(folder / "decomposition.csv")
    check(len(curves) == len(mix) == 36, "deadline coverage")
    for r in curves:
        cells = mix[r["mode"], float(r["deadline_us"])]
        check(len(cells) == len({x[0] for x in cells}) == 12, "duplicate or absent day")
        a, b, c = [mean(row[i] for row in cells) for i in (1, 2, 3)]
        for k, v in (
            ("observed", a),
            ("mix", b),
            ("full_loss", c),
            ("assignment", a - b),
            ("composition", b - c),
            ("total", a - c),
        ):
            near(v, r[k])
    print("Every service request was scored. All 36 deadline decompositions close.")


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results"
    protocols()
    market(path)
    timing(path)
    budgets(path)
    print("Checked published arithmetic. Source reconstruction and intervals need the full replay.")
