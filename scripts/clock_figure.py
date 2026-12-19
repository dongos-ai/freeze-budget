"""A standalone vector plot of measured work under simulated release deadlines."""

import csv
from html import escape
import json
import math
from pathlib import Path
import sys

COLORS = {"atomic": "#b34021", "current_first": "#3b56a1", "progressive": "#007268"}
LABELS = ("Wait for bundle", "Current first", "Progressive")


def read(folder):
    with (folder / "deadlines.csv").open(encoding="utf8") as f:
        records = list(csv.DictReader(f))
    service = json.loads((folder / "service.json").read_text())
    series = {}
    for name in COLORS:
        subset = [r for r in records if r["mode"] == name]
        series[name] = [
            [float(r[k]) for k in ("deadline_us", "loss", "fallback", "full")] for r in subset
        ]
    deadlines = [r[0] for r in series["atomic"]]
    if len(deadlines) != 12 or not all(
        [r[0] for r in rows] == deadlines for rows in series.values()
    ):
        raise ValueError("inconsistent deadline grid")
    return series, service


def figure(folder):
    data, service = read(folder)
    times = [r[0] for r in data["atomic"]]
    vals = [r[1] for rows in data.values() for r in rows] + [service["unlimited_loss"]]
    bottom = math.floor(min(vals) * 1000) / 1000
    top = math.ceil(max(vals) * 1000) / 1000
    if top == bottom:
        top += 0.001

    def x(i):
        return 122 + 905 * i / (len(times) - 1)

    def y(v):
        return 413 - (v - bottom) * 251 / (top - bottom)

    ink = "#102e30"
    muted = "#496560"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="532" viewBox="0 0 1080 532" role="img" aria-labelledby="title desc">',
        '<title id="title">Which forecast arrived on time?</title>',
        '<desc id="desc">Mean daily half-Brier loss of each serving mode at twelve hypothetical deadlines, including late requests. The green line uses provisional forecasts.</desc>',
        '<rect width="1080" height="532" fill="#fffefa" rx="16"/>',
        '<g font-family="Segoe UI,Arial,sans-serif" style="font-variant-numeric:tabular-nums">',
    ]

    def text(x, y, s, size=16, c=ink, weight=400, anchor="start"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{c}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'
        )

    def segment(x1, y1, x2, y2, color, width=1, dash="none"):
        parts.append(
            f'<path d="M{x1:.2f} {y1:.2f}L{x2:.2f} {y2:.2f}" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>'
        )

    text(35, 45, "Which forecast arrived on time?", 31, weight=650)
    text(
        35,
        78,
        "Mean daily half-Brier loss on all decisions. Trailing rates fill in until a prediction is ready. Lower is better.",
        17,
        muted,
    )
    for i, (key, label) in enumerate(zip(COLORS, LABELS)):
        edge = (39, 279, 510)[i]
        segment(edge, 117, edge + 38, 117, COLORS[key], 4)
        text(edge + 48, 123, label, 17, COLORS[key], 600)
    segment(764, 117, 804, 117, muted, 2, "5 4")
    text(814, 123, "No deadline", 17, muted, 600)
    for tick in range(5):
        v = bottom + tick * (top - bottom) / 4
        segment(x(0), y(v), x(len(times) - 1), y(v), "#d6ded8")
        text(104, y(v) + 5, f"{v:.4f}", 16, muted, anchor="end")
    mean = y(service["unlimited_loss"])
    segment(x(0), mean, x(len(times) - 1), mean, muted, 2, "5 4")
    for name, rows in data.items():
        color = COLORS[name]
        coords = " ".join(f"{x(i):.2f},{y(r[1]):.2f}" for i, r in enumerate(rows))
        parts.append(
            f'<polyline points="{coords}" stroke-linecap="round" stroke-linejoin="round" fill="none" stroke="{color}" stroke-width="3.5"/>'
        )
        for i, r in enumerate(rows):
            parts.append(
                f'<circle cx="{x(i):.2f}" cy="{y(r[1]):.2f}" r="4.7" fill="{color}" stroke="white" stroke-width="1.3"><title>{name} · {r[0]:g} µs · {r[1]:.6f}</title></circle>'
            )
    for i, v in enumerate(times):
        text(x(i), 447, f"{v:g}", 16, muted, anchor="middle")
    text(
        570,
        475,
        "Simulated deadline in microseconds · equally spaced settings",
        16,
        muted,
        500,
        "middle",
    )
    text(
        35,
        513,
        f"Measured CPU service times    /    {service['rows_per_mode']:,} requests per mode    /    12 BTC dates in 2025    /    Source data via Tardis.dev",
        16,
        muted,
    )
    parts.append("</g></svg>")
    (folder / "deadline.svg").write_text("\n".join(parts) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    figure(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results"))
