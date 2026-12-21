"""Check seven weighted breach lotteries against the retained binary64 tapes.

Only feasibility and achieved losses are audited here. verify_fractional
checks the original eight lower prices and attained schedules. Run
verify_breach.py for the inherited 68 exact dates and verify_sharp_four.py
for the matching October 4 price. We rescore that primal witness here.

Daily b, lower and old_upper are in units of 3,270 times probability.
Panel endpoints are probabilities. *_pct fields are outward-rounded
percentages. All loss figures are half-Brier units per missed forecast.
"""

import argparse
from datetime import timedelta
from fractions import Fraction
import gzip
from itertools import pairwise
import json
from math import ceil, floor
from pathlib import Path

import verify_fractional as prior
import verify_sharp_four as sharp
from verify_reserve import require

ROOT = prior.ROOT
SHARP_B = Fraction(115502051653061281, 5279462573028040)


def read(path):
    """Read ASCII receipts without silently discarding repeated fields."""

    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "duplicate packet key")
        return result

    with gzip.open(path, "rb") as stream:
        raw = stream.read(32_000_001)
    require(len(raw) <= 32_000_000, "oversized reweight packet")
    result = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
    require(type(result) is dict, "expected dates keyed by day")
    return result


def audit_day(row, data, ticks, unit):
    """Score the entire law, including any safe tickets in its residual mass."""
    day = row["date"]
    require(type(data) is dict and set(data) == {"scale", "b", "rows"}, day + " fields")
    d, rows = data["scale"], data["rows"]
    require(type(d) is int and d > 0, day + " scale")
    require(type(rows) is list and 0 < len(rows) <= prior.M * d, day + " row count")
    require(len(ticks) == prior.M and unit > 0, day + " loss grid")
    degrees = dict.fromkeys(ticks, 0)
    total = bad = over = 0
    previous = []
    for ticket in rows:
        require(
            type(ticket) is list
            and len(ticket) == prior.K + 1
            and all(type(x) is int for x in ticket),
            day + " ticket schema",
        )
        mass, *ids = ticket
        require(mass > 0, day + " nonpositive mass")
        require(previous < ids, day + " duplicate or unordered IDs")
        require(all(i in ticks for i in ids), day + " unretained start")
        require(all(b - a >= prior.GAP for a, b in pairwise(ids)), day + " spacing")
        previous = ids
        for i in ids:
            degrees[i] += mass
        cost = sum(ticks[i] for i in ids)
        total += mass
        if cost > 0:
            bad += mass
            over += mass * cost
    require(total == prior.M * d, day + " total mass")
    require(all(x == prior.K * d for x in degrees.values()), day + " start marginals")
    b = Fraction(bad, d)
    require(str(b) == data["b"], day + " incorrect or noncanonical b")
    low, old = prior.rational(row["lower"]), prior.rational(row["upper"])
    require(0 < low < old and low <= b <= old, day + " outside existing interval")
    return dict(
        scale=d,
        rows=len(rows),
        old_rows=int(row["rows"]),
        replicas=total,
        compression=str(Fraction(total, len(rows))),
        lower=str(low),
        old_upper=str(old),
        b=str(b),
        probability=str(Fraction(bad, total)),
        overrun=str(Fraction(over, total * prior.K * unit)),
        conditional=str(Fraction(over, bad * prior.K * unit)),
        gap_reduction=str((old - b) / (old - low)),
    )


def _pct(probability, rounding):
    """Twelve decimal places in percent with no intermediate float rounding."""
    places = 10**12
    whole, part = divmod(rounding(probability * 100 * places), places)
    return f"{whole}.{part:012d}"


