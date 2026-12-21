"""Build the historical risk comparison and its optional later bounds display."""

import argparse
import csv
from datetime import date, timedelta
from fractions import Fraction
import json
from math import ceil, floor, isfinite
from pathlib import Path
from statistics import fmean
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.frontier_plot import figure as frontier_figure, paths  # noqa: E402
import verify_reweight  # noqa: E402
from verify_sharp_four import DAY as FOURTH  # noqa: E402

M = 3270
DAY = "2026-11-08"
BASE = date(2026, 10, 1)


def check(ok, what):
    if not ok:
        raise ValueError(what)


def read(path):
    with path.open(newline="", encoding="ascii") as f:
        return list(csv.DictReader(f))


def dataset(root):
    laws = read(root / "breach/daily.csv")
    overrun = read(root / "lower/daily.csv")
    days = []
    check(len(laws) == len(overrun) == 76, "expected the 76 paired dates")
    for i, (r, alt) in enumerate(zip(laws, overrun, strict=True)):
        day = (BASE + timedelta(i)).isoformat()
        check(day == r["date"] == alt["date"], "non-aligned days")
        lo = Fraction(r["lower"])
        count = int(r["breaches"])
        ref = int(alt["breaches"])
        forced = int(r["forced"])
        peak = int(r["occupancy"])
        check(
            0 <= peak <= min(5, forced)
            and bool(peak) == bool(forced)
            and max(forced, 9 * peak) <= lo
            and count <= int(r["chronological"]) <= M,
            "inconsistent forced count or chronology",
        )
        charge = float(r["overrun"])
        other = float(alt["lower"])
        check(
            0 <= lo <= count <= ref <= M
            and count == ceil(lo) == int(r["discrete_lower"])
            and r["discrete_exact"] == "1"
            and int(r["exact"]) == int(count == lo)
            and r["min_overrun"] == str(ref),
            "bad frequency endpoint",
        )
        check(
            alt["exact"] == "1"
            and alt["lower"] == alt["feasible"]
            and 0 <= other <= charge <= float(alt["upper"])
            and isfinite(charge)
            and (other > 0) == (ref > 0)
            and (charge > 0) == (count > 0),
            "bad overrun totals",
        )
        if count:
            check(abs(float(r["conditional"]) * count / M - charge) < 1e-15, "conditional severity")
        else:
            check(r["conditional"] == "", "no observed breach")
        days.append(
            dict(
                date=day,
                lo=float(lo),
                count=count,
                sum=charge * 1e6,
                refCount=ref,
                refSum=other * 1e6,
                exact=lo == count,
                forced=forced,
                occupancy=peak,
            )
        )
    check(sum(x["exact"] for x in days) == 68 and days[38]["date"] == DAY, "unexpected sharp dates")
    finer = read(root / "fractional/daily.csv")
    open_dates = [
        (day, Fraction(r["lower"])) for day, r in zip(days, laws, strict=True) if not day["exact"]
    ]
    for (day, original_lower), row in zip(open_dates, finer, strict=True):
        scale = int(row["scale"])
        upper = Fraction(row["upper"])
        lower = Fraction(row["lower"])
        severity = Fraction(row["conditional"])
        overrun = Fraction(row["overrun"])
        check(
            day["date"] == row["date"]
            and scale > 0
            and (upper * scale).denominator == 1
            and original_lower < lower < upper < day["count"]
            and upper * severity == M * overrun
            and 0 < overrun <= severity <= 1,
            "weighted witness, date or units",
        )
        day["weighted"] = dict(
            numerator=int(upper * scale),
            denominator=M * scale,
            # Percent units, rounded outward with exact arithmetic.
            low=(lower * 10**9 // M) / 10**7,
            high=ceil(upper * 10**9 / M) / 10**7,
            severity=float(severity) * 1e6,
            cost=float(overrun) * 1e6,
        )
    return dict(days=days, curves=paths(root, days))


def percent(p, rounding):
    """Format an exact probability without rounding through binary64."""
    whole, part = divmod(rounding(p * 10**17), 10**15)
    return f"{whole}.{part:015d}%"


def overlay(days, earlier, report):
    """Join verified later laws without changing the first search or its figures.

    verify_reweight replays the Oct 4 lottery. Its matching lower bound comes
    from verify_sharp_four, run separately in the release checks.
    """
    dates = [d["date"] for d in days if not d["exact"]]
    check(
        len(dates) == 8
        and dates == [r["date"] for r in earlier]
        and FOURTH in dates
        and set(report["days"]) == set(dates) - {FOURTH},
        "updated dates differ from the first weighted search",
    )
    laws = {}
    low = high = sum(d["count"] for d in days if d["exact"])
    for first in earlier:
        day = first["date"]
        exact = day == FOURTH
        row = report["sharp_four"] if exact else report["days"][day]
        a, z = Fraction(first["lower"]), Fraction(first["upper"])
        b = Fraction(row["b"])
        lo = b if exact else Fraction(row["lower"])
        check(
            a <= lo <= b < z and (exact or (a == lo < b and z == Fraction(row["old_upper"]))),
            "expected an exact October 4 result and seven tighter intervals",
        )
        p = b / M
        severity = Fraction(row["conditional"])
        cost = Fraction(row["overrun"])
        copies = row["replicas"]
        breaching = p * copies
        check(
            p == Fraction(row["probability"])
            and 0 < cost == p * severity
            and breaching.denominator == 1
            and 0 < row["rows"] <= copies,
            "updated probability, weight or loss units",
        )
        laws[day] = dict(
            exact=exact,
            lower=str(lo),
            upper=str(b),
            lowPct=percent(lo / M, floor),
            highPct=percent(p, round if exact else ceil),
            # Subtract the exact endpoints first. Even a rounded reduction
            # of 100% must never turn a narrow interval into an exact result.
            remainingPct=float(100 * (b - lo) / (z - a)),
            # The Oct 4 denominator exceeds even the signed 64-bit range.
            breaching=f"{int(breaching):,}",
            copies=f"{copies:,}",
            rows=row["rows"],
            severity=float(severity * 10**6),
            cost=float(cost * 10**6),
        )
        low += lo
        high += b
    low, high = low / (M * len(days)), high / (M * len(days))
    check(
        low == Fraction(report["lower"]) and high == Fraction(report["upper"]),
        "updated equal-date mean",
    )
    return dict(laws=laws, lowPct=percent(low, floor), highPct=percent(high, ceil))


def figure(data):
    """One dot per breach. Both lotteries have the same 3,270-ticket base."""
    r = data["days"][38]
    check(r["date"] == DAY and r["count"] == 18 and r["refCount"] == 99, "unexpected focal date")
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 366" role="img" aria-labelledby="title desc">',
        '<title id="title">Trading frequency for severity on November 8</title>',
        '<desc id="desc">For the same 3,270 tickets per lottery, one construction has 99 breaches. The other has 18 but its mean overrun when breached is more than six times higher.</desc>',
        '<rect width="1000" height="366" fill="#fff"/>',
        '<g font-family="Arial,Helvetica,sans-serif" fill="#152f31">',
    ]

    def label(x, y, value, *, size=18, bold=False, color="#152f31", anchor="start"):
        out.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{700 if bold else 400}" text-anchor="{anchor}">{value}</text>'
        )

    label(12, 30, "How often?", size=24, bold=True)
    label(12, 58, "One dot per breach in 3,270 tickets", color="#3e5d60")
    label(470, 30, "How much when it happens?", size=24, bold=True)
    label(470, 58, "Mean overrun when breached, in millionths", color="#3e5d60")
    for i in range(4):
        x = 470 + 120 * i
        out.append(f'<path d="M{x} 95V289" fill="none" stroke="#b8ccc4"/>')
        label(x, 316, f"{i * 1000:,}", size=17, anchor="middle", color="#3e5d60")
    for y, name, count, cost, color in (
        (116, "Smallest mean overrun", r["refCount"], r["refSum"], "#00695e"),
        (224, "Fewest breaches", r["count"], r["sum"], "#a33920"),
    ):
        label(12, y - 17, name, bold=True, color=color, size=20)
        label(410, y - 17, str(count), bold=True, color=color, anchor="end", size=21)
        for i in range(count):
            out.append(
                f'<circle cx="{18 + 12 * (i % 33)}" cy="{y + 3 + 15 * (i // 33)}" r="4.6" fill="{color}"/>'
            )
        severity = cost * M / count
        out.append(
            f'<rect x="470" y="{y - 7}" width="{severity * 0.12:.4f}" height="36" fill="{color}"/>'
        )
        label(
            482 + round(severity * 0.12),
            y + 18,
            f"{severity:,.2f}",
            bold=True,
            color=color,
            size=21,
        )
    label(12, 351, "8 November 2026", size=17, bold=True)
    label(
        985,
        351,
        "Same start probabilities   ·   Tilted at 1.10×   ·   Nine stalls",
        anchor="end",
        size=17,
        color="#3e5d60",
    )
    return "\n".join([*out, "</g></svg>", ""])


