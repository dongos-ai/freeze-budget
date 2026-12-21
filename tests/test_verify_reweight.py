"""Exact small lotteries and a synthetic equal-date panel, without a solver."""

from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from datetime import timedelta
from fractions import Fraction
import gzip
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import verify_reweight as v


IDS = tuple(range(0, 90, 5))


def law(mass=7, scale=2):
    # The two contiguous halves partition the IDs, as do even/odd positions.
    # Only the first half has positive signed sum. Its counterpart offsets
    # it. Every ID has degree 9 * scale even for very large integer masses.
    rest = 9 * scale - mass
    rows = [
        [w, *ids]
        for w, ids in (
            (mass, IDS[:9]),
            (mass, IDS[9:]),
            (rest, IDS[::2]),
            (rest, IDS[1::2]),
        )
        if w
    ]
    rows.sort(key=lambda row: row[1:])
    return dict(scale=scale, b=str(Fraction(mass, scale)), rows=rows)


def write(path, data):
    path.write_bytes(gzip.compress(json.dumps(data).encode("ascii"), mtime=0))


@contextmanager
def panel():
    start, n, _ = v.prior.CALENDARS["tilt"]
    days = [(start + timedelta(days=i)).isoformat() for i in range(n)]
    rows = [dict(date=day, lower="3", upper="9", rows="2") for day in days[:8]]
    packet = {day: law() for day in days[:8] if day != v.sharp.DAY}
    packet[days[0]] = law(27, 3)  # Valid tie with a different scale.
    path = [-1.0] * 90
    path[::5] = [0.0] * 18
    path[0], path[50] = 1 / 1024, -1 / 1024
    initial = (rows, Fraction(68 * 9 + 8 * 3, n * 18), Fraction(1, 2), 8)
    with (
        TemporaryDirectory() as name,
        patch.object(v.prior, "M", 18),
        patch.object(v.sharp, "M", 18),
        patch.object(v, "SHARP_B", Fraction(7, 2)),
        patch.object(v.prior, "verify", return_value=initial),
        patch.object(v.prior, "check_release"),
        patch.object(v.prior, "tapes", return_value=(None, [path] * n)),
    ):
        root = Path(name)
        folder = root / "fractional"
        folder.mkdir()
        write(folder / "reweighted.json.gz", packet)
        write(folder / "sharp_four.json.gz", dict(date=v.sharp.DAY, prices=[], **law()))
        yield root, packet


