"""Construct an exact common lottery from the two archived October 14 tapes.

Run from the repository root with python -S -m scripts.common_lottery <new-file>.
A failed search is inconclusive. verify_common.py independently validates the
bounds for arbitrary laws, multiplicities and both signed ticket costs.
"""

import argparse
from collections import Counter
from fractions import Fraction
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.cent_archive import restore
from scripts.joint_certificate import inspect, signed_ticks, bounds, M, K, require
from scripts.lower_certificates import _extremes, _remainder, construct
from verify_placement import inputs, tapes

ROOT = Path(__file__).resolve().parents[1] / "results"
DAY, H = "2026-10-14", 222


def pair(root):
    days, _ = inputs(root / "tilt", "tilt")
    index = list(days).index(DAY)
    with TemporaryDirectory() as tmp:
        newer = Path(tmp) / "cents"
        restore(root, root / "midpoint/cents.zip", "cents", newer)
        vectors = [tapes(p / "placement/tilt.npz", days)[1][index] for p in (root, newer)]
    ticks, scale = signed_ticks(vectors[0] + vectors[1])
    n = len(vectors[0])
    return ticks[:n], ticks[n:], scale


def ranked(v):
    return sorted(range(len(v)), key=lambda i: (-v[i], i))[:M]


def crossing(a, b, support, h, minima):
    """Maximize the lower envelope of affine companion costs by exact cuts.

    Each choice of cheapest companions gives an upper supporting line to the
    concave bound. Start with the active line at either endpoint. At their
    crossing, replace the line with the same slope sign if there is a gap.
    The envelope has finitely many affine pieces. At equality both current
    lines certify a maximum. This case has nonzero slopes of opposite signs.
    """
    def line(w):
        x, y = w.numerator, w.denominator - w.numerator
        order = sorted(support, key=lambda i: (-x * a[i] - y * b[i], i))
        cold = (K - 1) * h
        require(cold >= 1 and h + cold <= len(order), "insufficient companion slots")
        ids = order[:h] + order[-cold:]
        gaps = [sum(v[i] for i in ids) - low for v, low in zip((a, b), minima, strict=True)]
        return gaps[0] - gaps[1], gaps[1], order

    left = line(Fraction(0))
    right = line(Fraction(1))
    require(left[0] > 0 > right[0], "need interior crossing")
    while True:
        weight = Fraction(right[1] - left[1], left[0] - right[0])
        require(0 < weight < 1, "no interior crossing")
        ceiling = weight * left[0] + left[1]
        active = line(weight)
        value = weight * active[0] + active[1]
        if value == ceiling:
            mix = Fraction(-right[0], left[0] - right[0])
            return weight, mix, value, left[2], right[2]
        require(value < ceiling and active[0] != 0, "degenerate lower envelope")
        if active[0] > 0:
            left = active
        else:
            right = active


def compatible(a, b, order, h):
    """Use conservative costs so the sign of every row is valid on both tapes."""
    weak = list(map(min, a, b))
    strong = list(map(max, a, b))
    high = _extremes(weak, order, h)
    rest = _remainder(strong, order[h:len(order) - (K - 1) * h])
    require(high is not None and rest is not None, "no common packing found")
    return high + rest


def compress(rows):
    return [[count, *row] for row, count in sorted(Counter(rows).items())]


def solve(root=ROOT):
    a, b, scale = pair(root)
    first, second = ranked(a), ranked(b)
    require(set(first) == set(second) and set(first[:H]) == set(second[:H]), "different support")
    minima = []
    for v, order in ((a, first), (b, second)):
        low, _, h = bounds(v, order, K)
        require(h == H, "different companion cut")
        minima.append(low)
    weight, mix, value, left, right = crossing(a, b, first, H, minima)
    lrows, rrows = [compatible(a, b, order, H) for order in (left, right)]
    solo = construct(b, second)
    require(solo is not None, "no individual optimum")
    for v, low in zip((a, b), minima, strict=True):
        x, y = [inspect(rows, set(first), v).overrun for rows in (lrows, rrows)]
        require((mix * x + (1 - mix) * y) / K - low == value, "open gap")
    print(f"Weight {weight}, mix {mix}, premium {float(value / (M * scale)):.15g}")
    return dict(date=DAY, h=H, weight=str(weight), mix=str(mix),
                cents=compress(solo), left=compress(lrows), right=compress(rrows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--results", type=Path, default=ROOT)
    args = parser.parse_args()
    data = json.dumps(solve(args.results), separators=(",", ":"), sort_keys=True)
    with args.output.open("xb") as dest:
        with gzip.GzipFile(fileobj=dest, mode="wb", filename="", mtime=0) as out:
            out.write((data + "\n").encode("ascii"))


if __name__ == "__main__":
    main()