def verify(root=ROOT, *, packet=None):
    """Return exact endpoint strings and individual receipts in calendar order."""
    root = Path(root)
    start, length, _ = prior.CALENDARS["tilt"]
    calendar = [(start + timedelta(days=i)).isoformat() for i in range(length)]
    folder = root / "fractional"
    candidate = read(packet or folder / "reweighted.json.gz")
    rows, first_lo, first_hi, _ = prior.verify(root)
    prior.check_release(rows, first_lo, first_hi)
    open_dates = {row["date"] for row in rows}
    require(
        len(open_dates) == 8
        and sharp.DAY in open_dates
        and set(candidate) == open_dates - {sharp.DAY},
        "expected exactly the seven remaining dates",
    )
    _, paths = prior.tapes(root / "placement/tilt.npz", calendar)
    tapes = dict(zip(calendar, paths, strict=True))
    denominator = length * prior.M
    # Strip the eight original intervals. The remaining 68 contributions
    # must coincide at both ends and be an integer in units of b.
    closed = first_lo * denominator - sum(prior.rational(r["lower"]) for r in rows)
    other = first_hi * denominator - sum(prior.rational(r["upper"]) for r in rows)
    require(
        closed == other
        and closed.denominator == 1
        and 0 <= closed <= (length - len(rows)) * prior.M,
        "inherited endpoint mismatch",
    )
    days = {}
    for row in rows:
        day = row["date"]
        ticks, unit = prior.signed(tapes[day])
        if day == sharp.DAY:
            proof = sharp.packet(folder / "sharp_four.json.gz")
            b, excess = sharp.primal(proof, ticks)
            require(
                prior.rational(row["lower"]) <= b < prior.rational(row["upper"]) and b == SHARP_B,
                "October 4 endpoint differs from the separately certified minimum",
            )
            fourth = dict(
                b=str(b),
                probability=str(b / prior.M),
                overrun=str(excess / unit),
                conditional=str(excess * prior.M / (unit * b)),
                rows=len(proof["rows"]),
                replicas=prior.M * proof["scale"],
            )
            closed += b
        else:
            days[day] = audit_day(row, candidate[day], ticks, unit)

    def mean(key):
        # Equal date weights, regardless of the scale chosen to encode a law.
        return (closed + sum(Fraction(r[key]) for r in days.values())) / denominator

    low, old, high = mean("lower"), mean("old_upper"), mean("b")
    require(first_lo <= low <= high <= old < first_hi and old > low, "panel interval")
    improved = sum(r["b"] != r["old_upper"] for r in days.values())
    count = sum(r["rows"] for r in days.values())
    replicas = sum(r["replicas"] for r in days.values())
    return dict(
        dates=length,
        inherited=length - len(rows),
        improved=improved,
        tied=len(days) - improved,
        rows=count,
        old_rows=sum(r["old_rows"] for r in days.values()),
        replicas=replicas,
        compression=str(Fraction(replicas, count)),
        fractional_lower=str(first_lo),
        fractional_upper=str(first_hi),
        old_lower=str(low),
        old_upper=str(old),
        lower=str(low),
        upper=str(high),
        lower_pct=_pct(low, floor),
        upper_pct=_pct(high, ceil),
        gap_reduction=str((old - high) / (old - low)),
        fractional_gap_reduction=str(1 - (high - low) / (first_hi - first_lo)),
        sharp_four=fourth,
        days=days,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--packet", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = verify(args.root, packet=args.packet)
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
        return
    print(f"{report['improved']} improved, {report['tied']} tied across seven dates.")
    print(f"{report['rows']:,} distinct schedules represent {report['replicas']:,} copies.")
    for day, row in report["days"].items():
        reduction = float(Fraction(row["gap_reduction"]))
        print(f"{day}  b in [{row['lower']}, {row['b']}]  gap reduced by {reduction:.6%}")
    print(f"Mean minimum over 76 dates in [{report['lower_pct']}%, {report['upper_pct']}%].")
    print(f"Exact probability endpoints [{report['lower']}, {report['upper']}].")
    print(f"Share of post-October 4 gap removed {float(Fraction(report['gap_reduction'])):.6%}.")


if __name__ == "__main__":
    main()
