"""Check permutation recovery independently of the published breach counts."""

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import csv
from fractions import Fraction
import gzip
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import permutation_gap as gap


# In the six-start example a row breaches iff at least two IDs are below 15.
A, B, C, D, E, F = range(0, 30, 5)
EQUAL = ((A, B, C), (A, B, D), (A, E, F), (B, E, F), (C, D, E), (C, D, F))
OTHER = ((A, B, C), (A, E, F), (B, D, F), (C, D, E))


class Matchings(unittest.TestCase):
    def check(self, rows):
        columns = gap.decompose(rows)
        starts = sorted({x for row in rows for x in row})
        self.assertEqual(len(columns), len(rows[0]))
        for column in columns:
            self.assertEqual(sorted(column), starts)
        self.assertEqual(list(map(sorted, zip(*columns, strict=True))), list(map(sorted, rows)))
        return columns

    def test_six_starts_and_arbitrary_slot_order(self):
        columns = self.check(EQUAL)
        self.assertEqual(columns, gap.decompose(reversed(row) for row in EQUAL))
        for law, target in ((EQUAL, Fraction(1, 3)), (OTHER, Fraction(1, 4))):
            counts = Counter(x for row in law for x in row)
            self.assertEqual(counts, {x: len(law) // 2 for x in range(0, 30, 5)})
            bad = sum(sum(x < D for x in row) >= 2 for row in law)
            self.assertEqual(Fraction(bad, len(law)), target)
        with self.assertRaises(ValueError):
            gap.decompose(OTHER)

    def test_repeated_rows_and_disconnected_components(self):
        self.check([(10,)])
        self.check([(4, 9), (4, 9), (3, 7), (7, 3)])
        for n in range(1, 14):
            for k in range(1, n + 1):
                self.check([[(i + j) % n for j in range(k)] for i in range(n)])

    def test_long_alternating_path(self):
        # The first greedy phase leaves the last row unmatched. Either
        # route to the free ID n-1 needs over 1,000 reassignments.
        n = 2402
        rows = [(i, i + 2) for i in range(n - 2)] + [(n - 2, n - 1), (0, 1)]
        self.check(rows)

    def test_invalid_degrees_and_identifiers(self):
        for bad in (
            [],
            [()],
            [(0, 1), (1,)],
            [(0, 0), (1, 1)],
            [(0, 1), (0, 2), (0, 1)],
            [(0, -1), (0, -1)],
            [(True,)],
            [(1.0,)],
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gap.decompose(bad)


class Command(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "breach").mkdir()
        (self.root / "fractional").mkdir()
        self.days = [f"2026-10-{j:02d}" for j in range(1, 9)]
        with (self.root / "breach/daily.csv").open("w", newline="") as f:
            out = csv.writer(f)
            out.writerow(["date", "breaches", "lower", "exact", "discrete_exact", "discrete_lower"])
            out.writerows((day, 2, "4/3", 0, 1, 2) for day in self.days)
        self.summary = self.root / "fractional/daily.csv"
        with self.summary.open("w", newline="") as f:
            out = csv.writer(f)
            out.writerow(gap.FIELDS)
            out.writerows((day, 2, "7/5", "1", "3/2", "1/4", "1", 4) for day in self.days)
        with gzip.open(self.root / "breach/tickets.csv.gz", "wt", newline="") as f:
            out = csv.writer(f)
            out.writerow(["date", "ticket", "start_0", "start_1", "start_2"])
            for day in self.days:
                out.writerows((day, j, *row) for j, row in enumerate(EQUAL))
        config = patch.multiple(gap, K=3, M=6)
        config.start()
        self.addCleanup(config.stop)

    def test_single_date_export_and_exclusive_creation(self):
        self.assertEqual(list(gap.compare(self.root)), self.days)
        path = self.root / "columns.csv"
        args = [str(self.root), "--write", str(path)]
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            gap.main(args)
        self.assertFalse(path.exists())
        args.extend(["--date", self.days[2]])
        with redirect_stdout(StringIO()) as stream:
            gap.main(args)
        self.assertIn("[7/5, 3/2]", stream.getvalue())
        self.assertIn(">= 1/2", stream.getvalue())
        with path.open(newline="") as f:
            header, *rows = csv.reader(f)
        self.assertEqual(header, ["date", "ticket", "slot_0", "slot_1", "slot_2"])
        self.assertEqual(len(rows), 6)
        for i, row in enumerate(rows):
            self.assertEqual(row[:2], [self.days[2], str(i)])
            self.assertEqual(tuple(sorted(map(int, row[2:]))), EQUAL[i])
        path.write_text("keep me")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            gap.main(args)
        self.assertEqual(path.read_text(), "keep me")

    def test_rejects_missing_date_and_misordered_bounds(self):
        with self.assertRaises(ValueError):
            gap.compare(self.root, "2026-11-08")
        self.summary.write_text(self.summary.read_text().replace("7/5", "5/3"))
        with self.assertRaisesRegex(ValueError, "inconsistent comparison"):
            gap.compare(self.root)
