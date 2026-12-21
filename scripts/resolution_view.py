"""Build a standalone viewer of the validated width report and table splits."""

import argparse
import json
from pathlib import Path

from scripts.resolution_figure import svg
from verify_resolution import check_release, load, require, summarize, unique


MARK = "__RESOLUTION__"


def bundle(report, entries):
    """Bind every displayed split to the reported integer counts after audit."""
    check_release(report)
    days = report["days"]
    require(len(days) == 76 and summarize(days) == report, "changed width summary")
    require(set(entries) == {day for day, info in days.items() if info["direct"]}, "direct dates")
    parts = {}
    for day, rows in entries.items():
        counts = days[day]["breaches"]
        require(len(rows) == len(counts) - 1 == 31, "missing alternatives")
        parts[day] = {}
        for q, item in enumerate(rows, 2):
            require(item["q"] == q and item["breaches"] == counts[q - 1], "incorrect width")
            pair = item["parts"]
            if q in days[day]["direct"]:
                require(not pair and item["rows"], "missing direct table")
            else:
                require(len(pair) == 2 and sum(pair) == q and not item["rows"], "expected two parts")
                require(
                    all(type(i) is int and 1 <= i < q for i in pair)
                    and sum(counts[i - 1] for i in pair) == counts[q - 1],
                    "wrong split",
                )
                parts[day][str(q)] = pair
    return dict(parts=parts, days=days, widths=report["widths"])


def render(data, template):
    require(template.count(MARK) == 1, "one expected report slot")
    text = json.dumps(data, allow_nan=False, separators=(",", ":"), sort_keys=True)
    return template.replace(MARK, text.replace("<", r"\u003c"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("html", type=Path)
    p.add_argument("figure", type=Path)
    args = p.parse_args()
    report = json.loads((args.folder / "report.json").read_bytes(), object_pairs_hook=unique)
    data = bundle(report, load(args.folder / "tables.json.gz"))
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    for path, content in ((args.html, render(data, template)), (args.figure, svg(report))):
        with path.open("x", encoding="utf-8", newline="\n") as f:
            f.write(content)


if __name__ == "__main__":
    main()
