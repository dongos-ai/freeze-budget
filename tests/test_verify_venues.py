"""Run with python -m unittest discover -s tests -p test_verify_venues.py."""

import copy
import io
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import verify_venues as check


class PublishedStudy(unittest.TestCase):
    def test_published_decision(self):
        result = check.verify(selected="2024-03-06")
        self.assertTrue(result["supports_regret"])
        self.assertFalse(result["clears_deployment"])
        self.assertEqual(result["panels"]["joint"]["failed"], ["damage_1", "uniform"])
        self.assertEqual(result["panels"]["forward"]["failed"], ["uniform"])
        self.assertEqual(result["schedules"], (213 + 244 + 365) * 7)
        self.assertEqual(result["flow"], {"cases": 72, "capped": 24, "tightened": 22})
        self.assertEqual(len(result["detail"]), 6)
        for name in ("joint", "forward"):
            self.assertFalse(result["panels"][name]["economic"])

    def test_cli_rejects_changed_sample_and_flow_counts(self):
        # A different sample can still clear both protocol coverage floors.
        # Only the release command requires these specific published counts.
        receipt = dict(
            panels={"joint": {"dates": 213}, "forward": {"dates": 365}},
            schedules=5754,
            flow=dict(cases=72, capped=24, tightened=22),
        )
        with (
            patch.object(check, "verify", return_value=receipt),
            patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(check.main(["--json"]), 0)
        for key in (
            "panels.joint.dates",
            "panels.forward.dates",
            "schedules",
            "flow.cases",
            "flow.capped",
            "flow.tightened",
        ):
            changed = copy.deepcopy(receipt)
            node = changed
            *parts, field = key.split(".")
            for part in parts:
                node = node[part]
            node[field] -= 1
            with (
                self.subTest(key=key),
                patch.object(check, "verify", return_value=changed),
                patch("sys.stderr", io.StringIO()) as errors,
            ):
                self.assertEqual(check.main(["--json"]), 1)
                self.assertIn("changed", errors.getvalue())

    def test_schedule_and_price_mutations(self):
        row = dict(
            strikes="0 5 10 15 20 25 30 35 3596",
            price="10",
            relaxed="0",
            integer_score="90",
            regret_9="0.000001",
        )
        check.witness(row, "example")
        for change in (
            {"strikes": "0 4 10 15 20 25 30 35 3596"},
            {"strikes": "0 5 10 15 20 25 30 35 3597"},
            {"strikes": "0 5 10 15 20 25 30 35"},
            {"price": "11"},
            {"integer_score": "91"},
            {"regret_9": "0.000002"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check.witness(row | change, "changed")

    def test_retained_calendar_and_modified_gate(self):
        folder = check.ARCHIVE
        eligible, days = check.coverage(folder, "joint")
        self.assertIn(("bybit", "2024-03-31"), eligible)
        self.assertNotIn("2024-03-31", days)
        # Isolate the gate from the more expensive packet reconstruction.
        rows = check.table(folder / "channel.csv", "venue", "date", "mode")
        masks = {(v, d[-2:], m): int(r["late"]) for (v, d, m), r in rows.items()}
        sources = check.sessions(folder, "joint", eligible, masks)
        report = check.load(folder / "summary.json")["joint"]
        for cause in ("sign", "gate", "number", "reversed"):
            bad = copy.deepcopy(report)
            if cause == "sign":
                bad["effects"]["cost"]["mean"] *= -1
            elif cause == "number":
                bad["passed"]["uniform"] = 0
            elif cause == "reversed":
                bad["effects"]["regret_9"]["hi14"] = -1
            else:
                bad["passed"]["uniform"] = True
            with (
                self.subTest(cause=cause),
                self.assertRaisesRegex(ValueError, "cost|thresholds|interval"),
            ):
                check.panel(folder, "joint", check.VENUES, days, sources, bad)

    def test_impossible_cap(self):
        folder = check.ARCHIVE
        _, days = check.coverage(folder, "joint")
        daily = check.table(folder / "daily_joint.csv", "venue", "date", "policy")
        for row in daily.values():
            for k in check.BUDGETS:
                row[f"regret_{k}"] = float(row[f"regret_{k}"])
        lines = (folder / "flow.csv").read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if line.split(",")[2] == "9")
        fields = lines[index].split(",")
        with TemporaryDirectory() as tmp:
            for cap in (-90_000_001, int(fields[3]) + 1):
                fields[5] = str(cap)
                lines[index] = ",".join(fields)
                (Path(tmp) / "flow.csv").write_text("\n".join(lines), encoding="utf-8")
                with self.subTest(cap=cap), self.assertRaisesRegex(ValueError, "cap"):
                    check.flow(Path(tmp), days, daily)

    def test_ambiguous_or_nonfinite_json(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.json"
            for text in ('{"pass":false,"pass":true}', '{"v":NaN}', '{"v":1e400}'):
                path.write_text(text, encoding="utf-8")
                with self.subTest(text=text), self.assertRaises(ValueError):
                    check.load(path)

    def test_duplicate_rows(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "bad.csv"
            file.write_text("date,score\n2024-01-01,1\n2024-01-01,2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                check.table(file, "date")


class Packets(unittest.TestCase):
    def test_deadline_boundary_and_long_runs(self):
        packets = [(0, 1, 2)] + [(-1, -1, -1)] * 5 + [(0, 0, 2), (1, 2, 3)]
        counts, samples = check.trace(iter(packets), "coalesced", (10, 2, 0), len(packets))
        self.assertEqual(counts["late"], 6)
        self.assertEqual(counts["skipped"], 5)
        self.assertEqual(counts["incidents"], 2)
        self.assertEqual(counts["max_run"], 5)
        self.assertEqual(counts["after_four"], 1)
        self.assertEqual(dict(check.percentiles(samples))["total_p99_ns"], 3)
        for bad in ([(-1, -1, -1)], [(0, 5, 4)], [(0, 2, 20), (0, 0, 1)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check.trace(iter(bad), "paced", (10, 2, 0), len(bad))
        with self.assertRaisesRegex(ValueError, "expired"):
            check.trace(iter([(3, 4, 5)]), "coalesced", (10, 2, 0), 1)

    def test_npy_number_type_and_shape(self):
        memory = io.BytesIO()
        header = b"{'descr':'<i8','fortran_order':False,'shape':(1,1,3)}\n"
        raw = b"\x93NUMPY\x01\x00" + struct.pack("<H", len(header)) + header
        raw += struct.pack("<qqq", 2, 3, 4)
        with ZipFile(memory, "w") as archive:
            archive.writestr("ok.npy", raw)
            archive.writestr("object.npy", raw.replace(b"<i8", b"|O8"))
            archive.writestr("wrong.npy", raw.replace(b"1,1,3", b"1,3,1"))
            archive.writestr("short.npy", raw[:-1])
        with ZipFile(memory) as archive:
            self.assertEqual(list(check.offsets(archive, "ok.npy", (1, 1, 3))), [(2, 3, 4)])
            for member in ("object.npy", "wrong.npy", "short.npy"):
                with self.subTest(member=member), self.assertRaises(ValueError):
                    check.offsets(archive, member, (1, 1, 3))
