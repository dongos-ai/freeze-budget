import dataclasses
import io
import itertools
import json
import unittest
import zipfile

import numpy as np

from src.archives import HEADER, midnight, prefix, source
from src.books import BadSession, build, deltas
from src.envelope import cost_plane
from src.flow import transport, verify_flow
from src.obligations import stale, cash, placements, stall_signals
from src.policy import FIRST, L, VERTICES
from src.slots import solve


class Reader(unittest.TestCase):
    def test_strict_fifo_and_future_invariance(self):
        d = "2023-06-01"
        t = midnight(d) + np.array([1, 500, 480, 500, 1300, 2000])
        b = np.array([[2, p + 1, p, 3] for p in range(100, 106)], float)
        g, m, h = build(t, b, d, 4)
        np.testing.assert_array_equal(g[:, 2], [100, 103, 104, 104])
        np.testing.assert_array_equal(g[:, 5], [1, 3, 1, 0])
        np.testing.assert_array_equal(g[:, 6], [0, 3, 1, 0])
        self.assertEqual(h["reversals"], 1)
        self.assertEqual(m[0, 2], 103)
        future = b.copy()
        future[1:, 1:3] += 20
        np.testing.assert_array_equal(build(t, future, d, 4)[0][0], g[0])
        b[0, 2] = b[0, 1]
        with self.assertRaises(BadSession):
            build(t, b, d, 4)

    def test_bybit(self):
        def row(u, kind, asks, bids):
            return json.dumps(
                dict(
                    ts=u,
                    type=kind,
                    topic="orderbook.500.BTCUSDT",
                    data=dict(u=u, s="BTCUSDT", a=asks, b=bids),
                )
            )

        first = row(2, "snapshot", [[4, 2], [6, 9]], [[2, 1], [1, 3]])
        update = row(3, "delta", [[4, 0], [5, 2]], [[2, 7]])
        reset = row(8, "snapshot", [[10, 1]], [[9, 1]])
        self.assertEqual(
            list(deltas([first, update, reset], check=True)),
            [(2, 2, 4, 2, 1, 1), (3, 2, 5, 2, 7, 0), (8, 1, 10, 9, 1, 1)],
        )
        for rows in [
            [update],
            [first, update, update],
            [first, row(3, "delta", [[4, 0], [6, 0]], [])],
        ]:
            with self.assertRaises(BadSession):
                list(deltas(rows))

    def test_zip_member_end_and_header(self):
        day = "2024-01-01"

        def zip_bytes(rows, member=source("binance", day)[1]):
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as f:
                f.writestr(member, rows)
            return data.getvalue()

        row = b"1,100,3,101,1,1," + str(midnight(day) + 1).encode() + b"\n"
        end = b"2,100,3,101,1,1," + str(midnight(day) + 1861000).encode() + b"\n"
        data = HEADER + b"\n" + row + end + b"ignored\n"
        z = zip_bytes(data)
        self.assertEqual(list(prefix("binance", day, [z[:70], z[70:]])), [row, end])
        for obj in [
            zip_bytes(data, "other"),
            zip_bytes(row),
            zip_bytes(HEADER + b"\n" + row),
            z[:73],
        ]:
            with self.assertRaises(ValueError):
                list(prefix("binance", day, [obj]))


class IndependentFlow(unittest.TestCase):
    def test_against_complete_search_and_native(self):
        rng = np.random.default_rng(812)
        feasible = infeasible = 0
        for _ in range(160):
            n = int(rng.integers(2, 11))
            gap = int(rng.integers(1, n + 2))
            k = int(rng.integers(0, 4))
            w = rng.integers(-4, 5, n)
            ok = rng.random(n) > 0.14
            caps = [(n // 2, n, 1)] if rng.random() < 0.5 else []
            choices = [
                sum(int(w[i]) for i in s)
                for s in itertools.combinations(range(n), k)
                if all(ok[i] for i in s)
                and all(b - a >= gap for a, b in zip(s, s[1:]))
                and all(sum(a <= i < b for i in s) <= lim for a, b, lim in caps)
            ]
            if not choices:
                infeasible += 1
                with self.assertRaises(ValueError):
                    transport(w, ok, gap, k, caps)
                continue
            feasible += 1
            proof = transport(w, ok, gap, k, caps)
            self.assertEqual(proof.value, max(choices))
            if not caps:
                self.assertEqual(solve(w, ok, gap, k).value, proof.value)
            for bad in (
                dataclasses.replace(proof, value=proof.value + 1),
                dataclasses.replace(proof, flows=proof.flows[:-1]),
                dataclasses.replace(proof, flows=(-1, *proof.flows[1:])),
                dataclasses.replace(proof, starts=(n, *proof.starts)),
            ):
                self.assertFalse(verify_flow(w, ok, gap, k, bad, caps))
        self.assertGreater(min(feasible, infeasible), 20)

    def test_extreme_signed_ties(self):
        for v in (10**9, -(10**9), 0):
            proof = transport([v] * 8, [True] * 8, 3, 3)
            self.assertEqual(proof.value, 3 * v)
        with self.assertRaises(ValueError):
            transport([0], [True], 1, 1, [(0, 1, 2)])


class Effects(unittest.TestCase):
    def test_delivery_recovery_and_tail(self):
        rng = np.random.default_rng(3)
        bank = rng.dirichlet([1, 2, 1], size=(150, 5))
        rate = rng.dirichlet([2, 1, 1], size=150)
        mask = np.array([True] * 6 + [False] + [True] * 2)
        p = stale(bank, rate, VERTICES["ahead"], mask)
        np.testing.assert_array_equal(p[:4], bank[FIRST - 1, 1:])
        np.testing.assert_array_equal(p[4], rate[FIRST - 1])
        np.testing.assert_array_equal(p[6:9], bank[FIRST + 6, :3])
        signal = stall_signals(bank, rate, VERTICES["ahead"], np.array([0]))
        np.testing.assert_allclose(signal, p[:4, 2] - p[:4, 0])
        trial = placements("2024-08-14").reshape(-1, 9)
        self.assertGreaterEqual(np.diff(trial, axis=1).min(), L + 1)
        self.assertLessEqual(trial.max() + L, 3600)

    def test_two_sides_and_costs(self):
        # Up forecast buys now and sells later. The reverse would pay the move twice.
        q = (
            np.ones(1, bool),
            np.array([100.0]),
            np.array([[101.0, 99.0]]),
            np.array([[105.0, 103.0]]),
        )
        pos = cash(np.array([0.5]), q, 0.0, 0.0)
        neg = cash(np.array([-0.5]), q, 0.0, 0.0)
        self.assertEqual(pos["cost"], -100.0)
        self.assertEqual(neg["cost"], 300.0)
        self.assertEqual(pos["trip"], 200.0)
        self.assertEqual(neg["trip"], -600.0)
        self.assertGreater(cash(np.array([0.5]), q)["cost"], pos["cost"])

    def test_constant_schedule_gradient(self):
        rng = np.random.default_rng(9007)
        z = rng.normal(size=(4, 3, 3))
        g = z @ z.transpose(0, 2, 1)
        w = rng.dirichlet([1] * 3, size=4)
        v, d = cost_plane(g, w)
        other = rng.dirichlet([1] * 3, size=4)
        self.assertGreaterEqual(cost_plane(g, other)[0], v + (d * (other - w)).sum() - 1e-12)
