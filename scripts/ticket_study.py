"""Price exact worst nine-stall schedules on the recorded Bybit forecasts."""

import argparse
import csv
import json
from hashlib import sha256
from itertools import chain
from pathlib import Path

import numpy as np

from scripts.ticket_bound import check
from scripts.ticket_inputs import preflight
from scripts.venue_fit import fit
from scripts.venue_stats import intervals
from src.policy import FIRST
from src.reserve import DEN, SCALE, STEPS, blend, capped, predictions, protect, protect_tail, rate_fraction, score
from src.ticket import protect_ticket
from src.tilt import protect_tilt
from src.venues import calibrated, session, sessions, table
from verify_reserve import require

FLOORS=(0,49,99)
POLICIES=("average","guarded","tilted","r0","r49","r99")


def schedule(x, count=9):
    """Integer optimum on exactly count starts. Trace from the left, favor early starts."""
    n=len(x)
    if count<1 or n<1+5*(count-1):
        raise ValueError("infeasible schedule")
    prev=[0]*(n+5)
    take=[]
    for k in range(count):
        row=[0]*(n+5)
        chosen=bytearray(n)
        last=n-1-5*k
        for i in range(last,-1,-1):
            gain=x[i]+prev[i+5]
            if i==last or gain>=row[i+1]:
                row[i]=gain
                chosen[i]=1
            else:
                row[i]=row[i+1]
        prev=row
        take.append(chosen)
    starts=[]
    at=0
    for bitmap in reversed(take):
        at=bitmap.index(1,at)
        starts.append(at)
        at+=5
    require(sum(x[j] for j in starts)==prev[0],"traceback")
    return prev[0],starts


