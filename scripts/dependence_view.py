"""Generate a self-contained, exact-witness explorer for the Tilted midpoint."""

import argparse
import csv
from datetime import date, timedelta
from statistics import fmean
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.joint_certificate import (  # noqa: E402
    DATE,
    K,
    M,
    N,
    bounds,
    certificate,
    inspect,
    require,
    signed_ticks,
)

LABELS = {"minimum": "Minimum", "chronological": "Time order", "maximum": "Maximum"}
TEMPLATE = Path(__file__).with_name("dependence.html")


def dataset(folder):
    losses, laws = certificate(folder)
    ticks, scale = signed_ticks(losses)
    order = sorted(range(N), key=lambda i: (-ticks[i], i))[:M]
    retained = set(order)
    lower, upper, count = bounds(ticks, retained, K)
    require(tuple(laws) == tuple(LABELS), "unexpected constructions")
    data = {}
    for key, rows in laws.items():
        totals = inspect(rows, retained, ticks)
        # Store each distinct row once. Ticket order and multiplicities are
        # preserved because a repeated row must retain its full probability.
        lookup = dict.fromkeys(rows)
        for i, row in enumerate(lookup):
            lookup[row] = i
        gains = [sum(ticks[j] for j in row) for row in lookup]
        data[key] = dict(
            label=LABELS[key],
            rows=list(lookup),
            tickets=[lookup[row] for row in rows],
            means=[100 + gain * 1_000_000 / (K * scale) for gain in gains],
            breaches=totals.breaches,
            probability=totals.breaches / M,
            severity=totals.overrun * 1_000_000 / (K * scale * totals.breaches),
            overrun=totals.overrun * 1_000_000 / (K * M * scale),
        )
    require(
        data["minimum"]["overrun"] == lower * 1_000_000 / (M * scale)
        and data["maximum"]["overrun"] == upper * 1_000_000 / (M * scale),
        "endpoint mismatch",
    )
    return dict(
        date=DATE,
        mean=100 + sum(ticks[i] for i in order) * 1_000_000 / (M * scale),
        values=[x * 1_000_000 for x in losses],
        retained=sorted(retained),
        largest=order[0],
        smallest=order[-1],
        heavy=count,
        positive=sum(ticks[i] > 0 for i in order),
        laws=data,
    )


def comparison(laws):
    """Show exact certificate totals even with scripting disabled."""
    html = []
    columns = ("probability", "severity", "overrun")
    captions = ("Breach probability", "Mean overrun on a breach", "Expected overrun")
    for key, law in laws.items():
        html.append(f'<tr class="{key}"><th scope="row">{law["label"]}</th>')
        for field, caption in zip(columns, captions, strict=True):
            value = law[field]
            share = value / max(r[field] for r in laws.values())
            label = f"{value:.3f}" if field == "severity" else f"{value:.6f}"
            if field == "probability":
                label = f"{value:.2%} <small>{law['breaches']:,} / {M:,}</small>"
            html.append(
                f'<td><span class="mobile">{caption}</span><b>{label}</b>'
                f'<div class="rail" aria-hidden="true"><i style="width:{share:.5%}"></i></div></td>'
            )
        html.append("</tr>")
    return "\n".join(html)


def calendar(folder):
    with (folder.parent / "lower/daily.csv").open(encoding="ascii", newline="") as stream:
        daily = list(csv.DictReader(stream))
    records = []
    require(len(daily) == 76, "incomplete forward calendar")
    for j, row in enumerate(daily):
        day = str(date(2026, 10, 1) + timedelta(days=j))
        require(
            row["date"] == day and row["exact"] == "1" and row["lower"] == row["feasible"],
            "missing sharp bound",
        )
        prices = [float(row[k]) * 1e6 for k in ("lower", "chronological", "upper")]
        require(0 <= prices[0] <= prices[1] <= prices[2] <= 1e6, "invalid loss interval")
        records.append([day, *prices])
    return records


def render(folder):
    data = dataset(folder)
    laws = data["laws"]
    data["days"] = calendar(folder)
    point = data["days"][38]
    require(
        point[0] == DATE
        and all(abs(point[i] - law["overrun"]) < 1e-10 for i, law in enumerate(laws.values(), 1)),
        "midpoint disagrees with forward panel",
    )
    fields = {
        "MEAN": f"{data['mean']:.6f}",
        "LOW": f"{laws['minimum']['overrun']:.6f}",
        "HIGH": f"{laws['maximum']['overrun']:.6f}",
        "ALL_MIN": f"{fmean(x[1] for x in data['days']):.2f}",
        "ALL_MAX": f"{fmean(x[3] for x in data['days']):.2f}",
        "ALL_TIME": f"{fmean(x[2] for x in data['days']):.2f}",
        "HEAVY": str(data["heavy"]),
        "PARTNERS": str(data["heavy"] * (K - 1)),
        "POSITIVE": str(data["positive"]),
        "COMPARISON": comparison(laws),
        "DATA": json.dumps(data, separators=(",", ":"), allow_nan=False),
    }
    page = TEMPLATE.read_text(encoding="utf-8")
    for name, value in fields.items():
        marker = f"@@{name}@@"
        require(marker in page, f"missing field {name}")
        page = page.replace(marker, value)
    require("@@" not in page, "unknown template field")
    return page


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tilt", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(render(args.tilt).encode("utf-8"))
