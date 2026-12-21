"""Price a rational number of breaches using a tail allocation and exact marginals."""

import sys
from pathlib import Path
from collections import Counter
from fractions import Fraction
import csv
import gzip
import io
import argparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.joint_certificate import GAP, K, M, signed_ticks
from scripts.lower_certificates import _remainder
from scripts.companion_trades import balanced
from scripts.offsets import complete
from scripts.strict_price import optimize


def plan(ticks, ranked, h, b):
    """Give each retained start n units. Put b*n units on the most expensive IDs."""
    b = Fraction(b)
    if b <= 0 or not 0 < h <= len(ranked):
        raise ValueError("positive target and a nonempty high group required")
    if b < K:
        share = b / K
        n = share.denominator
        counts = [share.numerator] * K
    else:
        n = b.denominator
        whole, part = divmod(b.numerator, n)
        counts = [n] * whole + ([part] if part else [])
    if len(counts) > h:
        return None
    used = dict(zip(ranked[: len(counts)], counts, strict=True))
    if any(K * sum(used.get(i + j, 0) for j in range(GAP)) > b * n for i in used):
        return None
    high = []
    for i, s in enumerate(ranked[:h]):
        high.extend([s] * (n - (counts[i] if i < len(counts) else 0)))
    cold = (K - 1) * len(high)
    edge, part = divmod(cold, n)
    stop = len(ranked) - edge
    if stop - int(part > 0) < h:
        return None
    pool = ranked[stop:] * n + [ranked[stop - 1]] * part
    middle = ranked[h:stop]
    # A boundary ID can be shared by the middle and the low tail. Divide
    # the middle into two layers, one with it, one without.
    return n, high, pool, middle, part


def build(ticks, ranked, h, b):
    spec = plan(ticks, ranked, h, b)
    if spec is None:
        return None
    n, high, pool, middle, part = spec
    if high and sum(ticks[i] for i in high) + sum(ticks[i] for i in pool) >= 0:
        return None
    body = balanced(ticks, high, pool) if high else []
    if body is None:
        return None
    # Multiply every row by nine before restoring the two middle layers.
    safe = Counter()
    for r in body:
        safe[tuple(sorted(r))] += K
    for copies, ids in ((n - part, middle), (part, middle[:-1])):
        if not copies:
            continue
        supplement = _remainder(ticks, ids)
        if supplement is None:
            return None
        for ticket in supplement:
            safe[tuple(sorted(ticket))] += copies
    if any(
        len(row) != K
        or any(j - i < GAP for i, j in zip(row, row[1:]))
        or sum(ticks[i] for i in row) > 0
        for row in safe
    ):
        return None
    return n, safe


def prove(tape, earlier, target):
    """Find and check a concrete lottery, without assuming residuals breach."""
    ticks, scale = signed_ticks(tape)
    price = Fraction(earlier["price"])
    ranked = sorted(range(len(ticks)), key=lambda i: (-ticks[i], i))[:M]
    lower, cutoff = optimize(tape, ranked, price)
    if not Fraction(earlier["lower"]) < lower <= target < int(earlier["breaches"]):
        raise ValueError("invalid fractional target or unchanged dual")
    h = sum(ticks[i] > (K - 1) * price * scale for i in ranked)
    result = build(ticks, ranked, h, target)
    if not result:
        raise ArithmeticError(f"no completion at {target} for {earlier['date']}")
    n, safe = result
    d, tickets = complete(ranked, safe, n)
    if d != n:
        raise ArithmeticError("residual does not fit at the proposed denominator")
    counts = Counter()
    breaches = excess = 0
    for row, mass in tickets.items():
        if len(row) != K or any(v - u < GAP for u, v in zip(row, row[1:])) or mass <= 0:
            raise ArithmeticError("illegal ticket")
        for i in row:
            counts[i] += mass
        charge = sum(ticks[i] for i in row)
        if charge > 0:
            breaches += mass
            excess += mass * charge
    if counts != {i: K * d for i in ranked} or sum(tickets.values()) != M * d:
        raise ArithmeticError("marginals changed")
    upper = Fraction(breaches, d)
    if not lower <= upper <= target:
        raise ArithmeticError("inconsistent frequency")
    record = dict(
        date=earlier["date"],
        scale=d,
        lower=lower,
        cutoff=cutoff,
        upper=upper,
        overrun=Fraction(excess, scale * K * M * d),
        conditional=Fraction(excess, scale * K * breaches),
        rows=len(tickets),
    )
    return record, tickets


def main():
    import numpy as np

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root", type=Path, help="study output with placement and breach subdirectories"
    )
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--targets",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "docs/fractional_targets.csv",
    )
    args = parser.parse_args()
    with (args.root / "breach/daily.csv").open(newline="", encoding="ascii") as f:
        days = list(csv.DictReader(f))
    with args.targets.open(newline="", encoding="ascii") as f:
        params = list(csv.DictReader(f))
    with np.load(args.root / "placement/tilt.npz", allow_pickle=False) as records:
        if records["dates"].tolist() != [d["date"] for d in days]:
            raise ValueError("wrong tape calendar")
        tapes = records["tilted"]
    pending = [(r, tape) for r, tape in zip(days, tapes, strict=True) if r["exact"] == "0"]
    if [r["date"] for r in params] != [r["date"] for r, _ in pending]:
        raise ValueError("expected exactly the unresolved dates")
    args.out.mkdir(parents=True, exist_ok=True)
    summary = []
    with (
        (args.out / "tickets.csv.gz").open("wb") as output,
        gzip.GzipFile(filename="", fileobj=output, mode="wb", mtime=0) as gz,
        io.TextIOWrapper(gz, encoding="ascii", newline="") as file,
    ):
        w = csv.writer(file, lineterminator="\n")
        w.writerow(["date", "weight", *(f"start_{j}" for j in range(K))])
        for (earlier, tape), recipe in zip(pending, params, strict=True):
            result, law = prove(tape.tolist(), earlier, Fraction(recipe["target"]))
            summary.append(result)
            w.writerows((result["date"], law[key], *key) for key in sorted(law))
            print(
                result["date"],
                "attained",
                result["upper"],
                "vs lower",
                float(result["lower"]),
                "in",
                len(law),
                "distinct tickets",
                flush=True,
            )
    with (args.out / "daily.csv").open("w", encoding="ascii", newline="") as file:
        writer = csv.DictWriter(file, summary[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(summary)


if __name__ == "__main__":
    main()
