"""Trace one lagged midpoint through the fitted Bybit forests and both accounts.

Run python -B -m scripts.roundoff_trace INPUT OUT.json.gz after both midpoint
fits. The directions grid preserves the original travel column. Evaluate that
grid in the historical binary64 mode, then compare against the Cents replay.
The packet carries two endpoint pairs, split and leaf receipts, local
probabilities, gains and sparse level edits. It omits the books and forests.
"""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from scripts.cent_prepare import _cache
from src.policy import FIRST
from src.quotes import features
from src.reserve import blend, capped, predictions, protect, protect_tail, rate_fraction, score
from src.tilt import protect_tilt
from src.venues import calibrated
from verify_reserve import read_json, records, require

ROOT = Path(__file__).resolve().parents[1] / "results"
DAY, ROW, COLUMN = "2026-10-14", 2202, 13
START = ROW - (FIRST - 1)
SPAN = 244  # Eligible history i-244 through i-5, inclusive.


def path(nodes, root, x):
    visited = []
    j = int(root)
    require(0 <= j < len(nodes), "invalid forest root")
    while True:
        visited.append(j)
        value, feature, left, right = nodes[j]
        if feature == -1:
            return visited
        # C++ promotes the stored float to double for the comparison.
        require(0 <= feature < len(x), "invalid forest feature")
        child = int(left if float(x[int(feature)]) <= float(value) else right)
        require(j < child < len(nodes), "invalid forest edge")
        j = child


def explain(model, old, new):
    """Record the first fork and leaves, retaining addition order for exact replay."""
    nodes, roots, bias = (model[k] for k in ("nodes", "starts", "biases"))
    logits = bias.copy()
    leaves, affected, forks = {}, set(), []
    for j, root in enumerate(roots):
        h, c = (j // 225, j % 3)
        a, b = path(nodes, root, old), path(nodes, root, new)
        leaf = float(nodes[a[-1], 0])
        logits[h, c] += leaf
        leaves.setdefault((h, c), []).append(leaf)
        if a == b:
            continue
        pivot = next(k for k, (u, v) in enumerate(zip(a, b)) if u != v)
        fork = a[pivot - 1]
        threshold, feature, left, right = nodes[fork]
        require(
            feature == COLUMN and a[pivot] == right and b[pivot] == left,
            "unexpected forest divergence",
        )
        forks.append([j, fork, float(threshold), a[-1], b[-1], float(nodes[b[-1], 0])])
        affected.add((h, c))
    require(forks, "no split changes")
    streams = [[h, c, float(bias[h, c]), leaves[h, c]] for h, c in sorted(affected)]
    return dict(logits=logits.tolist(), forks=forks, streams=streams)


def replay(bank, rate, labels, weight):
    actions = predictions(bank, rate)
    base = blend(actions, weight)
    freq = actions[:, :, 1]
    gain = rate_fraction(base, freq, labels)
    preferred = base + gain[:, None, None] * (freq - base)
    target = protect_tail(base, capped(actions, preferred, 0.20), 0.50)
    accounts = (protect(base, target, labels), protect_tilt(base, target, labels))
    return base, gain, accounts


def changed(a, b):
    return np.flatnonzero((a != b).reshape(len(a), -1).any(axis=1)).tolist()


def trace(bundle, root=ROOT):
    (digest,) = [
        r["sha256"]
        for r in records(root / "tilt/inputs_tilt.csv")
        if r["date"] == DAY and r["venue"] == "bybit"
    ]
    caches = [bundle / key for key in ("directions", "cents")]
    grids, marks, info = zip(
        *(_cache(p / "grids/bybit" / (DAY + ".npz"), digest) for p in caches), strict=True
    )
    for metadata, p in zip(info, caches, strict=True):
        require(
            metadata["date"] == DAY
            and metadata["venue"] == "bybit"
            and metadata["status"] == "ok"
            and metadata.pop("feature_basis") == p.name,
            "wrong intervention grid",
        )
    require(info[0] == info[1], "grid metadata differs")
    np.testing.assert_array_equal(marks[0], marks[1])
    np.testing.assert_array_equal(grids[0][:, :6], grids[1][:, :6])
    x, y, rate, load, valid = features(grids[0])
    for g, basis in zip(grids, ("directions", "cents"), strict=True):
        other, *rest = features(g, basis=basis)
        for a, b in zip((y, rate, load, valid), rest, strict=True):
            np.testing.assert_array_equal(a, b)
        if basis == "directions":
            np.testing.assert_array_equal(x, other)
    require(np.argwhere(x != other).tolist() == [[ROW, COLUMN]], "feature support")
    pairs = np.rint(grids[0][[ROW - 4, ROW]][:, [2, 1]] * 100).astype(int)
    np.testing.assert_array_equal(pairs / 100, grids[0][[ROW - 4, ROW]][:, [2, 1]])

    with np.load(caches[0] / "bybit-forest.npz") as a, np.load(caches[1] / "bybit-forest.npz") as b:
        require(sorted(a.files) == sorted(b.files), "forest fields")
        for name in a.files:
            np.testing.assert_array_equal(a[name], b[name])
        forest = explain(a, x[ROW], other[ROW])
    model, _, _ = calibrated(caches[0], "bybit")
    with model:
        old, new = (model.score(v, "atomic")[0][:, 3:] for v in (x, other))
    require(changed(old, new) == [ROW], "raw prediction change support")
    labels = y[FIRST:-1]
    weight = np.array(read_json(root / "venues/bybit-fit.json")["weights"]["average"])
    before, gain, original = replay(old, rate, labels, weight)
    after, revised, cents = replay(new, rate, labels, weight)
    require(changed(before, after) == [START], "Average change support")
    require(changed(original[0].base, cents[0].base) == [START], "rounded Average support")
    touched = changed(original[0].target, cents[0].target)
    require(all(i == START or 5 <= i - START <= SPAN for i in touched), "proposal spillover")
    ticket = root / "ticket/BTCUSDT/tapes" / (DAY + ".npz")
    with np.load(ticket) as published:
        for key, value in (
            ("base", cents[0].base),
            ("target", cents[0].target),
            ("labels", labels),
        ):
            np.testing.assert_array_equal(value, published[key])
        np.testing.assert_array_equal(score(after, labels), published["controls"][:, 0])
        for j, acc in enumerate(cents):
            np.testing.assert_array_equal(acc.steps, published["levels"][:, j])
    levels = {}
    for name, a, b in zip(("guarded", "tilted"), original, cents, strict=True):
        levels[name] = [[i, int(a.steps[i])] for i in changed(a.steps, b.steps)]
    return dict(
        date=DAY,
        row=ROW,
        start=START,
        feature=COLUMN,
        bid_ask_cents=pairs.tolist(),
        delta=[float(v[ROW, COLUMN]) for v in (x, other)],
        forest=forest,
        bank=old[ROW - SPAN : ROW + SPAN + 1].tolist(),
        revised_bank=new[ROW].tolist(),
        average=[a[START].tolist() for a in (before, after)],
        gains=[g[START : START + SPAN + 1].tolist() for g in (gain, revised)],
        levels=levels,
        proposal_changes=touched,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    packet = trace(args.bundle)
    raw = (json.dumps(packet, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")
    if args.output.suffix == ".gz":
        raw = gzip.compress(raw, mtime=0)
    args.output.write_bytes(raw)
    print(DAY, len(packet["forest"]["forks"]), "split changes,", len(raw), "bytes")
