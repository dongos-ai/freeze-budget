"""Reprice both forecast clocks using exact integer schedules.

The post-fit audit uses the archived predictions. The full source replay
also trains the horizon bank and runs the future-grid interventions.
"""

import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
from statistics import fmean
from struct import iter_unpack
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from scripts.late_bound import check
from scripts.ticket_prices import GRID, LEVELS, SCALE, _controls, _load, _optimum
from verify_placement import array
from verify_reserve import number, read_json, records, require
from verify_ticket import PANELS, TAPES, check_identity, panel_dates, tape_digest

ROOT = Path(__file__).resolve().parent / "results"
N = 3596
CLOCKS = ("ordinary", "early")
FIELDS = "date clock policy mean worst regret expert fraction worst_indices regret_indices".split()
COMMON = "date policy mean low high low_indices high_indices".split()
MEMBERS = ("change", "controls", "early", "levels", "ordinary")
# Post-study digests cover fit metadata, intervention results and all tensor
# payloads. Daily and paired summaries must independently match these values.
RECEIPTS = {
    "BTCUSDT": "1a79b55bd929bc3c479c0524fb540a23cb93ca77be14d5667f47fce8023793a5",
    "ETHUSDT": "12858872c310f2c4c6e474acde09ebf9940d71f07c3b7bf2bc9eb1cfda991850",
}


def packet(path, h):
    require(0 < path.stat().st_size <= 1 << 20, "lead archive size")
    raw = {}
    h.update(path.name.encode("ascii"))
    with ZipFile(path) as archive:
        require(sorted(archive.namelist()) == [n + ".npy" for n in MEMBERS], "lead members")
        require(
            all(i.compress_type in (ZIP_STORED, ZIP_DEFLATED) for i in archive.infolist()),
            "unknown compression",
        )
        for key in MEMBERS:
            dtype, shape = {"controls": ("<f8", (N, 4)), "levels": ("<u2", (N, 2))}.get(
                key, ("<i4", (N, 4, 2))
            )
            raw[key] = array(archive, key, dtype, shape, N * (4 if key == "levels" else 32))
            h.update(key.encode("ascii"))
            h.update(sha256(raw[key]).digest())
    return raw


def restore(payload, source=None):
    """Restore one 3-way integer simplex per age. Reject corrupt differences."""
    pairs = iter_unpack("<2i", payload)
    rows = []
    for i in range(N):
        row = []
        for j in range(4):
            a, b = next(pairs)
            if source is not None:
                a += source[i][j][0]
                b += source[i][j][1]
            require(a >= 0 and b >= 0 and a + b <= GRID, "invalid restored probability")
            row.append([a, b, GRID - a - b])
        rows.append(row)
    require(next(pairs, None) is None, "extra probability")
    return rows


def reprice(base, target, labels, levels, average, shift):
    charged = []
    for i, (row, other, q) in enumerate(zip(base, target, levels, strict=True)):
        require(0 <= q <= LEVELS, "level outside grid")
        price = rounded = 0
        for h, (a, b) in enumerate(zip(row, other, strict=True)):
            for c in range(3):
                residual = a[c] - (GRID if c == labels[i + h] else 0)
                price += (residual * LEVELS + (b[c] - a[c]) * q) ** 2
                rounded += (residual * LEVELS) ** 2
        require(
            abs((rounded << shift) - average[i]) * 10**9 < 301 * (SCALE << shift),
            "average mismatch",
        )
        charged.append(price << shift)
    return charged


def schedule(indices, values):
    selected = list(map(int, indices.split()))
    require(
        indices == " ".join(map(str, selected))
        and len(selected) == 9
        and 0 <= selected[0]
        and selected[-1] < len(values)
        and all(b - a >= 5 for a, b in pairwise(selected)),
        "invalid lead-time schedule",
    )
    amount = sum(values[i] for i in selected)
    require(amount == _optimum(values), "nonmaximal schedule")
    return amount


def difference(a, b):
    return [x - y for x, y in zip(a, b, strict=True)]


def price(row, day, clock, policy, losses, controls, unit, levels):
    require(
        row
        and list(row) == FIELDS
        and (row["date"], row["clock"], row["policy"]) == (day, clock, policy),
        "unexpected daily price order",
    )
    excess = schedule(row["worst_indices"], difference(losses, controls[0]))
    values = [_optimum(difference(losses, y)) for y in controls[1:]]
    expert = 1 + values.index(max(values))
    regret = schedule(row["regret_indices"], difference(losses, controls[expert]))
    require(
        str(expert) == row["expert"] and 10_000 * excess <= 9 * unit, "unsafe or wrong comparator"
    )
    data = dict(
        mean=sum(losses) / (N * unit),
        worst=excess / (9 * unit),
        regret=regret / (9 * unit),
        fraction=sum(levels) / (N * LEVELS) if levels else 0.0,
    )
    require(all(number(row[key]) == val for key, val in data.items()), "lead price mismatch")
    return data


def common(row, day, policy, ordinary, early, unit):
    require(
        row and list(row) == COMMON and (row["date"], row["policy"]) == (day, policy),
        "unexpected common schedule order",
    )
    diff = difference(early, ordinary)
    lo = -schedule(row["low_indices"], [-v for v in diff])
    hi = schedule(row["high_indices"], diff)
    summary = dict(low=lo / (9 * unit), high=hi / (9 * unit), mean=sum(diff) / (N * unit))
    require(all(number(row[key]) == val for key, val in summary.items()), "same-schedule mismatch")
    return summary


