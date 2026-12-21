"""Audit the exploratory placement study offline with Python 3.10+.

The deposited loss tapes are inputs. Reconstructing quotes and predictions
requires the original replay. This check never changes the tilt decisions.
"""

import argparse
import ast
import csv
from datetime import date, timedelta
from itertools import product
from math import fsum
from operator import add, mul, sub
from pathlib import Path
from struct import iter_unpack
from zipfile import BadZipFile, ZipFile
import zlib

from verify_reserve import number, read_json, records, require
from verify_tilt import (
    CALENDARS,
    COLUMNS,
    N,
    RATIOS,
    calendar,
    close,
    daily,
    numerators,
    summary,
    worst9,
)

ROOT = Path(__file__).resolve().parent / "results"
COUNTS = {"tilt": (76, 75), "bridge": (119, 105)}  # retained and consecutive dates
BANDS = ((0, 101), (99, 101), (0, 110), (90, 110))
POLICIES = ("guarded", "tilted")
MAXIMA = ("max_guarded", "max_tilted")
CROSS = ("tilted_at_guarded", "guarded_at_tilted")
BOUNDS = ("min_common_difference", "max_common_difference")
LAG = ("prior_guarded", "prior_tilted")
FIELDS = ("date", "low", "high", *MAXIMA, *CROSS, *BOUNDS, "prior_date", *LAG)


def array(archive, key, dtype, shape, size):
    """Read a bounded NPY v1 payload. Never deserialize objects or extract files."""
    info = archive.getinfo(key + ".npy")
    require(size < info.file_size <= size + 512, f"{key} NPY size")
    data = archive.read(info)
    require(data[:8] == b"\x93NUMPY\x01\x00", f"{key} NPY version")
    start = 10 + int.from_bytes(data[8:10], "little")
    require(start + size == len(data), f"{key} NPY payload")
    header = ast.literal_eval(data[10:start].decode("ascii").strip())
    require(
        header == {"descr": dtype, "shape": shape, "fortran_order": False}
        and header["fortran_order"] is False,
        f"{key} NPY layout",
    )
    return data[start:]


def tapes(path, days):
    with ZipFile(path) as z:
        require(sorted(z.namelist()) == ["dates.npy", "guarded.npy", "tilted.npy"], "NPZ members")
        n = len(days)
        dates = array(z, "dates", "<U10", (n,), 40 * n).decode("utf-32-le")
        require(dates == "".join(days), "NPZ calendar mismatch")
        out = []
        for key in POLICIES:
            raw = array(z, key, "<f8", (n, N), 8 * n * N)
            rows = list(iter_unpack(f"<{N}d", raw))
            require(all(-1 <= x <= 1 for row in rows for x in row), f"{key} invalid excess")
            out.append(rows)
    return out


def inputs(folder, split):
    """Use the original coverage ledger, archived cutoffs and daily cap prices."""
    coverage = list(records(folder / f"coverage_{split}.csv"))
    days = calendar(split, coverage, list(records(folder / f"inputs_{split}.csv")))
    excluded = [(r["date"], r["status"]) for r in coverage if r["status"] != "ok"]
    ledger = [
        (r["date"], r["status"]) for r in records(folder / "exclusions.csv") if r["split"] == split
    ]
    require(excluded == ledger and len(days) == COUNTS[split][0], "coverage mask mismatch")
    by = daily(days, list(records(folder / f"{split}_days.csv")))
    flags = summary(split, days, by, read_json(folder / f"{split}.json"))
    require(flags["coverage"] == (split == "tilt"), "coverage decision changed")
    return days, by


def check_midpoint(rows, days, losses):
    mid = len(days) // 2
    require(len(rows) == N, "midpoint length")
    for j, r in enumerate(rows):
        require(
            r["date"] == days[mid]
            and r["origin"] == str(j)
            and all(number(r[p]) == x[mid][j] for p, x in zip(POLICIES, losses, strict=True)),
            f"midpoint mismatch at {j}",
        )


