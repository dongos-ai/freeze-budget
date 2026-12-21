"""Export verified, causal requests for the C++ benchmark. Run as a module."""

import argparse
from pathlib import Path

import verify_reserve as check


def export(output):
    folder = check.ARCHIVE
    dates = check.verify(folder)["certificates"]
    rows = check.records(folder / "reserve_paths.csv")
    temporary = output.with_suffix(output.suffix + ".tmp")
    with temporary.open("w", encoding="ascii", newline="\n") as stream:
        print("FBR1", len(dates), check.STARTS, file=stream)
        for day in dates:
            data = check.read_json(folder / "certificates" / (day + ".json.gz"))
            print(day, file=stream)
            for i, level in enumerate(data["levels"]):
                row = next(rows)
                check.require(row["date"] == day and int(row["origin"]) == i, "misaligned path")
                # Export only the label that is due, never a future outcome tape.
                slot, label = (i - 2, data["labels"][i - 2]) if i >= 2 else (-1, -1)
                ticks = [x for k in ("base", "target") for p in data[k][i] for x in p]
                print(
                    i,
                    slot,
                    label,
                    *ticks,
                    level,
                    row["settled"],
                    row["reserved_total"],
                    file=stream,
                )
        check.require(next(rows, None) is None, "extra path rows")
    temporary.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    export(parser.parse_args().output)
