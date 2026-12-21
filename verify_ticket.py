"""Verify the all-schedule experiment, including finite prices and calendar intervals.

The quick audit checks every optimal schedule and replays three selected
integer ledgers on each instrument for each floor. Add --exact for every
issued level. Refit and reconstruct the quote prefixes with ticket.sh.
"""

import argparse
from datetime import date,timedelta
from hashlib import sha256
from math import isclose
from statistics import fmean
from pathlib import Path
import re
from zipfile import ZipFile

from scripts.calendar_replay import intervals
from scripts.export_ticket import chosen, fixtures
from scripts.ticket_prices import MEMBERS, N, read_day
from verify_reserve import number,read_json,records,require
from verify_tilt import EXCLUSIONS

ROOT=Path(__file__).resolve().parent/"results/ticket"
PANELS=("BTCUSDT","ETHUSDT")
CALENDAR={"train":("2023-06-01",30),"fit":("2023-07-01",31),"tilt":("2026-10-01",76)}
POLICIES=("average","guarded","tilted","r0","r49","r99")
DAILY=("date","policy","worst","regret","expert","breach","fraction","zeros","late",
       "worst_indices","regret_indices")


# Post-study receipts for the recorded calendars and all five NPY members
# per date. The pre-acquisition design is a separate record in docs/TICKET.md.
INPUTS = {
    "BTCUSDT": {
        "train": "63fc0519feabfa2162401313487d3a553086ea15908f4f5b40348c1ff90cef86",
        "fit": "615e3bcf1d02dc6f5e5f16345f1dfd5234ac4b8932092750f8f8697b077da2e5",
        "tilt": "e9d6d8f7717f185618be8d862d5e554fd2b1756d234374f02b80d254512ee2bf",
    },
    "ETHUSDT": {
        "train": "9fdbd29d58f0e3571d9c0b6fd9184b8af61fee19e629ac33f17880652f008845",
        "fit": "0373e60dcd0c7aed5e2358974bedc0e2ce821a6f56e42a4eee2c8557da051a3b",
        "tilt": "a958f85cfe4de67c3f26abea6f9c5103ee80a57919fc71bcb8fb2fc30e8c71c2",
    },
}
TAPES = {
    "BTCUSDT": "7b04ff796531debffce80359780b168e88260490949d27c18f0a1650d50f87ea",
    "ETHUSDT": "d48a3e125678328e732e81bdf14f2d586a902fc9af3ef1f145467353d6caa155",
}


def check_identity(folder, report):
    require(folder.name in PANELS, "unknown instrument")
    digests = {s: sha256((folder / f"inputs_{s}.csv").read_bytes()).hexdigest() for s in CALENDAR}
    require(digests == INPUTS[folder.name], "source calendar differs from the recorded instrument")
    require(report["provenance"] == {
        "feature_basis": "cents", "symbol": folder.name, "manifests": digests
    }, "fit does not identify the inputs")


def tape_digest(folder, days):
    """Identify uncompressed arrays even after a change of ZIP encoding."""
    h = sha256()
    for d in days:
        path = folder / "tapes" / (d + ".npz")
        require(0 < path.stat().st_size <= 1 << 20, "oversized ticket archive")
        h.update(path.name.encode("ascii"))
        with ZipFile(path) as archive:
            require(sorted(archive.namelist()) == MEMBERS, "ticket archive members")
            for name in MEMBERS:
                require(archive.getinfo(name).file_size <= 1 << 18, "oversized ticket member")
                h.update(name.encode("ascii"))
                h.update(sha256(archive.read(name)).digest())
    return h.hexdigest()


def panel_dates(folder,split):
    first,n=CALENDAR[split]
    days=[(date.fromisoformat(first)+timedelta(days=i)).isoformat() for i in range(n)]
    eligible=[]
    for d,source,row in zip(days,records(folder/f"inputs_{split}.csv"),records(folder/f"coverage_{split}.csv"),strict=True):
        require(source["venue"]==row["venue"]=="bybit" and source["date"]==row["date"]==d,
                f"misaligned {folder.name} {split}")
        status=row["status"]
        require(status=="ok" or status in EXCLUSIONS,"undocumented exclusion")
        token=source["sha256"]
        require((token=="missing")==(status=="missing") and
                re.fullmatch("missing|[0-9a-f]{64}",token),"archive digest")
        if status in ("ok","coverage"):
            valid=int(row["valid"])
            require(0<=valid<=3600 and (valid>=3528)==(status=="ok"),"eligibility")
            require(int(row["snapshots"])>0 and int(row["updates"])>0,"missing tape")
        if status=="ok":
            eligible.append(d)
    return eligible


def numeric(actual,expected,where):
    if isinstance(expected,dict):
        require(isinstance(actual,dict) and expected.keys()==actual.keys(),where+" schema")
        for k,e in expected.items():
            numeric(actual[k],e,where+"/"+k)
    elif isinstance(expected,float):
        require(type(actual) in (float,int) and
                isclose(number(actual),expected,rel_tol=1e-12,abs_tol=1e-14),where+" value")
    else:
        require(type(actual) is type(expected) and actual==expected,where+" mismatch")


