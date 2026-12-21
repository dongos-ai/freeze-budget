"""Check sensitivity comparisons without needing regenerated price archives."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from math import inf, nextafter
from pathlib import Path
import unittest
from unittest.mock import patch

import verify_sensitivity as s


class SensitivityGuard(unittest.TestCase):
    def test_frozen_training_counts_classifier_and_mixtures(self):
        original = s.p.ROOT / "venues"
        s.v.frozen(original)
        for name in s.v.VENUES:
            fit = s.read_json(original / f"{name}-fit.json")
            s.check_fit(name, fit)
            for key, value in (
                ("venue", "other"),
                ("train_rows", fit["train_rows"] - 1),
                ("fit_dates", 30),
                ("max_abs_difference", 1e-10),
                ("max_abs_difference", -1e-12),
            ):
                with self.subTest(name=name, key=key), self.assertRaises(ValueError):
                    s.check_fit(name, {**fit, key: value})
            for invalid in ([0.5, 0.1, 0.1], [-0.1, 0.1, 1], [True, 0, 0], [0.5, 0.5]):
                bad = deepcopy(fit)
                bad["weights"]["guard"][3] = invalid
                with self.assertRaisesRegex(ValueError, "simplex"):
                    s.check_fit(name, bad)

    def test_joint_counts_once_per_venue_on_paired_dates_only(self):
        day, unpaired = "2023-10-02", "2023-10-03"
        old = [
            dict(venue=venue, date=date, policy=name, cost="1")
            for venue, date in (("binance", day), ("bybit", day), ("binance", unpaired))
            for name in ("average", "guard")
        ]
        new = [dict(row, cost="2") for row in old]
        with patch.object(s.v, "coverage", return_value=(None, [day])):
            with patch.object(s, "records", side_effect=[old, new]):
                changes = s.changes(Path("old"), Path("new"), "joint")
            self.assertEqual(changes, {("binance", day), ("bybit", day)})
            # Unpaired rows stay in the aligned source table and still require matching IDs.
            new[-1]["date"] = day
            with patch.object(s, "records", side_effect=[old, new]):
                with self.assertRaisesRegex(ValueError, "misaligned"):
                    s.changes(Path("old"), Path("new"), "joint")

    def test_caps_identify_single_ulp_and_order_checks_reject_same_histogram(self):
        day = "2026-10-01"
        shock = 2**-14
        quiet = [0.0] * s.p.N
        spread = quiet.copy()
        spread[:45:5] = [shock] * 9
        prices = {k: s.t.risk(spread, *cap) for k, cap in zip(s.t.COLUMNS, s.t.RATIOS, strict=True)}
        prices.update(max_prefix=shock, worst9=shock)
        by = {(day, policy): prices for policy in s.p.POLICIES}
        original = [[quiet], [spread]]

        def check(values, basis="cents"):
            return s.tape_counts([day], original, [[values], [spread]], by, basis)

        counts = check(spread)
        self.assertEqual(counts["guarded"], dict(equal_days=0, changed_starts=9))
        self.assertEqual(counts["tilted"], dict(equal_days=1, changed_starts=0))
        with self.assertRaisesRegex(ValueError, "unaffected"):
            check(spread, "directions")
        with self.assertRaisesRegex(ValueError, "max_prefix"):
            check([0.0] + spread[:-1])
        with self.assertRaisesRegex(ValueError, "worst9"):
            check([shock] * 9 + quiet[9:])
        prices["r101"] = nextafter(prices["r101"], inf)
        with self.assertRaisesRegex(ValueError, "r101"):
            check(spread)

    def test_verdict_comparison_reports_either_direction_and_rejects_omissions(self):
        original = s.decisions(s.p.ROOT)
        self.assertEqual(s.decision_changes(original, original.copy()), {})
        for key in ("joint.uniform", "guarded.material", "tilt.protection", "bridge.coverage"):
            changed = {**original, key: not original[key]}
            self.assertEqual(
                s.decision_changes(original, changed), {key: (original[key], not original[key])}
            )
            del changed[key]
            with self.assertRaisesRegex(ValueError, "decision set"):
                s.decision_changes(original, changed)

    def test_cli_does_not_claim_identical_conclusions_if_a_gate_changes(self):
        totals = dict(days=1, f64=0, f32=0)
        panel = dict(fraction=0.0, failed=[])
        summary = dict(
            changed={},
            panels=dict(joint=panel, forward=panel),
            guard_relative=0.0,
            guard_flags=[False, False, False],
            curves={},
            decision_changes={"joint.uniform": (False, True)},
        )
        out = StringIO()
        with (
            patch.object(s, "verify", return_value=(totals, {"cents": summary})),
            patch("sys.argv", ["verify_sensitivity.py"]),
            redirect_stdout(out),
        ):
            s.main()
        self.assertIn("joint.uniform changed from False to True", out.getvalue())
        self.assertNotIn("match the original", out.getvalue())


if __name__ == "__main__":
    unittest.main()
