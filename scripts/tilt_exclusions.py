"""Explain exclusions without relaxing or replacing the frozen eligibility rules."""

import argparse
import csv
import gzip
import json
from pathlib import Path

from src.archives import filename, midnight
from src.venues import table


def run(cache, out):
    records=[]
    for split in ("tilt","bridge"):
        with (out/f"coverage_{split}.csv").open(newline="") as f:
            rows=list(csv.DictReader(f))
        for row in rows:
            if row["status"]=="ok":
                continue
            day=row["date"]
            entry=dict(split=split,date=day,status=row["status"],first_record="",offset_ms="",
                       max_gap_ms=row["max_gap_ms"],valid=row["valid"])
            if row["status"]!="missing":
                with gzip.open(filename(cache,"bybit",day)) as stream:
                    opened=json.loads(next(stream))
                entry.update(first_record=opened["type"],offset_ms=opened["ts"]-midnight(day))
            records.append(entry)
    if not records:
        raise ValueError("reference windows unexpectedly have no exclusions")
    table(out/"exclusions.csv",records)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("cache",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    run(a.cache,a.out)
