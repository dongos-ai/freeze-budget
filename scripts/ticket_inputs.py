"""Build two separated Bybit datasets using the fixed clock and integer-cent inputs."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
import gzip
from hashlib import sha256
from io import BytesIO
import re
from pathlib import Path

import numpy as np

from scripts.cent_prepare import cent_grid
from src import archives, books
from src.quotes import features
from src.venues import table
from verify_reserve import require, records

CALENDARS = ("train","fit","tilt")
ASSETS = ("BTCUSDT","ETHUSDT")
ROOT = Path(__file__).resolve().parents[1]/"results"
COLUMNS = ("first_ms","gaps_gt_1s","gaps_gt_2s","gaps_gt_30s","gaps_gt_5s","id_reversals",
           "max_gap_ms","reversals","snapshots","ties","updates","valid")


def lock(symbol,split,initial):
    if symbol == "BTCUSDT":
        folder = ROOT/("tilt" if split=="tilt" else "venues")
    elif initial:
        return {}
    else:
        folder = ROOT/"ticket"/symbol
    data = [row for row in records(folder/f"inputs_{split}.csv") if row["venue"]=="bybit"]
    require([r["date"] for r in data]==[d for v,d in archives.dates(split) if v=="bybit"],
            "input order changed")
    require(all(isinstance(r.get("sha256"),str)
                and re.fullmatch(r"(?:[0-9a-f]{64}|missing)",r["sha256"]) for r in data),
            "invalid input digest")
    return {r["date"]:r["sha256"] for r in data}


def preflight(stage, out, symbol):
    """Refuse an untagged, stale or cross-instrument grid before training."""
    require(symbol in ASSETS,"unknown instrument")
    for split in CALENDARS:
        days=[d for v,d in archives.dates(split) if v=="bybit"]
        accepted=0
        for day,row,item in zip(days,records(out/f"coverage_{split}.csv"),
                records(out/f"inputs_{split}.csv"),strict=True):
            require(row["date"]==item["date"]==day and row["venue"]==item["venue"]=="bybit",
                    "unexpected input identity")
            if row["status"]!="ok":
                continue
            require(re.fullmatch("[0-9a-f]{64}",item.get("sha256") or ""),"invalid input digest")
            dest=stage/"grids"/"bybit"/f"{day}.npz"
            with np.load(dest,allow_pickle=False) as f:
                info=json.loads(str(f["info"]))
                require(str(f["sha256"])==item["sha256"] and info.get("symbol")==symbol
                        and info.get("feature_basis")=="cents" and
                        all(k in info and str(info[k])==v for k,v in row.items()),
                        "wrong symbol, basis, digest or coverage")
            accepted+=1
        if split!="tilt":
            require(accepted>=20, "insufficient training or calibration sessions")



def prepare(day, *, src, symbol, expected, stage, offline):
    venue = "bybit"
    wanted = expected.get(day)
    digest = ("missing" if wanted=="missing" else
              archives.ensure(src,venue,day,expected=wanted,offline=offline,symbol=symbol))
    item = dict(venue=venue,date=day,sha256=digest)
    row = dict(venue=venue,date=day,status="missing",**dict.fromkeys(COLUMNS,""))
    if digest=="missing":
        return item,row
    path = archives.filename(src,venue,day,symbol=symbol)
    try:
        blob=path.read_bytes()
        hasher=sha256()
        with gzip.open(BytesIO(blob),"rb") as data:
            while chunk:=data.read(1<<20):
                hasher.update(chunk)
        require(hasher.hexdigest()==digest,"archive changed after selection")
        times, book, meta = books.decode(venue,BytesIO(blob),depth=200 if day>="2025-08-21" else 500,symbol=symbol)
        grid,marks,clock = books.build(times,book,day)
        corrected = cent_grid(times,book,day,grid,marks,clock)
        valid = int(features(corrected,basis="cents")[-1][121:-1].sum())
    except books.BadSession as exc:
        row["status"] = str(exc)
        return item,row
    status = "ok" if valid>=3528 else "coverage"
    if status=="ok" and not (corrected[121:,4]>=0).all():
        status="incomplete"
    row.update(meta,**clock,valid=valid,status=status)
    info = dict(row,feature_basis="cents",symbol=symbol)
    if status=="ok":
        dest = stage/"grids"/venue/f"{day}.npz"
        with dest.open("xb") as f:
            np.savez(f,grid=corrected,marks=marks,info=json.dumps(info),sha256=digest)
    return item,row


def build(archive, late, stage, out, symbol, initial=False, offline=False, workers=2):
    if symbol not in ASSETS:
        raise ValueError("choose one preregistered market")
    if out.resolve().is_relative_to(ROOT) or stage.resolve().is_relative_to(ROOT):
        raise ValueError("rebuild outside published results")
    out.mkdir(parents=True,exist_ok=False)
    (stage/"grids"/"bybit").mkdir(parents=True,exist_ok=False)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for split in CALENDARS:
            days = [d for v,d in archives.dates(split) if v=="bybit"]
            expected = lock(symbol,split,initial)
            task = partial(prepare,src=late if split=="tilt" else archive,symbol=symbol,
                           expected=expected,stage=stage,offline=offline)
            items, rows = zip(*pool.map(task, days),strict=True)
            table(out/f"inputs_{split}.csv",items)
            table(out/f"coverage_{split}.csv",rows)
            eligible=sum(x["status"]=="ok" for x in rows)
            print(symbol,split,eligible,"of",len(rows),flush=True)
    for split in ("train","fit"):
        n=sum(x["status"]=="ok" for x in records(out/f"coverage_{split}.csv"))
        require(n>=20, f"insufficient {split} sessions")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("symbol", choices=ASSETS)
    for name in ("archive","stage","out"):
        p.add_argument(name,type=Path)
    p.add_argument("--late",type=Path,help="location of October through December prefixes")
    p.add_argument("--workers",type=int,choices=(1,2,3,4),default=2)
    p.add_argument("--offline",action="store_true")
    p.add_argument("--initial",action="store_true",help="first ETH collection, no stored manifest")
    a=p.parse_args()
    build(a.archive,a.late or a.archive,a.stage,a.out,a.symbol,a.initial,a.offline,a.workers)


if __name__=="__main__":
    main()
