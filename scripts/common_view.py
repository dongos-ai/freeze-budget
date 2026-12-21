"""Build a self-contained review of the verified common lottery.

python -B -S scripts/common_view.py results common.html
"""

import argparse
from fractions import Fraction
from html import escape
import json
from math import ceil, floor, lcm
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import verify_common as audit  # noqa: E402
from verify_reserve import require  # noqa: E402

TEMPLATE = Path(__file__).with_name("common_view.html")
UNIT = 10**9
TICKS = 10_000


def fixed(x, places):
    """Round nonnegative rationals once, with the same tie rule as the display."""
    require(x >= 0, "negative display value")
    n = int(x * 10**places + Fraction(1, 2))
    return f"{n // 10**places}.{n % 10**places:0{places}d}"


def axis(values):
    """Use a local scale when a zero baseline would hide the crossing."""
    lo, hi = min(values), max(values)
    require(hi > lo >= 0, "indistinct endpoints")
    if hi - lo >= hi / 2:
        lo = Fraction()
    unit = Fraction(1)
    while unit > (hi - lo) / 3:
        unit /= 10
    while unit * 10 <= (hi - lo) / 3:
        unit *= 10
    step = next(j * unit for j in (1, 2, 5, 10) if j * unit * 5 >= hi - lo)
    labels = [i * step for i in range(floor(lo / step), ceil(hi / step) + 1)]
    places = 0
    while (step * 10**places).denominator != 1:
        places += 1
    text = [fixed(x, places) if places else str(int(x)) for x in labels]
    return labels[0], labels[-1], text


def fields(report):
    w, q = report["weight"], report["mix"]
    require(0 < w < 1 and 0 < q < 1, "expected an interior solution")
    minima = [p * UNIT for p in report["minima"]]
    target = report["value"] * UNIT
    require(target > 0, "expected a positive penalty")
    pairs = {
        key: [p["overrun"] * UNIT - m for p, m in zip(law, minima, strict=True)]
        for key, law in report["prices"].items()
        if key in ("original", "cents", "left", "right")
    }
    a, b = pairs["left"], pairs["right"]
    require(pairs["original"][0] == pairs["cents"][1] == 0, "individual witnesses")
    require(all(min(pair) >= 0 for pair in pairs.values()), "below individual minimum")
    # Both endpoints are optimal for the proof-weighted objective because
    # an interior mixture attains its universal lower bound. Every point
    # on the segment therefore stays on the very same supporting line.
    require(all(w * x + (1 - w) * y == target for x, y in (a, b)), "supporting line")
    require(
        a[0] > a[1] and b[0] < b[1]
        and all(q * x + (1 - q) * y == target for x, y in zip(a, b, strict=True))
        and [v * UNIT for v in report["common"]] == [m + target for m in minima],
        "nonmatching crossing",
    )

    low, high, labels = axis(a + b)
    bar_max = max(max(row) for row in pairs.values())
    numbers = [*a, *b, *minima, target, low, high, bar_max]
    scale = lcm(*(v.denominator for v in numbers))

    def ticks(v):
        return str(int(v * scale))

    def ratio(v):
        return [str(v.numerator), str(v.denominator)]

    # Integer strings keep every digit intact through JSON and BigInt.
    data = dict(
        a=list(map(ticks, a)), b=list(map(ticks, b)), minima=list(map(ticks, minima)),
        unit=str(scale), floor=ticks(target), weight=ratio(w), mix=ratio(q),
        low=ticks(low), high=ticks(high), maximum=ticks(bar_max),
    )
    tick = int(q * TICKS + Fraction(1, 2))
    require(0 < tick < TICKS, "crossing outside slider")

    def y(v):
        return fixed(200 * (high - v) / (high - low), 6)

    def summary(name, pair, selected=False):
        costs = [fixed(x + m, 4) for x, m in zip(pair, minima, strict=True)]
        width = fixed(100 * max(pair) / bar_max, 5)
        ids = [' id="costO"', ' id="costC"', ' id="costGap"', ' id="bar"'] if selected else [""] * 4
        return (
            f'<tr><th scope="row">{name}</th>'
            f'<td{ids[0]}>{costs[0]}</td><td{ids[1]}>{costs[1]}</td>'
            f'<td><span{ids[2]}>{fixed(max(pair), 4)}</span>'
            f'<i{ids[3]} style="width:{width}%"></i></td></tr>'
        )

    chart_labels = "".join(
        f'<div class="tick" style="bottom:{100 * i / (len(labels) - 1):.6f}%">'
        f"<span>{label}</span></div>"
        for i, label in enumerate(labels)
    )
    cells = (
        summary("Original best", pairs["original"])
        + summary("Cents best", pairs["cents"])
        + summary("Your mix", [target, target], True)
    )
    return {
        "DATA": json.dumps(data, separators=(",", ":")),
        "DATE": escape(report["date"]),
        "SUPPORT": f"{report['support']:,}",
        "SLOTS": f"{report['companion_slots']:,}",
        "CHANGED": str(report["changed_starts"]),
        "HIGH": str(report["high"]),
        "REPLACED": str(report["replacements"]),
        "K": str(audit.K),
        "GAP": str(audit.GAP),
        "FORCED": " and ".join(map(str, report["forced"])),
        "OPTIMUM": fixed(target, 6),
        "Q": fixed(q * 100, 4),
        "W": fixed(w * 100, 4),
        "Q_FRAC": str(q),
        "W_FRAC": str(w),
        "V_FRAC": str(report["value"]),
        "TICK": str(tick),
        "TICKS": str(TICKS),
        "AXIS": chart_labels,
        "ZOOM": " · local scale" if low else "",
        "X": fixed(1000 * q, 6),
        "Y": y(target),
        "FLOOR": fixed(100 * (target - low) / (high - low), 6),
        "ORIGINAL": f"M0 {y(b[0])} L1000 {y(a[0])}",
        "CENTS": f"M0 {y(b[1])} L1000 {y(a[1])}",
        "LEFT": y(b[1]),
        "RIGHT": y(a[0]),
        "TABLE": cells,
    }


def render(root):
    content = TEMPLATE.read_text(encoding="utf-8")
    for key, text in fields(audit.verify(root)).items():
        marker = f"@@{key}@@"
        require(marker in content, f"missing field {key}")
        content = content.replace(marker, text)
    require("@@" not in content, "unknown template field")
    return content


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(render(args.root).encode("utf-8"))
