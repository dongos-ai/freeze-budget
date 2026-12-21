"""Train one robust blend over several budgets, with absolute-loss guardrails."""

import numpy as np
from scipy.optimize import linprog

from .policy import GAP, L, SCALE, natural, separate
from .slots import solve

COUNTS = (1, 9, 45)
REGRETS = tuple(f"regret_{k}" for k in COUNTS)
LIMITS = {**{f"damage_{k}": 0.0005 for k in COUNTS}, "uniform": 0.0001}
ERROR = 1 / SCALE


def cost_plane(gram, weights):
    gw = np.einsum("hjk,hk->hj", gram, weights)
    return float(np.sum(gw * weights) / L), 2 * gw / L


def on_tape(tape, weights):
    result = {}
    loss = tape.loss(weights)
    damage = loss - tape.fresh
    rounded = np.rint(damage * SCALE).astype(np.int64)
    for k in COUNTS:
        value, grad, _, _ = separate(tape, weights, k=k)
        result[f"regret_{k}"] = value, grad
        idx = solve(rounded, tape.allowed, GAP, k).starts
        _, grad = cost_plane(tape.gram[idx].mean(0), weights)
        result[f"damage_{k}"] = float(damage[idx].mean()), grad
    result["uniform"] = cost_plane(tape.gram.mean(0), weights)
    return result


def average_planes(tapes, weights):
    parts = [on_tape(t, weights) for t in tapes]
    return {
        key: (
            float(np.mean([p[key][0] for p in parts])),
            np.mean([p[key][1] for p in parts], axis=0).ravel(),
        )
        for key in parts[0]
    }


def lower_bound(A, b, dual):
    """Minimum of a nonnegative mixture of support planes over age simplices."""
    mix = np.maximum(0, -dual)
    s = -float(mix @ A[:, -1])
    if not s > 0:
        raise ArithmeticError("missing regret multiplier")
    mix /= s
    return float((mix @ A[:, :-1]).reshape(L, 3).min(1).sum() - mix @ b)


def envelope(tapes, tol=0.001, max_iter=120, verbose=False):
    start = natural(tapes)
    initial = average_planes(tapes, start)
    base = {key: x[0] for key, x in initial.items()}
    if min(base[k] for k in REGRETS) <= 0:
        raise ValueError("positive reference regrets required")
    x = start.copy()
    trace = []
    cuts = []
    rhs = []
    equality = np.zeros((L, 3 * L + 1))
    for j in range(L):
        equality[j, 3 * j : 3 * j + 3] = 1
    incumbent = np.inf
    for iteration in range(max_iter):
        planes = initial if not iteration else average_planes(tapes, x)
        # Shrink toward the strictly feasible average fit to construct a true upper
        # bound even if the LP relaxation suggests an infeasible point.
        alpha = 1.0
        for key, margin in LIMITS.items():
            excess = planes[key][0] - base[key]
            if excess > 0:
                alpha = min(alpha, (margin - ERROR) / excess)
        upper = max(
            (alpha * planes[key][0] + (1 - alpha) * base[key] + ERROR) / base[key]
            for key in REGRETS
        )
        if upper < incumbent:
            incumbent = upper
            best = alpha * x + (1 - alpha) * start
        for key, (v, g) in planes.items():
            if key in REGRETS:
                cuts.append(np.r_[g / base[key], -1.0])
                rhs.append((g @ x.ravel() - v) / base[key])
            else:
                cuts.append(np.r_[g, 0.0])
                rhs.append(base[key] + LIMITS[key] + g @ x.ravel() - v)
        A, b = np.asarray(cuts), np.asarray(rhs)
        sol = linprog(
            np.r_[np.zeros(3 * L), 1],
            A_ub=A,
            b_ub=b,
            A_eq=equality,
            b_eq=np.ones(L),
            bounds=[(0.0, 1.0)] * (3 * L) + [(None, None)],
            method="highs",
            options={"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9},
        )
        if not sol.success:
            raise ArithmeticError(sol.message)
        lower = lower_bound(A, b, sol.ineqlin.marginals)
        gap = incumbent - lower
        trace.append(dict(iteration=iteration, lower=lower, upper=incumbent, gap=gap, alpha=alpha))
        if verbose:
            print("envelope", iteration, round(lower, 7), round(incumbent, 7), flush=True)
        if gap < -1e-8:
            raise ArithmeticError("inverted bounds")
        if gap <= tol:
            break
        x = np.maximum(sol.x[:-1].reshape(L, 3), 0)
        x /= x.sum(1, keepdims=True)
    score = {k: v[0] for k, v in average_planes(tapes, best).items()}
    if any(score[k] + ERROR > base[k] + v + 1e-10 for k, v in LIMITS.items()):
        raise ArithmeticError("guardrail failure on calibration")
    if max(score[k] / base[k] for k in REGRETS) > incumbent + 1e-9:
        raise ArithmeticError("incorrect upper bound")
    return best, dict(base=base, score=score, trace=trace)
