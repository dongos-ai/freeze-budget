"""Independent integer checks of the clairvoyant Ticket loss floor.

The inputs fix the rounded forecasts for every start. At a given allowance
the feasible levels form a prefix. For each completion the excess is convex
in level and starts at zero. The levels that fit a nonnegative allowance
therefore form an interval containing zero. Intersecting those intervals
preserves this property. The realized loss is also convex. Its first
minimizing integer beats its left neighbor strictly and its right neighbor
weakly whenever those exist.

This certifies a retrospective bound. The minimizing level uses future labels.
"""

GRID = 10_000_000
LEVELS = 16_384
DEN = GRID * LEVELS
SCALE = 8 * DEN**2
PPM = SCALE // 1_000_000
LIMIT = 891 * PPM


def _integer(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def _vector(row, length, maximum):
    return type(row) is list and len(row) == length and all(_integer(x, maximum) for x in row)


def _squares(a, b, level):
    """Squared distances to the three one-hot outcomes, denominator DEN**2."""
    left = LEVELS - level
    x = left * a[0] + level * b[0]
    y = left * a[1] + level * b[1]
    z = left * a[2] + level * b[2]
    xx, yy, zz = x * x, y * y, z * z
    return (x - DEN) ** 2 + yy + zz, xx + (y - DEN) ** 2 + zz, xx + yy + (z - DEN) ** 2


def _loss(base, target, labels, level):
    return sum(_squares(a, b, level)[c] for a, b, c in zip(base, target, labels, strict=True))


def check_units(base, target, labels, cap, chosen, allowance):
    """Check one start in raw charge units and return its absolute loss times SCALE."""
    if not _integer(allowance, LIMIT):
        raise ValueError("allowance outside the ticket limit")
    if not _integer(cap, LEVELS) or not _integer(chosen, cap):
        raise ValueError("invalid cap or chosen level")
    if not _vector(labels, 4, 2):
        raise ValueError("expected four outcome classes")
    for rows in (base, target):
        if type(rows) is not list or len(rows) != 4:
            raise ValueError("expected four forecast ages")
        if any(not _vector(row, 3, GRID) or sum(row) != GRID for row in rows):
            raise ValueError("invalid forecast on the integer simplex")

    # The four labels are distinct slots. Maximizing separately is exact
    # over all 3**4 continuations, even if their maximizing classes differ.
    worst = successor = 0
    for a, b in zip(base, target, strict=True):
        p, q, r = _squares(a, b, 0)
        x, y, z = _squares(a, b, cap)
        worst += max(x - p, y - q, z - r)
        if cap < LEVELS:
            x, y, z = _squares(a, b, cap + 1)
            successor += max(x - p, y - q, z - r)
    if worst > allowance:
        raise ValueError("cap exceeds allowance")
    if cap < LEVELS and successor <= allowance:
        raise ValueError("cap is not maximal")

    loss = _loss(base, target, labels, chosen)
    if chosen and _loss(base, target, labels, chosen - 1) <= loss:
        raise ValueError("left neighbor is at least as good")
    if chosen < cap and _loss(base, target, labels, chosen + 1) < loss:
        raise ValueError("right neighbor is better")
    return loss


def check(base, target, labels, cap, chosen, budget):
    """As check_units, with the allowance in whole millionths of loss."""
    if not _integer(budget, 891):
        raise ValueError("expected an integer budget from 0 to 891 ppm")
    return check_units(base, target, labels, cap, chosen, budget * PPM)


def check_trace(bases, targets, labels, caps, chosen, reserve):
    """Check a complete session against all compatible predecessor sets.

    The empty set must maximize the padded past charge on this particular
    path. Each realized optimum can always choose zero movement. Reconstruct
    that maximum independently by exact cardinality, including negative sums.
    Return one unshifted realized loss numerator per start.
    """
    if not _integer(reserve, 99):
        raise ValueError("invalid reserve")
    if type(bases) is not list or not bases:
        raise ValueError("missing starts")
    n = len(bases)
    if type(targets) is not list or len(targets) != n:
        raise ValueError("wrong number of targets")
    if not _vector(labels, n + 3, 2):
        raise ValueError("incomplete or invalid labels")
    if not _vector(caps, n, LEVELS) or not _vector(chosen, n, LEVELS):
        raise ValueError("incomplete or invalid level paths")

    floor = reserve * PPM
    # table[p][k] = greatest sum on exactly k spaced starts in [0,p).
    table = [(0,)]
    losses = []
    for i, (a, b) in enumerate(zip(bases, targets, strict=True)):
        # A compatible predecessor ends at j <= i-5 and uses labels through i-2.
        prior = table[max(0, i - 4)]
        settled = max(total + (8 - k) * floor for k, total in enumerate(prior))
        if settled != 8 * floor:
            raise ValueError("settled oracle charge exceeds the empty-set bound")
        outcomes = labels[i : i + 4]
        loss = check_units(a, b, outcomes, caps[i], chosen[i], LIMIT - settled)
        excess = loss - _loss(a, b, outcomes, 0)
        if excess > 0:
            raise ValueError("oracle loss exceeds the rounded baseline")
        losses.append(loss)

        # Omit i or include i alongside any compatible set of up to seven.
        row = list(table[-1])
        for k, total in enumerate(prior[:8], 1):
            if k == len(row):
                row.append(total + excess)
            else:
                row[k] = max(row[k], total + excess)
        table.append(tuple(row))
    return losses
