"""Compile a standalone HTML explorer and its README figure from saved results."""

import argparse
import csv
import json
import math
from datetime import date
from html import escape
from pathlib import Path
from statistics import fmean

POLICIES = ("average", "envelope", "guard")
COUNTS = (1, 9, 45)
PANELS = ("joint", "binance", "bybit", "forward")


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def calendar(folder, split, summary):
    """Use the intersection even when displaying just one of the paired venues."""
    venues = ["binance", "bybit"] if split == "joint" else ["bybit"]
    source = list(rows(folder / f"coverage_{split}.csv"))
    planned = sorted({date.fromisoformat(r["date"]).isoformat() for r in source})
    accepted = [
        {r["date"] for r in source if r["status"] == "ok" and r["venue"] == v} for v in venues
    ]
    keep = sorted(set.intersection(*accepted))
    if keep != [r["date"] for r in rows(folder / f"{split}_dates.csv")]:
        raise ValueError(f"{split} has inconsistent eligible dates")
    values = {}
    for r in rows(folder / f"daily_{split}.csv"):
        if r["policy"] not in POLICIES:
            continue
        key = (r["date"], r["venue"], r["policy"])
        if key in values:
            raise ValueError(f"Duplicate daily record {key}")
        values[key] = [float(r[f"regret_{k}"]) for k in COUNTS]
    # Each date maps to one matrix per venue, then policy rows by budget columns.
    days = {
        d: [[[round(x, 10) for x in values[d, v, p]] for p in POLICIES] for v in venues]
        for d in keep
    }
    for panel in PANELS[:3] if split == "joint" else ["forward"]:
        members = venues if panel == split else [panel]
        if len(keep) != summary[panel]["days"]:
            raise ValueError(f"{panel} has inconsistent coverage")
        for policy in POLICIES:
            for j, count in enumerate(COUNTS):
                mean = fmean(values[d, v, policy][j] for v in members for d in keep)
                archived = summary[panel]["means"][policy][f"regret_{count}"]
                if not math.isclose(mean, archived, rel_tol=0, abs_tol=1e-12):
                    raise ValueError(f"{panel} {policy} {count} mean disagrees with daily rows")
    return {"calendar": planned, "days": days}


def dataset(folder):
    def read(name):
        return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))

    summary = read("summary")
    data = {name: calendar(folder, name, summary) for name in ("joint", "forward")}
    data["timing"] = {**read("wall"), **read("channel")}
    data["panels"] = {}
    for name in PANELS:
        p = summary[name]
        effects = {
            key: {k: row[k] for k in ("mean", "lo14", "hi14")}
            for key, row in p["effects"].items()
            if key.startswith(("regret_", "damage_", "guard_", "cost")) or key == "uniform"
        }
        data["panels"][name] = {
            "effects": effects,
            "means": {k: p["means"][k] for k in (*POLICIES, "rate")},
            "baseline": p["baseline"],
        }
    return data


def figure(data):
    """Two aligned interval plots with different natural units and decision rules."""
    ink, muted, grid = "#112f34", "#486265", "#cfdad6"
    green, red = "#00695c", "#a3381a"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="454" '
        'viewBox="0 0 1000 454" role="img" aria-labelledby="title desc">',
        '<title id="title">Regret clears the target. Uniform loss exceeds its cap.</title>',
        '<desc id="desc">Compared with Average, Envelope lowers worst regret at nine stalls '
        "on both samples. The upper confidence bounds on extra loss for uniform starts "
        "exceed 0.0001 on both samples.</desc>",
        '<rect width="1000" height="454" fill="#fafbf7"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def label(x, y, text, size=16, color=ink, bold=False, anchor="start"):
        parts.append(
            f'<text x="{x:g}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">{escape(text)}</text>'
        )

    def line(x1, y1, x2, y2, color=grid, width=1, dash=""):
        style = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(
            f'<path d="M{x1:.2f} {y1} L{x2:.2f} {y2}" stroke="{color}" '
            f'stroke-width="{width}"{style}/>'
        )

    line(28, 30, 56, 30, green, 4)
    label(68, 35, "BTCUSDT    /    ENVELOPE VS AVERAGE    /    1% MISSED UPDATES", 15, green, True)
    label(28, 82, "Lower worst-case regret, higher average loss", 35, ink, True)
    label(
        28,
        114,
        "Half-Brier per missed forecast. Each dashed line marks a decision threshold.",
        19,
        muted,
    )
    line(28, 137, 972, 137)
    line(553, 155, 553, 374)
    for key, y, title in [("joint", 249, "Paired"), ("forward", 327, "Later Bybit")]:
        label(28, y - 2, title, 20, ink, True)
        label(28, y + 21, f"{len(data[key]['days'])} dates", 16, muted)
    for left, right, key, color, heading, rule, cap, high in [
        (165, 429, "regret_9", green, "Worst regret saved", "Lower bound > 0.005", 0.005, 0.04),
        (
            584,
            853,
            "uniform",
            red,
            "Extra loss at uniform starts",
            "Upper bound ≤ 0.0001",
            0.0001,
            0.003,
        ),
    ]:

        def x(v):
            return left + (right - left) * v / high

        label(left, 171, heading, 22, color, True)
        label(left, 197, rule, 17, muted)
        for i in range(3):
            tick = high * i / 2
            line(x(tick), 214, x(tick), 352)
            label(x(tick), 374, f"{tick:g}", 15, muted, anchor="middle")
        line(x(cap), 214, x(cap), 352, ink, 2, "5 4")
        for sample, y in [("joint", 249), ("forward", 327)]:
            est = data["panels"][sample]["effects"][key]
            lo, mid, hi = (x(est[k]) for k in ("lo14", "mean", "hi14"))
            line(lo, y, hi, y, color, 4)
            for px in (lo, hi):
                line(px, y - 8, px, y + 8, color, 2)
            parts.append(f'<circle cx="{mid:.2f}" cy="{y}" r="7" fill="{color}"/>')
            label(right + 17, y + 6, f"{est['mean']:+.6f}", 18, color, True)
    line(28, 395, 972, 395)
    label(28, 429, "Mean and 95% interval", 17, ink, True)
    label(
        231,
        429,
        "14-day calendar blocks   /   Paired dates average Binance and Bybit equally.",
        17,
        muted,
    )
    return "\n".join([*parts, "</g></svg>", ""])


def build(folder, dest):
    data = dataset(folder)
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    html = Path(__file__).with_name("venue.html").read_text(encoding="utf-8")
    if html.count("__STUDY__") != 1:
        raise ValueError("Unexpected viewer template")
    dest.write_text(html.replace("__STUDY__", payload), encoding="utf-8", newline="\n")
    (folder / "figure.svg").write_text(figure(data), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    build(args.folder, args.dest)
