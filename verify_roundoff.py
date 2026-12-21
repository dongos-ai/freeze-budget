"""Replay the October 14 midpoint mechanism using only Python 3.10+.

Condition on the deposited endpoint pairs, forest decisions and local model
outputs. The raw book and fitted trees require FULL=1 bash midpoint.sh. Recheck
the split arithmetic, probabilities, trailing fit, projected proposals,
integer decisions and every recorded loss on both representations.
"""

import argparse
from bisect import insort
import gzip
from hashlib import sha256
from itertools import product
import json
from math import exp, fsum, isfinite, sqrt, ulp
from pathlib import Path
from struct import iter_unpack, pack, unpack
from tempfile import TemporaryDirectory
import zlib

from scripts.cent_archive import restore
from scripts.ticket_prices import _load
from verify_features import read as feature_rows
from verify_placement import POLICIES, ROOT, inputs, tapes
from verify_reserve import liability, read_json, require
from verify_tilt import B, D, M, N, Q, charges, score_at

DAY, INPUT, FEATURE = "2026-10-14", 2202, 13
START = INPUT - 120
WINDOW, DELAY = 240, 5
SPAN = WINDOW + DELAY - 1
PACKET_BYTES = 162_698
PACKET_SHA = "73c2df25c757bb9f64f216a251dce7110168a51704cf5bc8787b28f286ba360e"


def read_packet(path):
    """Pin all conditional inputs, including leaf IDs that need a refit to establish."""
    require(0 < path.stat().st_size <= 2 * PACKET_BYTES, "packet size")
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rb") as stream:
            raw = stream.read(PACKET_BYTES + 1)
    except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
        raise ValueError("corrupt packet") from exc
    require(len(raw) == PACKET_BYTES and sha256(raw).hexdigest() == PACKET_SHA, "packet digest")
    return json.loads(raw)


def numeric(x):
    return type(x) in (float, int) and isfinite(x)


def triple(xs):
    return (
        len(xs) == 3 and all(numeric(x) and 0 <= x <= 1 for x in xs) and abs(fsum(xs) - 1) < 1e-14
    )


def midpoint(pairs):
    require(
        all(type(x) is int for row in pairs for x in row)
        and sorted(pairs) == [[8341490, 8341520], [8341500, 8341510]],
        "price pairs in cents",
    )
    exact = [(a + b) for a, b in pairs]
    mids = [(a / 100 + b / 100) / 2 for a, b in pairs]
    require(exact[0] == exact[1] and mids[1] - mids[0] == ulp(mids[0]), "midpoint identity")
    value = unpack("<f", pack("<f", mids[1] - mids[0]))[0]
    return [value, (exact[1] - exact[0]) / 200]


def forest_receipt(forest, delta, old, new):
    """Check the changed leaf streams in stage order, never as a sum of deltas.

    A fork is [tree, first divergent node, threshold, original leaf,
    cents leaf, cents increment]. Stream entries supply all 75 original
    increments for that head/class. Unaffected logits are common inputs.
    """
    require(set(forest) == {"forks", "logits", "streams"}, "forest fields")
    logits = forest["logits"]
    require(
        len(logits) == 5 and all(len(v) == 3 and all(map(numeric, v)) for v in logits),
        "forest logits",
    )
    revised = [v.copy() for v in logits]
    changes = {}
    previous = -1
    for tree, node, threshold, a, b, leaf in forest["forks"]:
        require(
            all(type(i) is int for i in (tree, node, a, b))
            and previous < tree < 1125
            and 0 <= node < min(a, b)
            and a != b
            and numeric(threshold)
            and delta[1] <= threshold < delta[0]
            and numeric(leaf),
            "split crossing",
        )
        previous = tree
        h, offset = divmod(tree, 225)
        step, c = divmod(offset, 3)
        changes.setdefault((h, c), {})[step] = leaf
    require(changes and len(forest["streams"]) == len(changes), "changed streams")
    for h, c, bias, stream in forest["streams"]:
        require(
            type(h) is int
            and type(c) is int
            and (h, c) in changes
            and numeric(bias)
            and len(stream) == 75
            and all(map(numeric, stream)),
            "leaf stream",
        )
        replacements = changes.pop((h, c))
        before = after = bias
        for j, value in enumerate(stream):
            before += value
            after += replacements.get(j, value)
        require(before == logits[h][c], "original forest sum")
        revised[h][c] = after
    for source, bank in ((logits, old), (revised, new)):
        for row, expected in zip(source, bank, strict=True):
            z = [exp(x - max(row)) for x in row]
            total = z[0] + z[1] + z[2]
            require(
                all(abs(x / total - y) <= 5e-16 for x, y in zip(z, expected, strict=True)),
                "softmax mismatch",
            )
    affected = [h for h in range(5) if old[h] != new[h]]
    require(affected, "probabilities unchanged")
    return dict(
        forks=len(forest["forks"]),
        heads=affected,
        changed_heads=[dict(head=h, original=old[h], cents=new[h]) for h in affected],
        max_probability_shift=max(abs(old[h][c] - new[h][c]) for h in affected for c in range(3)),
    )


