"""Store just changed score files relative to a specified original study.

Archive members are chosen by this module. Readers never extract a path
supplied by the ZIP file. The digests identify inputs, not authorship.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

FILES = (
    "venues/binance-fit.json",
    "venues/bybit-fit.json",
    "venues/summary.json",
    "venues/joint_dates.csv",
    "venues/forward_dates.csv",
    "venues/binance_dates.csv",
    "venues/bybit_dates.csv",
    *(f"venues/{kind}_{split}.csv" for split in ("joint", "forward") for kind in ("daily", "fresh")),
    *(f"reserve/{split}{ext}" for split in ("pilot", "reserve") for ext in (".json", "_days.csv", "_paths.csv")),
    *(f"tilt/{split}{ext}" for split in ("tilt","bridge") for ext in (".json","_days.csv")),
    "placement/tilt.npz",
    "placement/bridge.npz",
)
BASES = ("directions", "cents")
INDEX = "index.json"


def _put(z, name, contents):
    info = ZipInfo(name)
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    z.writestr(info,contents,compress_type=ZIP_DEFLATED,compresslevel=6)


def digest(block):
    return sha256(block).hexdigest()


def pack(original, trial, basis, output):
    """Write only changed files. Both content digests are mandatory for every file."""
    if basis not in BASES:
        raise ValueError("unknown price basis")
    items = {}
    with ZipFile(output,"x") as z:
        for name in FILES:
            old, new = (original/name).read_bytes(), (trial/name).read_bytes()
            items[name] = [digest(old), digest(new)]
            if old != new:
                _put(z,name,new)
        index=dict(basis=basis, files=items)
        _put(z,INDEX,json.dumps(index,indent=2,sort_keys=True).encode("ascii"))
    return items


def restore(original, source, basis, fresh):
    """Materialize into a new isolated folder, ensuring exact original inputs."""
    if basis not in BASES:
        raise ValueError("unknown price basis")
    fresh.mkdir(parents=True,exist_ok=False)
    with ZipFile(source) as z:
        if any(i.file_size>16*1024**2 for i in z.infolist()):
            raise ValueError("oversized sensitivity file")
        if z.namelist().count(INDEX)!=1:
            raise ValueError("expected a single index")
        doc=json.loads(z.read(INDEX))
        if (set(doc)!={"files","basis"} or doc["basis"]!=basis or set(doc["files"])!=set(FILES)):
            raise ValueError("unknown sensitivity file or basis")
        expected = [p for p in FILES if doc["files"][p][0]!=doc["files"][p][1]]
        if z.namelist()!=[*expected, INDEX]:
            raise ValueError("changed file list differs from index")
        for name in FILES:
            old=(original/name).read_bytes()
            new=z.read(name) if name in expected else old
            if doc["files"][name]!=[digest(old),digest(new)]:
                raise ValueError(f"mismatched sensitivity input or output {name}")
            (fresh/name).parent.mkdir(parents=True,exist_ok=True)
            with (fresh/name).open("xb") as stream:
                stream.write(new)
    return doc["files"]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("pack","restore","compare"))
    p.add_argument("basis",choices=BASES)
    p.add_argument("original",type=Path)
    p.add_argument("trial",type=Path)
    p.add_argument("archive",type=Path)
    a=p.parse_args()
    if a.action=="pack":
        items=pack(a.original,a.trial,a.basis,a.archive)
    elif a.action=="restore":
        items=restore(a.original,a.archive,a.basis,a.trial)
    else:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            items=restore(a.original,a.archive,a.basis,Path(folder)/"saved")
            for name in FILES:
                if items[name][1]!=digest((a.trial/name).read_bytes()):
                    raise ValueError(f"replay differs for {a.basis} {name}")
    print(a.basis, a.action, sum(x!=y for x,y in items.values()),"changed of",len(items))


if __name__=="__main__":
    main()
