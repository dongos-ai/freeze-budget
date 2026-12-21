"""Hindsight selector and relaxed continuous bound on tiny constructed inputs."""

import unittest
from fractions import Fraction
from itertools import product
from random import Random

from scripts.ceiling_study import Q, M, UNIT, coefficients, minimize, continuous
from scripts.ceiling_bound import check
from verify_ceiling import relaxed


def distance(a,b,labels,u):
    return sum(
        (x*M+(y-x)*u-(Q*M if j==z else 0))**2
        for old,new,z in zip(a,b,labels,strict=True)
        for j,(x,y) in enumerate(zip(old,new,strict=True))
    )


class Ceiling(unittest.TestCase):
    def test_enumerate_all_grid_choices(self):
        rng = Random(15492)
        def make():
            lo,hi = sorted(rng.sample(range(Q),2))
            return [lo,hi-lo,Q-hi]
        for _ in range(7):
            old = [make() for _ in range(4)]
            new = [make() for _ in range(4)]
            if _ == 0:
                new = old
            labels = [rng.randrange(3) for j in range(4)]
            a,b,c,w = coefficients(old,new,labels)
            worst = max(
                distance(old,new,z,1)-distance(old,new,z,0)
                for z in product(range(3),repeat=4)
            )
            self.assertEqual(worst,a+w)
            for r in (0,49,99):
                cap, choice, value = minimize(a,b,c,w,r)
                self.assertEqual(check(old,new,labels,cap,choice,891-8*r), value)
                budget = (891-8*r)*(UNIT//10**6)
                feasible = [u for u in range(M+1) if a*u*u+w*u<=budget]
                self.assertEqual(cap,feasible[-1])
                self.assertEqual(min((distance(old,new,labels,u),u) for u in feasible),
                                 (value,choice))
                end = min(M,cap+1)
                point = min(end,max(0,Fraction(-b,2*a))) if a else 0
                floor = distance(old,new,labels,point)//1
                self.assertEqual(floor,continuous(a,b,c,cap))
                self.assertEqual(floor,relaxed(old,new,labels,cap))
                self.assertLessEqual(floor,value)

    def test_first_minimizer_on_half_integer(self):
        for k in (0,1,2,1150):
            cap, pick, _ = minimize(1,-(2*k+1),M*M,0,0)
            self.assertEqual((cap, pick),(M,k))
            self.assertEqual(continuous(1,-(2*k+1),M*M,cap), M*M-k*k-k-1)