class ReweightAudit(unittest.TestCase):
    def audit(self, witness, low="3", upper="9"):
        row = dict(date="tiny", lower=low, upper=upper, rows="2")
        ticks = dict.fromkeys(IDS, 0)
        ticks[0], ticks[50] = 5, -5
        with patch.object(v.prior, "M", 18):
            return v.audit_day(row, witness, ticks, 10)

    def test_zero_is_safe_and_losses_use_different_denominators(self):
        result = self.audit(law())
        self.assertEqual(result["b"], "7/2")
        self.assertEqual(result["probability"], "7/36")
        self.assertEqual(result["conditional"], "1/18")
        self.assertEqual(result["overrun"], "7/648")
        self.assertEqual(result["gap_reduction"], "11/12")
        self.assertEqual((result["rows"], result["replicas"], result["compression"]), (4, 36, "9"))
        # Neither incidence nor severity should change on multiplying masses.
        large = self.audit(law(7 * 10**40, 2 * 10**40))
        for key in ("probability", "conditional", "overrun", "gap_reduction"):
            self.assertEqual(large[key], result[key])

    def test_ties_require_a_real_law_and_worse_or_impossible_claims_fail(self):
        self.assertEqual(self.audit(law(9, 1))["gap_reduction"], "0")
        self.assertEqual(self.audit(law(), low="7/2")["gap_reduction"], "1")
        for witness, low, upper in ((law(9, 1), "3", "8"), (law(), "4", "9")):
            with self.assertRaisesRegex(ValueError, "interval"):
                self.audit(witness, low, upper)
        for b in ("14/4", "3.5", 3.5, "9", "07/2"):
            with self.subTest(b=b), self.assertRaisesRegex(ValueError, "canonical"):
                self.audit({**law(), "b": b})

    def test_tampered_weights_order_and_strict_integer_types(self):
        for field, value in (
            ("scale", 0),
            ("scale", True),
            ("scale", 2.0),
            ("rows", []),
            ("price", 0),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.audit({**law(), field: value})
        for index, value in ((0, True), (0, 0), (0, 7.0), (1, False), (1, 1), (2, 0)):
            amended = law()
            amended["rows"][0][index] = value
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                self.audit(amended)
        rows = law()["rows"]
        for altered in (rows[::-1], [rows[0], *rows], rows[1:], [rows[0][:-1], *rows[1:]]):
            with self.assertRaises(ValueError):
                self.audit({**law(), "rows": altered})
        # Preserve total mass, positive mass and ticket support, but move
        # a single unit of inclusion between two zero-charge rows.
        wrong = law()
        wrong["rows"][1][0] += 1
        wrong["rows"][2][0] -= 1
        with self.assertRaisesRegex(ValueError, "marginals"):
            self.audit(wrong)

    def test_duplicate_id_rows_cannot_hide_behind_different_masses(self):
        data = law()
        first, *rest = data["rows"]
        data["rows"] = [[3, *first[1:]], [4, *first[1:]], *rest]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.audit(data)

    def test_calendar_and_panel_recompute_both_gap_reductions(self):
        with panel() as (root, packet):
            result = v.verify(root)
            self.assertEqual(list(result["days"]), list(packet))
            self.assertEqual((result["dates"], result["inherited"]), (76, 68))
            self.assertEqual((result["improved"], result["tied"]), (6, 1))
            self.assertEqual((result["rows"], result["old_rows"]), (26, 14))
            self.assertEqual(result["replicas"], 6 * 36 + 54)
            self.assertEqual(result["compression"], "135/13")
            scale = 76 * 18
            self.assertEqual(Fraction(result["fractional_lower"]), Fraction(68 * 9 + 24, scale))
            self.assertEqual(result["fractional_upper"], "1/2")
            closed = 68 * 9 + Fraction(7, 2)
            self.assertEqual(Fraction(result["old_upper"]), (closed + 7 * 9) / scale)
            self.assertEqual(Fraction(result["lower"]), (closed + 7 * 3) / scale)
            self.assertEqual(Fraction(result["upper"]), (closed + 6 * Fraction(7, 2) + 9) / scale)
            self.assertEqual(result["gap_reduction"], "11/14")
            self.assertEqual(result["fractional_gap_reduction"], "13/16")
            # One legal row breaches by 1/1024 less the nine-slot cutoff.
            expected = Fraction(1, 9 * 1024) - Fraction(1, 10_000)
            self.assertEqual(Fraction(result["sharp_four"]["conditional"]), expected)
            self.assertEqual(Fraction(result["sharp_four"]["overrun"]), expected * 7 / 36)
            for day in result["days"].values():
                self.assertEqual(Fraction(day["conditional"]), expected)
            for key in ("lower", "upper"):
                exact = 100 * Fraction(result[key])
                shown = Fraction(result[key + "_pct"])
                difference = exact - shown if key == "lower" else shown - exact
                self.assertTrue(0 <= difference < Fraction(1, 10**12))

    def test_reject_wrong_dates_repeated_keys_and_uncertified_october_endpoint(self):
        with panel() as (root, packet):
            path = root / "amended.gz"
            omitted = deepcopy(packet)
            omitted.pop(next(iter(omitted)))
            for bad in (omitted, {**packet, v.sharp.DAY: law()}, {**packet, "extra": law()}):
                write(path, bad)
                with self.assertRaisesRegex(ValueError, "seven"):
                    v.verify(root, packet=path)
            raw = json.dumps(packet).replace('"scale":', '"scale": 0, "scale":', 1)
            path.write_bytes(gzip.compress(raw.encode("ascii")))
            with self.assertRaisesRegex(ValueError, "duplicate"):
                v.verify(root, packet=path)
            replacement = dict(date=v.sharp.DAY, prices=[], **law(8, 2))
            write(root / "fractional" / "sharp_four.json.gz", replacement)
            with self.assertRaisesRegex(ValueError, "October 4"):
                v.verify(root)

    def test_cli_json_reads_a_separate_receipt(self):
        with panel() as (root, packet):
            path = root / "rerun.gz"
            write(path, {k: law() for k in packet})
            args = ["verify_reweight", str(root), "--json", "--packet", str(path)]
            with patch.object(sys, "argv", args), redirect_stdout(StringIO()) as out:
                v.main()
            result = json.loads(out.getvalue())
            self.assertEqual((result["improved"], result["tied"]), (7, 0))
            self.assertEqual(result["gap_reduction"], "11/12")
