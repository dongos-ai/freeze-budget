"""A prefix-loss account shared across overlapping, as-yet-unobserved labels."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import ctypes as ct
from operator import index

import numpy as np
from .policy import FIRST, L

GRID = 10_000_000
STEPS = 16_384
DEN = GRID * STEPS
SCALE = 2 * L * DEN * DEN
LIB = Path(__file__).resolve().parents[1] / "build" / "reserve.so"


def _observed(values):
    """Check missing and complex data before NumPy can discard that information."""
    if np.ma.is_masked(values) or np.iscomplexobj(values):
        raise ValueError("expected real observations with no masked entries")
    return np.asarray(values)


def _native_labels(labels, n):
    """Validate before narrowing. Take a private, aligned copy for ctypes."""
    y = np.array(_observed(labels), order="C", copy=True)
    if (y.shape != (n + L - 1,) or y.dtype.kind not in "iu"
            or y.min() < 0 or y.max() > 2):
        raise ValueError("expected one integer class in 0..2 for each age")
    return y.astype(np.int32, copy=False)


def quantize(p):
    """Largest remainder on each simplex with a 1.0001-tick numerical tolerance."""
    p = _observed(p).astype(float, copy=False)
    if (
        p.ndim != 3
        or not len(p)
        or p.shape[1:] != (L, 3)
        or not np.isfinite(p).all()
        or p.min() < -1e-12
        or not np.allclose(p.sum(-1), 1.0, atol=1e-11, rtol=0.0)
    ):
        raise ValueError("expected finite four-age forecasts")
    p = np.maximum(p, 0)
    raw = GRID * p / p.sum(-1, keepdims=True)
    a = np.floor(raw).astype(np.int64)
    missing = GRID - a.sum(-1)
    # Select the largest one or two remainders. Ties break by class index.
    rem = raw - a
    order = np.argsort(-rem, axis=2, kind="stable")
    a += np.argsort(order, axis=2) < missing[..., None]
    if (a < 0).any() or (a.sum(-1) != GRID).any() or abs(a / GRID - p).max() > 1.0001 / GRID:
        raise ArithmeticError("invalid quantization")
    return np.ascontiguousarray(a)


def project_simplex(a):
    """Euclidean projection along the final dimension."""
    sorted_ = np.sort(a, axis=-1)[..., ::-1]
    cut = np.max((sorted_.cumsum(axis=-1) - 1) / np.arange(1, a.shape[-1] + 1), axis=-1)
    return np.maximum(0, a - cut[..., None])


def minimax(actions):
    """Pointwise minimax regret against the best expert after the class is known."""
    if actions.ndim != 4 or actions.shape[1:] != (L, 3, 3):
        raise ValueError("expected start, age, expert, class")
    u = actions - 0.5 * (actions * actions).sum(-1, keepdims=True)
    return project_simplex(u.max(axis=2))


def predictions(bank, rate):
    n = len(bank) - FIRST - L
    prev = slice(FIRST - 1, FIRST + n - 1)
    carry = bank[prev, :1]
    ahead = bank[prev, 1:]
    return np.stack(
        (
            np.broadcast_to(carry, ahead.shape),
            np.broadcast_to(rate[prev, None], ahead.shape),
            ahead,
        ),
        axis=2,
    )


def blend(actions, w):
    return np.einsum("ihjc,hj->ihc", actions, w)


def delays(labels):
    labels = _observed(labels)
    if (
        labels.ndim != 1
        or len(labels) < L
        or labels.dtype.kind not in "iu"
        or labels.min() < 0
        or labels.max() > 2
    ):
        raise ValueError("invalid labels")
    return np.eye(3)[np.lib.stride_tricks.sliding_window_view(labels, L)]


def rate_fraction(base, rate, labels, window=240):
    """Trailing squared-error fit. The last included start is i-5, ending at i-2."""
    if (
        isinstance(window, (bool, np.bool_))
        or not isinstance(window, (int, np.integer))
        or window < 1
    ):
        raise ValueError("expected positive integral history length")
    window = int(window)
    target = delays(labels)
    if np.shape(base) != target.shape or np.shape(rate) != target.shape:
        raise ValueError("target count does not match predictions")
    shift = rate - base
    linear = ((target - base) * shift).sum((1, 2)) / L
    curve = (shift * shift).sum((1, 2)) / L

    def history(x):
        cs = np.r_[0.0, x.cumsum()]
        stop = np.maximum(0, np.arange(len(x)) - L)
        return cs[stop] - cs[np.maximum(0, stop - window)]

    return np.clip(history(linear) / (0.05 + history(curve)), 0, 1)


def score(p, labels):
    target = delays(labels)
    if np.shape(p) != target.shape:
        raise ValueError("target count does not match predictions")
    return 0.5 * ((p - target) ** 2).sum(-1).mean(1)


@dataclass
class Guarded:
    steps: np.ndarray
    forecast: np.ndarray
    accounts: np.ndarray
    base: np.ndarray
    target: np.ndarray


@lru_cache(maxsize=1)
def native():
    f = ct.CDLL(str(LIB)).reserve
    p, i = ct.c_void_p, ct.c_int
    f.argtypes = [p, p, p, i, i, i, p, p]
    f.restype = i
    return f


def protect(base, target, labels, ppm=99, shared=True):
    base, target = quantize(base), quantize(target)
    n = len(base)
    if isinstance(ppm, (bool, np.bool_)) or not isinstance(ppm, (int, np.integer)):
        raise ValueError("expected integer credit")
    ppm = index(ppm)
    if (
        base.shape != target.shape
        or not 1 <= n <= 3_000_000
        or not 0 <= ppm <= 1_000_000
        or not isinstance(shared, bool)
    ):
        raise ValueError("invalid accounting inputs")
    y = _native_labels(labels, n)
    steps = np.empty(n, np.int32)
    record = np.empty((n, 2), float)
    status = native()(
        base.ctypes.data,
        target.ctypes.data,
        y.ctypes.data,
        n,
        ppm,
        int(shared),
        steps.ctypes.data,
        record.ctypes.data,
    )
    if status:
        raise ArithmeticError(f"failure in integer reserve {status}")
    out = (base * STEPS + (target - base) * steps[:, None, None]) / DEN
    return Guarded(steps, out, record, base, target)


def verify(result, labels, ppm=99, shared=True):
    """Independent certificate by direct integer Brier distances, with no C++ recurrence."""
    if (
        not isinstance(result, Guarded)
        or not isinstance(shared, bool)
        or isinstance(ppm, (bool, np.bool_))
    ):
        return False
    if not isinstance(ppm, (int, np.integer)) or not 0 <= ppm <= 1_000_000:
        return False
    if not all(
        isinstance(x, np.ndarray) and x.dtype.kind == "i" and x.dtype.itemsize <= 8
        for x in (result.steps, result.base, result.target)
    ):
        return False
    if not all(
        isinstance(x, np.ndarray) and x.dtype.kind == "f" and np.isfinite(x).all()
        for x in (result.accounts, result.forecast)
    ):
        return False
    a, b = result.base, result.target
    if a.ndim != 3 or len(a) < 1:
        return False
    n = len(a)
    labels = _observed(labels)
    if labels.ndim != 1 or labels.dtype.kind not in "iu":
        return False
    y = list(map(index, labels))
    if (
        len(y) != n + L - 1
        or not all(0 <= j <= 2 for j in y)
        or a.shape != b.shape
        or a.shape != (n, L, 3)
        or result.steps.shape != (n,)
        or result.accounts.shape != (n, 2)
        or not all(np.all((x >= 0) & (x <= GRID)) and np.all(x.sum(-1) == GRID) for x in (a, b))
    ):
        return False
    a, b = a.astype(np.int64, copy=False), b.astype(np.int64, copy=False)
    credit = index(ppm) * (SCALE // 1_000_000)
    unpaid = {}
    spent = 0

    def reserve_cost(pending):
        if shared:
            return sum(max(map(sum, zip(*values))) for values in pending.values())
        return sum(max(v) for values in pending.values() for v in values)

    for i, x in enumerate(result.steps):
        level = index(x)
        if not 0 <= level <= STEPS:
            return False
        if i >= 2:
            spent += sum(v[y[i - 2]] for v in unpaid.pop(i - 2))
        bound = credit * (i + 1)

        def liability(k):
            # Recompute the three possible outcomes directly from squared distances.
            pending = {slot: list(v) for slot, v in unpaid.items()}
            for h, (p, q) in enumerate(zip(a[i].tolist(), b[i].tolist(), strict=True)):
                old = [u * STEPS for u in p]
                new = [u * (STEPS - k) + v * k for u, v in zip(p, q)]
                row = tuple(
                    sum(
                        (g - DEN * (c == j)) ** 2 - (f - DEN * (c == j)) ** 2
                        for j, (f, g) in enumerate(zip(old, new))
                    )
                    for c in range(3)
                )
                pending.setdefault(i + h, []).append(row)
            return spent + reserve_cost(pending), pending

        hi, accepted = liability(level)
        if hi > bound or (level < STEPS and liability(level + 1)[0] <= bound):
            return False
        if (
            max(abs(result.accounts[i, 0] - spent / SCALE), abs(result.accounts[i, 1] - hi / SCALE))
            > 1e-10
        ):
            return False
        unpaid = accepted
    terminal = spent + sum(sum(row[y[u]] for row in rows) for u, rows in unpaid.items())
    return terminal <= credit * n and np.array_equal(
        result.forecast, (a * STEPS + (b - a) * result.steps[:, None, None].astype(np.int64)) / DEN
    )


def capped(actions, preferred, threshold):
    """Farthest point toward a preferred forecast under per-age worst regret."""
    if not np.isfinite(threshold) or threshold < 0:
        raise ValueError("invalid ceiling")
    center = minimax(actions)
    u = (actions - 0.5 * (actions * actions).sum(-1, keepdims=True)).max(axis=2)
    direction = preferred - center
    # Each label yields A x^2 + B_c x + C_c <= 0. The center is feasible.
    # Evaluate the positive root with cancellation-safe branches.
    point = 0.5 * (center * center).sum(-1, keepdims=True) - center + u
    c = point - np.maximum(threshold, point.max(-1, keepdims=True))
    a = 0.5 * (direction * direction).sum(-1, keepdims=True)
    b = (center * direction).sum(-1, keepdims=True) - direction
    root = np.sqrt(np.maximum(0, b * b - 4 * a * c))
    with np.errstate(invalid="ignore", divide="ignore"):
        x = np.where(b >= 0, -2 * c / (b + root), (root - b) / (2 * a))
    x = np.where((a + b + c <= 0) | (a == 0), 1.0, x)
    x = np.where((c == 0) & (b >= 0) & (a > 0), 0.0, x)
    weight = np.clip(x.min(-1, keepdims=True), 0, 1)
    ans = center + weight * direction
    if not np.isfinite(ans).all():
        raise ArithmeticError("invalid projection")
    return ans


def protect_tail(base, proposed, floor=0.4):
    """Intersect classwise loss caps along the ray from the uniform distribution."""
    if not np.isfinite(floor) or not 1 / 3 <= floor <= 1 or base.shape != proposed.shape:
        raise ValueError("invalid loss cap")
    bound = np.maximum(floor, 0.5 * (1 + (base * base).sum(-1, keepdims=True)) - base)
    direction = proposed - 1 / 3
    a = 0.5 * (direction * direction).sum(-1, keepdims=True)
    b = -direction
    c = 1 / 3 - bound
    root = np.sqrt(np.maximum(0, b * b - 4 * a * c))
    with np.errstate(divide="ignore", invalid="ignore"):
        answer = np.where(b >= 0, -2 * c / (b + root), (root - b) / (2 * a))
    answer = np.where(a + b + c <= 0, 1.0, answer)
    answer = np.where((c == 0) & (b >= 0) & (a > 0), 0.0, answer)
    p = 1 / 3 + np.clip(answer.min(-1, keepdims=True), 0.0, 1.0) * direction
    if not np.isfinite(p).all():
        raise ArithmeticError("nonfinite loss-constrained proposal")
    return p
