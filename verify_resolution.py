"""Verify the finite-resolution outage lotteries, using only archived evidence.

First check the original schedules and universal prices. For each of eight
nontrivial dates check the additional certificates, with the stronger
October 4 price. All other dates repeat the original exact construction.
"""

import argparse
from collections import Counter
import csv
from fractions import Fraction
import gzip
import json
from math import ceil
from pathlib import Path

from scripts.resolution_check import audit
from scripts.width_limit import check_translations, extend
import verify_breach as original
import verify_fractional as fractional
import verify_sharp_four as fourth
from verify_placement import ROOT, tapes
from verify_reserve import records, require


M, K, MAXIMUM = 3270, 9, 32


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "repeated field")
    return result


def load(path):
    with gzip.open(path, "rb") as f:
        raw = f.read(64_000_001)
    require(len(raw) <= 64_000_000, "oversized table packet")
    result = json.loads(raw, object_pairs_hook=unique)
    require(type(result) is dict, "expected mapping by date")
    return result


def base_tickets(rows, day):
    base = Counter()
    for j in range(M):
        row = next(rows, ())
        require(len(row) == K + 2 and row[:2] == [day, str(j)], "original table order")
        base[tuple(map(int, row[2:]))] += 1
    return base


def table(base, entries, width):
    """Resolve an audited table into its distinct rows. Repetitions stay compressed."""
    if type(width) is not int or not 1 <= width <= MAXIMUM:
        raise ValueError("invalid width")
    if not entries:
        return Counter({r: w * width for r, w in base.items()})
    # Propagate the number of copies backwards. This also handles shared subtrees.
    copies = Counter({width: 1})
    law = Counter()
    for q in range(width, 1, -1):
        if not copies[q]:
            continue
        item = entries[q - 2]
        for part in item["parts"]:
            copies[part] += copies[q]
        for w, *row in item["rows"]:
            law[tuple(row)] += copies[q] * w
    if copies[1]:
        for r, w in base.items():
            law[r] += copies[1] * w
    return law


def summarize(days):
    """Distinguish one exact width, a common cap and date-specific widths under a cap."""
    columns = []
    previous = {}
    best = {}
    common = None
    for q in range(1, MAXIMUM + 1):
        values, gaps, worse, better = {}, [], [], []
        for day, info in days.items():
            count = info["breaches"][q - 1]
            lower_count = ceil(Fraction(info["lower"]) * q)
            if count != lower_count:
                gaps.append(day)
            rate = values[day] = Fraction(count, q)
            if previous and rate > previous[day]:
                worse.append(day)
            if previous and rate < previous[day]:
                better.append(day)
            best[day] = min(best.get(day, (rate, q)), (rate, q))
        total = sum(values.values())
        common = min(common or (total, q), (total, q))
        scale = M * len(days)
        columns.append(
            dict(
                q=q,
                tickets=M * q,
                breaches=int(total * q),
                mean=str(total / scale),
                better=better,
                worse=worse,
                gaps=gaps,
                best_common_q=common[1],
                common_cap=str(common[0] / scale),
                daily_cap=str(sum(r for r, _ in best.values()) / scale),
            )
        )
        previous = values
    return dict(
        days=days,
        widths=columns,
        direct=sum(len(x["direct"]) for x in days.values()),
        cases=len(days) * MAXIMUM,
        exact=len(days) * MAXIMUM - sum(len(x["gaps"]) for x in columns),
    )


def record_widths(counts):
    """Exactly the widths whose integer lower counts require a fresh witness."""
    require(bool(counts), "empty count sequence")
    best = Fraction(counts[0])
    result = []
    for q, count in enumerate(counts[1:], 2):
        ratio = Fraction(count, q)
        if ratio < best:
            result.append(q)
            best = ratio
    return result


def check_release(report):
    """The saved study claims every lower count was met with no redundant direct entries."""
    require(report["exact"] == report["cases"] == 2432, "incomplete integer closure")
    for day, info in report["days"].items():
        require(record_widths(info["breaches"]) == info["direct"], day + " record widths")
    require(report["direct"] == 34, "unexpected number of direct constructions")
    fixed = report["widths"]
    rates = [Fraction(row["mean"]) for row in fixed]
    require(
        sum(len(row["worse"]) for row in fixed) == 110
        and sum(len(row["better"]) for row in fixed) == 116
        and sum(x < y for x, y in zip(rates, rates[1:])) == 13
        and rates.count(min(rates)) == 1
        and fixed[-1]["best_common_q"] == 27,
        "changed width comparison",
    )

    check_translations(report["days"])


