"""Independent exact-count placement by minimum-cost transshipment.

No calls to the priced recurrence. The primal potentials specify a schedule and
integer arc flows prove its optimality by exact arithmetic even after an LP solve.
"""

from dataclasses import dataclass
from operator import index

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix


@dataclass(frozen=True)
class FlowProof:
    value: int
    starts: tuple
    flows: tuple


def graph(weights, allowed, gap, k, limits):
    w = tuple(map(index, weights))
    n = len(w)
    ok = tuple(allowed)
    gap, k = index(gap), index(k)
    if (
        n == 0
        or len(ok) != n
        or any(type(q) not in (bool, np.bool_) for q in ok)
        or not 1 <= gap <= n + 1
        or not 0 <= k <= n
        or any(abs(x) > 10**9 for x in w)
    ):
        raise ValueError("invalid scheduling instance")
    # Arc (a,b,d) specifies P[b]-P[a] <= d.
    arcs = [(0, n, k), (n, 0, -k)]
    for i in range(n):
        arcs.extend(((i, i + 1, int(ok[i])), (i + 1, i, 0)))
    width = min(gap, n)
    if width > 1:
        arcs.extend((i, i + width, 1) for i in range(n + 1 - width))
    for a, b, d in limits:
        a, b, d = map(index, (a, b, d))
        if not 0 <= a < b <= n or not 0 <= d <= b - a:
            raise ValueError("invalid extra cap")
        arcs.append((a, b, d))
    demand = [-w[0], *(a - b for a, b in zip(w, w[1:])), w[-1]]
    return w, arcs, demand


def verify_flow(weights, allowed, gap, k, proof, limits=()):
    """Check both certificates without calling any optimizer."""
    w, arcs, demand = graph(weights, allowed, gap, k, limits)
    try:
        starts = tuple(map(index, proof.starts))
        flows = tuple(map(index, proof.flows))
        value = index(proof.value)
    except (ValueError, TypeError, AttributeError):
        return False
    if (
        len(starts) != k
        or starts != tuple(sorted(set(starts)))
        or any(i < 0 or i >= len(w) for i in starts)
        or len(flows) != len(arcs)
    ):
        return False
    hit = set(starts)
    p = [0]
    for i in range(len(w)):
        p.append(p[-1] + int(i in hit))
    balance = [0] * len(p)
    cost = 0
    for (a, b, d), y in zip(arcs, flows, strict=True):
        if y < 0 or p[b] - p[a] > d:
            return False
        balance[a] -= y
        balance[b] += y
        cost += y * d
    return balance == demand and cost == value == sum(w[i] for i in starts)


def transport(weights, allowed, gap, k, limits=()):
    w, ok, limits = tuple(weights), tuple(allowed), tuple(limits)
    w, arcs, demand = graph(w, ok, gap, k, limits)
    n = len(w)
    a, b, d = np.array(arcs, dtype=np.int64).T
    col = np.arange(len(d))
    values = np.ones_like(col, dtype=float)
    incidence = csc_matrix(
        (np.r_[-values, values], (np.r_[a, b], np.r_[col, col])), shape=(n + 1, len(d))
    )
    sol = linprog(
        d,
        A_eq=incidence,
        b_eq=demand,
        bounds=(0, None),
        method="highs-ds",
        options={"presolve": False},
    )
    if sol.status == 3:
        raise ValueError("infeasible count or caps")
    if not sol.success:
        raise ArithmeticError(sol.message)
    potential = sol.eqlin.marginals
    x = np.rint(np.diff(potential))
    starts = tuple(map(int, np.flatnonzero(x)))
    proof = FlowProof(sum(w[i] for i in starts), starts, tuple(map(round, sol.x)))
    if not verify_flow(w, ok, gap, k, proof, limits):
        raise ArithmeticError("rounded witness does not close the integer duality gap")
    return proof
