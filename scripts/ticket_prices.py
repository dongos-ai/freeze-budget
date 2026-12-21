"""Independent prices and receipt checks for one nine-stall session.

Only the final displayed means use floating point. Both the maximization
and the submitted schedules use the stored binary64 controls exactly.
"""

from itertools import accumulate, pairwise
from pathlib import Path
from struct import iter_unpack
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
import zlib

from scripts.ticket_bound import check as check_levels
from verify_placement import array, require

N, AGES, CLASSES = 3597, 4, 3
K, GAP = 9, 5
GRID, LEVELS = 10_000_000, 16_384
SCALE = 2 * AGES * (GRID * LEVELS) ** 2
ARMS = ("guarded", "tilted", "r0", "r49", "r99")
MEMBERS = sorted(f"{k}.npy" for k in ("base", "target", "labels", "levels", "controls"))


def _forecasts(archive, key):
    payload = array(archive, key, "<i4", (N, AGES, CLASSES), N * AGES * CLASSES * 4)
    rows = [list(age) for age in iter_unpack("<3i", payload)]
    require(all(min(age) >= 0 and sum(age) == GRID for age in rows), f"{key} simplex")
    return [rows[i : i + AGES] for i in range(0, len(rows), AGES)]


def _load(path):
    # Five fixed arrays contain less than 0.5 MiB before compression.
    # Bound the container (including the directory) and each NPY member.
    size = path.seek(0, 2) if hasattr(path, "seek") else Path(path).stat().st_size
    require(0 < size <= 1 << 20, "ticket archive size")
    try:
        with ZipFile(path) as archive:
            require(sorted(archive.namelist()) == MEMBERS, "ticket archive members")
            require(
                all(i.compress_type in (ZIP_STORED, ZIP_DEFLATED) for i in archive.infolist()),
                "ticket compression",
            )
            base = _forecasts(archive, "base")
            target = _forecasts(archive, "target")
            labels = list(array(archive, "labels", "|u1", (N + 3,), N + 3))
            steps = array(archive, "levels", "<u2", (N, 5), N * 10)
            controls = array(archive, "controls", "<f8", (N, 4), N * 32)
    except (BadZipFile, EOFError, KeyError, RuntimeError, SyntaxError, TypeError, zlib.error) as exc:
        raise ValueError("invalid ticket archive") from exc
    require(max(labels) < CLASSES, "invalid label")
    levels = [list(col) for col in zip(*iter_unpack("<5H", steps), strict=True)]
    require(all(max(col) <= LEVELS for col in levels), "invalid level")
    return base, target, labels, levels, controls


def _controls(payload):
    # Every binary64 denominator is a power of two. Its largest value
    # therefore determines the left shift required for all rational losses.
    ratios = []
    largest = 1
    for (x,) in iter_unpack("<d", payload):
        require(0 <= x <= 1, "invalid control loss")
        a, b = x.as_integer_ratio()
        largest = max(largest, b)
        ratios.append((a, b))
    shift = max(0, largest.bit_length() - (SCALE & -SCALE).bit_length())
    unit = SCALE << shift
    scaled = [a * (unit // b) for a, b in ratios]
    return [scaled[k::4] for k in range(4)], shift


def _losses(base, target, labels, levels, baseline, shift):
    """Expand the squared errors from the observed class at each age."""
    scores = [[] for _ in levels]
    # The quantizer bound in TICKET-PROOF.md is strictly below 301
    # billionths of half-Brier per age. Averaging four preserves the bound.
    limit = 301 * (SCALE << shift)
    for i in range(N):
        constant = linear = quadratic = 0
        for h in range(AGES):
            outcome = labels[i + h]
            before, after = base[i][h], target[i][h]
            for c in range(CLASSES):
                residual = before[c] - (GRID if outcome == c else 0)
                delta = after[c] - before[c]
                constant += residual * residual
                linear += residual * delta
                quadratic += delta * delta
        constant *= LEVELS**2
        linear *= 2 * LEVELS
        gap = abs((constant << shift) - baseline[i])
        require(gap * 1_000_000_000 < limit, f"baseline mismatch at {i}")
        for costs, col in zip(scores, levels, strict=True):
            k = col[i]
            costs.append((constant + k * (linear + k * quadratic)) << shift)
    return scores


def _optimum(weights):
    """Maximum signed sum of exactly K separated starts, in O(K*n) time."""
    # prev[i] is the optimum ending at or before i. Only indices at or
    # beyond the first feasible endpoint are read. Zero is never a default
    # for a feasible negative optimum.
    prev = list(accumulate(weights, max))
    for count in range(2, K + 1):
        first = GAP * (count - 1)
        best = prev[first - GAP] + weights[first]
        current = [0] * len(weights)
        current[first] = best
        for i in range(first + 1, len(weights)):
            take = weights[i] + prev[i - GAP]
            if take > best:
                best = take
            current[i] = best
        prev = current
    return prev[-1]


def _row(policy, scores, controls, unit, steps):
    prices = [
        _optimum([x - y for x, y in zip(scores, column, strict=True)]) for column in controls
    ]
    # max keeps the first expert on an exact tie.
    expert = max(range(1, 4), key=prices.__getitem__)

    def check(worst_indices, regret_indices):
        for indices, col in ((worst_indices, 0), (regret_indices, expert)):
            require(
                isinstance(indices, (list, tuple))
                and len(indices) == K
                and all(type(i) is int and 0 <= i < N for i in indices)
                and all(b - a >= GAP for a, b in pairwise(indices)),
                f"{policy} illegal schedule",
            )
            value = sum(scores[i] - controls[col][i] for i in indices)
            require(value == prices[col], f"{policy} nonoptimal schedule against control {col}")

    return dict(
        policy=policy,
        worst=prices[0] / (K * unit),
        breach=int(prices[0] * 10_000 > K * unit),
        regret=prices[expert] / (K * unit),
        expert=expert,
        fraction=sum(steps) / (N * LEVELS) if steps else 0,
        zeros=steps.count(0) if steps else 0,
        late=sum(steps[-600:]) / (600 * LEVELS) if steps else 0,
        check=check,
    )


def read_day(path, *, exact=True):
    """Price all six policies. exact=False skips only the three level proofs.

    Each returned check(worst_indices, regret_indices) accepts any legal
    maximizing pair of schedules and raises ValueError for an invalid receipt.
    The breach flag compares the exact worst mean strictly to 1/10,000.
    """
    require(type(exact) is bool, "expected an explicit verification flag")
    base, target, labels, levels, payload = _load(path)
    controls, shift = _controls(payload)
    scores = _losses(base, target, labels, levels, controls[0], shift)
    if exact:
        for col, floor in zip(levels[2:], (0, 49, 99), strict=True):
            check_levels(base, target, labels, col, floor)
    unit = SCALE << shift
    rows = [_row("average", controls[0], controls, unit, None)]
    for policy, losses, steps in zip(ARMS, scores, levels, strict=True):
        rows.append(_row(policy, losses, controls, unit, steps))
    return rows
