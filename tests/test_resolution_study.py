"""The arithmetic of finite menus, independent of the search for legal rows."""

from collections import Counter
from fractions import Fraction
import gzip
from math import ceil
from pathlib import Path
import tempfile
import unittest

from scripts.resolution_study import series
import verify_resolution as vr


class ResolutionTests(unittest.TestCase):
    def test_strict_records_are_exactly_the_indivisible_ceiling_counts(self):
        for den in range(1, 27):
            for num in range(den * 3):
                x = Fraction(num, den)
                counts = [ceil(q * x) for q in range(1, 33)]
                need = [
                    q
                    for q in range(2, 33)
                    if counts[q - 1] < min(counts[i - 1] + counts[q - i - 1] for i in range(1, q))
                ]
                self.assertEqual(vr.record_widths(counts), need)
                for q in need:
                    self.assertEqual(Fraction(counts[q - 1], q).denominator, q)

    def test_compositions_and_failed_proposal(self):
        requested = []

        def success(ticks, ranked, h, q, target):
            requested.append(q)
            return {(0, 5, 10): 1}

        lower = Fraction(13, 7)
        points = series([], [], 0, 2, lower, 21, proposal=success)
        self.assertEqual(requested, [7])
        self.assertEqual([r["breaches"] for r in points], [ceil(q * lower) for q in range(2, 22)])
        self.assertTrue(points[5]["rows"])
        self.assertEqual(points[12]["parts"], [7, 7])
        failed = series([], [], 0, 2, lower, 8, proposal=lambda *args: None)
        self.assertEqual(failed[5]["breaches"], 14)
        self.assertFalse(failed[5]["rows"])
        with self.assertRaises(ValueError):
            series([], [], 0, 3, lower, 2)

    def test_export_shared_and_repeated_tables(self):
        base = Counter({(0,): 1})
        entries = [
            dict(parts=[], rows=[[2, 1]]),
            dict(parts=[1, 2], rows=[]),
            dict(parts=[2, 2], rows=[]),
            dict(parts=[2, 3], rows=[]),
            dict(parts=[3, 3], rows=[]),
        ]
        self.assertEqual(vr.table(base, entries, 6), {(0,): 2, (1,): 4})
        self.assertEqual(vr.table(base, entries, 4), {(1,): 4})
        self.assertEqual(vr.table(base, [], 3), {(0,): 3})
        for q in (0, 33, True, 1.0):
            with self.assertRaises(ValueError):
                vr.table(base, entries, q)

    def test_exact_width_can_get_worse_and_common_cap_is_distinct(self):
        days = {
            str(x): dict(lower=str(x), breaches=[ceil(q * x) for q in range(1, 33)], direct=[])
            for x in (Fraction(3, 2), Fraction(4, 3))
        }
        report = vr.summarize(days)
        a, b, c = report["widths"][:3]
        self.assertEqual(a["breaches"], 4)
        self.assertEqual(b["better"], ["3/2", "4/3"])
        self.assertEqual(c["worse"], ["3/2"])
        self.assertLess(Fraction(c["daily_cap"]), Fraction(c["common_cap"]))
        with self.assertRaisesRegex(ValueError, "closure"):
            vr.check_release(report)

    def test_invalid_packet(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / "example.json.gz"
            f.write_bytes(gzip.compress(b'{"q": 2, "q": 3}'))
            with self.assertRaisesRegex(ValueError, "repeated"):
                vr.load(f)
            f.write_bytes(gzip.compress(b"[]"))
            with self.assertRaises(ValueError):
                vr.load(f)
