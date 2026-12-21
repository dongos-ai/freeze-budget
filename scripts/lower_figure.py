"""Render the certified ranges of expected overrun on the forward Tilted panel."""

import argparse
import csv
from datetime import date, timedelta
from html import escape
from math import fsum, isfinite
from pathlib import Path

INK, FINE = "#122e32", "#476262"
RUST, TEAL = "#a33920", "#00695e"
RULE, STEM = "#d6e2dd", "#94ada9"
FIRST, DAYS = date(2026, 10, 1), 76
MONTH = {10: "Oct", 11: "Nov", 12: "Dec"}


def read(root):
    with (root / "daily.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    days = [FIRST + timedelta(days=k) for k in range(DAYS)]
    if [r["date"] for r in rows] != [d.isoformat() for d in days]:
        raise ValueError("expected the complete ordered forward calendar")
    points = []
    for r in rows:
        values = tuple(float(r[k]) for k in ("lower", "chronological", "upper"))
        lo, mid, hi = values
        if r["exact"] != "1" or float(r["feasible"]) != lo:
            raise ValueError("each date requires a matching lower certificate")
        if not all(map(isfinite, values)) or not 0 <= lo <= mid <= hi <= 1:
            raise ValueError("invalid interval or chronological value")
        points.append(tuple(v * 1e6 for v in values))
    return days, points


def figure(root):
    days, points = read(root)
    means = [fsum(col) / DAYS for col in zip(*points, strict=True)]
    widths = [hi - lo for lo, _, hi in points]
    narrow = widths.index(min(widths))
    wide = widths.index(max(widths))
    peak = max(row[2] for row in points)
    step = next((v for v in (10, 20, 30, 40, 50, 75, 100, 150, 200) if peak <= 4.25 * v), None)
    if step is None:
        raise ValueError("results exceed the supported plotting range")
    left, right, top, bottom = 58, 784, 78, 328
    pitch = (right - left) / (DAYS - 1)

    def x(k):
        return left + k * pitch

    def y(value):
        return bottom - (bottom - top) * value / (4.25 * step)

    def day(k):
        return f"{days[k].day} {MONTH[days[k].month]}"

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="420" '
        'viewBox="0 0 1060 420" role="img" aria-labelledby="title desc">',
        '<title id="title">Expected overrun at fixed start probabilities</title>',
        '<desc id="desc">Daily results for Tilted at the 1.10 inclusion ceiling. '
        "Each vertical line connects the sharp minimum and maximum on one historical "
        "date. A dot marks the chronological lottery. Across 76 dates the respective "
        f"means for minimum, chronological and maximum are {means[0]:.2f}, {means[1]:.2f} "
        f"and {means[2]:.2f} millionths of half-Brier per missed forecast.</desc>",
        '<rect width="1060" height="420" fill="#fff"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def label(px, py, text, size=18, color=FINE, anchor="start", bold=False):
        weight = 700 if bold else 400
        parts.append(
            f'<text x="{px:.2f}" y="{py:.2f}" text-anchor="{anchor}" '
            f'font-size="{size}" font-weight="{weight}" fill="{color}">'
            f"{escape(str(text))}</text>"
        )

    def cap(px, py, color, half=3.6):
        parts.append(
            f'<path d="M{px - half:.2f} {py:.2f}h{2 * half:.2f}" '
            f'stroke="{color}" stroke-width="2.65"/>'
        )

    def dot(px, py, radius=2.7):
        parts.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{radius}" fill="{INK}"/>')

    label(18, 32, "Expected overrun at fixed start probabilities", 27, INK, bold=True)
    label(1042, 31, "Tilted  ·  1.10× ceiling  ·  9 stalls  ·  2026", 19, TEAL, "end", True)
    label(
        18,
        59,
        "Overrun = max(0, loss increase vs Average − 100), in millionths of half-Brier per missed forecast.",
    )
    for k in sorted({narrow, wide}):
        parts.append(
            f'<rect x="{x(k) - pitch / 2:.2f}" y="{top}" width="{pitch:.2f}" '
            f'height="{bottom - top + 8}" fill="#e0ece7"/>'
        )
    for j in range(5):
        level = j * step
        parts.append(
            f'<path d="M{left - 7} {y(level):.2f}H{right + 7}" stroke="{RULE}" '
            'stroke-width="1.35"/>'
        )
        label(left - 15, y(level) + 6, level, 17, FINE, "end")

    for k, (lo, mid, hi) in enumerate(points):
        parts.append(
            f'<g id="d{days[k]}"><title>{days[k]} · minimum {lo:.4f} · chronological '
            f"{mid:.4f} · maximum {hi:.4f}</title>"
        )
        parts.append(
            f'<path d="M{x(k):.2f} {y(lo):.2f}V{y(hi):.2f}" stroke="{STEM}" stroke-width="2.6"/>'
        )
        cap(x(k), y(hi), RUST)
        cap(x(k), y(lo), TEAL)
        dot(x(k), y(mid))
        parts.append("</g>")
        if days[k].day in (1, 15):
            label(x(k), 358, day(k), 17, FINE, "middle")
    if wide == narrow + 1 and days[wide].month == days[narrow].month:
        special = f"{days[narrow].day}–{day(wide)}"
        label((x(wide) + x(narrow)) / 2, 358, special, 16, TEAL, "middle", True)

    parts.append(f'<path d="M821 79V357" stroke="{RULE}" stroke-width="1.5"/>')
    label(846, 100, "Mean of 76 dates", 20, INK, bold=True)
    for j, name, color, line in (
        (2, "Sharp maximum", RUST, 139),
        (1, "Chronological", INK, 220),
        (0, "Sharp minimum", TEAL, 301),
    ):
        if j == 1:
            dot(854, line - 6, 4.8)
        else:
            cap(854, line - 6, color, half=8)
        label(874, line, name, 18, color, bold=True)
        label(874, line + 35, f"{means[j]:.2f}", 32, color, bold=True)

    parts.append(f'<path d="M18 376H1042" stroke="{RULE}" stroke-width="1.5"/>')
    for px, k, which in ((265, narrow, "Narrowest"), (795, wide, "Widest")):
        lo, _, hi = points[k]
        parts.append(
            f'<text x="{px}" y="405" font-size="19" font-weight="700" fill="{INK}" '
            f'text-anchor="middle">{which} range on {day(k)}'
            f'<tspan dx="16" fill="{TEAL}">{lo:.2f}–{hi:.2f}</tspan></text>'
        )
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path("results/lower"))
    folder = parser.parse_args().root
    (folder / "figure.svg").write_text(figure(folder), encoding="utf-8", newline="\n")
