"""Reference solver, checked C++ binding and independent certificate verifier."""

import ctypes as ct
from dataclasses import dataclass
from pathlib import Path
from functools import lru_cache
from operator import index

import numpy as np

LIB = Path(__file__).resolve().parents[1] / "build" / "slots.so"


@dataclass(frozen=True)
class Schedule:
    value: int
    starts: np.ndarray
    penalty: int
    relaxed: int
    passes: int


@lru_cache
def _solver():
    fn = ct.CDLL(str(LIB)).solve_slots
    fn.restype = ct.c_int
    fn.argtypes = [
        ct.c_void_p,
        ct.c_void_p,
        ct.c_int,
        ct.c_int,
        ct.c_int,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_int,
    ]
    return fn


def solve(weights, allowed, gap, k, *, slow=False):
    raw, mask = np.asarray(weights), np.asarray(allowed)
    n = raw.size
    k, gap = index(k), index(gap)
    if (
        not 0 <= k <= n
        or n > 3_000_000
        or gap < 1
        or gap > n + 1
        or raw.ndim != 1
        or mask.shape != raw.shape
        or raw.dtype.kind not in "iu"
        or mask.dtype.kind != "b"
        or (raw.dtype.kind == "u" and raw.max(initial=0) > 10**9)
    ):
        raise ValueError("Pass 1D integer costs, boolean eligibility and a feasible gap and k.")
    w, ok = np.ascontiguousarray(raw, np.int64), np.ascontiguousarray(mask, np.uint8)
    path = np.empty(max(k, 1), dtype=np.int32)
    result = np.zeros(4, dtype=np.int64)
    status = _solver()(
        w.ctypes.data, ok.ctypes.data, n, gap, k, path.ctypes.data, result.ctypes.data, int(slow)
    )
    if status == 1:
        raise ValueError("Infeasible count or costs outside ±1e9.")
    if status:
        raise ArithmeticError("Numeric range, allocation or internal certificate failure.")
    if slow:
        return int(result[0])
    return Schedule(int(result[0]), path[:k], *map(int, result[1:]))


def verify(weights, allowed, gap, k, plan):
    """A linear-time upper bound. Needs neither concavity nor the C++ code."""
    starts = list(map(int, plan.starts))
    if len(starts) != k or any(b - a < gap for a, b in zip(starts, starts[1:])):
        return False
    if any(i < 0 or i >= len(weights) or not allowed[i] for i in starts):
        return False
    if sum(int(weights[i]) for i in starts) != plan.value:
        return False
    relaxed = [0]
    for i, weight in enumerate(weights):
        skip = relaxed[-1]
        take = relaxed[max(0, i + 1 - gap)] + int(weight) - plan.penalty
        relaxed.append(max(skip, take) if allowed[i] else skip)
    return relaxed[-1] == plan.relaxed and relaxed[-1] + k * plan.penalty == plan.value


def reference(weights, allowed, gap, k):
    """Readable exact-k recurrence using Python integers. None means infeasible."""
    prev = [0] * (1 + len(weights))
    for _ in range(k):
        cur = [None]
        for i, weight in enumerate(weights):
            base = prev[max(0, i + 1 - gap)]
            best = cur[-1]
            if allowed[i] and base is not None:
                take = base + int(weight)
                if best is None or take > best:
                    best = take
            cur.append(best)
        prev = cur
    return prev[-1]
