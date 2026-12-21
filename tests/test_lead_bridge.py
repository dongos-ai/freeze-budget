"""Small independent rational examples for the two-clock diagnostic."""

from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations
import json
from math import nextafter
from random import Random
from struct import pack
from unittest import TestCase
from unittest.mock import patch

from scripts import lead_bridge as bridge

G, L = 10_000_000, 16_384


def reference(rows):
    """Center each observation directly, without sufficient-statistic shortcuts."""
    n = len(rows)
    p = [sum(a[c] for a, _ in rows) / n for c in range(3)]
    y = [F(sum(b == c for _, b in rows), n) for c in range(3)]
    pairs = [(a[c], F(b == c), p[c], y[c]) for a, b in rows for c in range(3)]
    return dict(
        bias=sum((a - b) ** 2 for a, b in zip(p, y)) / 2,
        spread=sum((a - m) ** 2 for a, _, m, _ in pairs) / (2 * n),
        minus_covariance=-sum((a - m) * (b - t) for a, b, m, t in pairs) / n,
        noise=sum((b - t) ** 2 for _, b, _, t in pairs) / (2 * n),
        loss=sum((a - b) ** 2 for a, b, _, _ in pairs) / (2 * n),
    )


def constant(prices, n):
    return [[p] * n for p in prices]


