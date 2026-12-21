"""Require exact agreement for all forecast arrays and every native level."""

import argparse
from pathlib import Path

import numpy as np

from src.ticket import protect_ticket
from src.reserve import GRID, STEPS, protect
from src.tilt import protect_tilt
from verify_reserve import require


def run(original,out):
    paths = sorted((original/"tapes").glob("*.npz"))
    require(paths and {x.name for x in paths} == {x.name for x in (out/"tapes").glob("*.npz")},
            "session set differs")
    n=0
    for t in paths:
        with np.load(t,allow_pickle=False) as old, np.load(out/"tapes"/t.name,allow_pickle=False) as a:
            require(sorted(old.files)==sorted(a.files), "forecast fields")
            for field in old.files:
                np.testing.assert_array_equal(old[field],a[field],strict=True,err_msg=t.name+" "+field)
            ticks=a["base"]
            target=a["target"]
            labels=a["labels"]
            costs=a["levels"]
            base,proposal=ticks/GRID,target/GRID
            rebuilt=[protect(base,proposal,labels),protect_tilt(base,proposal,labels)]
            rebuilt.extend(protect_ticket(base,proposal,labels,r) for r in (0,49,99))
            require(costs.shape==(len(base),len(rebuilt)), "expected five stored streams")
            for k,result in enumerate(rebuilt):
                np.testing.assert_array_equal(result.base,ticks)
                np.testing.assert_array_equal(result.target,target)
                np.testing.assert_array_equal(result.steps,costs[:,k])
                require(result.steps.max()<=STEPS,"excess level")
                n+=len(result.steps)
    print(out.name,n,"native levels match the archive")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    run(a.original,a.out)