def layout(rows, days, pairs):
    """Match every band and mask. A skipped calendar date breaks reuse."""
    require(len(rows) == len(days) * len(BANDS), "wrong placement row count")
    prior = {}
    for day in days:
        yesterday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        prior[day] = yesterday if yesterday in prior else ""
    require(sum(map(bool, prior.values())) == pairs, "wrong number of consecutive dates")
    for r, ((low, high), d) in zip(rows, product(BANDS, days), strict=True):
        require(tuple(r) == FIELDS, "placement columns")
        require((r["date"], r["low"], r["high"]) == (d, str(low), str(high)), "day or band")
        require(
            r["prior_date"] == prior[d] and all(bool(r[k]) == bool(prior[d]) for k in LAG),
            f"{d} prior-day mask",
        )
    return prior


def rank(x, reverse=True):
    # Python's stable sort gives the earliest origin priority in a tie.
    return sorted(range(len(x)), key=x.__getitem__, reverse=reverse)


def check_caps(values, order, original, label):
    """Reproduce all six binary64 prices from the original sorted cumulative sums."""
    sums = [0.0]
    for i in order:
        sums.append(sums[-1] + values[i])
    for key, (p, q) in zip(COLUMNS, RATIOS, strict=True):
        u, r = divmod(q * N, p)
        boundary = r * values[order[u]] if r else 0.0
        require((p * sums[u] + boundary) / (q * N) == original[key], f"{label} {key} mismatch")


def check_chronology(values, original, label):
    """Check two order-sensitive quantities that all six sorted prices ignore."""
    peak = max(t / (10 * i) for i, t in enumerate(numerators(values), 1))
    require(close(peak, original["max_prefix"]), f"{label} max_prefix mismatch")
    # The archived optimizer selected nine spaced starts on a 1e-7 grid.
    # Its unrounded score can trail the direct optimum by up to one tick.
    gap = worst9(values) - original["worst9"]
    require(-1e-13 <= gap <= 1.0001e-7, f"{label} worst9 mismatch")


def law(order, band):
    """Fill the box from the worst start down. Certify spacing before pricing."""
    low, high = band
    units = 100 * len(order)
    whole, tail = divmod(units - low * len(order), high - low)
    tickets = [low] * len(order)
    for i in order[:whole]:
        tickets[i] = high
    if tail:
        tickets[order[whole]] += tail
    # Even five times the largest inclusion mass fits within one offset cycle.
    require(
        sum(tickets) == units
        and 0 <= low <= min(tickets) <= max(tickets) <= high
        and 5 * 9 * high <= units,
        "uncertified inclusion masses",
    )
    return [v / units for v in tickets]


def price(w, x):
    return fsum(map(mul, w, x))


def reprice(days, losses, by, prior):
    """Construct one common-law range and both cross-prices for every tape."""
    result = {band: [] for band in BANDS}
    previous = {}
    for d, g, t in zip(days, *losses, strict=True):
        diff = list(map(sub, t, g))
        go, to, lo, hi = rank(g), rank(t), rank(diff, False), rank(diff)
        for policy, values, order in (("guarded", g, go), ("tilted", t, to)):
            original = by[d, policy]
            label = f"{d} {policy}"
            check_caps(values, order, original, label)
            check_chronology(values, original, label)
        for band in BANDS:
            wg, wt = law(go, band), law(to, band)
            row = dict(
                max_guarded=price(wg, g),
                max_tilted=price(wt, t),
                tilted_at_guarded=price(wg, t),
                guarded_at_tilted=price(wt, g),
                min_common_difference=price(law(lo, band), diff),
                max_common_difference=price(law(hi, band), diff),
            )
            if prior[d]:
                w = previous[band]
                row.update(prior_guarded=price(w, g), prior_tilted=price(w, t))
            previous[band] = wg
            result[band].append(row)
    return result


def mean(x):
    return fsum(x) / len(x)


def stats(x):
    return {"mean": mean(x), "breaches": sum(v > 0.0001 for v in x)}


