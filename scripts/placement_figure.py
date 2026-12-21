"""Draw the common-outage comparison from published day and period prices."""

import argparse
import csv
from datetime import date, timedelta
from html import escape
import json
from pathlib import Path

GREEN = "#00695e"
RED = "#a33920"
FINE = "#456061"
INK = "#122e32"
RULE = "#d1dcd7"
UNIT = 1_000_000


def figure(root):
    with (root / "tilt.csv").open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r["low"], r["high"]) == ("99", "101")]
    info = json.loads((root / "tilt.json").read_text(encoding="utf-8"))["99-101"]
    dates = [date.fromisoformat(r["date"]) for r in rows]
    if dates != [date(2026, 10, 1) + timedelta(days=i) for i in range(76)]:
        raise ValueError("need the complete forward window")
    intervals = [
        (UNIT * float(r["min_common_difference"]), UNIT * float(r["max_common_difference"]))
        for r in rows
    ]
    c = info["common"]
    fixed = info["fixed"]
    if (
        len(intervals) != info["sessions"]
        or sum(lo > 0 for lo, _ in intervals) != c["always_favors_guarded"]
        or sum(hi < 0 for _, hi in intervals) != c["always_favors_tilted"]
        or c["contains_zero"]
    ):
        raise ValueError("inconsistent daily ranking")
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="464" '
        'viewBox="0 0 1020 464" role="img" aria-labelledby="ttl desc">',
        '<title id="ttl">Daily and period differences in loss under a shared outage law</title>',
        '<desc id="desc">Every allowed placement distribution favors Tilted on '
        f"{c['always_favors_tilted']} of {len(rows)} dates. With a single distribution "
        "for the full sample, Guarded has lower mean loss for every choice.</desc>",
        '<rect width="1020" height="464" fill="white"/>',
        '<g font-family="Arial, Helvetica, sans-serif" style="font-variant-numeric:tabular-nums">',
    ]

    def label(x, y, s, size=16, color=FINE, align="start", weight=400):
        svg.append(
            f'<text x="{x:.2f}" y="{y:.2f}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{align}">{escape(str(s))}</text>'
        )

    def line(a, b, x, y, color=RULE, width=1):
        svg.append(
            f'<path d="M{a:.2f} {b:.2f}L{x:.2f} {y:.2f}" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round"/>'
        )

    def point(x, y, color, radius):
        svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{color}"/>')

    def tick(v):
        return 269 - 0.128 * v

    def axis(v):
        return 320 + 14 * v

    label(8, 22, "Tilted minus Guarded", 21, INK, weight=700)
    label(
        8,
        45,
        "Expected loss per miss in millionths of half-Brier  ·  Inclusion within ±1% of uniform",
    )
    label(991, 22, f"{c['always_favors_tilted']} dates favor Tilted", 18, GREEN, "end", 700)
    label(991, 45, f"{c['always_favors_guarded']} favor Guarded", 18, RED, "end", 700)
    for v in (1500, 1000, 500, 0, -250):
        y = tick(v)
        line(66, y, 990, y, RULE if v else INK, 1 if v else 1.5)
        label(56, y + 5, f"{v:,}".replace("-", "−"), 16, FINE, "end")
    for i, (d, (lo, hi)) in enumerate(zip(dates, intervals, strict=True)):
        if not -300 <= lo <= hi <= 1500:
            raise ValueError("daily range does not fit")
        x = 74 + 908 * i / (len(dates) - 1)
        if d.day in (1, 15):
            line(x, 301, x, 307, FINE)
            label(x, 325, f"{('Oct', 'Nov', 'Dec')[d.month - 10]} {d.day}", align="middle")
        color = GREEN if hi < 0 else RED
        svg.append(f"<g><title>{d} · {lo:.2f} to {hi:.2f}</title>")
        line(x, tick(lo), x, tick(hi), color, 4.6)
        point(x, tick(lo), color, 2.7)
        point(x, tick(hi), color, 2.7)
        if lo > 900:
            short = ("Oct", "Nov", "Dec")[d.month - 10]
            label(x, tick(hi) - 10, f"{short} {d.day}", 16, RED, "middle", 700)
        svg.append("</g>")
    line(8, 342, 997, 342)
    label(8, 369, "76-day mean", 19, INK, weight=700)
    for v in (0, 10, 20, 30):
        line(axis(v), 377, axis(v), 451, FINE if not v else RULE)
        label(axis(v), 368, v, 16, INK if not v else FINE, "middle")
    label(990, 368, "Attainable range", align="end")
    bars = (
        (
            "One law for all dates",
            fixed["min_common_difference"],
            fixed["max_common_difference"],
            RED,
        ),
        ("New law each day", c["mean_minimum"], c["mean_maximum"], INK),
    )
    for i, (name, low, high, color) in enumerate(bars):
        a, b = UNIT * low, UNIT * high
        if not -9 < a <= b < 36:
            raise ValueError("period range does not fit")
        y = 397 + i * 39
        label(8, y + 6, name, 17, INK)
        line(axis(a), y, axis(b), y, color, 5)
        point(axis(a), y, color, 5)
        point(axis(b), y, color, 5)
        label(990, y + 6, f"{a:+.2f} to {b:+.2f}".replace("-", "−"), 18, color, "end", 700)
    return "\n".join(svg + ["</g></svg>", ""])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, nargs="?", default=Path("results/placement"))
    root = p.parse_args().root
    (root / "figure.svg").write_text(figure(root), encoding="utf-8", newline="\n")
