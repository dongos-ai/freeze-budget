"""Evidence integrity for the instrument panels, beyond repricing losses."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZIP_STORED, ZipFile

from verify_ticket import CALENDAR, INPUTS, ROOT, TAPES, check_identity, panel_dates, tape_digest


class TicketReceipts(unittest.TestCase):
    def test_stored_receipts_match_both_panels(self):
        for symbol, expected in TAPES.items():
            folder = ROOT / symbol
            report = json.loads((folder / "bybit-fit.json").read_text())
            check_identity(folder, report)
            self.assertEqual(tape_digest(folder, panel_dates(folder, "tilt")), expected)
            other = "BTCUSDT" if symbol == "ETHUSDT" else "ETHUSDT"
            report["provenance"]["symbol"] = other
            with self.assertRaisesRegex(ValueError, "fit does not identify"):
                check_identity(folder, report)

    def test_self_consistent_substitution_fails(self):
        with TemporaryDirectory() as wd:
            folder = Path(wd) / "ETHUSDT"
            folder.mkdir()
            for split in CALENDAR:
                name = f"inputs_{split}.csv"
                (folder / name).write_bytes((ROOT / folder.name / name).read_bytes())
            report = {"provenance": {
                "symbol": folder.name, "feature_basis": "cents", "manifests": dict(INPUTS[folder.name])
            }}
            check_identity(folder, report)
            path = folder / "inputs_tilt.csv"
            data = path.read_bytes().splitlines(keepends=True)
            a, b = (s.split(b",") for s in data[1:3])
            a[-1], b[-1] = b[-1], a[-1]
            data[1:3] = [b",".join(a), b",".join(b)]
            path.write_bytes(b"".join(data))
            report["provenance"]["manifests"]["tilt"] = sha256(path.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "source calendar"):
                check_identity(folder, report)

    def test_digest_ignores_compression_and_detects_one_changed_byte(self):
        day = "2026-10-01"
        origin = ROOT / "ETHUSDT"
        expected = tape_digest(origin, [day])
        with TemporaryDirectory() as wd:
            folder = Path(wd)
            (folder / "tapes").mkdir()
            name = "tapes/" + day + ".npz"
            with ZipFile(origin / name) as archive:
                arrays = {k: archive.read(k) for k in archive.namelist()}
            for change in (False, True):
                if change:
                    raw = arrays["labels.npy"]
                    arrays["labels.npy"] = raw[:-1] + bytes([(raw[-1] + 1) % 3])
                with ZipFile(folder / name, "w", ZIP_STORED) as archive:
                    for member in reversed(arrays):
                        archive.writestr(member, arrays[member])
                self.assertEqual(expected == tape_digest(folder, [day]), not change)
