"""Adversarial checks of the standalone verifier. Only mutate in-memory copies."""

from copy import deepcopy
from itertools import combinations
from pathlib import Path
import unittest

import verify_tilt as v

DATA = Path(v.__file__).resolve().parent / "results/tilt"


class IndependentChecks(unittest.TestCase):
    def test_exact_tail_across_fractional_boundaries_and_ties(self):
        # One numerator tick is far below the ULP of a double at this scale.
        x = ([v.B, v.B + 1, v.B - 1, -10 * v.B, 0, 0, 5 * v.B] * 10)[::-1]
        actual = list(v.numerators(x))
        for n in range(1, len(x) + 1):
            mass = 10 * n
            total = 0
            for z in sorted(x[:n], reverse=True):
                take = min(11, mass)
                total += take * z
                mass -= take
            self.assertEqual(actual[n - 1], total)

    def test_worst_nine_must_choose_all_nine_even_with_negative_scores(self):
        # Removing four skipped slots after each nonfinal start leaves
        # exactly eleven interchangeable positions for the nine starts.
        for bias in (-50, 0):
            scores = [(i * 13 % 29) + bias for i in range(43)]
            optimum = max(
                sum(scores[q + 4 * j] for j, q in enumerate(choice))
                for choice in combinations(range(11), 9)
            )
            self.assertEqual(v.worst9(scores), optimum / 9)
        self.assertEqual(v.worst9([1.0] * 40), float("-inf"))

    def test_tied_distribution_and_rejected_successor(self):
        self.assertEqual(v.witness([v.B] * v.N), v.B / v.S)
        # At a fixed endpoint the loss difference is zero for all levels.
        # A level one tick below full is safe but fails maximality.
        point = [[[v.Q, 0, 0]] * 4]
        cert = dict(base=point, target=point, levels=[v.M], labels=[2] * 4)
        checks, excess = v.replay(cert)
        self.assertEqual((checks, excess), ([(0, 0.0, -1.0)], [0]))
        with self.assertRaisesRegex(ValueError, "nonmaximal"):
            v.replay(dict(cert, levels=[v.M - 1]))


@unittest.skipUnless(
    all((DATA / f"certificates/{split}.json.gz").is_file() for split in v.CALENDARS),
    "requires both archived tilt panels",
)
class ArchiveChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coverage = list(v.records(DATA / "coverage_bridge.csv"))
        cls.manifest = list(v.records(DATA / "inputs_bridge.csv"))
        cls.days = v.calendar("bridge", cls.coverage, cls.manifest)
        cls.daily = list(v.records(DATA / "bridge_days.csv"))
        cls.by = v.daily(cls.days, cls.daily)
        cls.report = v.read_json(DATA / "bridge.json")

    def test_correctly_reported_coverage_failure_is_verifiable(self):
        for split, n, coverage in (("tilt", 76, True), ("bridge", 119, False)):
            retained, flags, breaches, count = v.check_split(DATA, split)
            self.assertEqual((retained, flags["coverage"], breaches, count), (n, coverage, n, 19))

    def test_exclusions_must_remain_in_the_correct_calendar(self):
        excluded = next(i for i, r in enumerate(self.coverage) if r["status"] != "ok")
        for bad in (
            self.coverage[:excluded] + self.coverage[excluded + 1 :],
            [dict(self.coverage[0], venue="binance"), *self.coverage[1:]],
            [dict(self.coverage[0], valid="3527"), *self.coverage[1:]],
            [dict(self.coverage[0], status="unknown"), *self.coverage[1:]],
        ):
            with self.assertRaises(ValueError):
                v.calendar("bridge", bad, self.manifest)

    def test_flags_counts_and_paired_estimates_have_independent_checks(self):
        for group, name, key, value in (
            ("checks", None, "coverage", True),
            ("checks", None, "regret", False),
            ("checks", None, "damage", 1),
            ("breaches", "guarded", "r101", 999),
            ("means", "average", "damage_1", 0.9),
            ("paired", "tilted_regret_saved", "positive", 0),
            ("paired", "lower_tilted_loss", "lom_min", -1),
            ("paired", "shared_fraction_gain", "hi7", -1),
        ):
            report = deepcopy(self.report)
            target = report[group] if name is None else report[group][name]
            target[key] = value
            with self.subTest(group=group, key=key), self.assertRaises(ValueError):
                v.summary("bridge", self.days, self.by, report)

    def test_guarded_must_still_meet_the_uniform_limit(self):
        rows = deepcopy(self.daily)
        self.assertEqual(rows[3]["policy"], "guarded")
        rows[3]["r100"] = "0.00010001"
        with self.assertRaisesRegex(ValueError, "uniform breach"):
            v.daily(self.days, rows)

    def test_primary_gates_are_strict_at_the_boundary(self):
        days = v.calendar(
            "tilt",
            list(v.records(DATA / "coverage_tilt.csv")),
            list(v.records(DATA / "inputs_tilt.csv")),
        )
        by = v.daily(days, list(v.records(DATA / "tilt_days.csv")))
        report = v.read_json(DATA / "tilt.json")
        # Synthetic endpoints inside the observed daily range. The bootstrap
        # itself is replayed by tilt.sh and these checks test only its gates.
        report["paired"]["tilted_regret_saved"].update(lo14=0.005, hi14=0.006)
        report["paired"]["tilted_damage_1"]["hi14"] = 0.0005
        report["checks"].update(regret=False, damage=False)
        flags = v.summary("tilt", days, by, report)
        self.assertFalse(flags["regret"] or flags["damage"])
        report["paired"]["tilted_regret_saved"]["lo14"] += 1e-10
        report["paired"]["tilted_damage_1"]["hi14"] -= 1e-10
        report["checks"].update(regret=True, damage=True)
        flags = v.summary("tilt", days, by, report)
        self.assertTrue(flags["regret"] and flags["damage"])

    def test_published_cut_and_path_must_match_midpoint_receipt(self):
        cert = v.read_json(DATA / "certificates/bridge.json.gz")
        checks, excess = v.replay(cert)
        cuts = list(v.records(DATA / "bridge_cuts.csv"))
        mid = next(
            r
            for r in cuts
            if r["date"] == cert["date"] and r["policy"] == "tilted" and 0 < int(r["level"]) < v.M
        )
        mid["level"] = str(int(mid["level"]) - 1)
        with self.assertRaisesRegex(ValueError, "midpoint cut"):
            v.cuts(self.days, cuts, cert, checks)
        path = list(v.records(DATA / "bridge_paths.csv"))
        for policy, expected in (("guarded", "path tail"), ("tilted", "rounding correction")):
            altered = [dict(path[0], **{policy: 0.5}), *path[1:]]
            with self.assertRaisesRegex(ValueError, expected):
                v.paths(cert["date"], altered, self.by, excess)


if __name__ == "__main__":
    unittest.main()
