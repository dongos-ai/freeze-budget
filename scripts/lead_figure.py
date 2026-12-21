"""Draw the original paired Lead comparison from its signed schedule bounds.

python -B -S -m scripts.lead_figure results benchmark.svg
"""

import argparse
from datetime import date
from fractions import Fraction
from html import escape
from pathlib import Path
from typing import NamedTuple

from scripts import lead_envelope
from verify_reserve import require

INK, GRAY, TEAL, RUST = "#122e32", "#435f60", "#00695e", "#a33920"
MONTH = {10: "Oct", 11: "Nov", 12: "Dec"}


class Row(NamedTuple):
    name: str
    detail: str
    low: Fraction
    high: Fraction
    own: Fraction
    union: Fraction


def _value(item):
    value = Fraction(item["exact"])
    require(float(value * 10**6) == item["millionths"], "inconsistent display units")
    return value


def _rows(report):
    """Keep panel means and daily violation counts on their respective scales."""
    means, examples = [], []
    for symbol in ("BTCUSDT", "ETHUSDT"):
        asset = symbol[:3]
        panel = report[symbol]
        count, dates = panel["below"], panel["dates"]
        require(
            dates == 76
            and 0 < count <= dates
            and count == panel["impossible"] == panel["own_minus_low"]["negative"]
            and panel["above"] == 0,
            "unexpected daily violations",
        )
        low, high, own = (_value(panel[k]["mean"]) for k in ("low", "high", "own"))
        union = _value(panel["sets"]["union"]["delta"]["mean"])
        require(own - low == _value(panel["own_minus_low"]["mean"]), "inconsistent gap")
        means.append(
            Row(f"{asset} mean", f"Own below on {count}/{dates} days", low, high, own, union)
        )
        case = panel["example"]
        d = date.fromisoformat(case["date"])
        require(date(2026, 10, 1) <= d <= date(2026, 12, 15), "example outside the panel")
        examples.append(
            Row(
                f"{asset} · {d.day} {MONTH[d.month]} {d.year}",
                "Largest daily shortfall",
                _value(case["low"]),
                _value(case["high"]),
                _value(case["own"]),
                _value(case["sets"]["union"]["delta"]),
            )
        )
    # The panel examples maximize absolute distance outside the interval.
    # There are no above-range dates, so the larger shortfall wins.
    selected = max(examples, key=lambda r: r.low - r.own)
    for r in means + [selected]:
        require(
            min(r.low, r.own) >= Fraction(-3, 10)
            and r.low < 0 < r.union <= r.high <= Fraction(1, 5)
            and r.own < 0,
            "chart scale, shared bound or ranking changed",
        )
    require(selected.low - selected.own >= Fraction(13, 100), "insufficient annotation space")
    return (*means, selected)


def _fmt(value, places=5, signed=True):
    """Round directly from exact loss units, including plotted coordinates."""
    scale = 10**places
    rounded = round(value * scale)
    sign = "−" if rounded < 0 else "+" if signed and rounded else ""
    whole, fraction = divmod(abs(rounded), scale)
    return f"{sign}{whole}.{fraction:0{places}d}"


def _x(value):
    return _fmt(710 + 1500 * value, 3, signed=False)


