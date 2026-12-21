"""Build the offline nine-stall explorer from the two recorded ticket panels.

Run python -B -S scripts/ticket_view.py results ticket.html from the repo root.
Check the recorded schedules and levels before rounding anything for display.
"""

import argparse
from fractions import Fraction
import gzip
from itertools import islice
import json
from math import ceil
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import ticket_prices as prices  # noqa: E402
from scripts.ticket_bound import PPM, check  # noqa: E402
import verify_ceiling as ceiling  # noqa: E402
from verify_reserve import read_json, records, require  # noqa: E402
from verify_ticket import DAILY, POLICIES, numeric, panel_dates, summarize  # noqa: E402


PANELS = ("ETHUSDT", "BTCUSDT")
WINDOW = 60  # Half-second starts. The last window has 57.
TEMPLATE = Path(__file__).with_name("ticket_view.html")


def upper_millionths(value):
    """Round the exact continuous ceiling outward, including near zero."""
    return ceil(value * 10**10) / 10**4


def hindsight(path, rows, stream, checked):
    """Verify the Average maximum and one legal nine-start witness per bound.

    The full release audit separately checks grid attainment, every unshown
    level and global optimality of the submitted adversarial schedules.
    """
    require(
        len(rows) == len(ceiling.METHODS) and all(list(row) == ceiling.FIELDS for row in rows),
        "ceiling fields",
    )
    gains = ceiling.day_check(path, iter(rows), stream, exact=False)
    day = path.stem
    average = Fraction(rows[0]["regret_exact"])
    require(float(average) == checked[day, "average"]["regret"], "ceiling baseline")
    grid = [gains[m] for m in ("r0", "r49", "r99")]
    bound = gains["continuous_bound"]
    require(bound >= grid[0] >= grid[1] >= grid[2], "hindsight order")
    online = [float(average) - checked[day, m]["regret"] for m in ("r0", "r49", "r99")]
    require(
        all(a <= float(b) + 1e-15 for a, b in zip(online, grid, strict=True)),
        "online saving exceeds certificate",
    )
    require(bound < Fraction(1, 200), "ceiling reaches the target")
    return dict(
        online=[round(a * 1e6, 4) for a in online],
        grid=[round(float(b * 10**6), 4) for b in grid],
        upper=upper_millionths(bound),
        average=upper_millionths(average),
        floor=-upper_millionths(bound - average),
        ids=list(map(int, rows[-1]["starts"].split())),
        expert=int(rows[-1]["expert"]),
    )


def receipt(ids, expert, selected, costs, controls, unit):
    """Hold both the nine starts and the comparison forecast fixed across rows."""
    reference = controls[expert]
    parts = [costs[selected][i] - reference[i] for i in ids]
    totals = [sum(row[i] - reference[i] for i in ids) for row in costs]
    require(sum(parts) == totals[selected], "receipt sum")
    return dict(
        ids=ids,
        expert=expert,
        parts=[round(1_000_000 * x / unit, 4) for x in parts],
        same=[round(1_000_000 * x / (prices.K * unit), 4) for x in totals],
    )


def snapshots(levels, accounts, starts):
    """Store every half-minute and each exact start referenced by any schedule.

    The first five values are interpolation levels in producer order. For each
    reserve, the next two are prior and total charges in thousandths of a
    millionth. Rounding here affects the display only.
    """
    require(len(levels) == 5 and levels[0] and len(accounts) == 3, "trace shape")
    n = len(levels[0])
    require(
        all(len(col) == n for col in (*levels, *accounts)) and all(0 <= i < n for i in starts),
        "trace dimensions",
    )

    def sample(start, end):
        length = end - start
        values = [round(sum(col[start:end]) / length, 2) for col in levels]
        if length == 1:
            values = [int(v) for v in values]
        for account in accounts:
            for column in zip(*account[start:end], strict=True):
                values.append(round(sum(column) * 1000 / (length * PPM)))
        return values

    windows = [sample(i, min(i + WINDOW, n)) for i in range(0, n, WINDOW)]
    picks = {i: sample(i, i + 1) for i in sorted(starts)}
    return windows, picks


def movement(base, target, levels, starts):
    """Displacement-weighted level, excluding probability vectors that do not change."""
    distance = [
        sum(abs(q - p) for x, y in zip(a, b, strict=True) for p, q in zip(x, y, strict=True))
        for a, b in zip(base, target, strict=True)
    ]
    n = len(distance)
    require(n and all(len(col) == n for col in levels), "movement lengths")

    def ratios(first, last):
        size = sum(distance[first:last]) * prices.LEVELS
        if not size:
            return [None] * len(levels)
        return [
            round(100 * sum(col[i] * distance[i] for i in range(first, last)) / size, 5)
            for col in levels
        ]

    return dict(
        stationary=distance.count(0),
        session=ratios(0, n),
        windows=[ratios(i, min(i + WINDOW, n)) for i in range(0, n, WINDOW)],
        no_change=sorted(i for i in starts if not distance[i]),
    )