def score(row, labels, i):
    # Preserve the two short, ordered binary64 reductions in the saved tape.
    total = 0.0
    for h, p in enumerate(row):
        loss = 0.0
        for c, x in enumerate(p):
            d = x - (labels[i + h] == c)
            loss += d * d
        total += loss
    return total / 8


def quantize(p):
    raw = [Q * x / (p[0] + p[1] + p[2]) for x in p]
    ticks = [int(x) for x in raw]
    order = sorted(range(3), key=lambda c: ticks[c] - raw[c])
    require(0 <= Q - sum(ticks) <= 2 and min(ticks) >= 0, "quantization")
    for c in order[: Q - sum(ticks)]:
        ticks[c] += 1
    return ticks


def project(p, q, slack):
    """Largest step preserving each class cap on half the squared distance."""
    d = [b - a for a, b in zip(p, q, strict=True)]
    aa = fsum(x * x for x in d) / 2
    dot = fsum(a * b for a, b in zip(p, d, strict=True))
    step = 1.0
    for c, gap in enumerate(slack):
        linear = dot - d[c]
        if aa + linear > gap and aa > 0:
            root = sqrt(linear * linear + 4 * aa * gap)
            t = (
                (root - linear) / (2 * aa)
                if linear < 0
                else (2 * gap / (root + linear) if gap else 0.0)
            )
            step = min(step, t)
    return [a + step * b for a, b in zip(p, d, strict=True)]


def propose(actions, base, gain):
    def norm(p):
        return fsum(x * x for x in p) / 2

    # Worst regret against the three experts, then absolute class losses.
    u = [max(p[c] - norm(p) for p in actions) for c in range(3)]
    ordered = sorted(u, reverse=True)
    cut = max((fsum(ordered[:k]) - 1) / k for k in (1, 2, 3))
    center = [max(0, x - cut) for x in u]
    regret = [norm(center) - center[c] + u[c] for c in range(3)]
    cap = max(0.20, *regret)
    q = [a + gain * (b - a) for a, b in zip(base, actions[1], strict=True)]
    limited = project(center, q, [cap - r for r in regret])
    slack = [max(0.50, 0.5 + norm(base) - a) - 1 / 3 for a in base]
    return quantize(project([1 / 3] * 3, limited, slack))


def rebuild(packet, side, weights, labels, public):
    """Rebuild 245 forecasts from 489 raw model outputs and the public labels."""
    base, target, controls = (x.copy() for x in public)
    rates, averages, terms = [], [], []
    for j, original in enumerate(packet["bank"]):
        i = START - SPAN + j
        raw = packet["revised_bank"] if side and i == START else original
        # At forecast row 120+i the last sign corresponds to label i-2.
        recent = labels[i - 121 : i - 1]
        rate = [(recent.count(c) + 0.5) / 121.5 for c in range(3)]
        actions = [(raw[0], rate, ahead) for ahead in raw[1:]]
        avg = [
            [fsum(w[e] * a[e][c] for e in range(3)) for c in range(3)]
            for w, a in zip(weights, actions, strict=True)
        ]
        if i == START:
            exact = packet["average"][side]
            require(len(exact) == 4 and all(map(triple, exact)), "direct baseline")
            require(
                all(
                    abs(a - b) < 1e-15
                    for u, v in zip(avg, exact, strict=True)
                    for a, b in zip(u, v, strict=True)
                ),
                "Average mixture",
            )
            avg = exact
        control = score(avg, labels, i)
        if i != START:
            require(abs(control - controls[i]) < 2e-15, "public control")
        elif side:
            require(control == controls[i], "direct Cents control")
        else:
            controls[i] = control
        rates.append(actions)
        averages.append(avg)
        pairs = [
            (rate[c] - a, (c == labels[i + h]) - a)
            for h, v in enumerate(avg)
            for c, a in enumerate(v)
        ]
        terms.append((fsum(d * r for d, r in pairs) / 4, fsum(d * d for d, _ in pairs) / 4))

    gains = packet["gains"][side]
    require(len(gains) == SPAN + 1, "gain count")
    for delta, gain in enumerate(gains):
        i, j = START + delta, SPAN + delta
        # Direct sums avoid the original subtraction of long floating prefixes.
        linear, curve = zip(*terms[delta : delta + WINDOW], strict=True)
        expected = min(1.0, max(0.0, fsum(linear) / (0.05 + fsum(curve))))
        require(
            numeric(gain) and 0 <= gain <= 1 and abs(gain - expected) <= 5e-12, f"trailing gain {i}"
        )
        base[i] = [quantize(v) for v in averages[j]]
        target[i] = [propose(a, v, gain) for a, v in zip(rates[j], averages[j], strict=True)]
        if side:
            require(base[i] == public[0][i] and target[i] == public[1][i], f"Cents forecast {i}")
    return base, target, controls


