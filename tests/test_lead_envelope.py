"""Check both the universal and the expert-specific bounds on tiny tickets."""

from fractions import Fraction
from itertools import combinations
import json
from random import Random
from unittest import TestCase

from scripts.lead_envelope import day, maximize, summarize


def schedules(n):
    # Removing four empty positions between successive choices gives
    # ordinary nine-element subsets of an interval shorter by 32.
    return [[x + 4 * j for j, x in enumerate(s)] for s in combinations(range(n - 32), 9)]


class SharedEnvelope(TestCase):
    def test_all_signed_optima_and_all_ties_against_subsets(self):
        rng = Random(827)
        for n in (41, 42, 44):
            choices = schedules(n)
            for _ in range(3):
                issued = [[rng.randrange(3) for _ in range(n)] for _ in range(2)]
                experts = [[rng.randrange(5) for _ in range(n)] for _ in range(6)]
                result = day(issued, experts, 5)
                changes = [sum(issued[1][i] - issued[0][i] for i in s) for s in choices]
                for key, op in (("low", min), ("high", max)):
                    ids = result[key + "_ids"]
                    self.assertEqual(result[key], op(changes))
                    self.assertEqual(changes[choices.index(ids)], op(changes))
                for name, group in (
                    ("ordinary", range(3)),
                    ("early", range(3, 6)),
                    ("union", range(6)),
                ):
                    row = result["sets"][name]
                    maxima = []
                    for path, key, op in zip(issued, ("ordinary", "early"), (max, min)):
                        candidates = [
                            (sum(path[i] - experts[e][i] for i in ids), d, e, ids)
                            for e in group
                            for ids, d in zip(choices, changes)
                        ]
                        best = max(p for p, *_ in candidates)
                        tight = op(d for p, d, *_ in candidates if p == best)
                        w = row[key]
                        self.assertIn((w.regret, w.change, w.expert, w.ids), candidates)
                        self.assertEqual((w.regret, w.change), (best, tight))
                        maxima.append(best)
                    self.assertEqual(row["delta"], maxima[1] - maxima[0])
                    self.assertLessEqual(row["lower"], row["delta"])
                    self.assertLessEqual(row["delta"], row["upper"])

    def test_sharpen_across_tied_experts_and_schedules(self):
        ordinary = [10] * 42
        early = [7, 14] + [10] * 40
        refs = [[10, 11] + [10] * 40, [11, 10] + [10] * 40, [25] * 42] + [early] * 3
        r = day([ordinary, early], refs, 25)
        self.assertEqual((r["low"], r["high"]), (-3, 4))
        # The first two ordinary experts tie, but only expert 1 can
        # certify the tight lower endpoint on this side.
        a, b = r["sets"]["ordinary"], r["sets"]["early"]
        self.assertEqual((a["ordinary"].expert, a["lower"], a["delta"]), (1, 4, 4))
        self.assertEqual((b["upper"], b["delta"]), (-3, -3))

    def test_hindsight_reference_vectors_fill_the_outer_interval(self):
        ordinary, early = [40] * 42, [28, 56] + [40] * 40
        for k in range(5):
            ref = [((4 - k) * x + k * y) // 4 for x, y in zip(early, ordinary)]
            r = day([ordinary, early], [ref] * 6, 80)
            self.assertEqual((r["low"], r["high"]), (-12, 16))
            self.assertEqual(r["own"], -3 * (4 - k) + 4 * k)

    def test_both_signs_and_average_distance_are_distinct(self):
        a, b = [10] * 41, [11] * 41
        old, new = [[8] * 41] * 3, [[10] * 41] * 3
        below = day([a, b], old + new, 100)
        above = day([b, a], new + old, 100)
        inside = day([a, b], old + old, 100)
        report = summarize({"a": below, "b": above, "c": inside})
        self.assertEqual((report["below"], report["above"], report["impossible"]), (1, 1, 2))
        self.assertEqual(report["panel_signed_distance"]["exact"], "0")
        self.assertEqual(report["mean_absolute_distance"]["exact"], "1/75")
        self.assertEqual(report["example"]["date"], "a")
        self.assertEqual(report["signed_distance"]["zero"], 1)
        self.assertEqual(summarize({"a": below})["panel_signed_distance"]["exact"], "-1/50")
        json.dumps(report, allow_nan=False)

    def test_one_tick_outside_huge_scale_and_no_feasible_shortcut(self):
        unit = 10**40
        first, second = [0] * 41, [unit] * 41
        ref = [1] + [0] * 40
        result = day([first, second], [first] * 3 + [ref] * 3, unit)
        self.assertEqual(result["low"] - result["own"], 1)
        summary = summarize({"tiny": result})
        self.assertEqual(summary["impossible"], 1)
        self.assertEqual(
            Fraction(summary["own_minus_low"]["mean"]["exact"]), Fraction(-1, 9 * unit)
        )
        self.assertEqual(maximize([-12] * 41), (-108, list(range(0, 41, 5))))
        with self.assertRaises(ValueError):
            maximize([0] * 40)
