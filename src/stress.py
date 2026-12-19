"""Alternative placements, exact stress tests and day-level paired inference."""

import numpy as np
from src.policy import FIRST, GAP, K, L, SCALE, EXPERTS, separate
from src.slots import solve, verify


def placements(tape):
    """One start per block with a reserved healthy refresh. No outcome lookahead."""
    blocks = np.arange(K) * 400
    lo = np.maximum(blocks - FIRST, 0)
    hi = np.minimum(blocks + 400 - GAP - FIRST, len(tape.load) - 1)
    if (hi < lo).any():
        raise ValueError("incomplete day")
    rng = np.random.default_rng(int(tape.day.replace("-", "")))
    random = rng.integers(lo, hi + 1, size=(128, K))
    pressure = hi.copy()
    forced = 0
    for j, (a, b) in enumerate(zip(lo, hi)):
        past = tape.load[max(0, a - 3600) : a]
        if len(past):
            threshold = np.quantile(past, 0.99, method="higher")
            for i in range(a, b + 1):
                if tape.load[i] > threshold:
                    pressure[j] = i
                    break
            else:
                forced += 1
        else:
            forced += 1
    if np.any(np.diff(random, axis=1) < GAP) or np.any(np.diff(pressure) < GAP):
        raise ValueError("overlap")
    return random, pressure, forced


def score_day(tape, policies):
    random, pressure, forced = placements(tape)
    loss = {name: tape.loss(w) for name, w in policies.items()}
    rows = []
    shared = None
    for name, w in policies.items():
        value, _, j, plan = separate(tape, w)
        per = loss[name]
        weights = np.rint((per - tape.experts[:, j]) * SCALE).astype(np.int64)
        if not verify(weights, tape.allowed, GAP, K, plan):
            raise ArithmeticError("certificate failed independent verification")
        if name == "average":
            shared = plan.starts
        damage = per - tape.fresh
        max_damage = solve(np.rint(damage * SCALE).astype(np.int64), tape.allowed, GAP, K)
        min_damage = solve(np.rint(-damage * SCALE).astype(np.int64), tape.allowed, GAP, K)
        row = dict(
            day=tape.day,
            policy=name,
            regret=value,
            comparator=EXPERTS[j],
            certificate_checked=1,
            dirty_starts=int((~tape.clean[plan.starts]).sum()),
            random=per[random].mean(),
            pressure=per[pressure].mean(),
            pressure_forced=forced,
            delta_random=damage[random].mean(),
            delta_pressure=damage[pressure].mean(),
            delta_max=damage[max_damage.starts].mean(),
            delta_min=damage[min_damage.starts].mean(),
            all_random=tape.base["fresh"] + damage[random].mean() * K * L / (len(per) + L - 1),
            all_pressure=tape.base["fresh"] + damage[pressure].mean() * K * L / (len(per) + L - 1),
            regret_clean=separate(tape, w, clean=True)[0],
            regret_43=separate(tape, w, k=43)[0],
            regret_2160=separate(tape, w, k=2160)[0],
        )
        rows.append(row)
    for row in rows:
        row["on_average_worst"] = loss[row["policy"]][shared].mean()
    return rows


def interval(daily, block=3, seed=334025, reps=20000):
    a = np.asarray(daily, dtype=float)
    n = len(a)
    if n < 2 or not 1 <= block <= n or not np.isfinite(a).all():
        raise ValueError("check series")
    starts = np.random.default_rng(seed).integers(n, size=(reps, (n + block - 1) // block))
    indices = ((starts[:, :, None] + np.arange(block)) % n).reshape(reps, -1)[:, :n]
    lo, hi = np.quantile(a[indices].mean(1), [0.025, 0.975])
    loo = (a.sum() - a) / (n - 1)
    return dict(
        mean=float(a.mean()),
        lo=float(lo),
        hi=float(hi),
        loo_min=float(loo.min()),
        loo_max=float(loo.max()),
        positive=int((a > 0).sum()),
        days=n,
        block=block,
    )


def summarize(rows, base):
    metrics = [key for key in rows[0] if key not in ("day", "policy", "comparator")]
    series = {
        p: {key: np.array([r[key] for r in rows if r["policy"] == p]) for key in metrics}
        for p in dict.fromkeys(r["policy"] for r in rows)
    }

    def contrast(a, b, m):
        return interval(series[a][m] - series[b][m])

    effects = {
        "primary": contrast("average", "guard", "regret"),
        "cost": contrast("guard", "average", "random"),
        "pressure_cost": contrast("guard", "average", "pressure"),
        "same_schedule": contrast("average", "guard", "on_average_worst"),
        "pressure_minus_random": interval(
            series["guard"]["delta_pressure"] - series["guard"]["delta_random"]
        ),
    }
    for k in ("regret_43", "regret_2160", "regret_clean"):
        effects[k] = contrast("average", "guard", k)
    for k in ("carry", "rate", "equal", "ahead"):
        effects["vs_" + k] = contrast(k, "guard", "regret")
    gain = series["average"]["regret"] - series["guard"]["regret"]
    cost = series["guard"]["random"] - series["average"]["random"]
    for b in [1, 6]:
        effects[f"primary_block_{b}"] = interval(gain, b)
        effects[f"cost_block_{b}"] = interval(cost, b)
    return dict(
        effects=effects,
        supported=bool(effects["primary"]["lo"] > 0.005 and effects["cost"]["hi"] < 0.0005),
        policy_means={
            p: {k: float(v.mean()) for k, v in stats.items()} for p, stats in series.items()
        },
        fresh_means={k: float(np.mean([d[k] for d in base])) for k in base[0] if k != "day"},
        thirds=[float(g.mean()) for g in np.array_split(gain, 3)],
        worst_day=base[int(gain.argmin())]["day"],
        worst_gain=float(gain.min()),
        highest_cost_day=base[int(cost.argmax())]["day"],
        highest_cost=float(cost.max()),
    )
