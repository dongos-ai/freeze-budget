"""Counterfactual top-of-book costs in bp. No placement, fill or exchange API."""

import numpy as np
from .policy import FIRST, L


def placements(day):
    """Replicated stratified 1% masks, with one healthy refresh per 400-slot block."""
    rng = np.random.default_rng(int(day.replace("-", "")))
    # Each block uses offsets 0..395. Its last slot is always healthy.
    starts = rng.integers(0, 396, (64, 9)) + 400 * np.arange(9)
    return starts.ravel()


def stall_signals(bank, rate, weights, starts):
    prev = FIRST + starts - 1
    src = bank[prev]
    p = (
        weights[None, :, 0, None] * src[:, :1]
        + weights[None, :, 1, None] * rate[prev, None, :]
        + weights[None, :, 2, None] * src[:, 1 : L + 1]
    )
    return (p[:, :, 2] - p[:, :, 0]).ravel()


def quotes_at(grid, marks, idx, latency):
    if latency not in (0, 100, 500):
        raise ValueError("unsupported latency")
    q = marks if latency == 100 else grid[:, :4]
    i = idx + int(latency == 500)
    good = i + 1 < len(q)
    i = np.minimum(i, len(q) - 2)
    now, later = q[i], q[i + 1]
    # One shared denominator across methods. This is an ex post availability
    # diagnostic only and is never fed into the forecasting or timing decision.
    for b in (now, later):
        good &= (
            np.isfinite(b).all(1)
            & (b[:, 0] >= 0.001)
            & (b[:, 3] >= 0.001)
            & (b[:, 1] > b[:, 2])
            & (b[:, 2] > 0)
        )
    mid = grid[idx, 1:3].mean(1)
    good &= mid > 0
    if not good.any():
        raise ArithmeticError("no evaluable quote pairs")
    return good, mid[good], now[good, 1:3], later[good, 1:3]


def cash(signal, quotes, fee=2.0, slip=0.1):
    good, mid, now, later = quotes
    s = signal[good]
    buy, sell = now.T
    future_buy, future_sell = later.T
    pay = (1 + slip / 1e4) * (1 + fee / 1e4)
    receive = (1 - slip / 1e4) * (1 - fee / 1e4)
    paid = np.where(s < 0, future_buy, buy) * pay
    got = np.where(s > 0, future_sell, sell) * receive
    immediate = 5000 * (buy * pay - sell * receive) / mid
    cost = 5000 * (paid - got) / mid
    # A distinct diagnostic takes directional risk when the signed probability
    # gap reaches 0.10. Both legs cross the spread. All trials enter the mean.
    long = s >= 0.1
    short = s <= -0.1
    trip = (
        1e4
        * np.where(
            long,
            future_sell * receive - buy * pay,
            np.where(short, sell * receive - future_buy * pay, 0.0),
        )
        / mid
    )
    return dict(
        evaluable=len(s),
        missing=len(signal) - len(s),
        cost=float(cost.mean()),
        vs_now=float((cost - immediate).mean()),
        turnover=float((long | short).mean()),
        trip=float(trip.mean()),
    )


def economics(day, bank, rate, grid, marks, policies):
    starts = placements(day)
    idx = (FIRST + starts[:, None] + np.arange(L)).ravel()
    data = {f: quotes_at(grid, marks, idx, f) for f in [0, 100, 500]}
    out = {}
    for name, w in policies.items():
        diff = stall_signals(bank, rate, w, starts)
        r = cash(diff, data[100])
        for d in [0, 500]:
            tmp = cash(diff, data[d])
            r[f"cost_{d}ms"] = tmp["cost"]
            r[f"trip_{d}ms"] = tmp["trip"]
        for fee, slip in [(0, 0), (1, 0.1), (5, 0.1), (2, 0.5)]:
            tmp = cash(diff, data[100], fee, slip)
            suffix = f"{fee}fee_{int(round(slip * 10))}tenths"
            r["trip_" + suffix] = tmp["trip"]
            r["cost_" + suffix] = tmp["cost"]
        out[name] = r
    return out


def stale(bank, rate, weights, late):
    """Drop expired packets. Beyond the fourth miss use the last published rate."""
    idx = FIRST + np.arange(len(late))
    if len(bank) < idx[-1] + 1 or late.dtype.kind != "b":
        raise ValueError("invalid publication mask")
    last = np.maximum.accumulate(np.where(late, FIRST - 1, idx))
    age = idx - last
    p = bank[idx, 0].copy()
    pending = late & (age <= L)
    j = last[pending]
    h = age[pending]
    w = weights[h - 1]
    p[pending] = w[:, 0, None] * bank[j, 0] + w[:, 1, None] * rate[j] + w[:, 2, None] * bank[j, h]
    p[age > L] = rate[last[age > L]]
    return p
