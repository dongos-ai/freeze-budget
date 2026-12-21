"""Regression checks for paired signs, bootstrap fields and decisions."""

from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

import verify_calendar as v


class VerifyCalendar(unittest.TestCase):
    def test_every_bootstrap_endpoint_and_date_identity_matters(self):
        effects = v.read_json(v.ROOT / "venues/summary.json")["joint"]["effects"]
        original = {"regret_9": effects["regret_9"]}
        v._match("joint", original, deepcopy(original))
        for key in ("lo7", "hi7", "lo14", "hi14", "lo28", "hi28"):
            altered = deepcopy(original)
            altered["regret_9"][key] += 1e-10
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                v._match("joint", original, altered)
        altered = deepcopy(original)
        altered["regret_9"]["min_date"] = altered["regret_9"]["max_date"]
        with self.assertRaisesRegex(ValueError, "min_date"):
            v._match("joint", original, altered)
        del altered["regret_9"]["lo7"]
        with self.assertRaisesRegex(ValueError, "statistic names"):
            v._match("joint", original, altered)

    def test_envelope_orientation_and_fixed_policy_comparisons(self):
        fields = (
            "regret_9 damage_9 uniform mean_damage cost trip_0ms "
            "paced_miss paced_miss_sum expert_9 evaluable"
        )
        specs = v._venue_specs(fields.split())
        scores = dict(average=10, envelope=7, guard=8, transfer=4)
        signed = v._contrasts(specs, lambda policy, key: [scores[policy]])
        for key in ("regret_9", "cost", "paced_miss_sum"):
            self.assertEqual(signed[key], [3])
        for key in ("damage_9", "uniform", "mean_damage", "trip_0ms"):
            self.assertEqual(signed[key], [-3])
        for key in ("paced_miss", "expert_9", "evaluable"):
            self.assertNotIn(key, signed)
        self.assertEqual(signed["guard_vs_envelope"], [1])
        self.assertEqual(signed["guard_damage_45"], [-2])
        self.assertEqual(signed["guard_gain_1"], [2])
        self.assertEqual(signed["transfer_vs_average"], [6])
        self.assertEqual(signed["transfer_vs_envelope"], [-3])

    def test_coverage_and_flags_cannot_silently_change(self):
        expected = {"coverage": False, "regret": True}
        v._flags("bridge", expected.copy(), expected)
        for changed in ({"coverage": True}, {"coverage": 0}, {"unknown": False}):
            with self.assertRaisesRegex(ValueError, "decision mismatch"):
                v._flags("bridge", {**expected, **changed}, expected)
        rows = [dict(venue="bybit", date=day, status="ok") for day in v.reserve.DATES]
        rows[5]["status"] = "coverage"
        with patch.object(v, "records", return_value=rows):
            with self.assertRaisesRegex(ValueError, "reserve calendar"):
                v._guarded(Path("unused"))

    def test_archived_bridge_replay_preserves_failed_coverage(self):
        row = v._tilted(v.ROOT / "tilt", "bridge")
        self.assertEqual((row["days"], row["length"], row["contrasts"]), (119, 153, 15))
        self.assertIs(row["checks"]["coverage"], False)
        self.assertIs(row["checks"]["regret"], row["mean"] > 0)


if __name__ == "__main__":
    unittest.main()
