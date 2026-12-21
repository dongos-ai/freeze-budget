"""Independent small schedules, every delay, and the permanently blind case."""

from itertools import combinations, product
import unittest
import numpy as np

from scripts.late_bound import check
from src.late import from_ticks, protect_late
from src.reserve import GRID, SCALE, STEPS
from src.ticket import protect_ticket


def data(n,seed=552):
    rng=np.random.default_rng(seed)
    base=rng.dirichlet([3,3,3],(n,4))
    target=base*0.994+0.006*rng.dirichlet([2,2,2],(n,4))
    return base,target,rng.integers(0,3,n+3,dtype=np.int32)


def price(a,b,level,y):
    """Squared distances in the input grid, independent of the implementation."""
    tick=GRID*STEPS
    answer=0
    for h,label in enumerate(y):
        for c in range(3):
            z=tick*int(c==label)
            p=a[h][c]*STEPS
            q=p+(b[h][c]-a[h][c])*level
            answer+=(q-z)**2-(p-z)**2
    return answer


def brute(base,target,y,levels,i,delay,r):
    """Max over every legal predecessor set and each completion of its labels."""
    costs=[]
    for j in range(i-4):
        options=[[y[t]] if t<=i-2-delay and y[t]>=0 else range(3) for t in range(j,j+4)]
        costs.append(max(price(base[j],target[j],levels[j],v) for v in product(*options)))
    best=0
    tick=SCALE//10**6
    for size in range(1,min(8,(len(costs)+4)//5)+1):
        for row in combinations(range(len(costs)),size):
            if all(b-a>=5 for a,b in zip(row,row[1:])):
                best=max(best,sum(costs[k]-r*tick for k in row))
    return best+8*r*tick


class LateAccounting(unittest.TestCase):
    def test_small_all_predecessor_sets(self):
        a,b,y=data(19)
        y[2::5]=-1
        for delay,r in product(range(5),(0,49,99)):
            with self.subTest(delay=delay,r=r):
                result=protect_late(a,b,y,r,delay)
                base,target=result.base.tolist(),result.target.tolist()
                levels=result.steps.tolist()
                cert=check(base,target,y.tolist(),levels,r,delay)
                for i,k in enumerate(levels):
                    previous=brute(base,target,y.tolist(),levels,i,delay,r)
                    self.assertEqual(previous,cert[i][0])
                    def reserved(lev):
                        return previous+max(price(base[i],target[i],lev,row)
                                            for row in product(range(3),repeat=4))
                    self.assertEqual(reserved(k),cert[i][1])
                    self.assertLessEqual(cert[i][1],891*(SCALE//10**6))
                    if k<STEPS:
                        self.assertGreater(reserved(k+1),891*(SCALE//10**6))
                np.testing.assert_allclose(result.accounts,np.array(cert,dtype=float)/SCALE,rtol=0,atol=2e-18)

    def test_early_and_blind_issuance(self):
        a,b,y=data(223)
        now=protect_ticket(a,b,y)
        same=protect_late(a,b,y,delay=0)
        np.testing.assert_array_equal(now.accounts,same.accounts)
        np.testing.assert_array_equal(now.steps,same.steps)
        unknown=np.full(len(y),-1)
        blind=protect_late(a,b,unknown,delay=0)
        for delay in range(5):
            np.testing.assert_array_equal(blind.steps,protect_late(a,b,unknown,delay=delay).steps)
            early=protect_late(a,b,y,delay=delay)
            t=42
            later=y.copy()
            later[t:]=(later[t:]+1)%3
            until=t+2+delay
            different=protect_late(a,b,later,delay=delay)
            np.testing.assert_array_equal(early.accounts[:until],different.accounts[:until])
            self.assertTrue(early.steps[0]>0)
            check(early.base.tolist(),early.target.tolist(),y.tolist(),early.steps.tolist(),49,delay)
        np.testing.assert_array_equal(protect_late(a,b,y,99,0).steps,
                                      protect_late(a,b,unknown,99,4).steps)

    def test_reject_malformed(self):
        a,b,y=data(20)
        for delay in (-1,True,5,1.2,2**60):
            with self.assertRaises(ValueError):
                protect_late(a,b,y,delay=delay)
        for bad in (-2,3,2**50):
            z=y.astype(np.int64)
            z[2]=bad
            with self.assertRaises(ValueError):
                protect_late(a,b,z)
        result=protect_late(a,b,y)
        with self.assertRaises(ValueError):
            from_ticks(result.target,result.base+1,y)
        labels=np.ma.array(y,mask=False)
        labels.mask[2]=True
        with self.assertRaises(ValueError):
            protect_late(a,b,labels)
        base,target,steps=result.base.tolist(),result.target.tolist(),result.steps.tolist()
        steps[0]=0
        with self.assertRaisesRegex(ValueError,"unspent"):
            check(base,target,y.tolist(),steps,49,1)
