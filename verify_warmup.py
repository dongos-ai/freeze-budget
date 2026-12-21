"""Reprice the two clocks before and after enforcing a common warm-up.

Uses the original three-expert controls for both clocks. The clean replay
saves the issued loss numerators and recalibrated Average loss per start.
Full grid and classifier replay is a separate step in lead.sh.
"""

import argparse
from fractions import Fraction
import gzip
from hashlib import sha256
import json
from pathlib import Path
from struct import Struct

from scripts.ticket_prices import SCALE, _optimum
from verify_cross import choose, decode
from verify_lead import CLOCKS, N, RECEIPTS, ROOT, difference
from verify_reserve import number, read_json, records, require
from verify_ticket import PANELS, TAPES, panel_dates, tape_digest

TRIM = 3
ITEM = Struct("<10sd")
LENGTH = N - TRIM
DIGESTS = {
    "BTCUSDT": "02a053d0ea54155a21b5816aa3ddb204c79938a8c7dbd8490a00b32bf4698ea6",
    "ETHUSDT": "ecd6a7b6b1208264de1238fdd2a4fb3915b0a551bd785398b32b4d018b89d32b",
}


def charge(data, count=LENGTH):
    require(len(data) == count * ITEM.size, "truncated charge ledger")
    forecast, average = [], []
    for raw, value in ITEM.iter_unpack(data):
        amount = int.from_bytes(raw, "little")
        require(0 <= amount <= SCALE and 0 <= value <= 1, "invalid loss")
        forecast.append(amount)
        average.append(value.as_integer_ratio())
    # Every reference is a binary fraction. Scale both series without rounding.
    d = max(b for _, b in average)
    delta = [v * d - a * (d // b) * SCALE for v, (a, b) in zip(forecast, average, strict=True)]
    worst = Fraction(_optimum(delta), 9 * SCALE * d)
    require(worst <= Fraction(1, 10_000), "warm-up breached limit")
    return forecast, worst


def _calendar(root, symbol, dest, days, digest):
    source = root / "ticket" / symbol
    previous = read_json(root / "lead" / symbol / "fit.json")
    digest.update((dest / "fit.json").read_bytes())
    fitted = read_json(dest / "fit.json")
    require(sorted(fitted) == ["0", "1"], "fit inventory")
    for key, fit in fitted.items():
        require(
            all(
                fit[name] == previous[key][name]
                for name in ("horizons", "train_dates", "train_rows", "fit_dates")
            )
            and fit["fit_starts_per_date"] == LENGTH
            and 0 <= number(fit["max_abs_difference"]) < 1e-10
            and len(fit["weights"]) == 4
            and all(
                len(w) == 3 and min(w) >= 0 and abs(sum(w) - 1) < 1e-12 for w in fit["weights"]
            ),
            "inconsistent warm-up calibration",
        )
    # Validate the implication of the first timestamps and longest gaps,
    # separately from the generator's direct check of every feature window.
    info = {}
    for split in ("fit", "tilt"):
        calendar = panel_dates(source, split)
        require(len(calendar) == 31 if split == "fit" else calendar == days, "lost calendar")
        holes = []
        for day, row in zip(calendar, records(source / f"coverage_{split}.csv"), strict=True):
            first, gap = int(row["first_ms"]), int(row["max_gap_ms"])
            require(
                row["date"] == day and 0 <= first < 2000 and 0 <= gap <= 30_000,
                "common warm-up not guaranteed",
            )
            k = first // 500
            require(int(row["valid"]) == 3600 - max(0, k - 1), "unexpected later invalid row")
            holes.append(k)
        info[split] = {
            "days_without_first_bin": sum(k > 0 for k in holes),
            "days_missing_two_or_more": sum(k >= 2 for k in holes),
            # The original July ordinary fit starts at 121. Its evaluation starts at 122.
            "ordinary_incomplete": sum(holes)
            if split == "fit"
            else sum(max(0, k - 1) for k in holes),
            "early_incomplete": sum(holes),
        }
    return info


def assess(issued, experts, unit):
    require(
        len(issued) == 2
        and len(experts) == 6
        and min(map(len, issued + experts)) > 40
        and unit > 0,
        "invalid paired comparison",
    )
    costs = [[_optimum(difference(xs, ref)) for ref in experts] for xs in issued]
    result = {}
    for scenario in ("own", "union"):
        indices, delta = choose(costs, scenario)
        result[scenario] = Fraction(delta, 9 * unit)
        for k in range(2):
            result[(k, scenario)] = Fraction(costs[k][indices[k]], 9 * unit)
    for k in range(2):
        result[(k, "mean")] = Fraction(sum(issued[k]), len(issued[k]) * unit)
    result["mean"] = result[1, "mean"] - result[0, "mean"]
    return result


def summarize(series):
    result = {}
    for key in ("mean", "own", "union"):
        items = [row[key] for row in series.values()]
        result[key] = {
            "early_lower": sum(x < 0 for x in items),
            "ties": items.count(0),
            "mean_change": float(sum(items) / len(items)),
        }
    exc = [day for day, r in series.items() if r["own"] * r["union"] >= 0]
    return dict(result, reversed=len(series) - len(exc), exceptions=exc)


def panel(root, folder, symbol):
    source = root / "ticket" / symbol
    lead = root / "lead" / symbol
    dest = folder / symbol
    days = panel_dates(source, "tilt")
    require(
        len(days) == 76 and tape_digest(source, days) == TAPES[symbol], "Ticket source mismatch"
    )
    old, new = sha256(), sha256()
    for name in ("fit.json", "probes.csv"):
        old.update((lead / name).read_bytes())
    history = _calendar(root, symbol, dest, days, new)
    daily = iter(records(dest / "daily.csv"))
    costs = {k: {} for k in ("original", "remove_only", "recalibrate")}
    excess = []
    with gzip.open(dest / "charges.bin.gz", "rb") as f:
        for day in days:
            path = Path("tapes") / (day + ".npz")
            issued, experts, unit = decode(source / path, lead / path, old)
            costs["original"][day] = assess(issued, experts, unit)
            peers = [v[TRIM:] for v in experts]
            costs["remove_only"][day] = assess([v[TRIM:] for v in issued], peers, unit)
            data = f.read(10 + 2 * LENGTH * ITEM.size)
            new.update(data)
            require(data[:10] == day.encode("ascii"), "unexpected warm-up date")
            actual, worst = [], []
            require(unit % SCALE == 0, "bad scale")
            for k in range(2):
                offset = 10 + k * LENGTH * ITEM.size
                row, gap = charge(data[offset : offset + LENGTH * ITEM.size])
                actual.append([x * (unit // SCALE) for x in row])
                worst.append(gap)
            reset = assess(actual, peers, unit)
            costs["recalibrate"][day] = reset
            excess.extend(worst)
            for k, name in enumerate(CLOCKS):
                record = next(daily, None)
                require(
                    record
                    and (record["date"], record["clock"]) == (day, name)
                    and number(record["worst"]) == float(worst[k])
                    and all(
                        number(record[key]) == float(reset[k, key])
                        for key in ("mean", "own", "union")
                    ),
                    "incorrect recalibrated daily summary",
                )
        require(not f.read(1) and next(daily, None) is None, "extra warm-up data")
    require(old.hexdigest() == RECEIPTS[symbol], "changed original inputs")
    require(new.hexdigest() == DIGESTS[symbol], "changed warm-up receipt")
    return {
        "history": history,
        "starts": LENGTH,
        "largest_excess": float(max(excess)),
        "mean_sign_flips": {
            day: [float(costs[k][day]["mean"]) for k in ("original", "recalibrate")]
            for day in days
            if costs["original"][day]["mean"] * costs["recalibrate"][day]["mean"] < 0
        },
        **{k: summarize(series) for k, series in costs.items()},
    }


def verify(root=ROOT, *, folder=None):
    root = Path(root)
    folder = Path(folder) if folder else root / "lead" / "warmup"
    return {symbol: panel(root, folder, symbol) for symbol in PANELS}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, nargs="?", default=ROOT)
    p.add_argument("--folder", type=Path)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    report = verify(args.root, folder=args.folder)
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        for symbol, item in report.items():
            print(symbol, item["starts"], "complete starts per date after trimming")
            for mode in ("original", "remove_only", "recalibrate"):
                print(mode, item[mode]["reversed"], "strict reversals in 76 sessions")
