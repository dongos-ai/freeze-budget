"""Offline opening-ledger checks and mutations of in-memory records only."""

from copy import deepcopy
import unittest
from unittest.mock import patch

import verify_opening as v


SOURCE = v.ROOT / "tilt"
OPENING = v.ROOT / "opening"


class OpeningAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = list(v.records(OPENING / "calendar.csv"))
        cls.added = list(v.records(OPENING / "additional_days.csv"))
        cls.report = v.read_json(OPENING / "summary.json")

    def test_expansion_is_descriptive_and_does_not_overwrite_coverage(self):
        result = v.verify()
        self.assertIs(result["frozen_checks"]["coverage"], False)
        self.assertEqual(result["frozen_minimum_sessions"], 120)
        self.assertEqual(len(result["excluded"]), 7)
        self.assertEqual(len(self.added), 27 * 6)
        for name, n in (("original", 119), ("added", 27), ("expanded", 146)):
            panel = result[name]
            self.assertEqual(panel["sessions"], n)
            self.assertEqual(panel["breaches"]["guarded"]["r110"], n)
            self.assertEqual(panel["breaches"]["tilted"]["r110"], 0)
        for k, delta in result["expanded_minus_original_paired_means"].items():
            before, after = (result[name]["paired_means"][k] for name in ("original", "added"))
            self.assertAlmostEqual(delta, 27 / 146 * (after - before), places=15)

    def test_offsets_source_digests_and_all_three_kinds_of_exclusion(self):
        for day, changes in (
            ("2025-04-01", dict(replayed="1")),
            ("2025-04-09", dict(offset_ms="-1")),
            ("2025-04-09", dict(source_sha256="0" * 64)),
            ("2025-04-09", dict(max_gap_ms="30001")),
            ("2025-04-09", dict(valid="3527")),
            ("2025-04-27", dict(group="added", status="ok")),
            ("2025-06-18", dict(valid="3600")),
            ("2025-08-21", dict(replayed="1")),
        ):
            bad = [{**r, **changes} if r["date"] == day else r for r in self.ledger]
            with self.subTest(day=day, changes=changes), self.assertRaisesRegex(ValueError, day):
                v.partition(SOURCE, bad)
        with self.assertRaisesRegex(ValueError, "calendar length"):
            v.partition(SOURCE, self.ledger[:-1])

    def test_day_rows_cannot_be_dropped_duplicated_or_repriced(self):
        read = v.records
        for bad in (
            self.added[:-1],
            [self.added[1], *self.added[1:]],
            [dict(self.added[0], regret_9="0.2"), *self.added[1:]],
            [dict(self.added[0], date="2025-04-01"), *self.added[1:]],
        ):

            def altered(path):
                return bad if path.name == "additional_days.csv" else read(path)

            with patch.object(v, "records", side_effect=altered), self.assertRaises(ValueError):
                v.verify()

    def test_original_exclusions_match_gaps_offsets_and_valid_counts(self):
        read = v.records
        original = list(read(SOURCE / "exclusions.csv"))
        for day, change in (
            ("2025-04-09", {"valid": "0"}),
            ("2025-06-18", {"max_gap_ms": "39201"}),
            ("2025-06-18", {"valid": "3459"}),
            ("2025-08-21", {"offset_ms": "8057026"}),
        ):
            amended = [r | change if r["date"] == day else r for r in original]

            def altered(path):
                return amended if path.name == "exclusions.csv" else read(path)

            with (
                self.subTest(day=day, change=change),
                patch.object(v, "records", side_effect=altered),
                self.assertRaisesRegex(ValueError, day),
            ):
                v.partition(SOURCE, self.ledger)

    def test_changed_gates_breach_counts_and_small_contrast_deltas(self):
        for path in (
            "frozen_checks.coverage",
            "frozen_minimum_sessions",
            "replayed",
            "added.breaches.tilted.r110",
            "original.means.average.regret_9",
            "expanded.paired_means.tilted_damage_9",
            "expanded_minus_original_paired_means.tilted_regret_saved",
        ):
            tampered = deepcopy(self.report)
            parent = tampered
            *keys, field = path.split(".")
            for k in keys:
                parent = parent[k]
            value = parent[field]
            parent[field] = True if value is False else value + (1 if type(value) is int else 1e-9)
            with patch.object(
                v, "read_json", side_effect=[v.read_json(SOURCE / "bridge.json"), tampered]
            ):
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, field):
                    v.verify()


if __name__ == "__main__":
    unittest.main()
