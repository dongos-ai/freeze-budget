"""Measure and verify independent optimization on held-out integer instances."""

from pathlib import Path
import argparse
import time
import numpy as np
from src.archives import VENUES
from src.slots import solve, verify
from src.policy import separate, GAP, SCALE
from src.flow import transport, verify_flow
from src.venues import sessions, session, calibrated, table
from venue_score import policies_for


def compare(cache, out):
    records = []
    days = sorted(set.intersection(*(set(sessions(out, "joint", v)) for v in VENUES)))
    # First, last and evenly spaced paired dates. Include scores of both signs.
    selected = [days[j] for j in np.linspace(0, len(days) - 1, 12, dtype=int)]
    rng = np.random.default_rng(32136)
    for v in VENUES:
        w = policies_for(out, v)["envelope"]
        model, coef, offset = calibrated(cache, v)
        with model:
            for day in selected:
                tape, _ = session(cache, v, day, model, coef, offset)
                _, _, j, _ = separate(tape, w, k=9)
                costs = np.rint((tape.loss(w) - tape.experts[:, j]) * SCALE).astype(np.int64)
                ok = tape.allowed
                for k in [1, 9, 45]:
                    clocks = {}
                    for label in rng.permutation(["cpp", "flow"]):
                        begin = time.perf_counter_ns()
                        if label == "cpp":
                            p = solve(costs, ok, GAP, k)
                            if not verify(costs, ok, GAP, k, p):
                                raise ArithmeticError("invalid schedule")
                        else:
                            f = transport(costs, ok, GAP, k)
                        clocks[str(label)] = time.perf_counter_ns() - begin
                    if p.value != f.value or not verify_flow(costs, ok, GAP, k, f):
                        raise ArithmeticError("integer objective mismatch")
                    constrained = None
                    if k == 9:
                        # At most two starts per five-minute bucket, in addition
                        # to the original spacing. The fixed-count solver cannot
                        # express these caps in its original interface.
                        limits = [
                            (i, min(i + 600, len(costs)), 2) for i in range(0, len(costs), 600)
                        ]
                        limited = transport(costs, ok, GAP, k, limits)
                        constrained = limited.value
                        if constrained > p.value:
                            raise ArithmeticError("tighter cap improved maximum")
                    row = dict(
                        venue=v,
                        date=day,
                        k=k,
                        cpp=p.value,
                        flow=f.value,
                        capped=constrained,
                        cpp_ns=clocks["cpp"],
                        flow_ns=clocks["flow"],
                    )
                    records.append(row)
                print(v, day, flush=True)
    table(out / "flow.csv", records)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    compare(a.cache, a.out)
