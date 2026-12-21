"""Recalibrate and reset the two Bybit clocks with an observed 60-second history.

The independent reader needs only per-start charges. We reuse the six
published expert losses after requiring bitwise agreement on every start.
"""

import argparse
import gzip
import json
from pathlib import Path
from struct import Struct

import numpy as np

from scripts.lead_fit import N, TRIM, train
from scripts.ticket_inputs import ASSETS, preflight
from scripts.ticket_study import charged, schedule
from src.late import protect_late
from src.reserve import SCALE
from src.venues import sessions, table
from verify_reserve import require

ITEM = Struct("<10sd")


def encode(values, baseline):
    """Use an unsigned 80-bit numerator and an unrounded binary64 comparator."""
    out = bytearray()
    for amount, reference in zip(values, baseline, strict=True):
        require(0 <= amount <= SCALE and 0 <= reference <= 1, "invalid paired bill")
        out.extend(ITEM.pack(int(amount).to_bytes(10, "little"), reference))
    return out


def extrema(values, controls):
    # Reverse dynamic program. The reader independently recomputes prices
    # from the ledger and the original expert tapes by a forward recurrence.
    ratios = [[float(v).as_integer_ratio() for v in column] for column in controls.T]
    d = max(b for row in ratios for _, b in row)
    prices = []
    for ref in ratios:
        diff = [v * d - a * (d // b) * SCALE for v, (a, b) in zip(values, ref, strict=True)]
        prices.append(schedule(diff)[0])
    require(prices[0] * 10_000 <= 9 * d * SCALE, "loss limit")
    return prices, 9 * d * SCALE


def evaluate(stage, root, symbol, day, predict):
    path = Path("tapes") / (day + ".npz")
    with (
        np.load(stage / "grids" / "bybit" / (day + ".npz"), allow_pickle=False) as data,
        np.load(root / "ticket" / symbol / path, allow_pickle=False) as ticket,
        np.load(root / "lead" / symbol / path, allow_pickle=False) as lead,
    ):
        grid = data["grid"]
        expected = ticket["labels"][1 + TRIM :]
        experts = np.column_stack((ticket["controls"][1 + TRIM :, 1:], lead["controls"][TRIM:, 1:]))
    payload = bytearray(day.encode("ascii"))
    rows = []
    for k, name in enumerate(("ordinary", "early")):
        base, proposal, truth, controls = predict(grid, k)
        np.testing.assert_array_equal(truth, expected)
        require(
            controls[:, 1:].tobytes() == experts[:, 3 * k : 3 * k + 3].tobytes(),
            "warm-up changed a reference forecast",
        )
        issued = protect_late(base, proposal, truth, 49, k)
        costs = charged(issued, truth)
        require(len(costs) == N - TRIM, "wrong warm-up length")
        payload.extend(encode(costs, controls[:, 0]))
        prices, unit = extrema(costs, np.column_stack((controls[:, 0], experts)))
        rows.append(
            dict(
                date=day,
                clock=name,
                mean=sum(costs) / (SCALE * len(costs)),
                worst=prices[0] / unit,
                own=max(prices[1 + 3 * k : 4 + 3 * k]) / unit,
                union=max(prices[1:]) / unit,
            )
        )
    return payload, rows


def run(stage, root, out, symbol):
    source = root / "ticket" / symbol
    if out.resolve().is_relative_to(root.resolve()):
        raise ValueError("write outside source results")
    preflight(stage, source, symbol)
    days = sessions(source, "tilt", "bybit")
    require(len(days) == 76, "incomplete warm-up panel")
    dest = out / symbol
    dest.mkdir(parents=True, exist_ok=False)
    rows = []
    with (
        train(stage, source, warmup=True) as (predict, info),
        (dest / "charges.bin.gz").open("xb") as stream,
        gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as compressed,
    ):
        (dest / "fit.json").write_text(
            json.dumps(info, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="ascii",
            newline="\n",
        )
        for day in days:
            payload, daily = evaluate(stage, root, symbol, day, predict)
            compressed.write(payload)
            rows.extend(daily)
            print(symbol, day, "matched six experts", flush=True)
    table(dest / "daily.csv", rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("symbol", choices=ASSETS)
    p.add_argument("stage", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    run(args.stage, args.root, args.out, args.symbol)
