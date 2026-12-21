"""Read only a UTC session prefix from two independent daily ZIP archives."""

import calendar
import datetime as dt
import gzip
import hashlib
import os
import re
import struct
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

# Endpoints at .5, 1, ..., 1861s. Scores start at 61s. Each session has 3,600 labels.
BINS = 3722
STEP_MS = 500
END_MS = BINS * STEP_MS
VENUES = ("binance", "bybit")
SPLITS = {
    "train": ("2023-06-01", "2023-06-30"),
    "fit": ("2023-07-01", "2023-07-31"),
    "joint": ("2023-08-01", "2024-03-31"),
    "forward": ("2024-04-01", "2025-03-31"),
    "pilot": ("2025-09-01", "2025-09-10"),
    "reserve": ("2025-10-01", "2026-09-30"),
    "tilt": ("2026-10-01", "2026-12-15"),
    "bridge": ("2025-04-01", "2025-08-31"),
}


def dates(split):
    start, end = map(dt.date.fromisoformat, SPLITS[split])
    for j in range((end - start).days + 1):
        day = (start + dt.timedelta(days=j)).isoformat()
        for venue in VENUES if split in ("train", "fit", "joint") else ("bybit",):
            yield venue, day


def midnight(day):
    return 1000 * calendar.timegm(dt.date.fromisoformat(day).timetuple())


def _check_symbol(venue, symbol):
    if symbol != "BTCUSDT" and not (venue == "bybit" and symbol == "ETHUSDT"):
        raise ValueError("unsupported venue/symbol")


def source(venue, day, *, symbol="BTCUSDT"):
    _check_symbol(venue, symbol)
    midnight(day)
    if venue == "binance":
        return (
            "https://data.binance.vision/data/futures/um/daily/bookTicker/BTCUSDT/"
            f"BTCUSDT-bookTicker-{day}.zip",
            f"BTCUSDT-bookTicker-{day}.csv",
        )
    if venue == "bybit":
        depth = 200 if day >= "2025-08-21" else 500
        name = f"{day}_{symbol}_ob{depth}.data"
        return f"https://quote-saver.bycsi.com/orderbook/linear/{symbol}/{name}.zip", name
    raise ValueError(venue)


def compressed_blocks(url, chunk=4 << 20, limit=128 << 20):
    # Fail on a changed byte range or object between successive requests.
    identity = None
    for start in range(0, limit, chunk):
        req = urllib.request.Request(
            url,
            headers={
                "Range": f"bytes={start}-{start + chunk - 1}",
                "User-Agent": "FreezeBudgetResearch/2",
                "Accept-Encoding": "identity",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", ""))
            if r.status != 206 or match is None or int(match[1]) != start:
                raise ValueError("invalid or unsupported byte range")
            size = int(match[3])
            current = (r.headers.get("ETag"), r.headers.get("Last-Modified"), size)
            if identity is not None and identity != current:
                raise ValueError("archive changed mid-read")
            identity = current
            block = r.read(chunk + 1)
            if len(block) != min(chunk, size - start) or int(match[2]) + 1 != start + len(block):
                raise OSError("truncated byte range")
            yield block
            if start + len(block) == size:
                return
    raise ValueError("session exceeds download limit")


def lines(blocks, expected):
    """No extraction to disk. The only accepted member is a named DEFLATE file."""
    inflate = zlib.decompressobj(-15)
    suffix = b""
    for i, block in enumerate(blocks):
        if i == 0:
            magic, _, flags, method = struct.unpack_from("<4sHHH", block)
            n, m = struct.unpack_from("<HH", block, 26)
            if (
                magic != b"PK\x03\x04"
                or flags & 1
                or method != 8
                or block[30 : 30 + n] != expected.encode()
                or 30 + n + m > len(block)
            ):
                raise ValueError("unexpected ZIP member")
            block = block[30 + n + m :]
        while block:
            out = inflate.decompress(block, 4 << 20)
            records = (suffix + out).split(b"\n")
            suffix = records.pop()
            if len(suffix) > 1 << 20:
                raise ValueError("oversized record")
            yield from records
            if inflate.eof:
                if suffix:
                    yield suffix
                return
            block = inflate.unconsumed_tail


STAMP = re.compile(rb'"ts"\s*:\s*(\d+)')
HEADER = (
    b"update_id,best_bid_price,best_bid_qty,best_ask_price,best_ask_qty,transaction_time,event_time"
)


def prefix(venue, day, blocks, *, symbol="BTCUSDT"):
    """Include the first event at or beyond close as proof of coverage."""
    stop = midnight(day) + END_MS
    records = lines(blocks, source(venue, day, symbol=symbol)[1])
    if venue == "binance":
        if next(records, b"").rstrip(b"\r") != HEADER:
            raise ValueError("unexpected Binance header")
    for line in records:
        if venue == "binance":
            t = int(line.rsplit(b",", 1)[1])
        else:
            stamp = STAMP.search(line)
            if not stamp:
                raise ValueError("missing timestamp")
            t = int(stamp[1])
        yield line + b"\n"
        if t >= stop:
            return
    raise ValueError("no closing observation")


def filename(cache, venue, day, *, symbol="BTCUSDT"):
    _check_symbol(venue, symbol)
    folder = venue if symbol == "BTCUSDT" else "bybit-ethusdt"
    return Path(cache) / "archives" / folder / (day + ".gz")


def ensure(cache, venue, day, expected=None, offline=False, *, symbol="BTCUSDT"):
    path = filename(cache, venue, day, symbol=symbol)
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        if expected == "missing":
            return "missing"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.part")
        for attempt in range(5):
            try:
                blocks = compressed_blocks(source(venue, day, symbol=symbol)[0])
                try:
                    with gzip.open(tmp, "wb", compresslevel=1) as dst:
                        for row in prefix(venue, day, blocks, symbol=symbol):
                            dst.write(row)
                finally:
                    blocks.close()
                tmp.replace(path)
                break
            except (OSError, urllib.error.URLError) as exc:
                if isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
                    if expected is not None:
                        raise
                    return "missing"
                if attempt == 4:
                    raise
                time.sleep(2**attempt)
            finally:
                tmp.unlink(missing_ok=True)
    with gzip.open(path, "rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if expected is not None and actual != expected:
        raise ValueError(f"{venue} {day} input changed")
    return actual
