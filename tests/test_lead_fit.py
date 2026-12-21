"""Index, parity and feedback-clock tests with deterministic in-memory forecasts."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from scripts import lead_fit as fit
from src.quotes import features


def grid():
    ticks = np.arange(fit.BINS) + 1_000_000
    a = np.ones((fit.BINS, 7))
    a[:, 1] = (ticks + 1) / 100
    a[:, 2] = ticks / 100
    a[:, 6] = 0.01
    return a


def model(scores):
    # Atomic scoring puts the five completed heads after three unused columns.
    out = np.full((fit.BINS, 8, 3), np.nan)
    out[:, 3:] = scores

    def score(x, mode):
        assert mode == "atomic" and x.shape == (fit.BINS, 28)
        return out, None

    return SimpleNamespace(score=score)


class Pairing(TestCase):
    def test_training_requires_origin_and_all_five_targets(self):
        y = np.arange(20)
        x = y[:, None] + 100
        valid = np.ones(len(y), bool)
        valid[[0, 7, 15]] = False
        train, targets = fit._early_examples(x, y, valid)
        np.testing.assert_array_equal(train[:, 0], [101, 108, 109])
        np.testing.assert_array_equal(targets, [range(2, 7), range(9, 14), range(10, 15)])
        valid[:] = True
        train, targets = fit._early_examples(x, y, valid)
        self.assertEqual((train[0, 0], train[-1, 0], len(train)), (100, 114, 15))
        self.assertEqual(targets[-1, -1], 19)

    def test_heads_and_rates_use_their_own_clock(self):
        y = np.arange(fit.BINS)
        bank = np.arange(fit.BINS * 15).reshape(-1, 5, 3)
        rate = -np.arange(fit.BINS * 3).reshape(-1, 3)
        for lead in (0, 1):
            actions, truth = fit._paired(bank, rate, y, lead)
            np.testing.assert_array_equal(truth, np.arange(122, 3721))
            self.assertEqual(actions.shape, (3596, 4, 3, 3))
            origins = np.arange(122, 3718) - 1 - lead
            for age in range(4):
                np.testing.assert_array_equal(actions[:, age, 0], bank[origins, 0])
                np.testing.assert_array_equal(actions[:, age, 1], rate[origins])
                np.testing.assert_array_equal(actions[:, age, 2], bank[origins, age + 1])

    def test_gram_has_correct_diagonal_and_cross_terms(self):
        rng = np.random.default_rng(517)
        bank = rng.dirichlet([1, 3, 2], size=(fit.BINS, 5))
        rate = rng.dirichlet([7, 4, 1], size=fit.BINS)
        labels = rng.integers(3, size=fit.BINS)
        for lead in (0, 1):
            actions, truth = fit._paired(bank, rate, labels, lead)
            gram = fit._gram(actions, truth)
            for j in (0, 200, 3595):
                for age in range(4):
                    err = actions[j, age] - np.eye(3)[labels[j + 122 + age]]
                    np.testing.assert_allclose(gram[j, age], err @ err.T / 2, atol=1e-15, rtol=0)


class Replay(TestCase):
    def test_ordinary_controls_reproduce_original_tail_bit_for_bit(self):
        from src.policy import make_tape
        from src.reserve import blend, predictions, score

        a = grid()
        # Use all three classes instead of a day of identical labels.
        a[1::3, 1:3] = a[::3][: len(a[1::3]), 1:3]
        a[2::3, 1:3] = (999_999 + np.arange(len(a[2::3]))[:, None] + [1, 0]) / 100
        x, y, rate, load, valid = features(a, basis="cents")
        rng = np.random.default_rng(89)
        native = model(rng.dirichlet([2, 1, 7], size=(fit.BINS, 5)))
        weights = rng.dirichlet([1, 1, 1], size=4)
        bank = native.score(x, "atomic")[0][:, 3:]
        tape = make_tape("day", x, y, rate, load, valid, bank, bank[:, 0])
        old = blend(predictions(bank, rate), weights)
        reference = np.column_stack((score(old, y[121:-1]), tape.experts))
        base, _, truth, controls = fit._forecast(native, weights, a, 0)
        np.testing.assert_array_equal(truth, y[122:-1])
        self.assertEqual(old[1:].tobytes(), base.tobytes())
        self.assertEqual(reference[1:].tobytes(), controls.tobytes())

    def test_first_settlement_and_extra_delay(self):
        # A strictly rising grid makes every rate, prediction and label
        # identical across paired starts. Only feedback can move the proposal.
        native = model([1 / 3] * 3)
        weights = np.tile([1.0, 0.0, 0.0], (4, 1))
        a = grid()
        _, ordinary, y, _ = fit._forecast(native, weights, a, 0)
        _, early, same, _ = fit._forecast(native, weights, a, 1)
        self.assertTrue(np.all(y == 2))
        np.testing.assert_array_equal(y, same)
        np.testing.assert_array_equal(ordinary[:5], np.broadcast_to(ordinary[0], (5, 4, 3)))
        self.assertGreater(np.max(abs(ordinary[5] - ordinary[4])), 1e-5)
        np.testing.assert_array_equal(early[0], ordinary[0])
        np.testing.assert_array_equal(early[1:], ordinary[:-1])

    def test_july_check_covers_the_whole_native_bank(self):
        a = grid()
        x = features(a, basis="cents")
        native = model([0.25, 0.25, 0.50])
        reference = native.score(x[0], "atomic")[0][:, 3:].copy()
        models = [SimpleNamespace(predict_proba=lambda _, h=h: reference[:, h]) for h in range(5)]
        weights = np.tile([0.2, 0.3, 0.5], (4, 1))
        spec = {"weights": {"average": weights.tolist()}}
        with (
            patch("src.venues.arrays", return_value=(a, None, x)),
            patch("src.policy.natural", return_value=weights) as optimize,
        ):
            for lead in (0, 1):
                fitted, delta = fit._calibration(None, ["july"], lead, models, native, spec)
                np.testing.assert_array_equal(fitted, weights)
                self.assertEqual(delta, 0.0)
            optimize.assert_called_once()
            self.assertEqual(optimize.call_args.args[0][0].gram.shape, (3596, 4, 3, 3))
            for value in (0.250001, np.nan):
                reference[-1, 4, 0] = value
                with self.assertRaisesRegex(ArithmeticError, "classifier mismatch"):
                    fit._calibration(None, ["july"], 1, models, native, spec)
