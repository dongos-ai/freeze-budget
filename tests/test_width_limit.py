"""Exact width changes, including the distinction between an upper bound and a proof."""

from collections import Counter
from fractions import Fraction
from itertools import combinations
import unittest
from unittest.mock import patch

from scripts.width_limit import comparison, extend
import verify_resolution as vr


# At least 9q high appearances on 6q rows. A safe ticket has at most
# one high, every breach at most three, so 3q/2 breaches are necessary.
HIGH, LOW = (0, 5, 10), (15, 20, 25)
TICKS = {v: 2 if v in HIGH else -1 for v in HIGH + LOW}
ATTAINING = {HIGH: 3, **{(i, j, k): 1 for i in HIGH for j, k in combinations(LOW, 2)}}
ONE = Counter({HIGH: 1, (0, 5, 15): 1, (0, 15, 20): 1, (5, 15, 25): 1, (10, 20, 25): 2})


class WidthTranslation(unittest.TestCase):
    def test_rises_falls_and_ties(self):
        self.assertEqual(
            list(comparison([2, 3, 5, 6], Fraction(3, 2))), [(-1, -1), (1, 1), (-1, -1)]
        )
        self.assertEqual(list(comparison([2, 4, 5], Fraction(5, 3))), [(0, 1), (-1, -1)])
        self.assertEqual(list(comparison([2, 4], 2)), [(0, 0)])
        self.assertEqual(list(comparison([2, 4], 1)), [(0, None)])
        self.assertEqual(list(comparison([3, 5], 1)), [(-1, None)])

    def test_bad_bounds(self):
        for counts, b in [([], 0), ([1, -1], 0), ([2, 3], 2), ([True], 0), ([3], 1.2)]:
            with self.assertRaises(ValueError):
                list(comparison(counts, b))

    def test_unbounded_integer_translations(self):
        for width in (1, 2, 3, 2**100, 2**100 + 1):
            actual, summary = extend(
                TICKS, width, Fraction(3, 2), ATTAINING, lambda _: ONE, maximum=1, k=3
            )
            self.assertTrue(summary["proven_optimal"])
            self.assertEqual(sum(actual.values()), 6 * width)
            self.assertEqual(summary["breaches"], (3 * width + 1) // 2)
            self.assertEqual(summary["repacked"], 0)
            self.assertEqual(ONE[HIGH], 1)
            self.assertEqual(ATTAINING[HIGH], 3)

    def test_invalid_join(self):
        with self.assertRaisesRegex(ValueError, "inexact remainder"):
            extend(TICKS, 3, Fraction(3, 2), ATTAINING, lambda _: {HIGH: 3, LOW: 3}, maximum=1, k=3)
        with self.assertRaisesRegex(ValueError, "incorrect total"):
            extend(TICKS, 4, Fraction(3, 2), ONE, lambda _: ONE, k=3)

    def test_feasible_does_not_imply_optimal(self):
        with patch("scripts.width_limit.resize", return_value=({HIGH: 3, LOW: 3}, 6)):
            law, summary = extend(TICKS, 1, Fraction(3, 2), ATTAINING, None, maximum=0, k=3)
        self.assertFalse(summary["proven_optimal"])
        self.assertEqual(summary["lower_count"], 2)
        self.assertEqual(summary["breaches"], 3)
        self.assertEqual(summary["excess_over_unrestricted"], "1/4")
        self.assertEqual(law, {HIGH: 3, LOW: 3})

    def test_resize_rechecked_against_tape(self):
        law, summary = extend(TICKS, 101, Fraction(3, 2), ATTAINING, None, maximum=0, k=3)
        self.assertEqual(summary["method"], "floor and repack")
        self.assertGreater(summary["repacked"], 0)
        self.assertEqual(sum(law.values()), 606)
        self.assertGreaterEqual(summary["breaches"], 152)
        with patch("scripts.width_limit.resize", return_value=({HIGH: 606}, 5)):
            with self.assertRaisesRegex(ValueError, "inclusion"):
                extend(TICKS, 101, Fraction(3, 2), ATTAINING, None, maximum=0, k=3)

    def test_published_directions_and_altered_counts(self):
        import json
        from scripts.width_limit import check_translations

        days = json.loads((vr.ROOT / "resolution/report.json").read_bytes())["days"]
        check_translations(days)
        days["2026-10-04"]["breaches"][4] += 1
        with self.assertRaisesRegex(ValueError, "integer closure"):
            check_translations(days)
