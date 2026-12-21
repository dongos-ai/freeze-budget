"""Small independent counterexamples for the one-cell mechanism audit."""

import gzip
from math import exp, nextafter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import verify_roundoff as v
from verify_tilt import worst


class Roundoff(unittest.TestCase):
    def test_same_exact_midpoint_one_ulp_apart(self):
        pairs = [[8341490, 8341520], [8341500, 8341510]]
        pairs.sort(key=lambda pair: pair[0] / 100 + pair[1] / 100)
        self.assertEqual(v.midpoint(pairs), [2**-36, 0.0])
        with self.assertRaises(ValueError):
            v.midpoint(pairs[::-1])
        pairs[0][1] += 1
        with self.assertRaises(ValueError):
            v.midpoint(pairs)

    def test_left_includes_threshold_and_stream_is_ordered(self):
        delta = [2**-36, 0.0]
        original = [[1 / 3] * 3 for _ in range(5)]
        revised = original.copy()
        revised[1] = [x / (exp(1) + 2) for x in (1, 1, exp(1))]
        # Head 1, class 2, stage 2. The original additions lose the tiny
        # second increment before subtracting the first.
        tree = [233, 1700, 0.0, 1702, 1701, 0.0]
        stream = [1.0, 2**-54, -1.0] + [0.0] * 72
        doc = dict(
            logits=[[0.0] * 3 for _ in range(5)], forks=[tree], streams=[[1, 2, 0.0, stream]]
        )

        def check():
            return v.forest_receipt(doc, delta, original, revised)

        self.assertEqual(check()["heads"], [1])
        tree[2] = nextafter(delta[0], 0)
        self.assertEqual(check()["forks"], 1)
        for invalid in (delta[0], -1e-20):
            tree[2] = invalid
            with self.assertRaisesRegex(ValueError, "crossing"):
                check()
        tree[2] = 0.0
        stream[1], stream[2] = stream[2], stream[1]
        with self.assertRaisesRegex(ValueError, "sum"):
            check()

    def test_sparse_level_patch_and_ties(self):
        i = v.START
        full = [v.M] * (i + 2)
        old = v.recover(full, [[i, 0], [i + 1, 15]])
        self.assertEqual(old[-2:], [0, 15])
        self.assertEqual(full[-2:], [v.M, v.M])
        for rows in ([[i - 1, 0]], [[i, v.M]], [[i, 1], [i, 2]], [[i, True]], [[i + 2, 0]]):
            with self.assertRaises(ValueError):
                v.recover(full, rows)
        self.assertEqual(v.quantize([1 / 3] * 3), [3333334, 3333333, 3333333])

    def test_guarded_price_and_strict_successor(self):
        # Moving from certain class 0 to certain class 1 at fraction f
        # incurs f^2 against class 0, the worst label on every age.
        base = [[[v.Q, 0, 0]] * 4]
        target = [[[0, v.Q, 0]] * 4]
        for check in (v.guarded, v.tilted):
            check(base, target, [0] * 4, [163])
            for step in (162, 164):
                with self.assertRaises(ValueError):
                    check(base, target, [0] * 4, [step])

    def test_tilted_cuts_against_full_label_enumeration(self):
        # Cross both an 11-start boundary and the first fully settled cut.
        n = 13
        labels = [j % 3 for j in range(n + 3)]
        base = [[[v.Q // 2, v.Q // 4, v.Q // 4]] * 4] * n
        target = [
            [[v.Q * int(c == (i + 2 * h) % 3) for c in range(3)] for h in range(4)]
            for i in range(n)
        ]
        levels, rows = [], []
        for i in range(n):
            lo, hi = 0, v.M + 1
            while hi > lo + 1:
                step = (hi + lo) // 2
                row = v.charges(base[i], target[i], step)
                price = worst(i, rows, row, labels[: max(0, i - 1)])
                if price <= 10 * (i + 1) * v.B:
                    lo = step
                else:
                    hi = step
            rows.append(v.charges(base[i], target[i], lo))
            levels.append(lo)
        v.tilted(base, target, labels, levels)
        levels[-1] += 1 if levels[-1] < v.M else -1
        with self.assertRaises(ValueError):
            v.tilted(base, target, labels, levels)

    def test_deposited_trace(self):
        result = v.verify()
        self.assertGreater(result["forks"], 0)
        for name, count in zip(v.POLICIES, (252, 295), strict=True):
            row = result[name]
            self.assertEqual(row["changed_losses"], count)
            self.assertEqual(row["direct"] + row["rolling_proposal"] + row["level_only"], count)
            self.assertGreater(row["after_window"], 0)

    def test_corruption_and_syntactically_valid_leaf_rename(self):
        path = v.ROOT / "midpoint/roundoff.json.gz"
        raw = gzip.decompress(path.read_bytes())
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "copy.json"
            output.write_bytes(raw)
            self.assertEqual(v.read_packet(output), v.read_packet(path))
            # The arithmetic would still agree after a leaf ID change.
            # The independently pinned packet must reject it anyway.
            altered = raw.replace(b",1029,1028,", b",1030,1028,", 1)
            self.assertNotEqual(altered, raw)
            output.write_bytes(altered)
            with self.assertRaisesRegex(ValueError, "digest"):
                v.read_packet(output)
            output = output.with_suffix(".gz")
            for broken in (gzip.compress(raw + b" "), path.read_bytes()[:-2], b"bad"):
                output.write_bytes(broken)
                with self.assertRaises(ValueError):
                    v.read_packet(output)

    def test_first_eligible_trailing_gain_recomputed(self):
        packet = v.read_packet(v.ROOT / "midpoint/roundoff.json.gz")
        base, target, labels, _, controls = v._load(
            v.ROOT / "ticket/BTCUSDT/tapes" / (v.DAY + ".npz")
        )
        public = base, target, [row[0] for row in v.iter_unpack("<4d", controls)]
        weights = v.read_json(v.ROOT / "venues/bybit-fit.json")["weights"]["average"]
        gain = packet["gains"][1][5]
        packet["gains"][1][5] = 0.0 if gain > 0.5 else 1.0
        with self.assertRaisesRegex(ValueError, "trailing gain 2087"):
            v.rebuild(packet, 1, weights, labels, public)
