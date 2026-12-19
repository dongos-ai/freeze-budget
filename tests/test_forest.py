import unittest
import numpy as np
from src.forest import Forest, MODES, STAGES, by_deadline


def synthetic_bank():
    # One split per tree. The feature threshold is inclusive. Only class 0 moves.
    starts = np.arange(1125) * 3
    nodes = np.zeros((3 * len(starts), 4), float)
    nodes[starts, 0] = 0.25
    nodes[starts, 2] = starts + 1
    nodes[starts, 3] = starts + 2
    nodes[starts + 1, 1] = -1
    nodes[starts + 2, 1] = -1
    nodes[starts[::3] + 1, 0] = 0.01
    nodes[starts[::3] + 2, 0] = -0.01
    return nodes, starts, np.zeros((5, 3))


class ForecastTests(unittest.TestCase):
    def test_inclusive_threshold_and_stages(self):
        x = np.zeros((2, 28), np.float32)
        x[0, 0] = 0.25
        x[1, 0] = np.nextafter(np.float32(0.25), np.float32(1))
        with Forest(*synthetic_bank()) as m:
            for mode in MODES:
                out, t = m.score(x, mode)
                for j, steps in enumerate((*STAGES, 75, 75, 75, 75)):
                    if mode != "progressive" and j < 3:
                        self.assertTrue(np.isnan(out[:, j]).all())
                        self.assertTrue((t[:, j] == -1).all())
                        continue
                    q = np.exp(0.01 * steps * np.array([1, -1]))
                    p = np.column_stack((q, np.ones(2), np.ones(2))) / (q[:, None] + 2)
                    np.testing.assert_allclose(out[:, j], p, atol=1e-12, rtol=1e-12)
                if mode == "atomic":
                    np.testing.assert_equal(t[:, 3], t[:, 4])
            with self.assertRaises(ValueError):
                m.score(np.full_like(x, np.nan), MODES[0])
        with self.assertRaises(ValueError):
            m.score(x, MODES[0])

    def test_invalid_child_rejected(self):
        nodes, starts, biases = synthetic_bank()
        for bad in (-1, 0, 3, np.nan, 1.25):
            nodes[0, 2] = bad
            with self.assertRaises(ValueError):
                Forest(nodes, starts, biases)
        nodes[0, 2] = 1
        starts[2] = 0
        with self.assertRaises(ValueError):
            Forest(nodes, starts, biases)

    def test_no_row_drops_or_unreleased_outputs(self):
        p = np.full((2, 8, 3), np.nan)
        p[:, 3:] = [1, 0, 0]
        p[0, :3] = [0, 1, 0]
        ready = np.array([[0, 0, 1], [0, 0, 1]])
        y = np.array([1, 0])
        times = np.array([[100, 200, 300, 400, 500], [-1, -1, -1, 500, 500]])
        scores = by_deadline(p, times, ready, y, [0, 0.1, 0.2, 0.35, 0.4, 0.5])
        self.assertEqual([s["loss"] for s in scores], [1, 0.5, 0.5, 0.5, 1, 0.5])
        self.assertEqual([s["fallback"] for s in scores], [2, 1, 1, 1, 1, 0])
        self.assertEqual([s["full"] for s in scores], [0, 0, 0, 0, 1, 2])
