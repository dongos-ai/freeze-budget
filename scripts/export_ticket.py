"""Write only causal integer inputs for the native ticket benchmark."""

import argparse
from pathlib import Path

from scripts.ticket_prices import _load, N
from verify_reserve import require, records


def chosen(days):
    require(len(days)>=3, "need three test sessions")
    return days[0],days[len(days)//2],days[-1]


def fixtures(root):
    for symbol in ("BTCUSDT","ETHUSDT"):
        folder=root/symbol
        days=[r["date"] for r in records(folder/"coverage_tilt.csv") if r["status"]=="ok"]
        for day in chosen(days):
            base,target,labels,levels,_=_load(folder/"tapes"/(day+".npz"))
            for ppm,column in zip((0,49,99),levels[2:],strict=True):
                yield ppm,base,target,labels,column


def export(root,out):
    count=0
    total=0
    tmp=out.with_suffix(out.suffix+".tmp")
    with tmp.open("w",encoding="ascii",newline="\n") as stream:
        for floor,base,target,labels,levels in fixtures(root):
            for i,level in enumerate(levels):
                bits=[v for horizon in base[i]+target[i] for v in horizon]
                print(floor,i,labels[i-2] if i>=2 else -1,level,*bits,file=stream)
                count+=1
                total+=level
    require(count==18*N,"benchmark coverage")
    tmp.replace(out)
    return count,total


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1]/"results/ticket")
    args=parser.parse_args()
    n,total=export(args.root,args.file)
    print(n,"native decisions, level sum",total)
