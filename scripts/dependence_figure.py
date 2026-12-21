"""Visualize the 76 paired Tilted laws without suggesting extrema for incidence."""

import argparse
import csv
from math import fsum
from pathlib import Path

INK = "#122e32"
FINE = "#476262"
RUST = "#a33920"
TEAL = "#00695e"


def figure(root):
    with (root / "daily.csv").open(encoding="utf-8", newline="") as f:
        data = [
            r
            for r in csv.DictReader(f)
            if (r["split"], r["policy"], r["starts"]) == ("tilt", "tilted", "3270")
        ]
    if (
        len(data) != 76
        or len({r["date"] for r in data}) != 76
        or not all(r["feasible"] == "1" for r in data)
    ):
        raise ValueError("requires the complete paired forward study")

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1010" height="406" viewBox="0 0 1010 406" role="img" aria-labelledby="h d">',
        '<title id="h">Fixed marginal probabilities can hide larger overruns</title>',
        '<desc id="d">On all 76 dates, separating starts by loss increases mean overrun and reduces the probability of breaching the limit.</desc>',
        '<rect width="1010" height="406" fill="#fff"/>',
        '<g font-family="Arial, sans-serif">',
    ]

    def label(x, y, s, size=16, color=FINE, align="start", bold=400):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{align}" fill="{color}" font-weight="{bold}">{s}</text>'
        )

    for j, (title, a, b, scale, color, unit) in enumerate(
        [
            ("Expected overrun", "chronological", "separated", 1e6, RUST, "millionths"),
            ("Chance of a breach", "incidence", "separated_incidence", 100, TEAL, "%"),
        ]
    ):
        rows = [(r["date"], float(r[a]) * scale, float(r[b]) * scale) for r in data]
        if not all((y - x) * (1 if j == 0 else -1) > 0 for _, x, y in rows):
            raise ValueError("the direction is no longer unanimous")
        maxval = max(max(x, y) for _, x, y in rows)
        step = next(s for s in (10, 15, 20, 25, 30, 40, 50, 75, 100, 150, 200) if maxval <= 4 * s)
        origin = j * 515
        x0, y0, side = origin + 75, 71, 266
        label(origin + 6, 24, title, 22, INK, bold=700)
        label(origin + 6, 48, "One point per day  ·  Both axes in " + ("percent" if j else unit))
        for i in range(5):
            x, y = x0 + side * i / 4, y0 + side * (1 - i / 4)
            parts.append(f'<path d="M{x} {y0}v{side} M{x0} {y}h{side}" stroke="#d0ded6"/>')
            label(x, y0 + side + 23, i * step, 16, FINE, "middle")
            label(x0 - 10, y + 5, i * step, 16, FINE, "end")
        parts.append(
            f'<path d="M{x0} {y0 + side}l{side} -{side}" stroke="#627376" stroke-width="1.5" stroke-dasharray="4 4"/>'
        )
        parts.append(f'<g transform="translate({origin + 19} {y0 + side / 2}) rotate(-90)">')
        label(0, 0, "Separated by loss", 17, INK, "middle")
        parts.append("</g>")
        label(x0 + side / 2, 391, "Chronological", 17, INK, "middle")
        for day, u, v in rows:
            x, y = x0 + side * u / (4 * step), y0 + side * (1 - v / (4 * step))
            parts.append(
                f'<circle cx="{x:.3f}" cy="{y:.3f}" r="3.5" fill="{color}" fill-opacity=".6" stroke="{color}" stroke-width=".6"><title>{day} · {u:.3f} to {v:.3f}</title></circle>'
            )
        ax = origin + 364
        label(ax, 99, "Mean", 16, INK, bold=700)
        for i, (what, k) in enumerate([("Time order", 1), ("Separated", 2)]):
            y = 136 + i * 78
            mean = fsum(row[k] for row in rows) / len(rows)
            label(ax, y, what)
            label(
                ax,
                y + 28,
                f"{mean:.2f}" + ("%" if j else ""),
                23,
                INK if not i else color,
                bold=700,
            )
        label(ax, 296, f"{len(rows)} of {len(rows)}", 19, color, bold=700)
        label(ax, 320, "lower" if j else "higher", 18, color)
    parts.append('<path d="M499 6V396" stroke="#c7d6d0"/></g></svg>')
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path("results/dependence"))
    folder = parser.parse_args().root
    (folder / "figure.svg").write_text(figure(folder), encoding="utf-8", newline="\n")
