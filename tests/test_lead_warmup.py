"""Boundary, price, calibration and no-memory-reset checks for the clean replay."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from scripts import lead_fit as fit
from scripts.lead_warmup import SCALE, encode, extrema
from src.quotes import features
from tests.test_lead_fit import grid, model
from verify_warmup import assess, charge, summarize


def delayed(open_at):
    values = grid()
    values[:open_at] = 0
    values[:open_at, 4] = -1
    return values


class Opening(TestCase):
    def test_first_bin_is_strict_and_final_label_is_observed(self):
        valid = features(delayed(3), basis="cents")[-1]
        self.assertFalse(valid[122])
        self.assertTrue(valid[123])
        self.assertEqual(fit._history(valid, warmup=True), 3)
        for bad in (123, 2000, 3720):
            lost = valid.copy()
            lost[bad] = False
            with self.assertRaisesRegex(ValueError, "missing observation"):
                fit._history(lost, warmup=True)
        self.assertEqual(fit._history(lost, warmup=False), 0)

    def test_no_spurious_jump_or_missing_ending(self):
        bank = model([0.2, 0.3, 0.5])
        weights = np.tile([0.0, 1.0, 0.0], (4, 1))
        for k in (0, 1):
            _, _, truth, controls = fit._forecast(bank, weights, delayed(3), k, warmup=True)
            np.testing.assert_array_equal(truth, features(grid(), basis="cents")[1][125:-1])
            self.assertEqual(controls.shape, (3593, 4))
            with self.assertRaisesRegex(ValueError, "missing observation"):
                fit._forecast(bank, weights, delayed(4), k, warmup=True)

    def test_first_valid_window_excludes_the_opening_jump(self):
        missing = delayed(3)
        complete = missing.copy()
        complete[2] = missing[3]
        complete[2, 1:3] = np.round(complete[2, 1:3] + 1.0, 2)
        left, _, r0, _, _ = features(missing, basis="cents")
        right, _, r1, _, _ = features(complete, basis="cents")
        self.assertNotEqual(left[122, 23], right[122, 23])
        self.assertFalse(np.array_equal(r0[122], r1[122]))
        np.testing.assert_array_equal(left[123:], right[123:])
        np.testing.assert_array_equal(r0[123:], r1[123:])

    def test_reset_changes_the_window_not_the_experts(self):
        bank = model([1 / 3] * 3)
        weights = np.tile([1.0, 0, 0], (4, 1))
        for k in (0, 1):
            a, b, y, costs = fit._forecast(bank, weights, grid(), k)
            base, sub, truth, controls = fit._forecast(bank, weights, grid(), k, warmup=True)
            np.testing.assert_array_equal(a[3:], base)
            np.testing.assert_array_equal(y[3:], truth)
            np.testing.assert_array_equal(costs[3:], controls)
            np.testing.assert_array_equal(sub[: 5 + k], b[: 5 + k])
            self.assertGreater(np.max(np.abs(sub[: 5 + k] - b[3 : 8 + k])), 1e-6)

    def test_both_july_optimizers_receive_only_the_common_panel(self):
        observed = delayed(3)
        example = features(observed, basis="cents")
        bank = model([0.25, 0.25, 0.5])
        values = bank.score(example[0], "atomic")[0][:, 3:]
        models = [SimpleNamespace(predict_proba=lambda _, i=i: values[:, i]) for i in range(5)]
        weights = np.tile([0.4, 0.3, 0.3], (4, 1))
        with (
            patch("src.venues.arrays", return_value=(observed, None, example)),
            patch("src.policy.natural", return_value=weights) as optimizer,
        ):
            for k in (0, 1):
                fit._calibration(None, ["july"], k, models, bank, {}, warmup=True)
                self.assertEqual(optimizer.call_args.args[0][0].gram.shape, (3593, 4, 3, 3))
            self.assertEqual(optimizer.call_count, 2)


class PairedBills(TestCase):
    def test_price_precision_and_inconsistent_bills(self):
        n = 50
        values = [SCALE // 2 + i - 25 for i in range(n)]
        baseline = np.full(n, 0.5)
        encoded = encode(values, baseline)
        billed, excess = charge(encoded, n)
        self.assertEqual(values, billed)
        self.assertGreater(excess, 0)
        prices, unit = extrema(values, baseline[:, None])
        self.assertEqual(excess * unit, prices[0])
        for invalid in (
            encoded[:-1],
            encode([SCALE] * n, baseline),
            b"\xff" * 10 + encoded[10:],
        ):
            with self.assertRaises(ValueError):
                charge(invalid, n)

    def test_common_set_changes_only_the_comparison(self):
        n = 41
        result = assess([[4] * n, [5] * n], [[1] * n] * 3 + [[5] * n] * 3, 10)
        self.assertLess(result["own"], 0)
        self.assertGreater(result["union"], 0)
        self.assertEqual(result["mean"], result["union"])
        self.assertEqual(summarize({"example": result})["reversed"], 1)