def check(root, packet, select=None, *, october_width=None):
    """Return the finite summary, and optionally one certificate or an October 4 extension."""
    require(select is None or october_width is None, "ambiguous selection")
    data = load(packet)
    first = original.verify(root)
    days = [r["date"] for r in first]
    open_dates = {r["date"] for r in first if r["exact"] == "0"}
    require(len(days) == 76 and set(data) == open_dates and len(data) == 8, "wrong date set")
    prices = list(records(root / "fractional/daily.csv"))
    require([r["date"] for r in prices] == [d for d in days if d in data], "price calendar")
    prices = {r["date"]: r for r in prices}
    sharp = Fraction(fourth.verify(root)["b"])
    witness = fourth.packet(root / "fractional/sharp_four.json.gz")
    require(witness["scale"] == sharp.denominator, "unverified October 4 minimum length")
    _, paths = tapes(root / "placement/tilt.npz", days)
    report = {}
    selected = None
    with gzip.open(root / "breach/tickets.csv.gz", "rt", encoding="ascii", newline="") as f:
        rows = csv.reader(f, strict=True)
        require(tuple(next(rows)) == original.COLUMNS, "calendar schema")
        for row, path in zip(first, paths, strict=True):
            day = row["date"]
            ticks, unit = fractional.signed(path)
            base = base_tickets(rows, day)
            lower = Fraction(row["lower"])
            if day in data:
                extra = prices[day]
                stronger = fractional.price_bound(
                    ticks, unit, Fraction(row["price"]), Fraction(extra["cutoff"])
                )
                require(lower < stronger == Fraction(extra["lower"]), "fractional price")
                lower = sharp if day == fourth.DAY else stronger
                require(lower >= stronger, "lost price tightness")
                entries = data[day]
                counts = audit(ticks, base, lower, entries, MAXIMUM)
            else:
                entries = []
                require(lower == int(row["breaches"]), "unproved repeated optimum")
                counts = [q * int(lower) for q in range(1, MAXIMUM + 1)]
            require(counts[0] == int(row["breaches"]), "original count")
            report[day] = dict(
                lower=str(lower),
                breaches=counts,
                direct=[r["q"] for r in entries if r["rows"]],
            )
            if day == fourth.DAY:
                witness_rows = {tuple(t): w for w, *t in witness["rows"]}
                # A minimum list, the next width, and a separate arbitrary width.
                # Compare JSON encodings so bools and floats cannot stand in for counts.
                reference = json.loads(
                    (root / "resolution/extended.json").read_bytes(), object_pairs_hook=unique
                )
                examples = (sharp.denominator, sharp.denominator + 1, 1_000_000_007)
                require(set(reference) == {str(w) for w in examples}, "extension example set")
                for width in dict.fromkeys((*examples, october_width)):
                    if width is None:
                        continue
                    enlarged, result = extend(
                        ticks,
                        width,
                        sharp,
                        witness_rows,
                        lambda r: table(base, entries, r),
                        maximum=MAXIMUM,
                    )
                    if width in examples:
                        require(
                            json.dumps(result, sort_keys=True)
                            == json.dumps(reference[str(width)], sort_keys=True),
                            f"changed extended table at width {width}",
                        )
                    if width == october_width:
                        selected = enlarged, result
            if select and select[0] == day:
                q = select[1]
                selected = table(base, entries, q)
                require(sum(selected.values()) == M * q, "export mass")
                require(
                    sum(w for t, w in selected.items() if sum(ticks[i] for i in t) > 0)
                    == counts[q - 1],
                    "export breach count",
                )
                degrees = Counter()
                for t, weight in selected.items():
                    for i in t:
                        degrees[i] += weight
                require(degrees == {i: K * q for i in ticks}, "export marginals")
        require(next(rows, None) is None, "trailing calendar")
    require((select is None and october_width is None) or selected, "unknown date")
    return summarize(report), selected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", nargs="?", type=Path, default=ROOT)
    p.add_argument("--packet", type=Path)
    p.add_argument("--json", action="store_true")
    p.add_argument("--date")
    p.add_argument("--q", type=int, choices=range(1, MAXIMUM + 1))
    p.add_argument(
        "--october-four",
        type=int,
        metavar="WIDTH",
        help="price a positive width on October 4. Certify a join or report a feasible upper bound",
    )
    p.add_argument("--write", type=Path, help="write one checked table to a new weighted CSV")
    args = p.parse_args()
    selected = (args.date, args.q, args.write)
    if args.october_four is not None:
        if args.october_four < 1 or args.date is not None or args.q is not None or args.packet:
            p.error("--october-four needs a positive width without --date, --q or --packet")
    elif any(selected) and not all(selected):
        p.error("use --date, --q and --write together")
    folder = args.root / "resolution"
    report, table_rows = check(
        args.root,
        args.packet or folder / "tables.json.gz",
        selected[:2] if all(selected) else None,
        october_width=args.october_four,
    )
    if not args.packet:
        check_release(report)
        saved = json.loads((folder / "report.json").read_bytes(), object_pairs_hook=unique)
        require(
            json.dumps(saved, sort_keys=True) == json.dumps(report, sort_keys=True),
            "published resolution summary differs",
        )
    if args.october_four is not None:
        table_rows, receipt = table_rows
    if args.write:
        with args.write.open("x", newline="", encoding="ascii") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["count", *(f"start_{i}" for i in range(K))])
            for t in sorted(table_rows):
                writer.writerow([table_rows[t], *t])
    if args.october_four is not None:
        print(json.dumps(receipt, indent=2))
        return
    if args.json:
        print(json.dumps(report, indent=2))
        return
    print(
        f"{report['exact']:,} of {report['cases']:,} cases match their integer lower count. "
        f"{report['direct']} new direct tables."
    )
    if not args.packet:
        print(
            "The 13 mean rises and 18 falls recur after every common attaining width. "
            "22 daily ties become rises."
        )
    print("Width   Rows/date    Total breaches   Mean breach probability    Cases above bound")
    for row in report["widths"]:
        print(
            f"{row['q']:>5}  {row['tickets']:>9,}  {row['breaches']:>16,}  "
            f"{float(Fraction(row['mean'])):>20.8%}  {len(row['gaps']):>12}"
        )


if __name__ == "__main__":
    main()
