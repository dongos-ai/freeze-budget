"""Independent exhaustive tests for the four-plus-four search."""

from itertools import combinations, pairwise
from random import Random
import unittest

from verify_sharp_four import GAP, halves, primal, violation, packet, ROOT


class Pricing(unittest.TestCase):
    def test_integer_sweep_matches_every_eight_subset(self):
        rng = Random(83166)
        for _ in range(10):
            ids = sorted(rng.sample(range(-40,110), 14))
            signed = [rng.randrange(-22,6) for _ in ids]
            prices = [rng.randrange(6) for _ in ids]
            points = halves(ids, signed, prices)
            possible = [
                (sum(signed[i] for i in row),sum(prices[i] for i in row))
                for row in combinations(range(len(ids)),8)
                if all(ids[j]-ids[i]>=GAP for i,j in pairwise(row))
            ]
            for _ in range(20):
                charge,price = rng.randrange(90),rng.randrange(1,31)
                expected = any(c+charge <= 0 and p < price for c,p in possible)
                self.assertEqual(violation(points,ids,charge,price),expected)

    def test_weak_loss_and_strict_price_boundary(self):
        ids = list(range(0,40,5))
        groups = halves(ids, [-1]*8, [1]*8)
        self.assertTrue(violation(groups,ids,8,9))
        self.assertFalse(violation(groups,ids,9,9))
        self.assertFalse(violation(groups,ids,8,8))
        ids[-1] -= 1
        self.assertFalse(violation(halves(ids,[-1]*8,[1]*8),ids,8,9))

    def test_actual_weights_reject_single_unit_change(self):
        doc = packet(ROOT/"fractional/sharp_four.json.gz")
        x = dict.fromkeys((i for _,*ids in doc["rows"] for i in ids),-1)
        doc["rows"][0][0] += 1
        with self.assertRaisesRegex(ValueError,"mass|inclusion"):
            primal(doc,x)
