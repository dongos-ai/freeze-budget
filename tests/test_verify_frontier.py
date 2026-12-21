"""Small exact frontiers, including a binding window and fractional budget."""

from copy import deepcopy
from datetime import timedelta
from fractions import Fraction
from io import StringIO
import json
from math import inf, nextafter
from unittest import TestCase
from unittest.mock import patch

import verify_frontier as v


UNIT = 10_000
M = 36


def example(extra_cold=False):
    """Two forced starts 0 and 10. Only the latter can use cheap start 1.

    At budget 9 put both forced starts together. At 18 separate them and
    use start 1 with start 10. Their equal mixture has b=27/2. An optional
    second cheap start at 2 conflicts with both 0 and 1 and cannot help.
    All ordinary companions cost -1 tick. Each eligible ID needs nine uses.
    """
    ticks = {0: 100, 10: 100, 1: -2}
    if extra_cold:
        ticks[2] = -2
    ordinary = [20 + 5 * i for i in range(M - len(ticks))]
    ticks.update(dict.fromkeys(ordinary, -1))
    together = [[9, 0, 10, *ordinary[:7]]]
    apart = [[9, 0, *ordinary[:8]], [9, 1, 10, *ordinary[8:15]]]

    def knot(scale, rows, loss, core=0):
        return dict(
            b=str(Fraction(9 * len(rows), scale)),
            scale=scale,
            core=core,
            bad=deepcopy(rows),
            overrun=str(Fraction(loss, scale * M * UNIT)),
        )

    record = dict(
        date=v.FOCUS, forced="2", occupancy="1", lower="9", breaches="9", min_overrun="18"
    )
    packet = dict(
        date=v.FOCUS,
        cores=[[[9, *ordinary[-9:]]], []],
        knots=[
            knot(1, together, 193),
            knot(2, together + apart, 193 + 183),
            knot(1, apart, 183, core=1),
        ],
        duals=[dict(total="1/10000", windows=[[0, "1/10000"]]) for _ in range(2)],
    )
    return packet, record, ticks


