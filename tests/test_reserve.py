"""Check the prefix certificate independently of the native binary search."""

from dataclasses import replace
from itertools import product
import os
import unittest

import numpy as np

from src import reserve as r


def regret(actions, q):
    """Three half-Brier regrets by direct distances, with a class-specific oracle."""
    eye = np.eye(3)
    experts = 0.5 * ((actions[..., :, None, :] - eye) ** 2).sum(axis=-1)
    return 0.5 * ((q[..., None, :] - eye) ** 2).sum(axis=-1) - experts.min(axis=-2)


def conflict(n=6):
    """Adjacent proposals push in opposite directions for three common targets."""
    a = np.tile([2, 2, 0], (n, 4, 1))
    b = np.tile([4, 0, 0], (n, 4, 1))
    b[1::2] = [0, 4, 0]
    return a.astype(np.int64), b.astype(np.int64)


def scan(a, b, labels, ppm, shared):
    """Scan *every* coefficient by integer squared distances on quarter-grid inputs.

    Dividing all probability numerators by GRID/4 first keeps arithmetic in
    signed 64 bits for these tiny examples. Rebuild every outstanding cost
    from the original accepted forecasts, including duplicate target times.
    """
    n = len(a)
    if n > 10 or r.GRID % 4 or not np.all(a.sum(-1) == 4) or not np.all(b.sum(-1) == 4):
        raise ValueError("tiny quarter-grid examples only")
    unit = 4 * r.STEPS
    scale = 2 * 4 * unit**2
    levels = np.arange(r.STEPS + 1, dtype=np.int64)[:, None, None]
    onehot = np.eye(3, dtype=np.int64) * unit
    accepted, forecast, chosen, ledger = [], [], [], []
    for i in range(n):
        candidates = r.STEPS * a[i] + levels * (b[i] - a[i])
        distance = ((candidates[:, :, None] - onehot) ** 2).sum(axis=-1)
        costs = distance - distance[:1]
        paid = 0
        pending = {}
        for j, rows in enumerate(accepted):
            for age, row in enumerate(rows):
                slot = j + age
                if slot < i - 1:
                    paid += int(row[labels[slot]])
                else:
                    pending.setdefault(slot, []).append(row)
        value = np.full(len(levels), paid, np.int64)
        for slot in range(max(i - 1, 0), i + 4):
            old = pending.get(slot, [])
            extra = costs[:, slot - i] if slot >= i else np.zeros((1, 3), np.int64)
            if shared:
                value += (sum(old) + extra).max(axis=1)
            else:
                value += sum(d.max() for d in old) + extra.max(axis=1)
        k = int(np.flatnonzero(value * 1_000_000 <= ppm * (i + 1) * scale)[-1])
        if shared:
            # Enumerate every common-label completion at the claimed optimum
            # and its successor. No cellwise maximization enters this check.
            for trial in {k, min(r.STEPS, k + 1)}:
                rows = [*accepted, costs[trial]]
                start = max(0, i - 1)
                best = max(
                    sum(
                        row[complete[j + h]]
                        for j, window in enumerate(rows)
                        for h, row in enumerate(window)
                    )
                    for suffix in product(range(3), repeat=i + 4 - start)
                    for complete in [(*labels[:start], *suffix)]
                )
                if best != value[trial]:
                    raise ArithmeticError("rowwise bound failed on a consistent completion")
        chosen.append(k)
        accepted.append(costs[k].copy())
        forecast.append(candidates[k] / unit)
        ledger.append((paid / scale, value[k] / scale))
    return r.Guarded(
        np.asarray(chosen, np.int32),
        np.array(forecast),
        np.array(ledger),
        a * (r.GRID // 4),
        b * (r.GRID // 4),
    )


class Proposals(unittest.TestCase):
    def test_minimax_by_primal_and_dual_payoffs(self):
        rng = np.random.default_rng(9125)
        actions = rng.dirichlet([0.3, 0.5, 0.8], size=(40, 4, 3))
        actions[0] = np.eye(3)
        actions[1] = [0, 0, 1]
        q = r.minimax(actions)
        self.assertGreaterEqual(q.min(), 0)
        np.testing.assert_allclose(q.sum(axis=-1), 1, atol=1e-14)
        cost = regret(actions, q)
        maximum = cost.max(axis=-1)
        np.testing.assert_allclose((q * cost).sum(axis=-1), maximum, atol=2e-15)
        np.testing.assert_allclose(q[0], 1 / 3, atol=2e-15)
        np.testing.assert_allclose(q[1, 0], [0, 0, 1], atol=2e-15)
        for _ in range(4):
            z = rng.dirichlet([1, 1, 1], size=q.shape[:2])
            oracle = regret(actions, z).max(axis=-1)
            self.assertTrue(np.all(oracle + 1e-14 >= maximum + 0.5 * ((q - z) ** 2).sum(-1)))

    def test_cap_by_feasibility_and_independent_bisection(self):
        rng = np.random.default_rng(91)
        acts = rng.dirichlet([0.4, 1.7, 0.8], size=(32, 4, 3))
        center = r.minimax(acts)
        preferred = rng.dirichlet([0.8, 1, 0.7], size=center.shape[:2])
        preferred[1] = center[1]
        for threshold in [0, 0.025, 0.1, 0.33, 1]:
            got = r.capped(acts, preferred, threshold)
            floor = regret(acts, center).max(-1)
            limit = np.maximum(threshold, floor)
            self.assertTrue(np.all(regret(acts, got).max(-1) <= limit + 5e-15))
            np.testing.assert_allclose(got.sum(-1), 1, atol=2e-15)
            # At the minimax value the unique optimizer is the center.
            np.testing.assert_allclose(
                got[floor >= threshold], center[floor >= threshold], atol=2e-14
            )
            lo = np.zeros_like(floor)
            hi = np.ones_like(floor)
            for _ in range(48):
                mid = (lo + hi) / 2
                candidate = center + mid[..., None] * (preferred - center)
                good = regret(acts, candidate).max(-1) <= limit
                lo, hi = np.where(good, mid, lo), np.where(good, hi, mid)
            ok = threshold > floor + 1e-10
            expected = center + lo[..., None] * (preferred - center)
            np.testing.assert_allclose(got[ok], expected[ok], atol=1e-12, rtol=0)
        for value in [-1, np.nan, np.inf]:
            with self.assertRaises(ValueError):
                r.capped(acts, preferred, value)

    def test_tail_cap_including_tangent_and_inactive_constraints(self):
        rng = np.random.default_rng(2607)
        base = rng.dirichlet([0.1, 0.3, 0.1], size=(45, 4))
        proposal = rng.dirichlet([0.7, 1.2, 0.3], size=(45, 4))
        base[0] = 1 / 3
        proposal[0] = [1, 0, 0]
        proposal[1] = 1 / 3

        def losses(p):
            return 0.5 * ((p[..., None, :] - np.eye(3)) ** 2).sum(-1)

        for floor in (1 / 3, 0.4, 0.85, 1):
            wanted = np.maximum(floor, losses(base))
            q = r.protect_tail(base, proposal, floor)
            self.assertTrue(np.all(losses(q) <= wanted + 3e-15))
            # The bound is a convex sublevel set containing the baseline.
            self.assertTrue(np.all(losses(0.31 * q + 0.69 * base) <= wanted + 3e-15))
            # Every truncated ray ends on at least one active constraint.
            truncated = (losses(proposal) > wanted + 1e-14).any(-1)
            np.testing.assert_allclose((losses(q) - wanted).max(-1)[truncated], 0, atol=3e-15)
            np.testing.assert_allclose(q[~truncated], proposal[~truncated], atol=3e-15)
        np.testing.assert_allclose(r.protect_tail(base, proposal, 1 / 3)[0], 1 / 3)
        for bad in (0, 0.33, 1.1, np.inf, np.nan):
            with self.assertRaises(ValueError):
                r.protect_tail(base, proposal, bad)

    def test_causal_rate_fit_and_last_available_label(self):
        rng = np.random.default_rng(2192)
        n = 30
        base = rng.dirichlet([1, 2, 1], size=(n, 4))
        rate = rng.dirichlet([2, 1, 2], size=(n, 4))
        y = rng.integers(3, size=n + 3)
        for window in (1, 5, 240):
            got = r.rate_fraction(base, rate, y, window)
            for i in range(n):
                linear, curvature = 0.0, 0.05
                for j in range(max(0, i - 4 - window), i - 4):
                    for age in range(4):
                        d = rate[j, age] - base[j, age]
                        linear += (np.eye(3)[y[j + age]] - base[j, age]) @ d / 4
                        curvature += d @ d / 4
                self.assertAlmostEqual(got[i], np.clip(linear / curvature, 0, 1), places=12)
                changed = y.copy()
                changed[max(i - 1, 0) :] = (changed[max(i - 1, 0) :] + 1) % 3
                self.assertEqual(r.rate_fraction(base, rate, changed, window)[i], got[i])
        # Only y[3] changes. The first completed four-label start enters at i=5.
        a = np.tile([1.0, 0, 0], (n, 4, 1))
        b = np.tile([0, 1.0, 0], (n, 4, 1))
        labels = np.zeros(n + 3, dtype=int)
        labels[3] = 1
        fraction = r.rate_fraction(a, b, labels, 1)
        np.testing.assert_array_equal(fraction[:5], 0)
        self.assertAlmostEqual(fraction[5], 0.5 / 2.05)
        for window in (-1, 0, 2.5, True):
            with self.assertRaises(ValueError):
                r.rate_fraction(base, rate, y, window)

    def test_predictions_read_only_the_last_healthy_bundle(self):
        rng = np.random.default_rng(1031)
        rows = r.FIRST + 4 + 7
        bank = rng.dirichlet([1, 1, 1], size=(rows, 5))
        rate = rng.dirichlet([1, 1, 1], size=rows)
        groups = r.predictions(bank, rate)
        self.assertEqual(groups.shape, (7, 4, 3, 3))
        for i in range(7):
            prev = r.FIRST + i - 1
            for h in range(4):
                np.testing.assert_array_equal(
                    groups[i, h], [bank[prev, 0], rate[prev], bank[prev, h + 1]]
                )


class Certificate(unittest.TestCase):
    def test_quantization_and_split_ties(self):
        p = np.full((1, 4, 3), 1 / 3)
        np.testing.assert_array_equal(r.quantize(p)[0, 0], [3_333_334, 3_333_333, 3_333_333])
        rng = np.random.default_rng(4)
        p = rng.dirichlet([0.1, 0.3, 0.1], size=(60, 4))
        rounded = r.quantize(p)
        np.testing.assert_array_equal(rounded.sum(-1), r.GRID)
        self.assertLess(np.max(np.abs(rounded / r.GRID - p)), 1.0001 / r.GRID)

    def test_shared_label_strictly_saves_credit(self):
        a, b = conflict()
        y = np.arange(9) % 3
        shared = scan(a, b, y, 30_000, True)
        loose = scan(a, b, y, 30_000, False)
        self.assertTrue(r.verify(shared, y, 30_000, True))
        self.assertTrue(r.verify(loose, y, 30_000, False))
        self.assertEqual(shared.steps[0], loose.steps[0])
        self.assertGreater(shared.steps[1], loose.steps[1])
        self.assertFalse(r.verify(shared, y, 30_000, False))
        self.assertFalse(r.verify(loose, y, 30_000, True))

    def test_tampering_and_censoring(self):
        a, b = conflict(3)
        y = np.arange(6) % 3
        cert = scan(a, b, y, 99, True)
        self.assertTrue(r.verify(cert, y))
        for attr in ("steps", "forecast", "accounts", "base", "target"):
            invalid = getattr(cert, attr).copy()
            invalid.flat[0] += 1
            self.assertFalse(r.verify(replace(cert, **{attr: invalid}), y), attr)
        for j in (0, 1):
            bad = cert.accounts.copy()
            bad[0, j] = np.nan
            self.assertFalse(r.verify(replace(cert, accounts=bad), y))
        for labels in [y[:-1], y[:4], np.full_like(y, -1), np.full_like(y, 3)]:
            self.assertFalse(r.verify(cert, labels))
            with self.assertRaises(ValueError):
                r.score(cert.forecast, labels)
            with self.assertRaises(ValueError):
                r.rate_fraction(cert.forecast, cert.forecast, labels)
        self.assertFalse(r.verify(cert, y, True))
        self.assertFalse(r.verify(cert, y, 99, "yes"))
        # A narrow integer dtype can overflow the forecast reconstruction.
        # Deliberately offer that overflowed value as a forged certificate.
        p, q = cert.base.astype(np.int32), cert.target.astype(np.int32)
        forged = (p * r.STEPS + (q - p) * cert.steps[:, None, None]) / r.DEN
        self.assertFalse(r.verify(replace(cert, base=p, target=q, forecast=forged), y))


@unittest.skipUnless(os.name == "posix" and r.LIB.exists(), "Linux requires make build/reserve.so")
class NativeReserve(unittest.TestCase):
    def test_all_levels_and_every_joint_completion(self):
        rng = np.random.default_rng(512)
        cases = [conflict(5)]
        cases.append(tuple(rng.multinomial(4, [0.5, 0.3, 0.2], size=(6, 4)) for _ in range(2)))
        for a, b in cases:
            y = rng.integers(3, size=len(a) + 3)
            for ppm in (0, 99, 30_000, 1_000_000):
                for shared in (False, True):
                    expected = scan(a, b, y, ppm, shared)
                    actual = r.protect(a / 4, b / 4, y, ppm, shared)
                    np.testing.assert_array_equal(actual.steps, expected.steps)
                    np.testing.assert_array_equal(actual.forecast, expected.forecast)
                    np.testing.assert_allclose(
                        actual.accounts, expected.accounts, atol=1e-14, rtol=0
                    )
                    self.assertTrue(r.verify(actual, y, ppm, shared))

    def test_future_invariance_and_unrounded_baseline(self):
        rng = np.random.default_rng(5554)
        n = 21
        a = rng.dirichlet([1, 1, 1], size=(n, 4))
        b = rng.dirichlet([0.3, 0.3, 0.3], size=(n, 4))
        y = rng.integers(3, size=n + 3)
        out = r.protect(a, b, y)
        for i in range(n):
            changed = y.copy()
            start = max(i - 1, 0)
            changed[start:] = (changed[start:] + 1) % 3
            alt = r.protect(a, b, changed)
            np.testing.assert_array_equal(out.steps[: i + 1], alt.steps[: i + 1])
            np.testing.assert_array_equal(out.accounts[: i + 1], alt.accounts[: i + 1])
        # End labels have yet to settle even when the last start is proposed.
        changed = y.copy()
        changed[-5:] = (changed[-5:] + 1) % 3
        self.assertTrue(r.verify(out, changed))
        extra = r.score(out.forecast, y) - r.score(a, y)
        self.assertTrue(np.all(extra.cumsum() <= 0.0001 * np.arange(1, n + 1)))
        with self.assertRaises((ValueError, TypeError)):
            r.protect(a, b, y, ppm=True)
