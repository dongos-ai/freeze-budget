"""Regenerate the headline vector figure directly from the study tables."""

import csv
import json
import sys
from pathlib import Path


def figure(folder):
    data = json.loads((folder / "summary.json").read_text())
    stats = data["effects"]
    with (folder / "daily.csv").open() as f:
        by_day = {}
        for r in csv.DictReader(f):
            if r["day"] != "2026-09-01":
                by_day.setdefault(r["day"], {})[r["policy"]] = float(r["regret"])
    d = [v["average"] - v["guard"] for v in by_day.values()]
    ink = "#122b36"
    sub = "#476273"
    good = "#006d64"
    bad = "#af3c18"
    grid = "#d5e1df"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="536" viewBox="0 0 1080 536" role="img">',
        "<title>Effect of a fallback calibrated for one percent missed updates</title>",
        '<rect width="1080" height="536" fill="#f8fbfa"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def label(x, y, t, size=17, c=ink, b=False, anchor="start"):
        parts.append(
            f'<text x="{x}" y="{y}" fill="{c}" font-size="{size}" font-weight="{700 if b else 400}" text-anchor="{anchor}">{t}</text>'
        )

    def line(x, y, x2, y2, c=grid, w=1):
        parts.append(f'<path d="M{x} {y} L{x2} {y2}" stroke="{c}" stroke-width="{w}"/>')

    label(
        42,
        40,
        "01   /   DERIBIT BTC-PERPETUAL     +     SIMULATED PUBLICATION STALLS",
        15,
        good,
        True,
    )
    label(42, 86, "A fallback trained for 1% misses loses its edge at 5%", 34, ink, True)
    label(
        42,
        119,
        "Reduction in worst regret per missed decision. Positive values favor the robust blend.",
        20,
        sub,
    )
    label(42, 167, "Miss rate", 16, sub, True)
    label(882, 167, "Mean difference", 16, sub, True)

    def pos(x):
        return 300 + 8400 * x

    for tick in [-0.01, 0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06]:
        xx = pos(tick)
        label(xx, 168, f"{tick:.2f}" if tick else "0", 15, sub, anchor="middle")
        line(xx, 181, xx, 335, sub if tick == 0 else grid, 2 if tick == 0 else 1)
    for i, (name, key) in enumerate(
        [("0.1%", "regret_43"), ("1.0%", "primary"), ("5.0%", "regret_2160")]
    ):
        y = 205 + i * 53
        st = stats[key]
        c = good if st["mean"] > 0 else bad
        label(42, y + 7, name, 23, ink, True)
        line(pos(st["lo"]), y, pos(st["hi"]), y, c, 4)
        for v in [st["lo"], st["hi"]]:
            line(pos(v), y - 7, pos(v), y + 7, c, 2)
        parts.append(f'<circle cx="{pos(st["mean"])}" cy="{y}" r="8" fill="{c}"/>')
        label(883, y + 8, f"{st['mean']:+.5f}", 23, c, True)
    line(42, 356, 1038, 356)
    label(42, 392, "At 1% on each date", 19, ink, True)
    label(42, 418, f"{sum(v > 0 for v in d)} of {len(d)} improved", 17, sub)
    line(290, 429, 1030, 429, sub)
    for j, v in enumerate(d):
        x = 290 + 23 * j
        line(x, 429, x, 429 - 1580 * v, good if v > 0 else bad, 13)
    label(280, 467, "Jan 2024", 14, sub)
    label(1027, 467, "Aug 2026", 14, sub, anchor="end")
    label(
        42,
        508,
        "95% moving-block intervals  /  32 first-of-month dates  /  Rate sensitivity is exploratory  /  Data via Tardis.dev",
        16,
        sub,
    )
    (folder / "figure.svg").write_text(
        "\n".join([*parts, "</g></svg>"]) + "\n", encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    figure(Path(sys.argv[1]))
