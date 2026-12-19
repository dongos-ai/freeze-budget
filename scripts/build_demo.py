"""Compile the offline viewer from aggregate tables only. No raw data or fitted weights."""

import csv
import json
from pathlib import Path
import sys
from clock_figure import read as read_timings

ROOT = Path(__file__).resolve().parents[1]


def build(folder=ROOT / "results", dest=ROOT / "index.html"):
    def rows(name):
        with (folder / name).open(encoding="utf8") as f:
            return list(csv.DictReader(f))

    good = [
        r["day"] for r in rows("quality.csv") if r["quality_pass"] == "1" and r["day"] >= "2024"
    ]
    daily = {(r["day"], r["policy"]): r for r in rows("daily.csv")}
    btc = json.loads((folder / "summary.json").read_text())
    eth = json.loads((folder / "eth/summary.json").read_text())
    market = []
    for key, field, k in [
        ("regret_43", "regret_43", 43),
        ("regret", "primary", 432),
        ("regret_2160", "regret_2160", 2160),
    ]:
        market.append(
            dict(
                asset="BTC",
                k=k,
                stat=btc["effects"][field],
                rows=[
                    [
                        day,
                        float(daily[(day, "average")][key]),
                        float(daily[(day, "guard")][key]),
                    ]
                    for day in good
                ],
            )
        )
    for count, field in [
        (432, "one_at_one_vs_average"),
        (2160, "one_at_five_vs_average"),
    ]:
        market.append(
            dict(
                asset="ETH",
                k=count,
                stat=eth[field],
                rows=[
                    [
                        r["day"],
                        float(r[f"fit_average_test_{count}"]),
                        float(r[f"fit_{count}_test_{count}"]),
                    ]
                    for r in rows("eth/daily.csv")
                ],
            )
        )
    source = (ROOT / "scripts" / "viewer.html").read_text(encoding="utf8")
    payload = json.dumps(market, separators=(",", ":"), allow_nan=False)
    times, service = read_timings(folder)
    samples = json.dumps(
        {"modes": times, "limit": service["unlimited_loss"]},
        separators=(",", ":"),
        allow_nan=False,
    )
    dest.write_text(
        source.replace("__TABLES__", payload).replace("__CLOCK__", samples),
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    if len(sys.argv) == 3:
        build(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        build()
