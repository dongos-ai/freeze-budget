"""Constructed forecast movements and small Ticket/Late joins without NumPy."""

from contextlib import redirect_stdout
import csv
import gzip
from io import StringIO
import json
from pathlib import Path
from struct import pack
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import ticket_motion as m

M, Q = m.LEVELS, m.GRID
A = (Q, 0, 0)
B = (0, 0, Q)
BASE = (A,) * 4
ONE = (B, A, A, A)
THREE = (B, B, B, A)


def day(proposals, steps):
    return [BASE] * len(proposals), proposals, {key: steps for key in m.METHODS}


class Movement(unittest.TestCase):
    def test_stationary_and_two_different_magnitudes(self):
        # One full move does nothing. The other starts propose one and
        # three units of TV, and move by 1/2 and 3/4 of a unit respectively.
        result = m.summarize([
            day([BASE], [M]),
            day([ONE, THREE], [M // 2, M // 4]),
        ])
        self.assertEqual((result["dates"], result["starts"], result["moving"]), (2, 3, 2))
        self.assertEqual(result["stationary"], 1)
        self.assertEqual(result["stationary_share"], 1 / 3)
        self.assertEqual(result["proposal_tv_per_age"], 1 / 3)
        for group in ("ticket", "late"):
            for row in result[group].values():
                self.assertEqual(row, dict(
                    mean_level=7 / 12, moving_level=3 / 8, l1_fraction=5 / 16,
                    tv_per_age=5 / 48, moved=2, stationary_full=1,
                ))

    def test_one_tick_move_and_zero_level(self):
        tick = ((Q - 1, 1, 0), A, A, A)
        result = m.summarize([day([tick, ONE], [1, 0])])
        self.assertEqual(result["moving"], 2)
        row = result["ticket"]["r0"]
        self.assertEqual(row["moved"], 1)
        self.assertEqual(row["moving_level"], 1 / (2 * M))
        self.assertEqual(row["l1_fraction"], 1 / (M * (Q + 1)))
        self.assertEqual(row["tv_per_age"], 1 / (8 * M * Q))

    def test_no_displacement_is_undefined_as_a_fraction(self):
        result = m.summarize([day([BASE, BASE], [M, M])])
        row = result["late"]["blind"]
        self.assertEqual(row["mean_level"], 1)
        self.assertEqual(row["tv_per_age"], 0)
        self.assertEqual(row["moved"], 0)
        self.assertIsNone(row["moving_level"])
        self.assertIsNone(row["l1_fraction"])
        output = StringIO()
        with (
            patch.object(sys, "argv", ["ticket_motion.py", "--json"]),
            patch.object(m, "analyze", return_value={"tiny": result}),
            redirect_stdout(output),
        ):
            m.main()
        self.assertEqual(json.loads(output.getvalue()), {"tiny": result})

    def test_invalid_levels_and_incomplete_panels(self):
        for levels in ([M + 1], [-1], [True], [1.0], [], [1, 2]):
            with self.subTest(levels=levels), self.assertRaises(ValueError):
                m.summarize([day([ONE], levels)])
        with self.assertRaises(ValueError):
            m.summarize([])
        with self.assertRaises(ValueError):
            m.summarize([([BASE], [BASE], {})])


DATE = "2026-10-01"


def daily(folder, names, header, columns):
    with (folder / "daily.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=header)
        writer.writeheader()
        for name in names:
            steps = columns[name]
            share = sum(steps) / (3 * M)
            row = dict(date=DATE, policy=name, fraction=share, late=share, zeros=steps.count(0))
            if name in m.LATE:
                pairs = list(zip(steps, columns["r49"], strict=True))
                row.update(
                    changed=sum(a != b for a, b in pairs), higher=sum(a > b for a, b in pairs)
                )
            writer.writerow(row)


class SettlementJoin(unittest.TestCase):
    def test_little_endian_delay_order_original_and_trailing_data(self):
        with TemporaryDirectory() as temp:
            ticket, late = Path(temp) / "ticket", Path(temp) / "late"
            ticket.mkdir()
            late.mkdir()
            columns = {name: [M, 0, 0] for name in m.ARMS}
            columns.update(
                average=[], r49=[M, 1, 2], original=[M, 1, 2],
                one=[M, 0, 3], four=[M, 256, 0], blind=[M, 0, 0],
            )
            daily(ticket, ("average", *m.ARMS), m.DAILY, columns)
            daily(late, m.LATE, m.KEYS, columns)
            raw = b"".join(pack("<3H", *columns[name]) for name in ("one", "four", "blind"))
            tape = ([BASE] * 3, [BASE, ONE, THREE], None, [columns[k] for k in m.ARMS], None)

            def load(data):
                (late / "levels.u16.gz").write_bytes(gzip.compress(data))
                with patch.object(m, "N", 3), patch.object(m, "_load", return_value=tape):
                    return m.summarize(m._days(ticket, late, [DATE]))

            result = load(raw)
            self.assertEqual(result["ticket"]["r49"], result["late"]["original"])
            self.assertEqual(result["late"]["four"]["moving_level"], 128 / M)
            self.assertEqual(result["late"]["one"]["l1_fraction"], 9 / (4 * M))
            self.assertEqual(result["late"]["blind"]["moved"], 0)
            for edited in (raw[:-1], raw + b"\0", raw[6:12] + raw[:6] + raw[12:]):
                with self.subTest(length=len(edited)), self.assertRaises(ValueError):
                    load(edited)
            # Preserve the level total and zero count but change how often
            # the decisions disagree with the original.
            with self.assertRaisesRegex(ValueError, "changed levels"):
                load(pack("<3H", M - 1, 0, 4) + raw[6:])

    def test_last_600_has_its_own_denominator(self):
        row = dict.fromkeys(m.DAILY, "")
        row.update(date=DATE, policy="r0", fraction=str(1 / 601), zeros="600", late="0")
        m._match(iter([row]), DATE, "r0", [M] + [0] * 600)
        with self.assertRaisesRegex(ValueError, "daily levels"):
            m._match(iter([row]), DATE, "r0", [0] * 600 + [M])


if __name__ == "__main__":
    unittest.main()