def weighted_figure(data, bounds):
    """Compare provable savings in 3,270-ticket units on all eight open dates."""
    days = [d for d in data["days"] if "weighted" in d]
    check(len(days) == len(bounds) == 8, "expected eight dates")
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 358" role="img" aria-labelledby="title desc">',
        '<title id="title">Unequal weights improve every remaining date</title>',
        '<desc id="desc">The bar is an attainable reduction in breaches per 3,270 schedules. The last column bounds any additional reduction.</desc>',
        '<rect width="1000" height="358" fill="white"/>',
        '<g font-family="Arial,sans-serif" font-size="19" fill="#122e32">',
    ]

    def label(x, y, value, align="end", color="#122e32", bold=False):
        out.append(
            f'<text x="{x}" y="{y}" fill="{color}" text-anchor="{align}" '
            f'font-weight="{700 if bold else 400}">{value}</text>'
        )

    def bar(x, y, w, h, fill):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')

    for x, t in (
        (85, "Date"),
        (178, "Equal"),
        (320, "Weighted"),
        (849, "Reduction"),
        (989, "Gap ≤"),
    ):
        label(x, 23, t, bold=True)
    label(355, 23, "Breaches avoided per 3,270", "start", bold=True)
    bar(13, 36, 974, 1, "#a8bdba")
    for i in range(4):
        bar(15, 41 + i * 70, 974, 35, "#f0f6f4")
    for j in range(5):
        x = 355 + 95 * j
        bar(x, 40, 1, 280, "#b7ceca")
        label(x, 348, format(j / 5, "g"), "middle", "#456061")
    for i, (d, r) in enumerate(zip(days, bounds, strict=True)):
        low, high = Fraction(r["lower"]), Fraction(r["upper"])
        check(r["date"] == d["date"] and low <= high < d["count"], "weighted intervals")
        gained = d["count"] - high
        check(gained <= Fraction(4, 5), "reduction axis")
        y = 65 + 35 * i
        label(85, y, d["date"][5:])
        label(178, y, d["count"])
        label(320, y, str(high), color="#00695e", bold=True)
        bar(355, y - 14, f"{float(475 * gained):.4f}", 14, "#00695e")
        label(849, y, f"{float(gained):.5f}", color="#00695e", bold=True)
        label(989, y, f"{ceil((high - low) * 100000) / 100000:.5f}", color="#9e331d")
    return "\n".join([*out, "</g></svg>", ""])


def render(data):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    check(template.count("__DATA__") == 1, "one expected payload")
    return template.replace("__DATA__", json.dumps(data, allow_nan=False, separators=(",", ":")))


def published(root):
    """Build the complete browser dataset including the later price certificates."""
    data = dataset(root)
    first = read(root / "fractional/daily.csv")
    data["latest"] = overlay(data["days"], first, verify_reweight.verify(root))
    return data, first


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root",
        type=Path,
        help="results directory containing lower, breach, fractional and frontier",
    )
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data, first = published(args.root)
    (args.root / "breach/figure.svg").write_bytes(figure(data).encode("utf8"))
    svg = weighted_figure(data, first)
    (args.root / "fractional/figure.svg").write_bytes(svg.encode("utf8"))
    (args.root / "frontier/figure.svg").write_bytes(frontier_figure(data).encode("utf8"))
    args.output.write_bytes(render(data).encode("utf8"))
    for k in ("count", "refCount"):
        print(k, f"{fmean(x[k] for x in data['days']) / M:.6%}")


if __name__ == "__main__":
    main()
