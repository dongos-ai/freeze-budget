"""Differential checks for the all-schedule pipeline, independent of any data pull."""

from itertools import combinations
import unittest

import numpy as np

from scripts.ticket_bound import check
from scripts.ticket_study import charged, integer_controls, schedule
from src.reserve import SCALE, STEPS, score
from src.ticket import protect_ticket


class TicketSystem(unittest.TestCase):
    def test_exact_schedule(self):
        rng=np.random.default_rng(1105)
        for n in (1,6,9,11,17,23):
            for k in range(1, min(5,(n-1)//5+1)+1):
                for _ in range(10):
                    x=rng.integers(-11,4,size=n).tolist()
                    candidates=[(sum(x[i] for i in z),z) for z in combinations(range(n),k)
                                if all(j-i>=5 for i,j in zip(z,z[1:]))]
                    total,path=schedule(x,k)
                    self.assertEqual((total,tuple(path)),max(candidates,key=lambda row:(row[0],tuple(-i for i in row[1]))))
        self.assertEqual(schedule([-7]*41),(9*(-7),list(range(0,41,5))))
        with self.assertRaises(ValueError):
            schedule([9]*40)

    def test_integer_comparison_sees_lowest_bit(self):
        x=np.array([[1e-4,np.nextafter(1e-4,0),np.nextafter(1e-4,1),0.0]])
        numerators,d=integer_controls(x)
        self.assertTrue(numerators[1][0]<numerators[0][0]<numerators[2][0])
        self.assertEqual([row[0]/(d*SCALE) for row in numerators],x[0].tolist())

    def test_classwise_arithmetic_and_no_lookahead(self):
        rng=np.random.default_rng(13537)
        n=156
        base=rng.dirichlet([2,3,1],size=(n,4))
        target=rng.dirichlet([3,1,1],size=(n,4))
        labels=rng.integers(0,3,n+3)
        for floor in (0,1,49,98,99):
            acc=protect_ticket(base,target,labels,floor)
            health=check(acc.base.tolist(),acc.target.tolist(),labels.tolist(),acc.steps.tolist(),floor)
            np.testing.assert_allclose(acc.accounts,np.asarray(health,dtype=float)/SCALE,rtol=0,atol=1e-18)
            direct=charged(acc,labels)
            np.testing.assert_allclose([p/SCALE for p in direct],score(acc.forecast,labels),rtol=0,atol=5e-16)
            for pivot in (0,3,4,7,14,153):
                alternate=labels.copy()
                alternate[pivot:]=(alternate[pivot:]+1)%3
                replay=protect_ticket(base,target,alternate,floor)
                np.testing.assert_array_equal(acc.steps[:pivot+2],replay.steps[:pivot+2])
                np.testing.assert_array_equal(acc.accounts[:pivot+2],replay.accounts[:pivot+2])

    def test_same_proposal_has_no_cost_and_full_admission(self):
        source=np.full((52,4,3),1/3)
        labels=np.zeros(55,dtype=np.int64)
        for r in (0,49,99):
            p=protect_ticket(source,source,labels,r)
            self.assertTrue((p.steps==STEPS).all())
            np.testing.assert_allclose(p.accounts,8*r*1e-6,atol=1e-18,rtol=0)
        for wrong in (-1,100,True,0.0):
            with self.assertRaises(ValueError):
                protect_ticket(source,source,labels,wrong)
        for wrong in (labels[:-1],labels.astype(float),labels+3):
            with self.assertRaises(ValueError):
                protect_ticket(source,source,wrong)
