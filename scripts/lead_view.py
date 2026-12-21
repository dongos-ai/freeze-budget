"""Price the six-expert panel and embed the receipts for a local browser."""

import argparse
import json
from pathlib import Path

from verify_cross import verify
from verify_reserve import require


def render(report):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    marker = "__CROSS_PAYLOAD__"
    require(template.count(marker) == 1, "lead view marker")
    encoded = json.dumps(report, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return template.replace(marker, encoded.replace("<", "\\u003c"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--folder", type=Path)
    args = parser.parse_args()
    report = verify(args.root, folder=args.folder, details=True)
    args.out.write_text(render(report), encoding="utf8", newline="\n")
    print(sum(x["witnesses"] for x in report.values()), "expert schedules checked")
