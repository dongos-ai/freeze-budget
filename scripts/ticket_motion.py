"""Measure issued probability movement on the archived Ticket and Late panels.

This descriptive check leaves the original mean interpolation levels intact.
It reconciles the tapes with the daily level summaries. Use verify_ticket.py
and verify_late.py with --exact to check the level decisions and losses.
"""

import argparse
import gzip
import json
from pathlib import Path
from struct import unpack
import sys

ROOT = Path(__file__).resolve().parents[1] / "results"
if not __package__:
    sys.path.insert(0, str(ROOT.parent))

from scripts.ticket_prices import AGES, ARMS, GRID, LEVELS, N, _load  # noqa: E402
from verify_late import ARMS as DELAYS, KEYS  # noqa: E402
from verify_reserve import number, read_json, records, require  # noqa: E402
from verify_ticket import (  # noqa: E402
    DAILY, PANELS, TAPES, check_identity, panel_dates, tape_digest,
)

LATE = tuple(name for name, _ in DELAYS)
METHODS = (*ARMS, *LATE[1:])  # Late's original levels are Ticket r49.


def summarize(tapes):
    """Pool starts over days. One changed age makes a proposal nonstationary.

    Let w_i be the L1 distance in integer ticks across all four ages.
    Actual movement is exactly w_i * level_i / LEVELS ticks. Dividing by
    twice the grid gives total variation, then average across all ages,
    including unchanged ones. All sums are integer until the final ratios.
    """
    dates = starts = moving = mass = 0
    totals = {m: [0] * 5 for m in METHODS}
    for base, target, columns in tapes:
        require(len(base) > 0 and set(columns) == set(METHODS), "empty day or wrong policy set")
        dates += 1
        weights = [
            sum(
                abs(x - y)
                for a, b in zip(before, after, strict=True)
                for x, y in zip(a, b, strict=True)
            )
            for before, after in zip(base, target, strict=True)
        ]
        starts += len(weights)
        moving += sum(w > 0 for w in weights)
        mass += sum(weights)
        for name, levels in columns.items():
            total, active, amount, moved, full = totals[name]
            for k, w in zip(levels, weights, strict=True):
                require(type(k) is int and 0 <= k <= LEVELS, "invalid level")
                total += k
                if w:
                    active += k
                    amount += k * w
                    moved += k > 0
                else:
                    full += k == LEVELS
            totals[name] = total, active, amount, moved, full
    require(dates, "empty panel")
    scale = 2 * GRID * AGES * starts
    arms = {
        name: dict(
            mean_level=total / (LEVELS * starts),
            moving_level=active / (LEVELS * moving) if moving else None,
            l1_fraction=amount / (LEVELS * mass) if mass else None,
            tv_per_age=amount / (LEVELS * scale),
            moved=moved,
            stationary_full=full,
        )
        for name, (total, active, amount, moved, full) in totals.items()
    }
    return dict(
        dates=dates, starts=starts, stationary=starts - moving, moving=moving,
        stationary_share=(starts - moving) / starts, proposal_tv_per_age=mass / scale,
        ticket={name: arms[name] for name in ARMS},
        late={name: arms["r49" if name == "original" else name] for name in LATE},
    )


def _match(rows, day, name, levels, primary=None):
    """Check date, column identity and the stored summaries of level decisions."""
    row = next(rows, None)
    header = DAILY if primary is None else tuple(KEYS)
    require(row and tuple(row) == header and row["date"] == day and row["policy"] == name,
            f"{day} {name} daily row order")
    tail = levels[-600:]
    require(
        number(row["fraction"]) == (sum(levels) / (len(levels) * LEVELS) if levels else 0)
        and number(row["late"]) == (sum(tail) / (len(tail) * LEVELS) if tail else 0)
        and row["zeros"] == str(levels.count(0)),
        f"{day} {name} daily levels",
    )
    if primary is not None:
        changed = sum(k != a for k, a in zip(levels, primary, strict=True))
        higher = sum(k > a for k, a in zip(levels, primary, strict=True))
        require(row["changed"] == str(changed) and row["higher"] == str(higher),
                f"{day} {name} changed levels")


def _days(ticket, late, days):
    regular = records(ticket / "daily.csv")
    delayed = records(late / "daily.csv")
    with gzip.open(late / "levels.u16.gz", "rb") as stream:
        for day in days:
            base, target, _, levels, _ = _load(ticket / "tapes" / (day + ".npz"))
            columns = dict(zip(ARMS, levels, strict=True))
            _match(regular, day, "average", [])
            for name in ARMS:
                _match(regular, day, name, columns[name])
            primary = columns["r49"]
            _match(delayed, day, "original", primary, primary)
            for name in LATE[1:]:
                raw = stream.read(2 * N)
                require(len(raw) == 2 * N, f"{day} truncated late levels")
                columns[name] = unpack(f"<{N}H", raw)
                _match(delayed, day, name, columns[name], primary)
            yield base, target, columns
        require(not stream.read(1), "extra late levels")
        require(next(regular, None) is None and next(delayed, None) is None, "extra daily rows")


def analyze(root=ROOT):
    root = Path(root)
    result = {}
    for name in PANELS:
        folder = root / "ticket" / name
        check_identity(folder, read_json(folder / "bybit-fit.json"))
        days = panel_dates(folder, "tilt")
        require(tape_digest(folder, days) == TAPES[name], f"{name} changed ticket inputs")
        result[name] = summarize(_days(folder, root / "late" / name, days))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    panels = analyze(args.root)
    if args.json:
        print(json.dumps(panels, indent=2, allow_nan=False))
        return

    def share(x):
        return "n/a" if x is None else f"{x:.4%}"

    for symbol, panel in panels.items():
        print(f"{symbol}  {panel['stationary']:,}/{panel['starts']:,} unchanged proposals "
              f"({panel['stationary_share']:.2%})")
        print(f"Mean proposed total variation per age {panel['proposal_tv_per_age']:.8f}")
        print("method            level     on moving   L1 fraction     TV per age     moved")
        for group in ("ticket", "late"):
            for name, row in panel[group].items():
                print(f"{group + '/' + name:<15}{share(row['mean_level']):>9}"
                      f"{share(row['moving_level']):>14}{share(row['l1_fraction']):>14}"
                      f"{row['tv_per_age']:15.8f}{row['moved']:10,}")


if __name__ == "__main__":
    main()
