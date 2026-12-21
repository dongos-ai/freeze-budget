"""Boundary witnesses for the ticket guarantee and Python/native handoff."""

import ctypes as ct
from fractions import Fraction
import unittest
from unittest.mock import patch

import numpy as np

from scripts.ticket_bound import check
from src.reserve import STEPS
from src.ticket import protect_ticket


def fixture():
    # Exactly one legal nine-start schedule fits in 41 positions. Only its
    # first two starts move probability away from the certain class zero.
    base = np.zeros((41, 4, 3))
    base[:, :, 0] = 1
    proposal = base.copy()
    shift = np.array([14, 6, 0, 42]) / 1000
    proposal[[0, 5], :, 0] = 1 - shift
    proposal[[0, 5], :, 1] = shift
    return base, proposal, np.zeros(44, dtype=np.int32)


def final_excess_ppm(steps):
    # With all outcomes zero, moving mass p to class one costs p². Each
    # active start at full level costs (14² + 6² + 42²)/4 = 499 ppm.
    return Fraction(499 * sum(int(steps[i]) ** 2 for i in (0, 5)), 9 * STEPS**2)


class TicketAdversarial(unittest.TestCase):
    def test_a_single_revised_label_breaks_the_settlement_assumption(self):
        base, proposal, final = fixture()
        provisional = final.copy()
        provisional[3] = 1  # Arrives at start 5, the first compatible successor.
        issued = protect_ticket(base, proposal, provisional, 49)
        replay = protect_ticket(base, proposal, final, 49)
        np.testing.assert_array_equal(issued.steps[:5], replay.steps[:5])
        self.assertLess(replay.steps[5], issued.steps[5])
        self.assertLessEqual(final_excess_ppm(replay.steps), 99)
        self.assertEqual(final_excess_ppm(issued.steps), Fraction(998, 9))

        a, b = issued.base.tolist(), issued.target.tolist()
        levels = issued.steps.tolist()
        check(a, b, provisional.tolist(), levels, 49)
        with self.assertRaisesRegex(ValueError, "unaffordable level at start 5"):
            check(a, b, final.tolist(), levels, 49)

        # At floor 99 the same individual cap applies regardless of history.
        capped = protect_ticket(base, proposal, provisional, 99)
        final_cap = protect_ticket(base, proposal, final, 99)
        np.testing.assert_array_equal(capped.steps, final_cap.steps)
        self.assertLessEqual(final_excess_ppm(capped.steps), 99)

    def test_fresh_accounts_cannot_be_concatenated_across_a_session(self):
        base, proposal, labels = fixture()
        first = protect_ticket(base[:5], proposal[:5], labels[:8], 49)
        second = protect_ticket(base[5:], proposal[5:], labels[5:], 49)
        levels = np.concatenate((first.steps, second.steps))
        self.assertEqual(final_excess_ppm(levels), Fraction(998, 9))
        full = protect_ticket(base, proposal, labels, 49)
        self.assertLessEqual(final_excess_ppm(full.steps), 99)

    def test_missing_values_and_complex_forecasts_fail_before_native_call(self):
        base, proposal, labels = fixture()
        for i, slot in enumerate(((0, 0, 0), (5, 3, 1), 3)):
            args = [base, proposal, labels]
            masked = np.ma.array(args[i], mask=np.zeros(args[i].shape, dtype=bool))
            masked.mask[slot] = True  # Underlying storage still looks valid.
            args[i] = masked
            with self.subTest(masked=i), patch("src.ticket._call") as factory:
                with self.assertRaises(ValueError):
                    protect_ticket(*args)
                factory.assert_not_called()
        for i in (0, 1):
            args = [base, proposal, labels]
            args[i] = args[i].astype(complex)
            args[i][0, 0, 1] += 1j
            with self.subTest(complex_input=i), patch("src.ticket._call") as factory:
                with self.assertRaises(ValueError):
                    protect_ticket(*args)
                factory.assert_not_called()

    def test_aligned_private_snapshot_even_for_contiguous_labels(self):
        base, proposal, truth = fixture()
        unaligned = np.ndarray(
            truth.shape, np.int32, buffer=bytearray(truth.nbytes + 1), offset=1
        )
        self.assertTrue(unaligned.flags.c_contiguous)
        self.assertFalse(unaligned.flags.aligned)
        for labels in (truth, unaligned):
            with self.subTest(aligned=labels.flags.aligned):
                # Inspect the call boundary without ever dereferencing a bad
                # pointer. A nonzero status must suppress the batch result.
                with patch("src.ticket._call") as factory:
                    native = factory.return_value
                    native.return_value = 1
                    with self.assertRaises(ArithmeticError):
                        protect_ticket(base, proposal, labels, 49)
                    native.assert_called_once()
                    pointer = native.call_args.args[2]
                    self.assertEqual(pointer % ct.alignment(ct.c_int32), 0)
                    self.assertNotEqual(pointer, labels.ctypes.data)