def validate_fit(folder, archived):
    info = read_json(folder / "fit.json")
    require(set(info) == {"0", "1"}, "clock inventory")
    for j in range(2):
        fit = info[str(j)]
        require(
            fit["horizons"] == list(range(j, j + 5))
            and fit["train_dates"] == 30
            and fit["fit_dates"] == 31
            and fit["fit_starts_per_date"] == N + 1 - j
            and fit["train_rows"] == archived["train_rows"] - 30 * j
            and 0 <= number(fit["max_abs_difference"]) < 1e-10,
            "clock fit mismatch",
        )
        require(
            len(fit["weights"]) == 4
            and all(
                len(w) == 3 and min(w) >= 0 and abs(sum(w) - 1) < 1e-12 for w in fit["weights"]
            ),
            "invalid fitted weights",
        )
    require(info["0"]["weights"] == archived["weights"]["average"], "ordinary calibration differs")


def probes(rows, day, lead, summary):
    for j in (7, 1801, N - 2):
        row = next(rows, None)
        require(
            row
            and list(row) == "date clock cut end first base proposal level".split()
            and row["date"] == day
            and row["clock"] == CLOCKS[lead]
            and int(row["cut"]) == j
            and int(row["end"]) == 121 + j - lead
            and int(row["first"]) == j - 1 - lead,
            "probe clock",
        )
        for key in ("base", "proposal", "level"):
            require(row[key] in ("0", "1"), "invalid perturbation indicator")
            summary[key] += int(row[key])
        summary["tests"] += 1


def instrument(root, folder, exact):
    symbol = folder.name
    ticket = root / "ticket" / symbol
    archived = read_json(ticket / "bybit-fit.json")
    check_identity(ticket, archived)
    days = panel_dates(ticket, "tilt")
    require(tape_digest(ticket, days) == TAPES[symbol], "original tapes changed")
    require(sorted(p.stem for p in (folder / "tapes").glob("*.npz")) == days, "lead tape inventory")
    validate_fit(folder, archived)
    h = sha256()
    h.update((folder / "fit.json").read_bytes())
    h.update((folder / "probes.csv").read_bytes())
    daily = iter(records(folder / "daily.csv"))
    pairs = iter(records(folder / "common.csv"))
    tests = iter(records(folder / "probes.csv"))
    totals = defaultdict(list)
    counts = {c: defaultdict(int) for c in CLOCKS}
    for day in days:
        primary, goal, y, _, payload = _load(ticket / "tapes" / (day + ".npz"))
        raw = packet(folder / "tapes" / (day + ".npz"), h)
        controls, shift = _controls(payload[32:] + raw["controls"])
        base = restore(raw["early"])
        inputs = [
            (primary[1:], restore(raw["ordinary"], goal[1:])),
            (base, restore(raw["change"], base)),
        ]
        levels = [list(col) for col in zip(*iter_unpack("<2H", raw["levels"]), strict=True)]
        labels = y[1:]
        unit = SCALE << shift
        paths = []
        for lead, clock in enumerate(CLOCKS):
            peers = [row[lead * N : (lead + 1) * N] for row in controls]
            average = peers[0]
            a, b = inputs[lead]
            col = levels[lead]
            issued = reprice(a, b, labels, col, average, shift)
            if exact or day in (days[0], days[len(days) // 2], days[-1]):
                check(a, b, labels, col, 49, lead)
            for policy, loss, steps in (("average", average, None), ("r49", issued, col)):
                totals[clock + "_" + policy].append(
                    price(next(daily, None), day, clock, policy, loss, peers, unit, steps)
                )
            paths.append((average, issued))
            probes(tests, day, lead, counts[clock])
        for i, policy in enumerate(("average", "r49")):
            totals["common_" + policy].append(
                common(next(pairs, None), day, policy, paths[0][i], paths[1][i], unit)
            )
    require(all(next(it, None) is None for it in (daily, pairs, tests)), "trailing data")
    digest = h.hexdigest()
    require(digest == RECEIPTS[symbol], "unexpected lead data " + digest)
    stats = {}
    for key, rows in totals.items():
        stats[key] = {field: fmean(r[field] for r in rows) for field in rows[0]}
        if "worst" in rows[0]:
            stats[key]["peak"] = max(r["worst"] for r in rows)
        else:
            stats[key].update(
                positive_mean=sum(r["mean"] > 0 for r in rows),
                mixed=sum(r["low"] < 0 < r["high"] for r in rows),
                lowest=min(r["low"] for r in rows),
                highest=max(r["high"] for r in rows),
            )
    return dict(dates=len(days), probes=counts, stats=stats, digest=digest)


def verify(root=ROOT, *, folder=None, exact=False):
    root = Path(root)
    folder = Path(folder) if folder else root / "lead"
    return {asset: instrument(root, folder / asset, exact) for asset in PANELS}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", nargs="?", type=Path, default=ROOT)
    p.add_argument("--folder", type=Path)
    p.add_argument(
        "--exact", action="store_true", help="check affordability and maximality at every level"
    )
    args = p.parse_args()
    print(
        json.dumps(
            verify(args.root, folder=args.folder, exact=args.exact), indent=2, allow_nan=False
        )
    )
