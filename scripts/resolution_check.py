"""Verify exact-size breach tables using integer tickets and a prior lower price.

Signed ticks already subtract the loss threshold. A breach requires a
strictly positive sum. At width q the price in original ticket units is
breaches / q, so a verified lower price b requires ceil(q*b) breaches.
The input tape and the proof of b are checked separately.
"""

from collections import Counter
from fractions import Fraction
from itertools import pairwise
from math import ceil


def _score(ticks, tickets, q, k, gap):
    """Price every distinct ticket. The original Counter need not be ordered."""
    degrees = dict.fromkeys(ticks, 0)
    mass = bad = 0
    previous = None
    for ids, weight in tickets:
        if type(weight) is not int or weight <= 0:
            raise ValueError(f"q={q} invalid ticket weight")
        if type(ids) is not tuple or len(ids) != k or any(
            type(i) is not int or i not in ticks for i in ids
        ):
            raise ValueError(f"q={q} invalid ticket support")
        if any(b - a < gap for a, b in pairwise(ids)):
            raise ValueError(f"q={q} unordered or overlapping starts")
        if q > 1 and previous is not None and ids <= previous:
            raise ValueError(f"q={q} duplicate or unordered tickets")
        previous = ids
        signed = 0
        for i in ids:
            degrees[i] += weight
            signed += ticks[i]
        mass += weight
        if signed > 0:
            bad += weight
    if mass != len(ticks) * q or any(d != k * q for d in degrees.values()):
        raise ValueError(f"q={q} incorrect total mass or inclusion counts")
    return bad


def _tickets(rows, k):
    for row in rows:
        if type(row) is not list or len(row) != k + 1:
            raise ValueError("expected [weight, start_0, ..., start_k-1]")
        yield tuple(row[1:]), row[0]


def audit(ticks, base, lower, entries, maximum=32, *, m=3270, k=9, gap=5):
    """Return the verified breach count at q in position q-1, including q=1.

    Concatenating previously checked tables preserves legal rows and adds
    total mass, every start degree and breach count. Every reference must
    therefore be to a smaller width. Agreement with the lower count is
    mandatory for the original table only. A gap elsewhere stays visible.
    """
    if any(type(z) is not int or z < 1 for z in (m, k, gap, maximum)) or k > m:
        raise ValueError("invalid dimensions")
    if type(ticks) is not dict or len(ticks) != m or any(
        type(i) is not int or i < 0 or type(x) is not int for i, x in ticks.items()
    ):
        raise ValueError("expected the complete integer loss grid")
    if type(base) is not Counter or type(lower) is not Fraction or not 0 <= lower <= m:
        raise ValueError("expected a ticket Counter and exact lower price")
    if type(entries) is not list or len(entries) != maximum - 1:
        raise ValueError("wrong number of resolutions")

    original = _score(ticks, base.items(), 1, k, gap)
    if original != ceil(lower):
        raise ValueError("original table does not attain the integer lower count")
    verified = [original]
    for q, entry in enumerate(entries, 2):
        if type(entry) is not dict or set(entry) != {"q", "breaches", "parts", "rows"}:
            raise ValueError(f"q={q} incorrect fields")
        count, parts, rows = entry["breaches"], entry["parts"], entry["rows"]
        if type(entry["q"]) is not int or entry["q"] != q or type(count) is not int:
            raise ValueError(f"q={q} invalid resolution or count")
        if type(parts) is not list or type(rows) is not list or bool(parts) == bool(rows):
            raise ValueError(f"q={q} supply exactly one nonempty list")
        if parts:
            if (
                any(type(p) is not int or not 1 <= p < q for p in parts)
                or parts != sorted(parts)
                or sum(parts) != q
            ):
                raise ValueError(f"q={q} invalid decomposition")
            actual = sum(verified[p - 1] for p in parts)
        else:
            actual = _score(ticks, _tickets(rows, k), q, k, gap)
        if actual != count or not ceil(q * lower) <= count <= q * original:
            raise ValueError(f"q={q} inconsistent breach count or price bounds")
        verified.append(count)
    return verified