def figure(report):
    rows = _rows(report)
    largest = rows[-1]
    desc = " ".join(
        f"{r.name}. {r.detail}. Own {_fmt(r.own)}, all six {_fmt(r.union)}. "
        f"Shared bounds {_fmt(r.low)} to {_fmt(r.high)}."
        for r in rows
    )
    title = "Using the same six experts reverses both mean rankings"
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="416" '
        'viewBox="0 0 1060 416" role="img" aria-labelledby="title desc">',
        f'<title id="title">{title}</title>',
        f'<desc id="desc">Early minus ordinary regret in half-Brier per miss. {escape(desc)}</desc>',
        '<rect width="1060" height="416" fill="#fff"/>',
        '<rect y="283" width="1060" height="93" fill="#fbf5ec"/>',
        '<g font-family="Arial,Helvetica,sans-serif" font-size="19" fill="#122e32">',
    ]

    def text(x, y, value, *, size=19, color=INK, align="start", bold=False):
        out.append(
            f'<text x="{x}" y="{y}" fill="{color}" text-anchor="{align}" '
            f'font-weight="{700 if bold else 400}" font-size="{size}">{escape(value)}</text>'
        )

    def band(x1, x2, y):
        out.append(
            f'<path d="M{x1} {y}H{x2}" stroke="#bfd5cf" stroke-width="16"/>'
            f'<path d="M{x1} {y - 12}v24M{x2} {y - 12}v24" stroke="{GRAY}" stroke-width="3"/>'
        )

    def diamond(x, y):
        out.append(
            f'<path d="M{x} {y - 12}l12 12 -12 12 -12 -12Z" fill="{RUST}" '
            'stroke="white" stroke-width="2"/>'
        )

    def dot(x, y):
        out.append(
            f'<circle cx="{x}" cy="{y}" r="10" fill="{TEAL}" stroke="white" stroke-width="2"/>'
        )

    text(18, 32, title, size=28, bold=True)
    text(1042, 31, "Bybit  /  R49", color=GRAY, align="end", bold=True)
    text(
        18,
        60,
        "Early minus ordinary regret in half-Brier loss per missed forecast. Negative favors early.",
    )
    diamond(30, 88)
    text(51, 95, "Own three experts per clock", color=RUST, bold=True)
    dot(357, 88)
    text(377, 95, "All six experts for both", color=TEAL, bold=True)
    band(655, 703, 88)
    text(719, 95, "Bounds for any shared set", color=GRAY, bold=True)
    out.append('<path d="M16 108H1044M16 283H1044M16 376H1044" stroke="#b7c8c5"/>')
    for i in range(-3, 3):
        x = 710 + i * 150
        style = (
            'stroke="#d6dfdd" stroke-dasharray="4 5"' if i else 'stroke="#738b86" stroke-width="2"'
        )
        out.append(f'<path d="M{x} 109V376" {style}/>')
        text(x, 402, _fmt(Fraction(i, 10), 2) if i else "0", color=GRAY, align="middle", bold=not i)

    for key, r, y in zip(("btc", "eth", "example"), rows, (151, 238, 328), strict=True):
        out.append(f'<g id="{key}">')
        text(18, y - 2, r.name, size=22, bold=True)
        text(18, y + 24, r.detail, size=18, color=RUST)
        if r.own < r.low:
            out.append(
                f'<path d="M{_x(r.own)} {y}H{_x(r.low)}" stroke="{RUST}" '
                'stroke-width="2" stroke-dasharray="5 4"/>'
            )
        band(_x(r.low), _x(r.high), y)
        diamond(_x(r.own), y)
        dot(_x(r.union), y)
        for value, color in ((r.own, RUST), (r.union, TEAL)):
            text(_x(value), y - 17, _fmt(value), size=21, color=color, align="middle", bold=True)
        for bound in (r.low, r.high):
            text(_x(bound), y + 32, _fmt(bound), color=GRAY, align="middle")
        if r is largest:
            middle = (r.low + r.own) / 2
            left = _x(middle - Fraction(82, 1500))
            out.append(f'<rect x="{left}" y="{y - 13}" width="164" height="26" fill="#fbf5ec"/>')
            text(
                _x(middle),
                y + 7,
                _fmt(r.low - r.own, signed=False) + " below",
                color=RUST,
                bold=True,
                align="middle",
            )
        out.append("</g>")
    return "\n".join([*out, "</g></svg>", ""])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--folder", type=Path, help="alternate lead folder with both instruments")
    args = parser.parse_args(argv)
    report = lead_envelope.run(args.root, folder=args.folder)
    args.output.write_bytes(figure(report).encode("utf8"))


if __name__ == "__main__":
    main()