def integer_controls(controls):
    """Use all bits of each binary64 control. Never round a schedule price to a tick."""
    values=[[x.as_integer_ratio() for x in row] for row in controls.T.tolist()]
    d=max(den for _,den in chain.from_iterable(values))
    return [[a*(d//b)*SCALE for a,b in row] for row in values],d


def charged(account,labels):
    # Interpolation numerators fit int64. Squares require Python integers.
    p=account.base*STEPS+(account.target-account.base)*account.steps[:,None,None]
    p-=DEN*np.eye(3,dtype=np.int64)[np.lib.stride_tricks.sliding_window_view(labels,4)]
    return [sum(v*v for v in row) for row in p.reshape(len(p),-1).tolist()]


def price(day,accounts,controls,labels):
    prices,d=integer_controls(controls)
    unit=SCALE*d*9
    rows=[]
    for name in POLICIES:
        if name=="average":
            costs=prices[0]
            fraction=late=0.0
            zeros=0
        else:
            costs=[c*d for c in charged(accounts[name],labels)]
            steps=accounts[name].steps
            fraction=float(steps.mean()/STEPS)
            late=float(steps[-600:].mean()/STEPS)
            zeros=int((steps==0).sum())
        maxima=[schedule([c-ref for c,ref in zip(costs,y,strict=True)]) for y in prices]
        expert=max(range(1,4),key=lambda j:maxima[j][0])
        worst,which=maxima[0]
        regret,other=maxima[expert]
        if name.startswith("r"):
            require(worst*10000<=unit,"nine-start guarantee failed")
        rows.append(dict(date=day,policy=name,worst=worst/unit,regret=regret/unit,
                         expert=expert,breach=int(worst*10000>unit),fraction=fraction,zeros=zeros,late=late,
                         worst_indices=" ".join(map(str,which)),regret_indices=" ".join(map(str,other))))
    return rows


def day_scores(stage,model,coef,offset,day,weight,out):
    tape,(_,y,rate,bank,_,_)=session(stage,"bybit",day,model,coef,offset)
    require(len(tape.allowed)==3597 and np.all(tape.allowed),"incomplete start panel")
    labels=y[FIRST:-1]
    actions=predictions(bank,rate)
    base=blend(actions,weight)
    gain=rate_fraction(base,actions[:,:,1],labels)[:,None,None]
    proposal=protect_tail(base,capped(actions,base+gain*(actions[:,:,1]-base),0.20),0.50)
    policies={
        "guarded":protect(base,proposal,labels),
        "tilted":protect_tilt(base,proposal,labels),
        **{f"r{f}":protect_ticket(base,proposal,labels,f) for f in FLOORS},
    }
    require(tuple(policies)==POLICIES[1:],"changed policy set")
    item=policies["guarded"]
    for key,acc in policies.items():
        require(np.array_equal(acc.base,item.base) and np.array_equal(acc.target,item.target),
                "changed rounded inputs")
        require(acc.steps.min()>=0 and acc.steps.max()<=STEPS, "invalid level")
        if key.startswith("r"):
            charges=check(acc.base.tolist(),acc.target.tolist(),labels.tolist(),acc.steps.tolist(),int(key[1:]))
            np.testing.assert_allclose(np.asarray(charges,dtype=float)/SCALE, acc.accounts, atol=1e-18, rtol=0)
    expected=score(base,labels)
    np.testing.assert_allclose(expected,tape.loss(weight),atol=1e-12,rtol=0)
    controls=np.column_stack([expected,tape.experts])
    rows=price(day,policies,controls,labels)
    target=out/"tapes"/(day+".npz")
    with target.open("xb") as stream:
        np.savez_compressed(stream,base=np.ascontiguousarray(item.base,dtype="<i4"),
            target=np.ascontiguousarray(item.target,dtype="<i4"),labels=labels.astype("u1"),
            levels=np.column_stack([acc.steps for acc in policies.values()]).astype("<u2"),
            controls=np.ascontiguousarray(controls,dtype="<f8"))
    return rows

def identity(out,symbol):
    files={k:sha256((out/f"inputs_{k}.csv").read_bytes()).hexdigest() for k in ("train","fit","tilt")}
    return {"symbol":symbol,"feature_basis":"cents","manifests":files}


def report(out,symbol):
    spec=json.loads((out/"bybit-fit.json").read_text())
    require(spec.get("provenance")==identity(out,symbol),"instrument or manifest mismatch")
    with (out/"daily.csv").open(newline="") as stream:
        by={(r["date"],r["policy"]):r for r in csv.DictReader(stream)}
    days=sessions(out,"tilt","bybit")
    require(len(by)==len(days)*len(POLICIES),"missing policy-day")
    def column(name,key):
        return np.array([float(by[d,name][key]) for d in days])
    rows={}
    series={}
    for name in POLICIES:
        rows[name]={k:float(column(name,k).mean()) for k in ("worst","regret","fraction","late")}
        rows[name].update(zeros=int(column(name,"zeros").sum()),
                          breaches=int(column(name,"breach").sum()),
                          largest=float(column(name,"worst").max()))
        if name!="average":
            rows[name]["zero_share"]=rows[name]["zeros"]/(3597*len(days))
            series["saving_"+name]=column("average","regret")-column(name,"regret")
    series["saving_vs_r99"]=column("r99","regret")-column("r49","regret")
    series["saving_vs_r0"]=column("r0","regret")-column("r49","regret")
    covered=len(days)>=60
    estimates=intervals(days,"tilt",series) if covered else {}
    data=dict(symbol=symbol,dates=len(days),covered=covered,means=rows,intervals=estimates,
              material=(covered and estimates["saving_r49"]["lo7"]>0.005) if symbol=="ETHUSDT" else None)
    (out/"summary.json").write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")
    print("transfer" if symbol=="ETHUSDT" else "development",len(days),"eligible",
          "material",data["material"],"r49 vs Average",estimates.get("saving_r49"),flush=True)


def run(stage, out, symbol):
    preflight(stage,out,symbol)
    fit(stage,out,"bybit")
    spec=json.loads((out/"bybit-fit.json").read_text())
    spec["provenance"]=identity(out,symbol)
    (out/"bybit-fit.json").write_text(json.dumps(spec,indent=2,allow_nan=False)+"\n")
    weight=np.asarray(spec["weights"]["average"])
    model,coef,offset=calibrated(stage,"bybit")
    (out/"tapes").mkdir(exist_ok=False)
    records=[]
    with model:
        for day in sessions(out,"tilt","bybit"):
            with np.load(stage/"grids"/"bybit"/f"{day}.npz",allow_pickle=False) as f:
                meta=json.loads(str(f["info"]))
                require(meta["symbol"]==symbol and meta["feature_basis"]=="cents" and meta["date"]==day,
                        "wrong grid")
            records.extend(day_scores(stage,model,coef,offset,day,weight,out))
            print(symbol,day, "complete",flush=True)
    table(out/"daily.csv", records)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbol", choices=("BTCUSDT","ETHUSDT"))
    ap.add_argument("stage",type=Path)
    ap.add_argument("out",type=Path)
    ap.add_argument("--summary-only",action="store_true",help="recalculate intervals from the daily file")
    a=ap.parse_args()
    published=Path(__file__).resolve().parents[1]/"results"
    if any(x.resolve().is_relative_to(published) for x in (a.out,a.stage)):
        ap.error("choose a separate replay location")
    if not a.summary_only:
        run(a.stage,a.out,a.symbol)
    report(a.out,a.symbol)
