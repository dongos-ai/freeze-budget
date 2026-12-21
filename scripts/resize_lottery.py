"""Change the length of a uniform-inclusion schedule table by exact rounding."""

from collections import Counter
from collections.abc import Mapping
from itertools import pairwise
from numbers import Integral

from scripts.offsets import pack


def _integer(value, name, minimum=1):
    if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"invalid {name}")
    return int(value)


def _rows(law, k, gap):
    if not isinstance(law, Mapping) or not law:
        raise ValueError("expected a nonempty mapping of tickets to multiplicities")
    for row, copies in law.items():
        if not isinstance(row, tuple) or len(row) != k:
            raise ValueError("expected a sorted k-tuple")
        ids = tuple(_integer(i, "start ID", 0) for i in row)
        if any(b - a < gap for a, b in pairwise(ids)):
            raise ValueError("unordered or conflicting starts")
        yield ids, _integer(copies, "multiplicity")


def _degrees(rows):
    counts = Counter()
    for row, copies in rows:
        for i in row:
            counts[i] += copies
    return counts


def resize(law, width, *, k=9, gap=5):
    """Return (Counter of ticket multiplicities, number of rows repacked).

    The input gives positive integer weights to increasing k-tuples of
    nonnegative start IDs. Each pair is at least gap apart and every ID in
    the union has the same total weight. For m such IDs the new table has
    N = m * width rows, each ID appearing k * width times.

    Floor each ticket's ideal count N * weight / total. The omitted fractions
    sum to an integer R smaller than the number of distinct input tickets.
    They give *integer* remaining degrees since all target degrees are
    integers. Every window of gap consecutive positions has residual degree
    at most R, since each original ticket hits it at most once. Hence the
    systematic offset sweep can always pack these degrees into R legal rows.

    For any fixed ticket penalty in [0, 1], the absolute change in mean is
    at most R / N. Both laws share the floor counts, and each remaining part
    contributes between zero and R / N. The returned R counts rows before
    packing, even if some packed tickets coincide with the original ones.
    """
    width = _integer(width, "width")
    k = _integer(k, "ticket size")
    gap = _integer(gap, "gap")
    original = dict(_rows(law, k, gap))
    degrees = _degrees(original.items())
    if len(set(degrees.values())) != 1:
        raise ValueError("all starts must have equal inclusion weight")

    total = sum(original.values())
    target = len(degrees) * width
    needed = dict.fromkeys(degrees, k * width)
    result = Counter()
    for row, copies in original.items():
        whole = copies * target // total
        if whole:
            result[row] = whole
            for i in row:
                needed[i] -= whole

    residual_rows = target - sum(result.values())
    if not 0 <= residual_rows < len(original):
        raise ArithmeticError("invalid sum of fractional parts")
    if residual_rows:
        result.update(pack(needed, residual_rows, k, gap))

    expected = dict.fromkeys(degrees, k * width)
    if sum(result.values()) != target or _degrees(_rows(result, k, gap)) != expected:
        raise ArithmeticError("resized lottery failed its mass or inclusion checks")
    return Counter(dict(sorted(result.items()))), residual_rows
