"""Build the offline prefix-account exhibit from the frozen test panel only."""

import argparse
from collections import defaultdict
import csv
from datetime import date
from html import escape
import json
import math
from pathlib import Path
from statistics import fmean

STEPS = 16_384
CREDIT = 99 / 1_000_000
CAP = 0.0001
TARGET = 0.005
DAMAGE = 0.0005
COUNTS = (1, 9, 45)
PRECISION = 10**10
FIELDS = ("uniform", *(f"regret_{k}" for k in COUNTS), *(f"damage_{k}" for k in COUNTS))
LABELS = {
    "average": "Average",
    "guarded": "Guarded",
    "fixed": "Fixed 25%",
    "proposal": "Full proposal",
    "rate": "Trailing rate",
    "separate": "Separate reserves",
    "no_tail": "No class loss cap",
    "guarded_envelope": "Guarded Envelope",
    "envelope": "Envelope",
    "guard": "Earlier Guard",
    "rolling": "Trailing fit",
    "minimax": "Minimax center",
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def close(a, b):
    return math.isclose(a, b, abs_tol=1e-11, rel_tol=1e-12)


def rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        yield from csv.DictReader(file)


def records(folder, summary):
    daily = {name: {} for name in LABELS}
    for row in rows(folder / "reserve_days.csv"):
        d = date.fromisoformat(row["date"]).isoformat()
        p = row["policy"]
        require(p in daily and d not in daily[p], f"unknown or duplicate {d} {p}")
        daily[p][d] = {key: float(row[key]) for key in (*FIELDS, "max_prefix", "excess")}
    days = sorted(daily["average"])
    require(len(days) == summary["days"] >= 300, "incomplete reserve dates")
    require("2025-10-01" <= days[0] <= days[-1] <= "2026-09-30", "wrong study period")
    policies = {}
    for name, values in daily.items():
        require(values.keys() == daily["average"].keys(), f"unpaired {name} dates")
        for d, row in values.items():
            require(all(map(math.isfinite, row.values())), f"nonfinite {name} {d}")
            excess = row["uniform"] - daily["average"][d]["uniform"]
            require(
                close(excess, row["excess"]) and excess <= row["max_prefix"] + 1e-11,
                f"inconsistent prefix {name} {d}",
            )
        means = {key: fmean(values[d][key] for d in days) for key in FIELDS}
        for key, val in means.items():
            require(close(val, summary["means"][name][key]), f"inconsistent {name} {key}")
        highs = [values[d]["max_prefix"] for d in days]
        policies[name] = dict(
            label=LABELS[name], means=means, failed=sum(x > CAP for x in highs), maximum=max(highs)
        )
    return days, daily, policies


def traces(folder, days, daily, n):
    """Keep every start. Store cumulative scores to ten decimal places for display."""
    paths = defaultdict(list)
    for row in rows(folder / "reserve_paths.csv"):
        d, j, q = row["date"], int(row["origin"]), int(row["level"])
        require(j == len(paths[d]) and 0 <= q <= STEPS, f"{d} invalid level or order")
        limit = float(row["limit"])
        a, upper, realized = (float(row[k]) for k in ("settled", "reserved_total", "realized"))
        require(
            math.isfinite(a) and math.isfinite(upper) and math.isfinite(realized), "nonfinite path"
        )
        require(
            close(limit, (j + 1) * CREDIT) and upper <= limit + 1e-11, f"{d} inconsistent reserve"
        )
        require(close(realized / (j + 1), float(row["posthoc_mean"])), f"{d} incorrect mean")
        # The realized score uses the original baseline. Its cumulative excess
        # may exceed the rounded-baseline reserve by the quantization allowance.
        require(realized <= upper + (j + 1) * 3.01e-7 + 1e-11, f"{d} exceeds reserve")
        paths[d].append([q, *(round(x * PRECISION) for x in (a, upper, realized))])
    selected = [days[0], days[len(days) // 2], days[-1]]
    require(paths.keys() == set(selected), "expected first, middle and last retained dates")
    for d in selected:
        path = paths[d]
        require(len(path) == n, f"{d} truncated trajectory")
        row = daily["guarded"][d]
        peak = max(r[3] / PRECISION / (i + 1) for i, r in enumerate(path))
        require(
            close(path[-1][3] / PRECISION / n, row["excess"])
            and abs(peak - row["max_prefix"]) <= 1 / PRECISION,
            f"{d} trajectory mismatch",
        )
    return {d: paths[d] for d in selected}


def dataset(folder):
    summary = json.loads((folder / "reserve.json").read_bytes())
    days, daily, policies = records(folder, summary)
    n = summary["starts_per_day"]
    require(n == 3600 - 4 + 1, "incorrect start count")
    effects = {}
    for key in FIELDS:
        stats = summary["effects"][key]
        sign = 1 if key.startswith("regret_") else -1
        diff = {d: sign * (daily["average"][d][key] - daily["guarded"][d][key]) for d in days}
        require(close(fmean(diff.values()), stats["mean"]), f"incorrect sign for {key}")
        require(
            min(diff.values()) - 1e-12
            <= stats["lo14"]
            <= stats["hi14"]
            <= max(diff.values()) + 1e-12,
            f"invalid interval for {key}",
        )
        positives = sum(x > 0 for x in diff.values())
        require(positives == stats["positive"], f"incorrect positive count for {key}")
        effects[key] = dict(
            mean=stats["mean"], lo=stats["lo14"], hi=stats["hi14"], positive=positives
        )
    maximum = policies["guarded"]["maximum"]
    require(
        close(maximum, summary["accounts"]["guarded"]["maximum_prefix_excess"]), "prefix mismatch"
    )
    gates = {
        "uniform_cap": maximum <= CAP,
        "material": effects["regret_9"]["lo"] > TARGET,
        "all_damage_caps": all(effects[f"damage_{k}"]["hi"] < DAMAGE for k in COUNTS),
    }
    require(all(summary[k] is val for k, val in gates.items()), "inconsistent decision")
    return dict(
        n=n,
        dates=len(days),
        limit=CAP,
        credit=CREDIT,
        target=TARGET,
        damage=DAMAGE,
        paths=traces(folder, days, daily, n),
        precision=PRECISION,
        steps=STEPS,
        effects=effects,
        policies=policies,
        gates=gates,
        fractions={k: summary["accounts"][k]["mean_level"] for k in ("guarded", "separate")},
        checked=summary["accounts"]["guarded"]["checked"],
    )


def figure(data):
    """Show an illustrative opening minute alongside the full-panel decision rules."""
    ink, green, red, grey, rule = "#102e30", "#006d60", "#ab391f", "#496463", "#cddad4"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="482" '
        'viewBox="0 0 1000 482" role="img" aria-labelledby="title desc">',
        '<title id="title">The forecast reserve and the nine-stall test</title>',
        '<desc id="desc">Reserve, realized loss and proposal shares in the first scored '
        "minute of the middle date. Full-sample decisions appear on the right.</desc>",
        '<rect width="1000" height="482" fill="#fbfbf6"/>',
        '<g font-family="Arial,Helvetica,sans-serif">',
    ]

    def label(x, y, txt, size=16, color=ink, bold=False, anchor="start"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">{escape(txt)}</text>'
        )

    def line(x1, y1, x2, y2, c=rule, width=1, dashed=False):
        pattern = ' stroke-dasharray="6 4"' if dashed else ""
        parts.append(
            f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{c}" stroke-width="{width}"{pattern}/>'
        )

    day = list(data["paths"])[1]
    trace = data["paths"][day][:120]
    n = len(trace)
    limit = data["credit"] * n
    upper = [r[2] / data["precision"] for r in trace]
    label(
        28,
        33,
        f"BYBIT BTCUSDT   /   {data['dates']} TEST DATES   /   GUARDED VS AVERAGE",
        15,
        green,
        True,
    )
    actual = [r[3] / data["precision"] for r in trace]
    label(28, 79, "How far can a forecast move?", 35, ink, True)
    line(28, 102, 972, 102)
    line(595, 120, 595, 420)
    label(28, 137, f"First scored minute on {day}", 21, ink, True)
    label(28, 163, "Cumulative extra half-Brier across possible starts", 16, grey)

    low, high = min(0, min(upper), min(actual)), max(limit, max(actual))

    def xy(i, val):
        return 90 + 466 * (i + 0.5) / n, 292 - 93 * (val - low) / (high - low)

    for v in (low, 0, high):
        _, y = xy(0, v)
        line(90, y, 556, y)
        if v != 0 or (low < 0 and xy(0, 0)[1] - 199 > 16 and 292 - xy(0, 0)[1] > 16):
            label(80, y + 5, f"{v:.3f}".replace("-", "−"), 14, grey, anchor="end")
    purple = "#58479b"
    for series, color in [(actual, purple), (upper, green)]:
        path = " ".join(f"{x:.1f},{y:.1f}" for i, v in enumerate(series) for x, y in [xy(i, v)])
        parts.append(f'<polyline points="{path}" stroke="{color}" stroke-width="2" fill="none"/>')
    line(*xy(0, data["credit"]), *xy(n - 1, limit), red, 1.8, True)
    line(91, 182, 116, 182, green, 3)
    label(124, 186, "Reserved total", 14, green)
    line(254, 182, 279, 182, red, 2, True)
    label(287, 186, "Credit limit", 14, red)
    line(402, 182, 427, 182, purple, 2)
    label(435, 186, "Realized later", 14, purple)
    label(28, 324, "Share of proposal accepted", 17, ink, True)
    label(80, 350, "100%", 14, grey, anchor="end")
    label(80, 398, "0%", 14, grey, anchor="end")
    line(90, 345, 556, 345)
    line(90, 395, 556, 395)
    # The publisher makes two decisions a second.
    for i, r in enumerate(trace):
        fraction = r[0] / data["steps"]
        x, _ = xy(i, 0)
        line(round(x, 2), 395, round(x, 2), round(395 - 50 * fraction, 2), green, 3)
    for pos, text, anchor in [(90, "0 s", "start"), (323, "30 s", "middle"), (556, "60 s", "end")]:
        label(pos, 415, text, 14, grey, anchor=anchor)

    label(625, 137, "Full test sample", 21, ink, True)
    labels = [
        (
            "uniform_cap",
            "Largest prefix mean excess",
            data["policies"]["guarded"]["maximum"],
            f"Limit ≤ {data['limit']:.4f}",
            8,
        ),
        (
            "material",
            "Regret saved at nine stalls",
            data["effects"]["regret_9"]["lo"],
            f"Lower 95% endpoint > {data['target']:.3f}",
            6,
        ),
        (
            "all_damage_caps",
            "Damage increase across budgets",
            max(data["effects"][f"damage_{k}"]["hi"] for k in COUNTS),
            f"Largest upper endpoint < {data['damage']:.4f}",
            6,
        ),
    ]
    for j, (field, heading, value, criterion, digits) in enumerate(labels):
        y = 170 + 90 * j
        passed = data["gates"][field]
        color = green if passed else red
        label(625, y, heading, 17, ink, True)
        label(625, y + 32, f"{value:+.{digits}f}".replace("-", "−"), 26, color, True)
        label(968, y + 29, "PASS" if passed else "FAIL", 16, color, True, "end")
        label(625, y + 54, criterion, 16, grey)
    line(28, 436, 972, 436)
    label(
        28,
        464,
        "Each bar is one possible start. Stress tests use half-Brier per missed decision and 14-day calendar blocks.",
        16,
        grey,
    )
    return "\n".join([*parts, "</g></svg>", ""])


def build(folder, dest):
    data = dataset(folder)
    html = Path(__file__).with_name("reserve.html").read_text(encoding="utf-8")
    require(html.count("__RESERVE__") == 1, "expected a single data slot")
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    dest.write_text(html.replace("__RESERVE__", payload), encoding="utf-8", newline="\n")
    (folder / "figure.svg").write_text(figure(data), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    build(args.folder, args.dest)
