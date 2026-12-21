"""Late replay tests using constructed tapes and an isolated receipt calendar."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import ticket_prices as prices
import verify_late as late
import verify_ticket as ticket


DAY = "2026-10-01"
SYMBOL = "ETHUSDT"


def _fixture(n):
    """One tick of possible movement. Scores differ below a displayed ULP."""
    grid = prices.GRID
    before = [[(grid, 0, 0)] * 4] * n
    after = [[(grid - 1, 1, 0)] * 4] * n
    controls = pack("<4d", 0, 0.25, 0.5, 0.75) * n
    original = 2
    tape = before, after, [0] * (n + 3), [[original] * n] * 5, controls
    rows, levels = [], bytearray()
    for (name, _), k in zip(late.ARMS, [original, 1, 3, original], strict=True):
        if name != "original":
            levels.extend(pack("<H", k) * n)
        # The four ages all have squared change 2*k^2. The integer
        # numerator per start differs, but every regret rounds to -0.25.
        ids = " ".join(str(i) for i in range(0, 45, 5))
        values = (
            DAY, name, 8 * k * k / prices.SCALE, -0.25, 1, k / prices.LEVELS, 0,
            k / prices.LEVELS, n * (k != original), n * (k > original), ids, ids,
        )
        rows.append(dict(zip(late.KEYS, map(str, values), strict=True)))
    return tape, rows, bytes(levels)


class LatePrices(unittest.TestCase):
    def test_regret_counts_use_integer_signs_before_display_rounding(self):
        # Exercise the schedule checker only. These constructed small levels
        # illustrate rounding and are deliberately below the maximal levels.
        tape, rows, raw = _fixture(600)
        with (
            patch.object(late, "N", 600),
            patch.object(prices, "N", 600),
            patch.object(late, "_load", return_value=tape),
        ):
            items = late.verify_day(DAY, None, iter(rows), BytesIO(raw), False)
            reports = {row["policy"]: late._summary([row]) for row in items}
        self.assertEqual({v["regret"] for v in reports.values()}, {-0.25})
        expected = {"original": (0, 0), "one": (1, 0), "four": (0, 1), "blind": (0, 0)}
        for name, report in reports.items():
            self.assertEqual((report["regret_down"], report["regret_up"]), expected[name])
            self.assertNotIn("_direction", report)

    def test_level_stream_is_checked_before_pricing(self):
        tape, rows, raw = _fixture(600)
        with patch.object(late, "N", 600), patch.object(late, "_load", return_value=tape):
            for data, reason in (
                (raw[:-1], "blind truncated levels"),
                (pack("<H", prices.LEVELS + 1) + raw[2:], "one invalid level"),
            ):
                with self.assertRaisesRegex(ValueError, reason):
                    next(late.verify_day(DAY, None, iter(rows), BytesIO(data), False))


class LatePanel(unittest.TestCase):
    def test_reject_forecast_or_calendar_substitution_before_settlement_replay(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "ticket" / SYMBOL
            tapes = folder / "tapes"
            tapes.mkdir(parents=True)
            source = folder / "inputs_tilt.csv"
            source.write_bytes(f"venue,date,sha256\nbybit,{DAY},{'a' * 64}\n".encode())
            digests = {"tilt": sha256(source.read_bytes()).hexdigest()}
            report = {"provenance": dict(symbol=SYMBOL, feature_basis="cents", manifests=digests)}
            (folder / "bybit-fit.json").write_text(json.dumps(report), encoding="utf8")
            (folder / "coverage_tilt.csv").write_text(
                f"venue,date,status,valid,snapshots,updates\nbybit,{DAY},ok,3600,1,10\n",
                encoding="utf8",
            )

            def write_panel(label):
                # Only the receipt is read. No forecast decoder should run.
                with ZipFile(tapes / f"{DAY}.npz", "w") as z:
                    for member in prices.MEMBERS:
                        z.writestr(member, label if member == "labels.npy" else b"same")

            write_panel(b"\0")
            frozen = ticket.tape_digest(folder, [DAY])
            with (
                patch.object(late, "PANELS", (SYMBOL,)),
                patch.dict(ticket.CALENDAR, {"tilt": (DAY, 1)}, clear=True),
                patch.dict(ticket.INPUTS, {SYMBOL: digests}),
                patch.dict(late.TAPES, {SYMBOL: frozen}),
            ):
                write_panel(b"\1")
                with self.assertRaisesRegex(ValueError, "changed Ticket forecast panel"):
                    late.verify(root, exact=True)
                (tapes / "extra.npz").touch()
                with self.assertRaisesRegex(ValueError, "unexpected Ticket calendar"):
                    late.verify(root)
                source.write_bytes(source.read_bytes().replace(b"a" * 64, b"b" * 64))
                with self.assertRaisesRegex(ValueError, "source calendar"):
                    late.verify(root)


if __name__ == "__main__":
    unittest.main()
