"""Direct schedule-law LP and systematic sampling checks for common placement."""

from fractions import Fraction
from importlib.util import find_spec
from itertools import combinations
import unittest

import numpy as np

from src.placement import extreme


def intersection(rows):
    """Solve a tiny square system by integer row operations. Skip singular bases."""
    rows = list(rows)
    for col in range(len(rows)):
        j = next((j for j in range(col, len(rows)) if rows[j][col]), None)
        if j is None:
            return None
        rows[col], rows[j] = rows[j], rows[col]
        pivot = rows[col]
        for i, r in enumerate(rows):
            if i != col and r[col]:
                rows[i] = tuple(pivot[col] * a - r[col] * b for a, b in zip(r, pivot))
    return tuple(Fraction(r[-1], r[i]) for i, r in enumerate(rows))


def law_vertices(n, count, gap, low, high):
    """Enumerate LP vertices in probabilities of complete legal schedules.

    With m variables, intersect the total-mass equality with m-1 active bounds.
    Discard infeasible intersections. No sorted fill or window formula is used.
    """
    schedules = [
        s for s in combinations(range(n), count) if all(b - a >= gap for a, b in zip(s, s[1:]))
    ]
    m = len(schedules)
    incidence = [tuple(int(i in s) for s in schedules) for i in range(n)]
    lo, hi = low * count, high * count
    active = [(*row, b) for row in incidence for b in (lo, hi)]
    active += [tuple(int(i == j) for i in range(m)) + (0,) for j in range(m)]
    total = 100 * n
    vertices = set()
    for binding in combinations(active, m - 1):
        q = intersection([(1,) * m + (total,), *binding])
        if q is None or min(q) < 0:
            continue
        included = [sum(p for used, p in zip(row, q) if used) for row in incidence]
        if min(included) >= lo and max(included) <= hi:
            vertices.add(tuple(p / (count * total) for p in included))
    return vertices


class Placement(unittest.TestCase):
    def test_exact_lp_over_whole_schedules(self):
        # Six legal schedules, five possible starts. Asymmetric floors and
        # ceilings require a partially filled start in the marginal optimum.
        vertices = law_vertices(5, 2, 2, 81, 114)
        self.assertGreater(len(vertices), 1)
        for x in ([3, -1, 7, 0, 4], [0, 3, 3, 3, 3], [-2, -1, -8, -3, -5]):
            scores = {sum(a * b for a, b in zip(w, x)) for w in vertices}
            for sign, oracle in ((1, max(scores)), (-1, min(scores))):
                w = extreme(sign * np.array(x), 81, 114, count=2, gap=2)
                self.assertAlmostEqual(w @ x, float(oracle), places=14)
                self.assertAlmostEqual(w.sum(), 1.0)
                ticks = np.rint(w * 500).astype(int)
                self.assertEqual(sorted(ticks), [81, 81, 110, 114, 114])
                # Assign 500 equally likely offsets directly to two tickets.
                rows = np.repeat(np.arange(5), 2 * ticks).reshape(2, 500).T
                self.assertTrue(np.all(rows[:, 1] - rows[:, 0] >= 2))
                self.assertAlmostEqual(np.array(x)[rows].mean(), float(oracle))

    def test_one_law_for_the_difference(self):
        a, b = np.eye(5)[:2] * 5
        w = extreme(a - b, 80, 120, count=2, gap=2)
        self.assertAlmostEqual(w @ a - w @ b, 0.4)
        separate = [extreme(x, 80, 120, count=2, gap=2) @ x for x in (a, b)]
        self.assertEqual(separate[0], separate[1])

    @unittest.skipUnless(find_spec("scipy"), "src.tilt imports SciPy via src.policy")
    def test_full_session_against_one_sided_tail(self):
        from src.tilt import bounds

        rng = np.random.default_rng(71)
        for x in (rng.normal(size=3597), rng.integers(-2, 3, size=3597)):
            for cap, ref in zip((100, 101, 105, 110, 125, 200), bounds(x), strict=True):
                w = extreme(x, 0, cap)
                self.assertAlmostEqual(w @ x, ref, places=12)
                self.assertAlmostEqual(w.sum(), 1.0)
                self.assertEqual(w.dtype, np.float64)

    def test_ties_and_one_percent_band(self):
        x = np.zeros(3597)
        one_sided = np.array([101] * 3561 + [39] + [0] * 35) / 359700
        np.testing.assert_array_equal(extreme(x, 0, 101), one_sided)
        expected = np.array([101] * 1798 + [100] + [99] * 1798) / 359700
        np.testing.assert_array_equal(extreme(x, np.int64(99), 101), expected)
        for low, high in ((100, 100), (0, 100), (100, 200)):
            np.testing.assert_array_equal(extreme(x, low, high), np.full(len(x), 1 / len(x)))
        # Unsigned values one unit apart above binary64's exact integer range.
        big = np.array([2**63, 2**63 + 1, 0], dtype=np.uint64)
        np.testing.assert_array_equal(
            extreme(big, 99, 101, count=1, gap=1), np.array([100, 101, 99]) / 300
        )

    def test_check_the_actual_spacing_including_equality(self):
        # Two adjacent maximal masses attain the boundary exactly at 125.
        extreme([5, 4, 3, 2, 1], 75, 125, count=2, gap=2)
        with self.assertRaisesRegex(ValueError, "spacing"):
            extreme([5, 4, 3, 2, 1], 75, 126, count=2, gap=2)
        # The same cap works with separated maxima.
        extreme([5, 3, 4, 2, 1], 75, 126, count=2, gap=2)

    def test_bad_domains_and_sizes(self):
        for x in (
            [],
            [[1]],
            [np.nan],
            [np.inf],
            [1j],
            ["5"],
            np.broadcast_to(1.0, 1_000_001),
        ):
            with self.assertRaises(ValueError):
                extreme(x, 0, 100, count=1, gap=1)
        for low, high in ((-1, 100), (101, 102), (95, 99), (0, 501), (False, 100), (0, 100.0)):
            with self.assertRaises(ValueError):
                extreme(np.arange(5), low, high, count=2, gap=2)
        for count, gap in ((0, 1), (1, 0), (1, 6), (3, 3), (2.0, 2), (1, np.bool_(True))):
            with self.assertRaises(ValueError):
                extreme(np.arange(5), 90, 110, count=count, gap=gap)


if __name__ == "__main__":
    unittest.main()
