import subprocess
import unittest
import numpy as np

from src.quotes import GRID, features, python_grid, STEP

HEADER = "exchange,symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount"
T = 1_650_000_000_000_000


def quote(offset=0, ask=10, ex=None):
    return f"deribit,BTC-PERPETUAL,{T + (offset if ex is None else ex)},{T + offset},10,{ask},8,2"


def run(rows):
    return subprocess.run(
        [str(GRID), str(T), "5"],
        input=("\n".join([HEADER, *rows]) + "\n").encode(),
        capture_output=True,
    )


class QuoteTests(unittest.TestCase):
    def test_receipt_boundary_and_file_tie_break(self):
        rows = [quote(STEP), quote(STEP, 11, ex=-10), quote(2 * STEP - 1, 13), quote(3 * STEP, 10)]
        got = run(rows)
        self.assertEqual(got.returncode, 0, got.stderr)
        grid = np.frombuffer(got.stdout, dtype=np.float64).reshape(5, 7)
        np.testing.assert_array_equal(grid, python_grid(rows, T, 5))
        self.assertEqual(grid[:, 1].tolist(), [0, 13, 13, 10, 10])
        self.assertEqual(grid[:, 5].tolist(), [0, 3, 0, 1, 0])
        self.assertEqual(grid[1, 6], 1.5)
        self.assertEqual(got.stderr.split()[:3], [b"4", b"1", b"1"])

    def test_tape_faults_fail_closed(self):
        for rows in [
            [],
            [quote(2), quote(1)],
            [quote(-1)],
            [quote(5 * STEP)],
            [quote(0, "nan")],
            [quote(0, "inf")],
            [quote(0, "8e-300")],
            [quote(0, 8)],
            [quote(0, 7)],
            ["bad"],
            [quote().replace("PERPETUAL", "X")],
            [quote() + ",junk"],
            [quote()[:-1]],
        ]:
            with self.subTest(rows=rows):
                self.assertNotEqual(run(rows).returncode, 0)

    def test_future_prices_do_not_change_features(self):
        rng = np.random.default_rng(18)
        grid = np.tile(np.array([10, 10, 8, 12, 10, 1, 0.0]), (500, 1))
        grid[:, 1:3] += rng.normal(size=(500, 1))
        a = features(grid)
        grid[301:, 1:3] += 50
        grid[301:, 4] = 40_000_000
        b = features(grid)
        for j in (0, 2, 3):
            np.testing.assert_array_equal(a[j][:301], b[j][:301])
        np.testing.assert_array_equal(a[1][:300], b[1][:300])
        self.assertFalse(b[4][300])
        self.assertTrue(a[4][300])
        np.testing.assert_allclose(a[2].sum(axis=1), 1)
