"""Exact lotteries on small synthetic tables, independent of market data."""

from contextlib import redirect_stdout
import csv
from fractions import Fraction
from io import StringIO
from math import inf, nextafter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import frontier_ticket as ticket


IDS = tuple(range(0, 135, 5))
TOGETHER = IDS[:9]
FILL = IDS[9:18]
CORE = IDS[18:]
LEFT = (IDS[0], *IDS[2:10])
RIGHT = (IDS[1], *IDS[10:18])


def example():
    # Two forced starts at +10, the rest at -1. Put both on a ticket
    # (charge 13/9) or separate them (two charges of 2/9). A third,
    # common ticket is always safe. The middle knot mixes 1/3 and 2/3.
    signed = {i: Fraction(10 if i < 10 else -1) for i in IDS}
    points = tuple((Fraction(b), Fraction(p, 27)) for b, p in ((9, 13), (15, 7), (18, 4)))
    knots = [
        dict(scale=1, core=0, bad=[[9, *TOGETHER]]),
        dict(scale=3, core=0, bad=[[9, *TOGETHER], [18, *LEFT], [18, *RIGHT]]),
        dict(scale=2, core=0, bad=[[18, *LEFT], [18, *RIGHT]]),
    ]
    for knot, (b, overrun) in zip(knots, points, strict=True):
        knot.update(b=str(b), overrun=str(overrun))
    return dict(cores=[[[9, *CORE]]], knots=knots), points, signed


class Tickets(unittest.TestCase):
    def test_mix_knots_of_different_scales_and_merge_shared_rows(self):
        packet, points, signed = example()
        q = Fraction(33, 2)
        weights, b, overrun = ticket.lottery(packet, points, signed, q)
        self.assertEqual(weights, {TOGETHER: 1, FILL: 1, CORE: 6, LEFT: 5, RIGHT: 5})
        self.assertEqual((b, overrun), (q, Fraction(11, 54)))
        self.assertEqual(overrun / (b / 27), Fraction(1, 3))
        for i in IDS:
            self.assertEqual(sum(w for r, w in weights.items() if i in r), 6)

    def test_budget_endpoints_zero_residual_and_arbitrary_fraction(self):
        packet, points, signed = example()
        with self.assertRaisesRegex(ValueError, "minimum is 9"):
            ticket.lottery(packet, points, signed, Fraction(8999, 1000))
        for b, optimum in points:
            self.assertEqual(ticket.lottery(packet, points, signed, b)[1:], (b, optimum))
        with patch.object(ticket, "pack", side_effect=AssertionError("zero residual")):
            weights, b, optimum = ticket.lottery(packet, points, signed, 25)
        self.assertEqual((b, optimum), points[-1])
        self.assertEqual(weights, {LEFT: 1, RIGHT: 1, CORE: 1})
        q = Fraction(9) + Fraction(1, 10**29)
        weights, b, optimum = ticket.lottery(packet, points, signed, q)
        self.assertEqual((b, optimum), (q, (22 - q) / 27))
        self.assertTrue(all(type(w) is int and w > 0 for w in weights.values()))

    def test_tied_ranks_and_a_strict_zero_crossing(self):
        threshold = 0.0001
        costs = ticket.support([threshold, nextafter(threshold, -inf), 0.0, 0.0], 3)
        self.assertEqual(set(costs), {0, 1, 2})
        self.assertGreater(costs[0], 0)
        self.assertLess(costs[1], 0)
        balanced = dict.fromkeys(CORE, Fraction(-1))
        balanced[CORE[0]] = Fraction(8)
        self.assertEqual(ticket.price({CORE: 1}, balanced), (0, 0))
        balanced[CORE[0]] += Fraction(1, 10**90)
        self.assertEqual(ticket.price({CORE: 1}, balanced), (9, Fraction(1, 9 * 10**90)))

    def test_reject_bad_counts_sign_spacing_and_mismatched_oracle(self):
        packet, points, signed = example()
        with patch.object(ticket, "pack", return_value={CORE: 9}):
            with self.assertRaisesRegex(ValueError, "marginals"):
                ticket.lottery(packet, points, signed, 9)
        with self.assertRaisesRegex(ValueError, "certificate"):
            ticket.lottery(packet, ((Fraction(9), Fraction(1)), *points[1:]), signed, 9)
        for bad in (
            [0, *TOGETHER], [True, *TOGETHER], [9, *FILL], [9, *TOGETHER[:-1]],
            [9, IDS[0], *TOGETHER[:-1]], [9, *TOGETHER[:-1], 999],
        ):
            packet["knots"][0]["bad"] = [bad]
            with self.subTest(row=bad), self.assertRaises(ValueError):
                ticket.lottery(packet, points, signed, 9)

    def test_cli_reports_actual_frequency_and_never_replaces_a_file(self):
        packet, points, signed = example()
        solved = ticket.lottery(packet, points, signed, Fraction(33, 2))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "tickets.csv"
            output = StringIO()
            with (
                patch.object(ticket, "reconstruct", return_value=(signed, solved)) as replay,
                redirect_stdout(output),
            ):
                ticket.main(["--budget", "16.5", "--csv", str(path)])
            self.assertEqual(replay.call_args.args[1:], ("2026-11-08", Fraction(33, 2)))
            self.assertIn("Actual breaches b=33/2", output.getvalue())
            with path.open(encoding="ascii", newline="") as f:
                header, *rows = csv.reader(f)
            self.assertEqual(header, ["weight", "breach", *(f"start_{i}" for i in range(1, 10))])
            self.assertEqual(len(rows), 5)
            self.assertEqual(sum(int(w) for w, flag, *_ in rows if flag == "1"), 11)
            self.assertEqual({tuple(map(int, r)): int(w) for w, _, *r in rows}, solved[0])
            saved = path.read_bytes()
            with self.assertRaises(FileExistsError):
                ticket.export(path, {}, signed)
            self.assertEqual(path.read_bytes(), saved)

    @unittest.skipUnless(
        (ticket.frontier.ROOT / "frontier/certificates.json.gz").is_file(),
        "requires the archived frontier",
    )
    def test_focal_budget_on_verified_archive(self):
        budget = Fraction(117, 2)
        signed, (weights, actual, loss) = ticket.reconstruct(
            ticket.frontier.ROOT, "2026-11-08", budget
        )
        self.assertEqual(actual, budget)
        self.assertGreater(loss, 0)
        self.assertEqual(len(signed), 3270)
        self.assertEqual(sum(signed.values()) / 3270, sum(
            w * sum(signed[i] for i in row) for row, w in weights.items()
        ) / (9 * sum(weights.values())))


if __name__ == "__main__":
    unittest.main()
