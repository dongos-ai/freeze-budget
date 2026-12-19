"""Convex policy training with an exact (up to score rounding) separation oracle."""

from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy.optimize import linprog, minimize

from src.slots import solve

L = 4  # missed 500 ms publications per stall
GAP = L + 1  # at least one live refresh between stalls
K = 432
FIRST = 121
SCALE = 10_000_000
EXPERTS = ("carry", "rate", "ahead")
VERTICES = {name: np.tile(np.eye(3)[j], (L, 1)) for j, name in enumerate(EXPERTS)}


@dataclass
class Tape:
    day: str
    gram: np.ndarray
    experts: np.ndarray
    allowed: np.ndarray
    clean: np.ndarray
    load: np.ndarray
    fresh: np.ndarray
    base: dict

    def loss(self, weights):
        """Average half-Brier per missed decision for every possible stall start."""
        quad = np.einsum("hj,hk->hjk", weights, weights)
        return self.gram.reshape(len(self.gram), -1) @ quad.ravel() / L


def make_tape(day, x, y, rate, load, valid, bank, logit):
    # At t we must use only outputs from s=t-1, the last healthy publication.
    idx = np.arange(FIRST, len(y) - L)
    prev = idx - 1
    target = np.eye(3)[y]
    gram = np.empty((len(idx), L, 3, 3))
    fresh_loss = 0.5 * ((bank[:, 0] - target) ** 2).sum(axis=-1)
    clean = valid[prev].copy()
    fresh = np.zeros(len(idx))
    for age in range(L):
        pred = np.stack((bank[prev, 0], rate[prev], bank[prev, age + 1]), axis=1)
        err = pred - target[idx + age, None, :]
        gram[:, age] = np.einsum("nij,nkj->nik", err, err) * 0.5
        clean &= valid[idx + age]
        fresh += fresh_loss[idx + age] / L
    base = {}
    for name, p in (("logit", logit), ("rate", rate), ("fresh", bank[:, 0])):
        losses = 0.5 * ((p - target) ** 2).sum(axis=-1)[FIRST:-1]
        base[name] = float(losses.mean())
        base[name + "_clean"] = float(losses[valid[FIRST:-1]].mean())
    experts = np.diagonal(gram, axis1=2, axis2=3).mean(axis=1)
    return Tape(day, gram, experts, np.ones(len(idx), bool), clean, load[prev], fresh, base)


def read_tape(cache: Path, day):
    with (
        np.load(cache / "cache" / f"{day}.npz") as d,
        np.load(cache / "scores" / f"{day}.npz") as p,
    ):
        return make_tape(day, None, d["y"], d["rate"], d["load"], d["valid"], p["bank"], p["logit"])


def simplex(weights):
    w = np.maximum(weights, 0)
    return w / w.sum(axis=1, keepdims=True)


def natural(tapes):
    # Equal weight per day. Within a day, all hypothetical starts have equal mass.
    G = np.mean([t.gram.mean(0) for t in tapes], axis=0)

    def fun(x):
        w = x.reshape(L, 3)
        gw = np.einsum("hjk,hk->hj", G, w)
        return np.sum(w * gw), (2 * gw).ravel()

    res = minimize(
        fun,
        np.full(L * 3, 1 / 3),
        jac=True,
        constraints={"type": "eq", "fun": lambda x: x.reshape(L, 3).sum(1) - 1},
        method="SLSQP",
        bounds=[(0, 1)] * (L * 3),
        options={"ftol": 1e-13},
    )
    if not res.success:
        raise RuntimeError(res.message)
    return simplex(res.x.reshape(L, 3))


def separate(tape, weights, k=K, clean=False):
    """Return a feasible objective, supporting plane and solver witness."""
    loss = tape.loss(weights)
    allowed = tape.clean if clean else tape.allowed
    worst = -np.inf
    for j in range(3):
        costs = np.rint((loss - tape.experts[:, j]) * SCALE).astype(np.int64)
        plan = solve(costs, allowed, GAP, k)
        starts = plan.starts
        value = (loss[starts] - tape.experts[starts, j]).mean()
        if value > worst:
            worst = value
            best = j, plan
    j, plan = best
    G = tape.gram[plan.starts].mean(0)
    gradient = (2 / L) * np.einsum("hjk,hk->hj", G, weights)
    return float(worst), gradient, j, plan


def robust(tapes, initial, tol=0.00025, max_iter=72, k=K):
    """Multicut Kelley method. An LP variable lower-bounds each day's epigraph."""
    days = len(tapes)
    dim = 3 * L
    objective = np.r_[np.zeros(dim), np.full(days, 1 / days)]
    A = np.zeros((L, dim + days))
    for h in range(L):
        A[h, h * 3 : h * 3 + 3] = 1
    rows = []
    intercept = []
    trace = []
    best = np.inf
    weights = initial.copy()
    with ThreadPoolExecutor(3) as pool:
        for iteration in range(max_iter):
            pieces = list(pool.map(lambda tape: separate(tape, weights, k=k), tapes))
            # Each rounded-window optimum gives a real supporting plane. True
            # optimum is within 1/SCALE by two half-unit rounding errors.
            upper = float(np.mean([r[0] for r in pieces])) + 1 / SCALE
            if upper < best:
                best = upper
                policy = weights.copy()
            for d, (value, gradient, _, _) in enumerate(pieces):
                row = np.zeros(dim + days)
                row[:dim] = gradient.ravel()
                row[dim + d] = -1
                rows.append(row)
                intercept.append(np.sum(gradient * weights) - value)
            lp = linprog(
                objective,
                A_ub=rows,
                b_ub=intercept,
                A_eq=A,
                b_eq=np.ones(L),
                bounds=[(0, 1)] * dim + [(-1, 1)] * days,
                method="highs",
                options={"dual_feasibility_tolerance": 1e-9, "primal_feasibility_tolerance": 1e-9},
            )
            if not lp.success:
                raise RuntimeError(lp.message)
            # Independently evaluate a feasible dual mixture of cuts. For any
            # distribution over cuts per day, min of that linear combination
            # on a product of simplices is a lower bound.
            mix = np.maximum(-lp.ineqlin.marginals.reshape(-1, days), 0)
            sums = mix.sum(0)
            if np.any(sums <= 0):
                raise ArithmeticError("invalid mixture")
            mix = (mix / sums / days).ravel()
            slope = mix @ np.asarray(rows)[:, :dim]
            lower = float(slope.reshape(L, 3).min(axis=1).sum() - mix @ intercept)
            trace.append(
                {
                    "iter": iteration,
                    "current": upper,
                    "upper": best,
                    "lower": lower,
                    "gap": best - lower,
                }
            )
            print(f"cut {iteration:02d} [{lower:.7f}, {best:.7f}]", flush=True)
            if best - lower < -1e-8:
                raise ArithmeticError("inverted numerical bounds")
            if best - lower <= tol:
                break
            weights = simplex(lp.x[:dim].reshape(L, 3))
    return policy, trace
