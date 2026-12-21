"""Check a ticket policy trace with a full exact-cardinality prefix table.

All charges are signed integers in units of 1 / SCALE. See TICKET-PROOF.md.
This module uses no native library, producer helpers or floating point.
"""

GRID = 10_000_000
LEVELS = 16_384
DEN = GRID * LEVELS
SCALE = 8 * DEN**2
PPM = SCALE // 1_000_000
CAP = 9 * 99 * PPM


def _integers(row, length, limit):
    return (
        type(row) is list
        and len(row) == length
        and all(type(x) is int and 0 <= x <= limit for x in row)
    )


def _charge(base, target, level, outcomes=None):
    """Return a realized charge or, with no labels, its exact maximum."""
    total = 0
    for h, (a, b) in enumerate(zip(base, target, strict=True)):
        p = [x * LEVELS for x in a]
        q = [x * (LEVELS - level) + y * level for x, y in zip(a, b, strict=True)]
        shift = sum(y * y - x * x for x, y in zip(p, q, strict=True))
        if outcomes is None:
            delta = min(y - x for x, y in zip(p, q, strict=True))
        else:
            c = outcomes[h]
            delta = q[c] - p[c]
        total += shift - 2 * DEN * delta
    return total


def check(base, target, labels, levels, floor_ppm):
    """Validate every chosen level and return (settled, reserved) integer pairs.

    Supply lists of n four-age forecasts, n+3 labels and n levels. Each age
    has three nonnegative integer entries summing to GRID. At start i only
    labels through i-2 contribute to the decision.
    """
    if type(floor_ppm) is not int or not 0 <= floor_ppm <= 99:
        raise ValueError("floor must be an integer from 0 to 99 ppm")
    if type(base) is not list or not base:
        raise ValueError("missing starts")
    n = len(base)
    if not _integers(labels, n + 3, 2) or not _integers(levels, n, LEVELS):
        raise ValueError("invalid or incomplete labels or levels")
    for forecasts in (base, target):
        if type(forecasts) is not list or len(forecasts) != n:
            raise ValueError("forecast count")
        for i, row in enumerate(forecasts):
            if type(row) is not list or len(row) != 4 or any(
                not _integers(p, 3, GRID) or sum(p) != GRID for p in row
            ):
                raise ValueError(f"invalid forecast at start {i}")

    # table[p][r] maximizes realized excess for exactly r starts in [0,p).
    # A row ends at the largest attainable cardinality, truncated at eight.
    floor = floor_ppm * PPM
    table = [(0,)]
    accounts = []
    for i, level in enumerate(levels):
        if i >= 5:
            j = i - 5
            charge = _charge(base[j], target[j], levels[j], labels[j : j + 4])
            row = list(table[-1])  # omit j
            # Including j allows earlier indices through j-5.
            for r, earlier in enumerate(table[max(0, j - 4)][:8], 1):
                if r == len(row):
                    row.append(earlier + charge)
                else:
                    row[r] = max(row[r], earlier + charge)
            table.append(tuple(row))

        settled = max(total + (8 - r) * floor for r, total in enumerate(table[-1]))
        reserved = settled + _charge(base[i], target[i], level)
        if reserved > CAP:
            raise ValueError(f"unaffordable level at start {i}")
        if level < LEVELS and settled + _charge(base[i], target[i], level + 1) <= CAP:
            raise ValueError(f"nonmaximal level at start {i}")
        accounts.append((settled, reserved))
    return accounts
