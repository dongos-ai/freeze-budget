"""Measure only settlement delay. Read the frozen forecast and label tapes."""

import argparse
import gzip
from pathlib import Path
import numpy as np

from scripts.ticket_study import charged, integer_controls, schedule
from src.late import from_ticks
from src.reserve import SCALE, STEPS
from src.venues import table
from verify_reserve import records, require


def evaluate(path,stream):
    with np.load(path,allow_pickle=False) as tape:
        base,target,truth,controls=[tape[k] for k in ("base","target","labels","controls")]
        primary=tape["levels"][:,3]
    prices,d=integer_controls(controls)
    unit=9*SCALE*d
    for policy,delay in (("original",0),("one",1),("four",4),("blind",0)):
        observed=np.full(len(truth),-1,dtype=np.int32) if policy=="blind" else truth
        account=from_ticks(base,target,observed,49,delay)
        steps=account.steps
        if policy=="original":
            np.testing.assert_array_equal(steps,primary)
        else:
            stream.write(steps.astype("<u2").tobytes())
        costs=[v*d for v in charged(account,truth)]
        opt=[schedule([c-x for c,x in zip(costs,column,strict=True)]) for column in prices]
        expert=max(range(1,4),key=lambda c:opt[c][0])
        worst,a=opt[0]
        regret,b=opt[expert]
        require(worst*10_000<=unit,"schedule budget exceeded")
        yield dict(date=path.stem,policy=policy,worst=worst/unit,regret=regret/unit,expert=expert,
                 fraction=float(steps.mean()/STEPS),zeros=int((steps==0).sum()),
                 late=float(steps[-600:].mean()/STEPS),changed=int((steps!=primary).sum()),
                 higher=int((steps>primary).sum()),worst_indices=" ".join(map(str,a)),
                 regret_indices=" ".join(map(str,b)))


def run(root,out):
    if out.resolve().is_relative_to(root.resolve()):
        raise ValueError("keep the primary results intact")
    for key in ("BTCUSDT","ETHUSDT"):
        folder=root/key
        target=out/key
        target.mkdir(parents=True,exist_ok=False)
        rows=[]
        with (target/"levels.u16.gz").open("xb") as raw, gzip.GzipFile(
                filename="",fileobj=raw,mode="wb",mtime=0) as stream:
            for row in records(folder/"coverage_tilt.csv"):
                if row["status"]=="ok":
                    rows.extend(evaluate(folder/"tapes"/(row["date"]+".npz"),stream))
        table(target/"daily.csv",rows)
        print(key,len(rows),"policy days",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("ticket",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    run(a.ticket,a.out)
