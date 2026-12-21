"""Standard-library replay of the calendar block intervals in venue_stats.py.

The random stream matches default_rng(917030).integers(length). The
resampling calculation adds circular block totals directly, independently
of the production matrix of normalized per-date frequencies.
"""

from datetime import date
from functools import lru_cache
from itertools import islice
from math import fsum, isfinite, nan
from statistics import median
import struct

SEED = 917030
REPS = 10_000
BLOCKS = (7, 14, 28)
MASK32 = (1 << 32) - 1


def pcg_words(seed):
    """PCG64 low word first, with SeedSequence for a single 32-bit seed."""
    if type(seed) is not int or not 0 <= seed <= MASK32:
        raise ValueError("expected a 32-bit seed")
    h = 0x43B0D7E5

    def fold(word):
        nonlocal h
        word ^= h
        h = (h * 0x931E8875) & MASK32
        word = (word * h) & MASK32
        return word ^ (word >> 16)

    pool = [fold(x) for x in (seed, 0, 0, 0)]
    for i in range(4):
        for j in range(4):
            if j != i:
                x = (0xCA01F9DD * pool[j] - 0x4973F715 * fold(pool[i])) & MASK32
                pool[j] = x ^ (x >> 16)
    h = 0x8B51F9DD
    words = []
    for x in pool * 2:
        x ^= h
        h = (h * 0x58F38DED) & MASK32
        x = (x * h) & MASK32
        words.append(x ^ (x >> 16))
    u, v, a, b = struct.unpack("<4Q", struct.pack("<8I", *words))
    multiplier = 0x2360ED051FC65DA44385DF649FCCF645
    modulus = 1 << 128
    increment = (a << 65 | b << 1 | 1) % modulus
    state = ((increment + (u << 64 | v)) * multiplier + increment) % modulus
    while True:
        state = (state * multiplier + increment) % modulus
        x = (state ^ (state >> 64)) & ((1 << 64) - 1)
        r = state >> 122
        value = (x >> r) | (x << (64 - r))
        yield value & MASK32
        yield (value >> 32) & MASK32


def bounded(n, seed):
    """Multiply and reject the overhang, consuming both halves of PCG64 outputs."""
    if type(n) is not int or not 1 <= n <= 1 << 32:
        raise ValueError("invalid integer bound")
    threshold = (1 << 32) % n
    for word in pcg_words(seed):
        product = word * n
        if (product & MASK32) >= threshold:
            yield product >> 32


@lru_cache(maxsize=2)
def _starts(length):
    # The producer resets the seed independently for each block length.
    # The smallest block uses the longest prefix of this common stream.
    width = 1 + (length - 1) // min(BLOCKS)
    return tuple(islice(bounded(length, SEED), REPS * width))


def _summary(days, values):
    n = len(values)
    total = fsum(values)
    low, high = min(values), max(values)
    months = [d[:7] for d in days]
    leave = []
    for omit in sorted(set(months)):
        group = [x for x, m in zip(values, months, strict=True) if m != omit]
        # NumPy's mean of an empty deletion panel is undefined.
        leave.append(fsum(group) / len(group) if group else nan)
    return dict(
        mean=total / n,
        median=float(median(values)),
        positive=sum(x > 0 for x in values),
        negative=sum(x < 0 for x in values),
        minimum=low,
        min_date=days[values.index(low)],
        maximum=high,
        max_date=days[values.index(high)],
        loo_min=(total - high) / (n - 1) if n > 1 else nan,
        loo_max=(total - low) / (n - 1) if n > 1 else nan,
        lom_min=min(leave),
        lom_max=max(leave),
    )


def _percentile(ordered, q):
    # Linear interpolation between adjacent order statistics.
    position = q * (len(ordered) - 1)
    j = int(position)
    part = position - j
    lo, hi = ordered[j], ordered[j + 1]
    return lo + part * (hi - lo) if part < 0.5 else hi - (1 - part) * (hi - lo)


def _totals(calendar, block, tail):
    """Look up the total of a circular block by its start offset."""
    circular = calendar * 2
    offsets = range(len(calendar))
    last = [fsum(circular[i : i + tail]) for i in offsets]
    full = last
    if block < len(calendar) and block != tail:
        full = [fsum(circular[i : i + block]) for i in offsets]
    return full, last


def _resample(calendar, samples, block, tail):
    full, last = _totals(calendar, block, tail)
    lookup = full.__getitem__
    return [fsum(map(lookup, heads)) + last[end] for heads, end in samples]


def _day(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("expected an ISO calendar date")
    return parsed


def intervals(days, start, length, series):
    """Reproduce all estimates on a full UTC calendar with omitted dates.

    days lists retained dates in increasing order. length includes every
    excluded date from start to the end of the original sampling period.
    """
    if type(length) is not int or not 1 <= length <= 1 << 32:
        raise ValueError("invalid calendar length")
    origin = _day(start)
    if length > (date.max - origin).days + 1:
        raise ValueError("calendar exceeds ISO date range")
    offsets = [(_day(day) - origin).days for day in days]
    if not offsets or offsets != sorted(set(offsets)) or offsets[0] < 0 or offsets[-1] >= length:
        raise ValueError("invalid calendar")
    if not series:
        raise ValueError("missing contrasts")
    mask = [0] * length
    for i in offsets:
        mask[i] = 1
    columns, result = {}, {}
    for name, daily in series.items():
        values = [float(x) for x in daily]
        if len(values) != len(offsets) or not all(map(isfinite, values)):
            raise ValueError(f"invalid daily contrast {name}")
        result[name] = _summary(days, values)
        calendar = [0.0] * length
        for i, x in zip(offsets, values, strict=True):
            calendar[i] = x
        columns[name] = calendar

    draws = _starts(length)
    for block in BLOCKS:
        # Retain one last block even when length is an exact multiple.
        whole = (length - 1) // block
        tail = length - whole * block
        samples = [
            (draws[j : j + whole], draws[j + whole])
            for j in range(0, REPS * (whole + 1), whole + 1)
        ]
        # Omitted dates have zero mass and retain their original positions.
        # Each draw must be normalized by its own retained count.
        counts = _resample(mask, samples, block, tail)
        if min(counts) <= 0:
            raise ArithmeticError("empty resample")
        for name, calendar in columns.items():
            totals = _resample(calendar, samples, block, tail)
            ordered = sorted(x / n for x, n in zip(totals, counts, strict=True))
            result[name][f"lo{block}"] = _percentile(ordered, 0.025)
            result[name][f"hi{block}"] = _percentile(ordered, 0.975)
    return result
