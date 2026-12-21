"""Lower bound on b = M Pr(breach) for the fixed-marginal nine-stall problem.

Use the exact binary64 entries and the exact decimal limit. The returned
cutoff is a witness in raw loss units. The bound allows arbitrary ticket
probabilities and requires no assumptions on how the starts co-occur.
"""

from bisect import bisect_right
from fractions import Fraction
from itertools import combinations
from math import isfinite, lcm

K, GAP = 9, 5
LIMIT = Fraction(1, 10_000)


def _lift(losses, ranked, t):
    """Integer prices and their common denominator, preserving all safe tickets."""
    raw = [Fraction(losses[i]) for i in ranked]
    d = max(v.denominator for v in raw)
    # Each sum of nine raw losses is a multiple of 1/d. Since d is a power
    # of two, 9*d/10000 is never integral. On a safe ticket, the signed
    # sum is at most -epsilon, even at the closest possible lattice point.
    epsilon = Fraction((K * d) % 10_000, 10_000 * d)
    # With h >= 1 positive prices, the original price sum is at most the
    # signed sum minus K(h-1)t. Raising each positive price by delta costs
    # h*delta. It suffices to check h=1 and h=K because both sides are
    # affine in h. Tickets with no positives keep their nonpositive sum.
    delta = min(epsilon, epsilon / K + (K - 1) * t)
    prices = []
    for value in raw:
        x = value - LIMIT
        y = max(0, x - (K - 1) * t) - max(0, -x - t)
        prices.append(y + delta if y > 0 else Fraction(y))
    scale = lcm(*(p.denominator for p in prices))
    return [p.numerator * (scale // p.denominator) for p in prices], scale


def _lines(data, upper):
    """Upper envelope of ticket prices between consecutive positive cutoffs.

    In this band each start contributes either the variable s or a fixed
    price. For each count and number capped, keep the largest intercept.
    The predecessor excludes exactly the immediately conflicting indices.
    """
    table = [{(0, 0): 0}]
    for stop, value in data:
        current = table[-1].copy()
        capped = int(value >= upper)
        for (size, slope), old in table[stop].items():
            if size == K:
                continue
            key = size + 1, slope + capped
            total = old if capped else old + value
            if key not in current or total > current[key]:
                current[key] = total
        table.append(current)
    return sorted((a, b) for (size, a), b in table[-1].items() if size == K)


def _cuts(lines, lower, upper):
    """Numerators and denominators of the upper endpoint and interior crossings."""
    yield upper, 1
    for (a, b), (c, d) in combinations(lines, 2):
        n, q = b - d, c - a
        if lower * q < n < upper * q:
            yield n, q


def optimize(losses, ranked, price):
    """Return (best bound, cutoff) as Fractions, or (0, 0) for no positive bound.

    ranked contains the M highest raw losses, with earlier index first on
    ties. Each retained index must occur with probability K/M. The price
    parameter t and the output cutoff s are in unscaled half-Brier units.

    Write w_i = min(lifted_price_i, s) and A(s) for the largest sum of w
    over a legal ticket. Capping from above preserves every safe inequality.
    Hence K sum(w)/M = E[sum of ticket prices] <= Pr(breach) A(s).
    A positive numerator implies a positive denominator on a feasible panel.

    At the largest cutoff this includes the top-K price bound. At the
    first prefix j reaching the total price, use its last price as cutoff.
    Then A(s) <= K*s gives the second capacity bound in BREACH-RESULTS.
    For a fractional original endpoint b the lift improves it strictly.
    In the top-K case the numerator gains K*h*delta for h positive prices
    and the denominator gains at most min(h,K)*delta, with b<K. In the
    prefix case the ratio (before spacing) moves from b to
    (b*s + h*delta)/(s + delta), with h >= j > b and s the old cutoff.
    """
    ids = list(ranked)
    m = len(ids)
    if not isinstance(price, (Fraction, int)) or price < 0:
        raise ValueError("expected a nonnegative rational price")
    if any(not isinstance(v, (float, int)) or not isfinite(v) for v in losses):
        raise ValueError("expected finite binary64 losses")
    if m < K or ids != sorted(range(len(losses)), key=lambda i: (-losses[i], i))[:m]:
        raise ValueError("expected the top losses in chronological tie order")
    # A five-slot window can hold at most one selected start. With equal
    # marginals this condition also suffices by systematic sampling.
    times = sorted(ids)
    if any(b - a < GAP for a, b in zip(times, times[m // K :])):
        raise ValueError("infeasible inclusion probabilities")
    scores, scale = _lift(losses, ids, price)
    # The other K-1 starts exclude at most (K-1)*(2*GAP-1) indices.
    # Any ticket using a lower-ranked start can replace it by a compatible
    # one among the first 73 without decreasing its value at any cutoff.
    limit = (K - 1) * (2 * GAP - 1) + 1
    top = sorted(zip(ids[:limit], scores[:limit], strict=True))
    times = [i for i, _ in top]
    data = [(bisect_right(times, i - GAP), score) for i, score in top]
    best = Fraction(), Fraction()
    tail = sum(scores)
    for h, upper in enumerate(scores, 1):
        if upper <= 0:
            break
        tail -= upper
        lower = max(0, scores[h]) if h < m else 0
        if upper == lower:
            continue
        if tail + h * upper <= 0:
            break
        # After 73 caps a fully capped legal ticket always exists. In
        # every band the numerator is affine. The denominator is the max
        # of <= K+1 lines. Their ratio is monotone or constant between
        # crossings. The lower endpoint begins the next band, and s=0
        # cannot give positive total price.
        lines = [(K, 0)] if h >= limit else _lines(data, upper)
        for n, q in _cuts(lines, lower, upper):
            total = h * n + q * tail
            if total > 0:
                peak = max(a * n + b * q for a, b in lines)
                best = max(best, (Fraction(K * total, peak), Fraction(n, q * scale)))
    return best


def bound(losses, ranked, price):
    """Lower bound in units of one ticket out of M, allowing fractional mass."""
    return optimize(losses, ranked, price)[0]