def session(path, day, rows):
    """Expand one tape once, independently repricing each submitted maximum."""
    base, target, labels, levels, payload = prices._load(path)
    controls, shift = prices._controls(payload)
    losses = prices._losses(base, target, labels, levels, controls[0], shift)
    costs = [controls[0], *losses]
    unit = prices.SCALE << shift
    checks, display, starts = {}, [], set()
    for j, (name, row) in enumerate(zip(POLICIES, rows, strict=True)):
        require(
            tuple(row) == DAILY and row["date"] == day and row["policy"] == name,
            f"{day} policy order",
        )
        expected = prices._row(name, costs[j], controls, unit, levels[j - 1] if j else None)
        worst, regret = (
            [int(i) for i in row[key].split()] for key in ("worst_indices", "regret_indices")
        )
        expected.pop("check")(worst, regret)
        starts.update(worst + regret)
        for key in ("worst", "regret", "fraction", "late"):
            require(float(row[key]) == expected[key], f"{day} {name} {key}")
        for key in ("breach", "expert", "zeros"):
            require(row[key] == str(expected[key]), f"{day} {name} {key}")
        require(j < 3 or not expected["breach"], "nine-start guarantee")
        checks[day, name] = expected
        display.append(
            dict(
                mean=round(expected["fraction"] * 100, 4),
                late=round(expected["late"] * 100, 4),
                zeros=expected["zeros"],
                breach=expected["breach"],
                worst=receipt(worst, 0, j, costs, controls, unit),
                regret=receipt(regret, expected["expert"], j, costs, controls, unit),
            )
        )
    accounts = [
        check(base, target, labels, col, floor)
        for col, floor in zip(levels[2:], (0, 49, 99), strict=True)
    ]
    windows, picks = snapshots(levels, accounts, starts)
    saving = checks[day, "average"]["regret"] - checks[day, "r49"]["regret"]
    return dict(
        rows=display,
        windows=windows,
        picks=picks,
        saving=saving * 1e6,
        movement=movement(base, target, levels, starts),
    ), checks


def panel(folder):
    days = panel_dates(folder, "tilt")
    require(days and POLICIES == ("average", *prices.ARMS), "empty panel or policy mismatch")
    require(
        {p.stem for p in (folder / "tapes").glob("*.npz")} == set(days),
        "unexpected ticket calendar",
    )
    dates, checked = {}, {}
    stream = records(folder / "daily.csv")
    certificates = folder.parents[1] / "ceiling" / folder.name
    witness = records(certificates / "daily.csv")
    with gzip.open(certificates / "levels.u16.gz", "rb") as levels:
        for day in days:
            path = folder / "tapes" / (day + ".npz")
            rows = list(islice(stream, len(POLICIES)))
            dates[day], truth = session(path, day, rows)
            checked.update(truth)
            group = list(islice(witness, len(ceiling.METHODS)))
            dates[day]["ceiling"] = hindsight(path, group, levels, truth)
        require(next(witness, None) is None and not levels.read(1), "extra ceiling data")
    require(next(stream, None) is None, "extra policy-day")
    summary = summarize(folder.name, days, checked)
    numeric(read_json(folder / "summary.json"), summary, folder.name)
    means = summary["means"]
    primary = summary["intervals"].get("saving_r49")
    return dict(
        dates=dates,
        saved=[
            round((means[p]["regret"] - means["r49"]["regret"]) * 1e6, 4)
            for p in ("average", "r0", "r99")
        ],
        interval=[round(primary[k] * 1e6, 4) for k in ("lo7", "hi7")] if primary else None,
        material=summary["material"],
        breaches=[means[p]["breaches"] for p in POLICIES],
    )


def render(data):
    template = TEMPLATE.read_text(encoding="utf8")
    token = "__TICKET_DATA__"
    require(template.count(token) == 1, "ticket template marker")
    encoded = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return template.replace(token, encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    root = args.results / "ticket"
    data = {symbol: panel(root / symbol) for symbol in PANELS}
    page = render(data)
    args.destination.write_text(page, encoding="utf8", newline="\n")
    print(f"{args.destination} · {len(page.encode('utf8')):,} bytes · all displayed days verified")


if __name__ == "__main__":
    main()