def guarded(base, target, labels, levels):
    pending, paid = {}, 0
    for i, k in enumerate(levels):
        if i >= 2:
            paid += pending.pop(i - 2)[labels[i - 2]]
        margin = (i + 1) * B - paid
        due, active, _ = liability(pending, i, base[i], target[i], k)
        require(due <= margin, f"Guarded unaffordable {i}")
        if k < M:
            higher = liability(pending, i, base[i], target[i], k + 1)[0]
            require(higher > margin, f"Guarded successor {i}")
        pending = active


def tilted(base, target, labels, levels):
    """All cuts, with a sorted settled prefix and direct enumeration of unresolved labels."""
    pending, settled = [], []
    for i, k in enumerate(levels):
        if i >= 5:
            cost = score_at(pending.pop(0), labels, i - 5)
            insort(settled, -max(-10 * B, cost))
        row = charges(base[i], target[i], k)
        higher = charges(base[i], target[i], k + 1) if k < M else None
        rejected = higher is None
        u, v = divmod(10 * (i + 1), 11)
        # Every settled value before cut is in the top u in all completions.
        cut = max(0, u - len(pending) - 1)
        remaining = 10 * (i + 1) * B + 11 * sum(settled[:cut])
        fringe = [-x for x in settled[cut : u + 1]]
        known = labels[len(settled) : max(0, i - 1)]
        for future in product(range(3), repeat=min(i + 3, 4)):
            y = known + list(future)
            values = fringe + [max(-10 * B, score_at(r, y, j)) for j, r in enumerate(pending)]

            # The final slot is unique to the new start. Taking its worst
            # class is exact because the sorted tail is monotone in each entry.
            def feasible(candidate):
                at = len(pending)
                z = max(-10 * B, score_at(candidate[:3], y, at) + max(candidate[3]))
                ordered = sorted(values + [z], reverse=True)
                m = u - cut
                return 11 * sum(ordered[:m]) + v * ordered[m] <= remaining

            require(feasible(row), f"Tilted unaffordable {i}")
            if not rejected and not feasible(higher):
                rejected = True
        require(rejected, f"Tilted successor {i}")
        pending.append(row)


def replay(panel, labels, levels, losses):
    base, target, controls = panel
    for j, account in enumerate((guarded, tilted)):
        require(len(levels[j]) == len(losses[j]) == N, "daily horizon")
        account(base, target, labels, levels[j])
        for i, k in enumerate(levels[j]):
            row = [
                [((M - k) * x + k * y) / D for x, y in zip(a, b, strict=True)]
                for a, b in zip(base[i], target[i], strict=True)
            ]
            require(
                score(row, labels, i) - controls[i] == losses[j][i], f"{POLICIES[j]} excess {i}"
            )


def recover(current, updates):
    old = current.copy()
    last = START - 1
    for i, k in updates:
        require(
            type(i) is int
            and type(k) is int
            and last < i < len(old)
            and 0 <= k <= M
            and k != current[i],
            "level patch",
        )
        old[i] = k
        last = i
    return old


def differences(a, b):
    return [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]


