"""Regression checks for the 1.01x midpoint certificate. No native dependencies."""

from math import fsum, inf, nextafter
import unittest
from unittest.mock import patch

from scripts import check_one_percent as check


class OnePercent(unittest.TestCase):
    def test_both_archived_dates_and_policy_specific_peaks(self):
        for split, day in (("tilt", "2026-11-08"), ("bridge", "2025-07-02")):
            actual, certs = check.check(check.ROOT, split)
            self.assertEqual(actual, day)
            self.assertEqual(set(certs), {"guarded", "tilted"})
            rows = check.read(check.ROOT / f"{split}_paths.csv")
            for name, cert in certs.items():
                values = [float(row[name]) for row in rows]
                self.assertEqual((cert.offsets, cert.max_inclusions), (119900, 303))
                self.assertLessEqual(cert.blocks, 3562)
                self.assertGreaterEqual(cert.minimum_gap, 5)
                # Price the complement of the 35 dropped and one partially
                # dropped start. Use accuracy-preserving sums in this oracle.
                low = sorted(values)
                expected = (101 * fsum(values) - 101 * fsum(low[:35]) - 62 * low[35]) / 359700
                self.assertAlmostEqual(cert.expected, expected, places=15)
                self.assertEqual(cert.expected > 0.0001, name == "guarded")
                self.assertAlmostEqual(
                    cert.peak, fsum(values[i] for i in cert.peak_starts) / 9, places=15
                )
                self.assertGreater(cert.peak, cert.expected)
                # Direct ticket walk at the reported peak. No binary search.
                mass = [303] * 3597
                removed = sorted(range(3597), key=lambda i: (values[i], -i))[:36]
                for i in removed[:35]:
                    mass[i] = 0
                mass[removed[35]] = 117
                at = cert.peak_offset
                starts = []
                for i, count in enumerate(mass):
                    if at < count:
                        starts.append(i)
                        at += 119900
                    at -= count
                self.assertEqual(tuple(starts), cert.peak_starts)

    def test_ties_clip_fractional_boundary_and_reconcile_exact_csv_float(self):
        values = [1.0] + [0.0] * 3596
        price = 101 / 359700
        cert = check.certify(values, price)
        self.assertEqual((cert.expected, cert.peak, cert.peak_offset), (price, 1 / 9, 0))
        self.assertEqual(cert.peak_starts, tuple(119900 * j // 303 for j in range(9)))
        with self.assertRaisesRegex(ValueError, "r101 mismatch"):
            check.certify(values, nextafter(price, inf))

    def test_bad_tape_and_illegal_or_incomplete_witness(self):
        for values in ([0.0] * 3596, [0.0] * 3596 + [float("nan")]):
            with self.assertRaisesRegex(ValueError, "invalid excess tape"):
                check.certify(values, 0.0)
        legal = tuple(range(0, 45, 5))
        for row, end, reason in (
            ((0, 4, *legal[2:]), 119900, "live refresh"),
            (legal, 119899, "incomplete offset coverage"),
            (legal, 119900, "per-start inclusion mismatch"),
        ):
            with patch.object(check, "runs", return_value=[(0, end, row)]):
                with self.assertRaisesRegex(ValueError, reason):
                    check.certify([0.0] * 3597, 0.0)

    def test_duplicate_daily_reference_or_reordered_path(self):
        ref = {"date": "2026-11-08", "policy": "guarded", "r101": "0"}
        rows = [{"date": ref["date"], "origin": str(i)} for i in range(3597)]
        with patch.object(check, "read", side_effect=[[ref, ref], rows]):
            with self.assertRaisesRegex(ValueError, "duplicate daily row"):
                check.check(check.ROOT, "tilt")
        rows[300], rows[301] = rows[301], rows[300]
        with patch.object(check, "read", side_effect=[[ref], rows]):
            with self.assertRaisesRegex(ValueError, "origins out of order"):
                check.check(check.ROOT, "tilt")


if __name__ == "__main__":
    unittest.main()