def summarize(panel,days,by):
    means={}
    series={}
    def column(p,k):
        return [by[d,p][k] for d in days]
    for name in POLICIES:
        t={k:fmean(column(name,k)) for k in ("worst","regret","fraction","late")}
        t.update(breaches=sum(column(name,"breach")),largest=max(column(name,"worst")),
                 zeros=sum(column(name,"zeros")))
        means[name]=t
        if name!="average":
            t["zero_share"]=t["zeros"]/(N*len(days))
            series["saving_"+name]=[by[d,"average"]["regret"]-by[d,name]["regret"] for d in days]
    for arm in ("r99","r0"):
        series["saving_vs_"+arm]=[by[d,arm]["regret"]-by[d,"r49"]["regret"] for d in days]
    covered=len(days)>=60
    stats=intervals(days,*CALENDAR["tilt"],series) if covered else {}
    return dict(symbol=panel,dates=len(days),covered=covered,means=means,intervals=stats,
                material=(covered and stats["saving_r49"]["lo7"]>0.005) if panel=="ETHUSDT" else None)

def audit_day(stream,folder,day,exact):
    rows=read_day(folder/"tapes"/(day+".npz"),exact=exact)
    for name,comparison in zip(POLICIES,rows,strict=True):
        row=next(stream,None)
        require(row and tuple(row)==DAILY and row["date"]==day and
                row["policy"]==comparison["policy"]==name,day+" row order")
        comparison.pop("check")(*[list(map(int,row[k].split()))
                                  for k in ("worst_indices","regret_indices")])
        for key in ("worst","regret","fraction","late"):
            require(number(row[key])==comparison[key],day+" "+key)
        for key in ("expert","breach","zeros"):
            require(str(comparison[key])==row[key],day+" "+key)
        if name in ("r0","r49","r99"):
            require(comparison["breach"]==0,day+" schedule exceeded the limit")
    return rows


def verify_panel(folder,exact):
    train,fit,days=(panel_dates(folder,split) for split in CALENDAR)
    report=read_json(folder/"bybit-fit.json")
    check_identity(folder, report)
    for split in CALENDAR:
        ref=ROOT.parent/("tilt" if split=="tilt" else "venues")/f"inputs_{split}.csv"
        btc=[row for row in records(ref) if row["venue"]=="bybit"]
        rows=list(records(folder/f"inputs_{split}.csv"))
        if folder.name=="BTCUSDT":
            require(rows==btc,"BTC source mismatch")
        else:
            require(not ({r["sha256"] for r in rows} & {r["sha256"] for r in btc})-{"missing"},
                    "reused BTC data in ETH panel")
    require(len(train)>=20 and len(fit)>=20 and report["fit_dates"]==len(fit)
            and report["venue"]=="bybit" and 0<report["train_rows"]<=3597*len(train)
            and 0<=report["max_abs_difference"]<1e-10,"training or calibration")
    weights=report["weights"]["average"]
    require(len(weights)==4 and all(len(w)==3 and min(w)>=-1e-12 and max(w)<=1+1e-12
                 and abs(sum(w)-1)<1e-10 for w in weights),"bad baseline blend")
    require({f.name for f in (folder/"tapes").glob("*.npz")}=={d+".npz" for d in days},
            "tape count")
    require(tape_digest(folder, days) == TAPES[folder.name], "changed forecast panel")
    selected=set(days if exact else chosen(days))
    grouped={}
    stream=records(folder/"daily.csv")
    for day in days:
        for r in audit_day(stream,folder,day,day in selected):
            grouped[day,r["policy"]]=r
    require(next(stream,None) is None,"unpriced date")
    stats=summarize(folder.name,days,grouped)
    numeric(read_json(folder/"summary.json"),stats,folder.name)
    return stats


def timing(root):
    item=read_json(root/"stream.json")
    calls=18*N*20
    checksum=sum(sum(column) for *_,column in fixtures(root))*20
    require(all(type(x) is int and x>0 for x in item.values()),"timing counters")
    require(item["rows"]==18*N and item["sessions"]==18 and item["repetitions"]==20 and
            item["calls_per_pass"]==calls and item["level_sum"]==checksum,"timing coverage")
    require(item["calls_per_second"]==(10**9*calls)//item["throughput_ns"]
            and item["account_bytes"]>=item["state_bytes"] and item["p50_ns"]<=item["p99_ns"],
            "timing rates")
    return item


def verify(root=ROOT,*,exact=False):
    root=Path(root)
    results={p:verify_panel(root/p,exact) for p in PANELS}
    return results,timing(root)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path,nargs="?",default=ROOT)
    parser.add_argument("--exact",action="store_true")
    a=parser.parse_args()
    results,bench=verify(a.root,exact=a.exact)
    for panel,stats in results.items():
        print(panel,stats["dates"],"verified tapes, integer level and successor checks on",
              stats["dates"] if a.exact else 3,"dates,", ("development" if stats["material"] is None else f"material {stats['material']}"))
        for name,r in stats["means"].items():
            print(f"  {name:>8}  breaches {r['breaches']:2d}, peak {r['largest']:.9f}, mean regret {r['regret']:.9f}")
        if stats["covered"]:
            print("  r49 vs Average",stats["intervals"]["saving_r49"])
    print("Recorded C++ update benchmark",bench)


if __name__=="__main__":
    main()