def verify(root=ROOT, packet=None):
    root = Path(root)
    doc = read_packet(Path(packet) if packet else root / "midpoint/roundoff.json.gz")
    require(
        set(doc)
        == {
            "date",
            "row",
            "start",
            "feature",
            "bid_ask_cents",
            "delta",
            "forest",
            "bank",
            "revised_bank",
            "average",
            "gains",
            "levels",
            "proposal_changes",
        },
        "trace fields",
    )
    require(
        (doc["date"], doc["row"], doc["start"], doc["feature"]) == (DAY, INPUT, START, FEATURE),
        "event clock",
    )
    local = [
        r
        for r in feature_rows(root / "midpoint/feature.csv.gz")
        if r[:6] == ["tilt", "bybit", DAY, "1", "original_cents", "origin"]
    ]
    require(
        len(local) == 1 and local[0][8:10] == ["1", "1"] and local[0][10 + FEATURE] == "1",
        "feature evidence",
    )
    require(doc["delta"] == midpoint(doc["bid_ask_cents"]), "midpoint difference")
    require(
        len(doc["bank"]) == 2 * SPAN + 1
        and len(doc["gains"]) == len(doc["average"]) == 2
        and all(
            len(row) == 5 and all(map(triple, row)) for row in [*doc["bank"], doc["revised_bank"]]
        ),
        "model history",
    )
    result = forest_receipt(doc["forest"], doc["delta"], doc["bank"][SPAN], doc["revised_bank"])
    folder = root / "ticket/BTCUSDT"
    base, target, labels, current, controls = _load(folder / "tapes" / (DAY + ".npz"))
    public = base, target, [row[0] for row in iter_unpack("<4d", controls)]
    weights = read_json(root / "venues/bybit-fit.json")["weights"]["average"]
    require(weights == read_json(folder / "bybit-fit.json")["weights"]["average"], "ticket fit")
    days, _ = inputs(root / "tilt", "tilt")
    index = days.index(DAY)
    with TemporaryDirectory() as tmp:
        trial = Path(tmp) / "cents"
        restore(root, root / "midpoint/cents.zip", "cents", trial)
        require(
            weights == read_json(trial / "venues/bybit-fit.json")["weights"]["average"], "Cents fit"
        )
        losses = [
            [rows[index] for rows in tapes(p / "placement/tilt.npz", days)] for p in (root, trial)
        ]
    require(set(doc["levels"]) == set(POLICIES), "policy names")
    old = [recover(current[j], doc["levels"][policy]) for j, policy in enumerate(POLICIES)]
    panels = [rebuild(doc, side, weights, labels, public) for side in (0, 1)]
    require(differences(panels[0][0], panels[1][0]) == [START], "Average support")
    touched = differences(panels[0][1], panels[1][1])
    require(
        touched == doc["proposal_changes"]
        and all(i == START or DELAY <= i - START <= SPAN for i in touched),
        "proposal support",
    )
    for side, levels in enumerate((old, current)):
        replay(panels[side], labels, levels, losses[side])
    result["changed_proposals"] = len(touched)
    changed_gains = differences(*doc["gains"])
    require(all(delta >= DELAY for delta in changed_gains), "premature gain response")
    result["changed_gains_in_window"] = len(changed_gains)
    result["initial_gain"] = doc["gains"][0][0]
    result["initial_rounded_change"] = dict(
        average=[
            [y - x for x, y in zip(a, b, strict=True)]
            for a, b in zip(panels[0][0][START], panels[1][0][START], strict=True)
        ],
        proposal=[
            [y - x for x, y in zip(a, b, strict=True)]
            for a, b in zip(panels[0][1][START], panels[1][1][START], strict=True)
        ],
    )
    for j, name in enumerate(POLICIES):
        different = set(differences(losses[0][j], losses[1][j]))
        require(len(different) == (252, 295)[j] and min(different) == START, "loss support")
        # These disjoint groups identify which same-start inputs changed.
        # Changed proposals can coincide with an already changed account.
        direct = {START}
        rolling = different.intersection(touched) - direct
        level_only = different - rolling - direct
        levels = differences(old[j], current[j])
        require(level_only.issubset(levels), "unexplained excess")
        result[name] = dict(
            changed_losses=len(different),
            direct=1,
            rolling_proposal=len(rolling),
            level_only=len(level_only),
            after_window=sum(i > START + SPAN for i in different),
            last_change=max(different),
            changed_levels=len(levels),
            first_level_change=min(levels, default=None),
            initial_levels=[old[j][START], current[j][START]],
            initial_excess=[side[j][START] for side in losses],
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--packet", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.packet), indent=2))