class Frontier(TestCase):
    def test_mixture_remaining_degrees_and_all_budget_proof(self):
        for extra in (False, True):
            packet, record, ticks = example(extra)
            result = v.audit_day(packet, record, ticks, UNIT)
            self.assertEqual(result["forced"], 2)
            self.assertEqual(result["cheap"], not extra)
            points = result["points"]
            self.assertEqual([b for b, _ in points], [9, Fraction(27, 2), 18])
            self.assertEqual([x * M * UNIT for _, x in points], [193, 188, 183])
            intercept, rate = v.dual_line(packet["duals"][0], ticks, UNIT, {0, 10})
            for denominator in (3, 7, 11):
                share = Fraction(1, denominator)
                b = 9 * (1 - share) + 18 * share
                self.assertEqual((intercept - rate * b) * UNIT * M, 193 - 10 * share)

    def test_exact_grid_and_box_terms(self):
        # One ordinary companion below the marginal price contributes
        # the reduced cost -2. Splitting the window price between two
        # overlapping windows makes a finer denominator necessary.
        _, _, ticks = example()
        ticks[20] = -3
        prices = dict(total="1/10000", windows=[[0, "1/20000"], [1, "1/20000"]])
        a, rate = v.dual_line(prices, ticks, UNIT, {0, 10})
        self.assertEqual(a * UNIT * M, 200 + 2 + Fraction(1, 2) - 2)
        self.assertEqual(rate * UNIT * M, Fraction(10, 9))

        path = [0.0001, nextafter(0.0001, -inf), 1 / 32, 0.0, 0.0]
        with patch.object(v, "M", 4):
            grid, unit = v.signed(path)
        self.assertEqual(set(grid), {0, 1, 2, 3})
        self.assertGreater(grid[0], 0)
        self.assertLess(grid[1], 0)
        for i, value in grid.items():
            self.assertEqual(Fraction(value, unit), Fraction(path[i]) - Fraction(1, 10_000))

    def test_knot_and_dual_mutations(self):
        original, old, ticks = example()
        for path, bad in (
            (("date",), "2026-11-09"),
            (("cores", 0, 0, 0), 8),
            (("cores", 0, 0, 1), 0),
            (("knots", 0, "bad", 0, 0), 0),
            (("knots", 0, "bad", 0, 1), True),
            (("knots", 0, "bad", 0, 2), 1),
            (("knots", 0, "bad", 0, 3), 19),
            (("knots", 1, "scale"), 1),
            (("knots", 1, "scale"), False),
            (("knots", 1, "core"), -1),
            (("knots", 1, "b"), "13"),
            (("knots", 1, "overrun"), str(Fraction(188, UNIT * M) + Fraction(1, 10**55))),
            (("knots", 2, "bad", 1, 3), 55),
            (("knots", 2, "bad", 1), [9, *range(65, 110, 5)]),
            (("duals", 0, "total"), "0"),
            (("duals", 0, "total"), "-1/10000"),
            (("duals", 0, "windows"), []),  # still touches the left endpoint
            (("duals", 1, "windows", 0, 0), 1),
            (("duals", 1, "windows", 0, 1), "1/9999"),
            (("duals", 1, "windows", 0, 1), "0/0"),
            (("duals", 1, "windows", 0, 1), 0),
        ):
            packet = deepcopy(original)
            target = packet
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = bad
            with self.subTest(path=path, bad=bad), self.assertRaises(ValueError):
                v.audit_day(packet, old, ticks, UNIT)

    def test_residual_and_endpoint_failures(self):
        packet, old, ticks = example(True)
        # One more residual in [0,5) gives 27 uses in only 18 free tickets.
        ticks[3] = ticks.pop(120)
        with self.assertRaisesRegex(ValueError, "residual conflict"):
            v.audit_day(packet, old, ticks, UNIT)
        packet, old, ticks = example()
        ticks[120] = 1
        with self.assertRaisesRegex(ValueError, "positive residual"):
            v.audit_day(packet, old, ticks, UNIT)
        packet, old, ticks = example()
        for knots, duals in (
            (packet["knots"], packet["duals"][:-1]),
            (packet["knots"][1:], packet["duals"][1:]),
            (packet["knots"][:-1], packet["duals"][:-1]),
            ([packet["knots"][0], *packet["knots"]], packet["duals"] + packet["duals"][:1]),
        ):
            with self.assertRaises(ValueError):
                v.audit_day(packet | dict(knots=knots, duals=duals), old, ticks, UNIT)
        for field, value in (("forced", "3"), ("occupancy", "2"), ("lower", "8")):
            with self.assertRaisesRegex(ValueError, "selection"):
                v.audit_day(packet, old | {field: value}, ticks, UNIT)

    def test_exact_slope_change_on_unequal_intervals(self):
        # Both perturbations disappear in binary64. Only the lower middle
        # value gives a strictly smaller decrease per unit on the right.
        epsilon = Fraction(1, 10**55)
        middle = Fraction(7, 2)
        v._check_bends([(9, 4), (Fraction(19, 2), middle - epsilon), (12, 1)])
        for value in (middle, middle + epsilon):
            with self.assertRaisesRegex(ValueError, "frontier knot at 19/2"):
                v._check_bends([(9, 4), (Fraction(19, 2), value), (12, 1)])

    def test_every_selected_date_required(self):
        packet, old, ticks = example()
        start, length, _ = v.CALENDARS["tilt"]
        days = [(start + timedelta(i)).isoformat() for i in range(length)]
        selected = days[:19] + [v.FOCUS]
        ledger = [
            old | dict(date=d, min_overrun="18" if d in selected else "27") for d in days
        ]
        # The generic proof accepts the extra illustrative mixture at 27/2.
        # The archive promises a frontier with all straight runs merged.
        compact = packet | dict(knots=packet["knots"][::2], duals=packet["duals"][:1])
        packets = [compact | {"date": d} for d in selected]

        def replay(data, source):
            with (
                patch.object(v, "records", return_value=source),
                patch.object(v.gzip, "open", return_value=StringIO(json.dumps(data))),
                patch.object(v, "tapes", return_value=(None, days)),
                patch.object(v, "signed", return_value=(ticks, UNIT)),
            ):
                return v.verify()

        self.assertEqual([r["date"] for r in replay(packets, ledger)], selected)
        with self.assertRaisesRegex(ValueError, rf"{v.FOCUS} .*frontier knot at 27/2"):
            replay([*packets[:-1], packet], ledger)
        for changed in (packets[:-1], packets[::-1], [packets[0], *packets[:-1]]):
            with self.assertRaises(ValueError):
                replay(changed, ledger)
        for changed in (ledger[:-1], [ledger[0] | {"forced": "1"}, *ledger[1:]]):
            with self.assertRaises(ValueError):
                replay(packets, changed)
