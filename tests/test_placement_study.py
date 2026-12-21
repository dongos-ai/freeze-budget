"""Hand-solvable checks of shared, full-information and lagged prices."""

import unittest
import numpy as np

from scripts.placement_study import calculate


class TimingLawTests(unittest.TestCase):
    def setUp(self):
        self.days = ["2025-04-01", "2025-04-02", "2025-04-04"]
        # A half of the starts pays two units and a half pays zero.
        # Each 100-vector is long enough for 9 stalls with a gap of 5.
        a = np.tile(np.array([0.0, 2e-4]), 50)
        self.g = np.array([a, a[::-1], a[::-1]])
        self.t = self.g[:, ::-1]

    def test_common_outages_can_reverse_the_ranking(self):
        rows, summary = calculate(self.days, self.g, self.t, 90, 110)
        for r in rows:
            for key in ("max_guarded", "max_tilted"):
                self.assertAlmostEqual(r[key], 0.000110)
            self.assertAlmostEqual(r["min_common_difference"], -0.000020)
            self.assertAlmostEqual(r["max_common_difference"], +0.000020)
        self.assertEqual(summary["common"]["contains_zero"], len(self.days))
        self.assertAlmostEqual(summary["fixed"]["guarded"]["mean"], 0.0001 + 0.00001 / 3)

    def test_lag_requires_prior_calendar_date_and_never_reads_a_future_day(self):
        rows, summary = calculate(self.days, self.g, self.t, 90, 110)
        self.assertEqual([r["prior_date"] for r in rows], [None, self.days[0], None])
        self.assertAlmostEqual(rows[1]["prior_guarded"], 0.000090)
        self.assertAlmostEqual(rows[1]["prior_tilted"], 0.000110)
        self.assertEqual(summary["previous_day"]["sessions"], 1)
        self.g[2] = self.t[2] = 0.2
        changed, _ = calculate(self.days, self.g, self.t, 90, 110)
        self.assertEqual(rows[:2], changed[:2])

    def test_one_shared_law_favors_one_policy_for_all_weights(self):
        _, result = calculate(self.days, self.g, self.g - 1e-5, 0, 101)
        self.assertEqual(result["common"]["always_favors_tilted"], 3)
        self.assertAlmostEqual(result["fixed"]["max_common_difference"], -1e-5)
        self.assertAlmostEqual(result["common"]["mean_minimum"], -1e-5)

    def test_two_sided_restriction_can_bind(self):
        g = np.full((1, 100), 1.0)
        g[0, 0] = 0
        # A 110% ceiling can exclude the single favorable value. The
        # two-sided rule must leave it with 90% of its original mass.
        a, info = calculate(self.days[:1], g, g, 0, 110)
        b, _ = calculate(self.days[:1], g, g, 90, 110)
        self.assertAlmostEqual(a[0]["max_guarded"], 1.0)
        self.assertAlmostEqual(b[0]["max_guarded"], 0.991)
        self.assertEqual(info["previous_day"]["prices"], {})

    def test_invalid_panels_are_rejected(self):
        for d, g, t in (
            (self.days[::-1], self.g, self.t),
            ([self.days[0]] * 3, self.g, self.t),
            (self.days, self.g[:2], self.t),
            (self.days, self.g, np.full_like(self.t, np.nan)),
        ):
            with self.assertRaises(ValueError):
                calculate(d, g, t, 0, 110)
