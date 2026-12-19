"""Fetch only the free first-of-month Deribit samples. Store locally, never in git."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import shutil
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLITS = {
    "fit": [f"2022-{m:02}-01" for m in range(1, 13)],
    "tune": [f"2023-{m:02}-01" for m in range(1, 13)],
    "test": [
        f"{y}-{m:02}-01" for y in (2024, 2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 9)
    ],
}
HEADER = "exchange,symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount"


def url(day, asset="BTC"):
    if asset not in ("BTC", "ETH"):
        raise ValueError("unexpected asset")
    return (
        "https://datasets.tardis.dev/v1/deribit/quotes/"
        + day.replace("-", "/")
        + f"/{asset}-PERPETUAL.csv.gz"
    )


def verify(file):
    digest = hashlib.sha256()
    with gzip.open(file, "rb") as stream:
        header = stream.readline()
        if header.decode().strip() != HEADER:
            raise ValueError(f"Unrecognised quote header in {file}")
        digest.update(header)
        while block := stream.read(2**20):
            digest.update(block)
    return digest.hexdigest()


def get(folder, day, expected=None, asset="BTC"):
    file = folder / f"{day}.csv.gz"
    if file.exists():
        sha = verify(file)
    else:
        tmp = file.with_suffix(".part")
        for attempt in range(4):
            try:
                req = urllib.request.Request(
                    url(day, asset), headers={"User-Agent": "FreezeBudget/1.0 (research)"}
                )
                with urllib.request.urlopen(req, timeout=120) as stream, tmp.open("wb") as output:
                    shutil.copyfileobj(stream, output)
                sha = verify(tmp)
                tmp.replace(file)
                break
            except (OSError, EOFError):
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
    if expected and sha != expected:
        raise RuntimeError(
            f"{day}: upstream content changed. Keep separate from the original study."
        )
    print(f"{day} {file.stat().st_size / 1e6:.1f} MB  {sha[:12]}", flush=True)
    return day, sha, file.stat().st_size, url(day, asset)


def fetch(cache, splits, manifest, asset="BTC"):
    folder = cache / "quotes"
    folder.mkdir(parents=True, exist_ok=True)
    expected = {}
    if manifest.is_file():
        with manifest.open() as f:
            expected = {row["day"]: row["sha256_csv"] for row in csv.DictReader(f)}
    days = [
        day for split in splits for day in SPLITS[split] if asset == "BTC" or day <= "2026-08-01"
    ]
    if expected and not set(days).issubset(expected):
        raise ValueError("Incomplete manifest")
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(lambda d: get(folder, d, expected.get(d), asset), days))
    with (cache / "downloads.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["day", "sha256_csv", "compressed_bytes", "url"])
        w.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--split", nargs="+", choices=SPLITS, default=list(SPLITS))
    args = parser.parse_args()
    fetch(args.cache, args.split, ROOT / "docs" / "manifest.csv")
