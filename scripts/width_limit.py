"""Prove which width comparisons recur and build a large table without expanding it.

Use after checking the integer lower counts, arbitrary-weight certificate
and finite-width witnesses. All bounds here are exact rational numbers.
"""

from collections import Counter
from fractions import Fraction
from math import ceil

from scripts.resize_lottery import resize
from scripts.resolution_check import _score


def comparison(counts, lower):
    """Signs of changes after shifting by any positive common attaining width.

    H is the unknown unrestricted count per unit width. A translated
    comparison has numerator A + t*(delta - H), where A is the original
    numerator, t the positive shift and delta the increment in counts.
    Report None if the available bounds alone do not establish a direction.
    """
    if not counts or any(type(v) is not int or v < 0 for v in counts):
        raise ValueError("expected nonnegative integer counts")
    if not isinstance(lower, (int, Fraction)) or isinstance(lower, bool) or lower < 0:
        raise ValueError("expected a rational lower count")
    upper = min(Fraction(v, q) for q, v in enumerate(counts, 1))
    if lower > upper:
        raise ValueError("inconsistent unrestricted bounds")
    for q, (a, b) in enumerate(zip(counts, counts[1:]), 1):
        delta = b - a
        initial = q * delta - a
        old = (initial > 0) - (initial < 0)
        if initial >= 0 and delta >= upper and (initial or delta > upper):
            new = 1
        elif initial <= 0 and delta <= lower and (initial or delta < lower):
            new = -1
        elif not initial and lower == upper == delta:
            new = 0
        else:
            new = None
        yield old, new


def check_translations(days):
    """Recover the post-study claims from the verified 76 by 32 calendar."""
    paths = [v["breaches"] for v in days.values()]
    if len(paths) != 76 or any(len(c) != 32 for c in paths):
        raise ValueError("wrong translation calendar")
    daily = Counter()
    total = Fraction(0)
    for info in days.values():
        lower = Fraction(info["lower"])
        counts = info["breaches"]
        if any(v != ceil(q * lower) for q, v in enumerate(counts, 1)):
            raise ValueError("translated counts require exact integer closure")
        daily.update(comparison(counts, lower))
        total += lower
    totals = list(map(sum, zip(*paths, strict=True)))
    if not 797 < total <= Fraction(totals[-1], 32) < 798:
        raise ValueError("unverified aggregate slope")
    panel = Counter(comparison(totals, total))
    if panel != {(1, 1): 13, (-1, -1): 18}:
        raise ValueError("unverified panel translations")
    if daily != {(1, 1): 110, (-1, -1): 116, (0, 0): 2108, (0, 1): 22}:
        raise ValueError("unverified daily translations")


def extend(ticks, target, optimum, attaining, small_table, *, maximum=32, k=9, gap=5):
    """Build a legal table for any width. Only report exactness at the lower count.

    optimum is the proven minimum count per unit width. The input must
    attain it at its reduced denominator. small_table(r) returns a fresh
    witness on the same support for any verified remainder 1..maximum.
    """
    if type(target) is not int or target < 1 or not isinstance(optimum, Fraction):
        raise ValueError("expected positive width and exact price")
    if type(maximum) is not int or maximum < 0:
        raise ValueError("invalid verified range")
    m, d = len(ticks), optimum.denominator
    bad = _score(ticks, sorted(attaining.items()), d, k, gap)
    if not m or bad != optimum.numerator:
        raise ValueError("starting table fails to attain the proven price")
    n, r = divmod(target, d)
    reallocated = 0
    if r <= maximum:
        result = Counter({row: w * n for row, w in attaining.items()}) if n else Counter()
        if r:
            tail = small_table(r)
            if _score(ticks, sorted(tail.items()), r, k, gap) != ceil(r * optimum):
                raise ValueError("inexact remainder")
            result.update(tail)
        method = "exact join"
    else:
        result, reallocated = resize(attaining, target, k=k, gap=gap)
        method = "floor and repack"
    actual = _score(ticks, sorted(result.items()), target, k, gap)
    minimum = ceil(target * optimum)
    excess = actual - target * optimum
    if actual < minimum or (r <= maximum and actual != minimum):
        raise ValueError("inconsistent extension price")
    if r > maximum and not 0 <= excess <= reallocated < len(attaining):
        raise ValueError("resizing bound violated")
    return result, dict(
        width=target,
        rows=target * m,
        distinct=len(result),
        breaches=actual,
        lower_count=minimum,
        proven_optimal=actual == minimum,
        method=method,
        repacked=reallocated,
        probability=str(Fraction(actual, m * target)),
        excess_over_unrestricted=str(excess / (m * target)),
    )
