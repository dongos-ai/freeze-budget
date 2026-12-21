"""Construct one fixed-width lottery from exact signed costs. See docs/RESOLUTION.md."""

from collections import Counter
from fractions import Fraction
from operator import index

from scripts.fractional_study import build as fractional
from scripts.joint_certificate import M
from scripts.offsets import complete


def _integer(value):
    if isinstance(value, bool):
        raise ValueError("expected an integer")
    try:
        return index(value)
    except TypeError as exc:
        raise ValueError("expected an integer") from exc


def build(ticks, ranked, h, q, breaches):
    """Return a Counter of M*q tickets with at most the requested breaches.

    Supply the retained IDs ranked by decreasing cost, breaking ties by time.
    ticks[i] is the signed loss *after* subtracting the threshold, in common
    integer units. h counts hot starts in the existing companion construction.
    None means this bounded proposal failed. It says nothing about optimality.
    """
    h, q, breaches = map(_integer, (h, q, breaches))
    if not (1 <= q <= 32 and 0 <= breaches <= M * q and 0 <= h <= M):
        raise ValueError("invalid table dimensions or breach budget")
    ids = [_integer(i) for i in ranked]
    if len(ids) != M or min(ids) < 0 or len(set(ids)) != M:
        raise ValueError("expected 3270 distinct nonnegative start IDs")
    try:
        cost = {i: _integer(ticks[i]) for i in ids}
    except (IndexError, KeyError) as exc:
        raise ValueError("missing retained cost") from exc
    if ids != sorted(ids, key=lambda i: (-cost[i], i)):
        raise ValueError("incorrect ranking or tie order")

    safe = Counter()
    if h and breaches:
        plan = fractional(cost, ids, h, Fraction(breaches, q))
        if plan is None:
            return None
        n, body = plan
        # For b=B/q >= K the reduced denominator n divides q. For b<K,
        # every one of the K top IDs needs exactly B residual appearances.
        # The fractional construction uses n=Kq/gcd(B,Kq). Each anchor row
        # has K copies, so multiplying by q/n still gives integral counts.
        # Its middle layer splits at p=((K-1)(h*n-b*n)) mod n. Then
        # p*q/n = ((K-1)(h*q-B)) mod q is integral, as is (n-p)*q/n.
        # Rescale before completion to avoid expanding any repeated rows.
        for row, weight in body.items():
            copies, remainder = divmod(weight * q, n)
            if remainder or copies <= 0:
                raise ArithmeticError("nonintegral ticket multiplicity")
            safe[row] = copies

    # complete checks the support, spacing and window capacities and packs
    # all missing appearances. A larger denominator cannot certify this q.
    width, law = complete(ids, safe, q)
    if width != q:
        return None
    actual = sum(w for row, w in law.items() if sum(cost[i] for i in row) > 0)
    return law if actual <= breaches else None