class Decomposition(TestCase):
    def test_direct_fraction_oracle_with_partial_levels_and_overlapping_labels(self):
        def profile(j):
            return [[17 + j, 729 * h, G - 17 - j - 729 * h] for h in range(4)]

        steps = [0, 1, L // 2 - 7, L - 1, L]
        truth = [0, 2, 1, 1, 0, 1, 1, 0]
        base = [profile(i) for i in range(5)]
        target = [profile(i * 347)[::-1] for i in range(5)]
        blocks = [[] for _ in range(4)]
        for i, k in enumerate(steps):
            for h in range(4):
                p = [F(a, G) + F(k, L) * F(b - a, G) for a, b in zip(base[i][h], target[i][h])]
                blocks[h].append((p, truth[i + h]))
        actual = bridge.moments(base, target, truth, steps)
        for h, rows in enumerate(blocks):
            self.assertEqual(actual[f"age_{h}"], reference(rows))
        self.assertEqual(actual["overall"], reference(sum(blocks, [])))
        self.assertNotEqual(
            actual["overall"]["bias"], sum(actual[f"age_{h}"]["bias"] for h in range(4)) / 4
        )
        self.assertEqual(
            actual["overall"]["loss"], sum(actual[f"age_{h}"]["loss"] for h in range(4)) / 4
        )

    def test_within_day_centering_and_signs(self):
        # Each day is constant. Pooling the two days before centering would
        # incorrectly assign a positive spread to the ordinary path.
        def forecast(a):
            base = [[[a, G - a, 0]] * 4] * 2
            return bridge.moments(base, base, [0] * 5, [0, 0])

        parts = {"a": [forecast(G), forecast(G // 2)], "b": [forecast(0), forecast(G // 2)]}
        x = bridge._decomposition(parts, "overall")
        self.assertEqual(x["ordinary"]["spread"]["exact"], "0")
        delta = x["delta"]["loss"]
        self.assertEqual(delta["mean"], {"exact": "-1/4", "millionths": -250000.0})
        self.assertEqual([delta["negative"], delta["zero"], delta["positive"]], [1, 0, 1])
        self.assertEqual((delta["min"]["date"], delta["max"]["date"]), ("b", "a"))
        self.assertEqual(x["delta"]["bias"], delta)
        with self.assertRaisesRegex(ValueError, "unpaired"):
            bridge.summarize(parts, {})

    def test_joint_restoration_discards_first_start_and_uses_both_corrections(self):
        n = 41
        base = [[[G, 0, 0]] * 4] * (n + 1)
        truth = [2] + [0] * (n + 3)
        first = nextafter(0.125, 1)
        old = pack("<4d", 1, 0, 0, 0) + pack("<4d", 0, first, 0.25, 0.5) * n
        packet = dict(
            ordinary=pack("<ii", -G, G) * (4 * n),
            early=pack("<ii", 0, G) * (4 * n),
            change=pack("<ii", G, -G) * (4 * n),
            controls=pack("<4d", 1, 0.75, 0.5, 0.25) * n,
            levels=pack("<2H", L // 2, L // 4) * n,
        )
        with (
            patch.object(bridge.lead, "N", n),
            patch.object(bridge, "_load", return_value=(base, base, truth, None, old)),
            patch.object(bridge.lead, "packet", return_value=packet),
        ):
            parts, prices = bridge._day(None, None, sha256())
        self.assertEqual([p["overall"]["loss"] for p in parts], [F(1, 4), F(9, 16)])
        self.assertEqual(prices["own"], [(F(1, 4) - F(first), 0), (F(5, 16), 5)])
        self.assertEqual(prices["union"][1], (F(9, 16) - F(first), 0))
        report = bridge.summarize({"a": parts}, {"a": prices})
        self.assertEqual(report["brier"]["overall"]["delta"]["loss"]["mean"]["exact"], "5/16")
        json.dumps(report, allow_nan=False)


class Benchmarks(TestCase):
    def test_exhaustive_schedules_and_one_expert_for_the_whole_ticket(self):
        n = 45
        rng = Random(400)
        paths = [[rng.randrange(50) for _ in range(n)] for _ in range(2)]
        peers = [[rng.randrange(100) for _ in range(n)] for _ in range(6)]
        schedules = [
            [i + 4 * k for k, i in enumerate(chosen)] for chosen in combinations(range(n - 32), 9)
        ]
        actual = bridge.benchmarks(paths, [peers[:3], peers[3:]], 100)
        for i, costs in enumerate(paths):
            exact = [
                max(sum(costs[j] - column[j] for j in ticket) for ticket in schedules)
                for column in peers
            ]
            for key, ids in (
                ("union", range(6)),
                ("ordinary", range(3)),
                ("early", range(3, 6)),
                ("own", range(3 * i, 3 * i + 3)),
            ):
                winner = max(ids, key=exact.__getitem__)
                self.assertEqual(actual[key][i], (F(exact[winner], 900), winner))
            oracle = max(sum(costs[j] - min(p[j] for p in peers) for j in t) for t in schedules)
            self.assertGreater(oracle, max(exact))

    def test_apparent_improvement_reverses_under_both_fixed_sets(self):
        paths = constant([55, 60], 41)
        refs = [constant([10, 10, 80], 41), constant([90, 50, 50], 41)]
        day = bridge.benchmarks(paths, refs, 100)
        self.assertEqual(day["own"], [(F(45, 100), 0), (F(10, 100), 4)])
        report = bridge._regrets({"d": day}, {"d": F(1, 20)})
        self.assertEqual(report["own"]["delta"]["mean"]["exact"], "-7/20")
        self.assertEqual(report["own"]["changed_family"], 1)
        self.assertEqual(report["own"]["opposite_to_loss"], 1)
        for key in ("ordinary", "early", "union"):
            self.assertEqual(report[key]["delta"]["mean"]["exact"], "1/20")
            self.assertTrue(report[key]["mean_reverses_own"])
            self.assertEqual(report[key]["opposite_to_own"], 1)
        for clock in ("early", "ordinary"):
            effect = report["early_experts_minus_ordinary"][clock]
            self.assertEqual(effect["mean"]["exact"], "-2/5")
        self.assertEqual(report["union"]["early"]["changed_from_own"], 1)

    def test_maximize_before_averaging_and_tie_order(self):
        paths = constant([30, 30], 41)
        low = constant([5, 5, 5], 41)
        high = constant([55, 55, 55], 41)
        a = bridge.benchmarks(paths, [low, high], 100)
        b = bridge.benchmarks(paths, [high, low], 100)
        tie = bridge.benchmarks(paths, [high, high], 100)
        self.assertEqual(tie["union"], [(F(-1, 4), 0)] * 2)
        report = bridge._regrets({"a": a, "b": b}, {"a": F(), "b": F()})
        self.assertEqual(report["ordinary"]["early"]["mean"]["exact"], "0")
        self.assertEqual(report["early"]["early"]["mean"]["exact"], "0")
        self.assertEqual(report["union"]["early"]["mean"]["exact"], "1/4")
        self.assertEqual(
            report["union"]["early"]["winners"], {"ordinary.carry": 1, "early.carry": 1}
        )
