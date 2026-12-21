"""Offline exhibit tests with constructed inputs and no market archive."""

from fractions import Fraction
from io import BytesIO
import json
from pathlib import Path
import re
from struct import pack
import unittest
from unittest.mock import patch

from scripts import ticket_view as tv


class TicketView(unittest.TestCase):
    def test_ceiling_prices_one_checked_schedule_per_method(self):
        n = tv.prices.N
        base = [[[tv.prices.GRID, 0, 0]] * 4] * n
        tape = base, base, [0] * (n + 3), [[16_384] * n] * 5, pack("<4d", 0, 0.5, 0.25, 0.25) * n
        day = "2026-10-01"
        ids = list(range(0, 45, 5))
        rows = [
            dict(
                zip(
                    tv.ceiling.FIELDS,
                    (day, method, "-1/4", "0", "2", " ".join(map(str, ids))),
                    strict=True,
                )
            )
            for method in tv.ceiling.METHODS
        ]
        truth = {(day, policy): dict(regret=-0.25) for policy in tv.POLICIES}
        stream = pack("<6H", *([16384, 0] * 3)) * n

        def check(data=rows, packet=stream):
            with patch.object(tv.ceiling, "_load", return_value=tape):
                return tv.hindsight(Path(day + ".npz"), data, BytesIO(packet), truth)

        result = check()
        self.assertEqual(result["online"], [0, 0, 0])
        self.assertEqual(result["grid"], [0, 0, 0])
        self.assertEqual((result["expert"], result["ids"]), (2, ids))
        self.assertEqual(result["average"], -250_000)
        self.assertEqual(result["upper"], 0)
        for mutation in (
            dict(starts="0 4 10 15 20 25 30 35 40"),
            dict(expert="1"),
            dict(saving="0.001"),
            dict(regret_exact="-1/3"),
            dict(date="2026-10-02"),
            dict(method="r99"),
        ):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                check([*rows[:-1], rows[-1] | mutation])
        with self.assertRaisesRegex(ValueError, "cap"):
            check(packet=bytes(2) + stream[2:])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            check(packet=stream[:-1])
        truth[day, "r49"]["regret"] = -0.26
        with self.assertRaisesRegex(ValueError, "online"):
            check()

    def test_ceiling_rounding_never_understates_an_upper_bound(self):
        grid = Fraction(78, 10**10)
        epsilon = Fraction(1, 10**40)
        self.assertEqual(tv.upper_millionths(grid), 0.0078)
        self.assertEqual(tv.upper_millionths(grid + epsilon), 0.0079)
        self.assertEqual(tv.upper_millionths(grid - epsilon), 0.0078)
        self.assertEqual(tv.upper_millionths(-grid + epsilon), -0.0077)

    def test_same_nine_uses_one_schedule_and_one_expert_for_every_policy(self):
        ids = list(range(0, 45, 5))
        controls = [[300] * 45, [323] * 45, [400] * 45, [201] * 45]
        selected = [344 if i in ids else 10 for i in range(45)]
        other = [234 if i in ids else 900 for i in range(45)]
        costs = [controls[0], selected, other]
        card = tv.receipt(ids, 1, 1, costs, controls, 1_000_000)
        self.assertEqual(card["parts"], [21] * 9)
        # Reoptimizing the third policy would instead pick its 900-cost starts.
        self.assertEqual(card["same"], [-23, 21, -89])
        comparison = tv.receipt(ids, 0, 1, costs, controls, 1_000_000)
        self.assertEqual(comparison["same"], [0, 44, -66])

    def test_last_window_and_exact_start_use_different_denominators(self):
        levels = [[0] * 3596 + [k] for k in (5, 6, 7, 8, 9)]
        accounts = [
            [(prior * tv.PPM, prior * tv.PPM)] * 3596 + [(prior * tv.PPM, (prior + 57) * tv.PPM)]
            for prior in (0, 392, 792)
        ]
        windows, picks = tv.snapshots(levels, accounts, {3596, 0})
        self.assertEqual((len(windows), list(picks)), (60, [0, 3596]))
        self.assertEqual(windows[0], picks[0])
        self.assertEqual(windows[-1][3], round(8 / 57, 2))
        self.assertEqual(windows[-1][5:], [0, 1000, 392000, 393000, 792000, 793000])
        self.assertEqual(picks[3596], [5, 6, 7, 8, 9, 0, 57000, 392000, 449000, 792000, 849000])
        with self.assertRaises(ValueError):
            tv.snapshots(levels, accounts, {3597})

    def test_flat_tape_checks_signed_prices_and_each_legal_tie(self):
        # Bypass ZIP decoding only. Every direction is perfectly predicted,
        # movement is free, and the two best fixed experts tie.
        n = 3597
        base = [[[10_000_000, 0, 0]] * 4] * n
        tape = base, base, [0] * (n + 3), [[16_384] * n] * 5, pack("<4d", 0, 0.5, 0.25, 0.25) * n
        day = "2026-10-05"
        rows = []
        for j, policy in enumerate(tv.POLICIES):
            share = "1" if j else "0"
            worst = " ".join(map(str, range(0, 45, 5)))
            regret = " ".join(map(str, range(1, 46, 5)))
            fields = (day, policy, "0", "-0.25", "2", "0", share, "0", share, worst, regret)
            rows.append(dict(zip(tv.DAILY, fields, strict=True)))
        with patch.object(tv.prices, "_load", return_value=tape):
            view, checks = tv.session(None, day, rows)
            self.assertEqual(checks[day, "r49"]["expert"], 2)
            self.assertEqual(view["rows"][4]["regret"]["parts"], [-250_000] * 9)
            self.assertEqual(len(view["picks"]), 18)
            self.assertEqual(view["windows"][0][5:], [0, 0, 392000, 392000, 792000, 792000])
            for change in (
                {"worst_indices": "0 4 10 15 20 25 30 35 40"},
                {"expert": "3"},
                {"regret": "0.25"},
                {"date": "2026-10-06"},
            ):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    tv.session(None, day, [rows[0] | change, *rows[1:]])

    def test_displacement_weights_and_empty_windows(self):
        base = [[[10, 0]]] * 61
        target = [[[8, 2]], [[4, 6]]] + [[[10, 0]]] * 59
        levels = [[0] + [16_384] * 60, [8_192] * 61]
        spans = tv.movement(base, target, levels, {0, 5, 60})
        self.assertEqual(spans["stationary"], 59)
        self.assertEqual(spans["session"], [75, 50])
        self.assertEqual(spans["windows"], [[75, 50], [None, None]])
        self.assertEqual(spans["no_change"], [5, 60])

    def test_standalone_document_escapes_embedded_data(self):
        data = {"test": "</script><b>example</b>"}
        html = tv.render(data)
        self.assertEqual(html, tv.render(data))
        self.assertNotIn("__TICKET_DATA__", html)
        self.assertNotIn(data["test"], html)
        block = re.search(r'<script id="data" type="application/json">(.*?)</script>', html)
        self.assertIsNotNone(block)
        self.assertEqual(json.loads(block[1]), data)
        self.assertNotIn("https://", html)
        self.assertIn('href="#ceiling"', html)
        for control in (
            "day",
            "markets",
            "modes",
            "ceiling",
            "ceilingRange",
            "ceilingBest",
            "ceilingMarkets",
            "ceilingProof",
            "ceilingPlot",
            "ceilingIds",
        ):
            self.assertEqual(html.count('id="' + control + '"'), 1)
        with self.assertRaises(ValueError):
            tv.render({"value": float("nan")})