def columns(rows):
    # Consecutive additions along the date axis, including for each daily T-G.
    sums = [0.0] * N
    for row in rows:
        sums = list(map(add, sums, row))
    return [s / len(rows) for s in sums]


def fixed(losses):
    """Choose each fixed law on mean vectors, then apply it to every individual day."""
    result = {band: {} for band in BANDS}
    for p, panel in zip(POLICIES, losses, strict=True):
        order = rank(columns(panel))
        for band in BANDS:
            w = law(order, band)
            result[band][p] = stats([price(w, row) for row in panel])
    gap = columns([map(sub, t, g) for g, t in zip(*losses, strict=True)])
    for band in BANDS:
        for k, reverse in zip(BOUNDS, (False, True)):
            result[band][k] = price(law(rank(gap, reverse), band), gap)
    return result


def report(rows, fixed_prices):
    def table(panel, keys):
        return {k: stats([r[k] for r in panel]) for k in keys}

    lagged = [r for r in rows if LAG[0] in r]
    lo, hi = ([r[k] for r in rows] for k in BOUNDS)
    return dict(
        sessions=len(rows),
        adjustable=table(rows, MAXIMA + CROSS),
        common=dict(
            mean_minimum=mean(lo),
            mean_maximum=mean(hi),
            contains_zero=sum(a <= 0 <= b for a, b in zip(lo, hi)),
            always_favors_guarded=sum(a > 0 for a in lo),
            always_favors_tilted=sum(b < 0 for b in hi),
        ),
        previous_day=dict(sessions=len(lagged), prices=table(lagged, LAG + MAXIMA)),
        fixed=fixed_prices,
    )


def compare(actual, expected, label):
    require(type(actual) is type(expected), f"{label} type")
    if isinstance(expected, dict):
        require(actual.keys() == expected.keys(), f"{label} fields")
        for k, v in expected.items():
            compare(actual[k], v, f"{label}.{k}")
    else:
        require(actual == expected, f"{label} expected {expected}, found {actual}")


def check_split(root, split):
    source, folder = root / "tilt", root / "placement"
    days, by = inputs(source, split)
    rows = list(records(folder / f"{split}.csv"))
    prior = layout(rows, days, COUNTS[split][1])
    losses = tapes(folder / f"{split}.npz", days)
    check_midpoint(list(records(source / f"{split}_paths.csv")), days, losses)
    prices = reprice(days, losses, by, prior)
    constant = fixed(losses)
    actual = iter(rows)
    expected = {}
    for band, panel in prices.items():
        tag = "%d-%d" % band
        for day, row in zip(days, panel, strict=True):
            recorded = next(actual)
            compare({k: number(recorded[k]) for k in row}, row, f"{split}.{tag}.{day}")
        expected[tag] = report(panel, constant[band])
    compare(read_json(folder / f"{split}.json"), expected, split)
    return expected


def verify(root=ROOT):
    return {s: check_split(Path(root), s) for s in COUNTS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="?", type=Path, default=ROOT)
    try:
        checked = verify(parser.parse_args().results)
    except (
        ValueError,
        TypeError,
        ArithmeticError,
        OSError,
        KeyError,
        SyntaxError,
        BadZipFile,
        RuntimeError,
        zlib.error,
        csv.Error,
    ) as exc:
        parser.exit(1, f"Placement verification failed: {exc}\n")
    for split, bands in checked.items():
        n, pairs = COUNTS[split]
        print(
            f"{split} verified {len(bands) * n} rows, {n}/{CALENDARS[split][1]} dates, "
            f"{pairs} previous-day pairs. Guarded breaches by band"
        )
        print(
            "  "
            + "  ".join(
                f"{k}  {r['adjustable']['max_guarded']['breaches']}/{n}" for k, r in bands.items()
            )
        )
    print("Exploratory prices only. Original decisions unchanged. Bridge coverage failed.")


if __name__ == "__main__":
    main()
