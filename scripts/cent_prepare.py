"""Rebuild two offline grid variants from the original accepted BTC sessions.

Run python scripts/cent_prepare.py CACHE TILT_CACHE DEST --workers 3.
CACHE holds the six venue splits. TILT_CACHE supplies tilt and bridge.
DEST must be new. Its grid.csv counts changed per-bin dollar travel values
in binary64 and after casting each cell directly to binary32. Later rolling
feature sums and target construction are outside this preparation step.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import partial
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from typing import NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from src import archives, books  # noqa: E402
from src.quotes import features  # noqa: E402
from verify_reserve import records, require  # noqa: E402
from verify_tilt import EXCLUSIONS  # noqa: E402


RESULTS = ROOT / "results"
VENUE_SPLITS = ("train", "fit", "joint", "forward", "pilot", "reserve")
TILT_SPLITS = ("tilt", "bridge")


class Job(NamedTuple):
    cache: Path
    split: str
    coverage: dict
    digest: str


def jobs(cache, tilt_cache):
    """Visit the frozen calendars in manifest order, keeping every ok row."""
    for split in VENUE_SPLITS + TILT_SPLITS:
        later = split in TILT_SPLITS
        folder = RESULTS / ("tilt" if later else "venues")
        coverage = records(folder / f"coverage_{split}.csv")
        inputs = records(folder / f"inputs_{split}.csv")
        for pair, row, item in zip(archives.dates(split), coverage, inputs, strict=True):
            require(
                tuple(item) == ("venue", "date", "sha256")
                and pair == (row["venue"], row["date"]) == (item["venue"], item["date"]),
                f"{split} calendar or manifest mismatch",
            )
            digest, status = item["sha256"], row["status"]
            require((digest == "missing") == (status == "missing"), f"{pair} missing input")
            if status != "missing":
                require(re.fullmatch("[0-9a-f]{64}", digest), f"{pair} invalid digest")
            if status in ("ok", "coverage"):
                n = int(row["valid"])
                require(0 <= n <= 3600 and (n >= 3528) == (status == "ok"), f"{pair} coverage")
            else:
                require(status in EXCLUSIONS and not row["valid"], f"{pair} invalid exclusion")
            if status == "ok":
                yield Job(tilt_cache if later else cache, split, row, digest)


def _decode(path, venue, day, expected):
    # The manifest hashes uncompressed prefix bytes. Hash and decode the
    # same immutable local buffer, even if the cache file is later replaced.
    blob = path.read_bytes()
    digest = sha256()
    with gzip.open(BytesIO(blob), "rb") as rows:
        while chunk := rows.read(1 << 20):
            digest.update(chunk)
    require(digest.hexdigest() == expected, "archive digest mismatch")
    if venue == "binance":
        # loadtxt infers gzip from a path suffix only. Supply decoded rows.
        with gzip.open(BytesIO(blob), "rb") as rows:
            return books.decode(venue, rows)
    return books.decode(venue, BytesIO(blob), depth=200 if day >= "2025-08-21" else 500)


def _cache(path, digest):
    def unique(pairs):
        info = dict(pairs)
        require(len(info) == len(pairs), "duplicate cache metadata")
        return info

    with np.load(path, allow_pickle=False) as data:
        require(sorted(data.files) == ["grid", "info", "marks", "sha256"], "cache fields")
        grid, marks, info, key = (data[k] for k in ("grid", "marks", "info", "sha256"))
    require(
        grid.dtype == marks.dtype == np.float64
        and grid.shape == (archives.BINS, 7)
        and marks.shape == (archives.BINS, 4)
        and info.shape == key.shape == ()
        and info.dtype.kind == key.dtype.kind == "U",
        "cache schema",
    )
    require(str(key) == digest, "cache digest mismatch")
    return grid, marks, json.loads(str(info), object_pairs_hook=unique)


def cent_grid(times, book, day, grid, marks, clock):
    """Recompute travel only, using exact half-cent steps inside books.build."""
    prices = book[:, 1:3]
    cents = np.rint(prices * 100)
    require(
        np.all((cents > 0) & (cents < 2**51)) and np.array_equal(cents / 100, prices),
        "book prices do not round-trip in cents",
    )
    # The ask + bid in cents is the midpoint in half-cents. The final
    # record witnesses coverage and never enters the movement sum. All
    # increments are nonnegative integers, so this bound also holds for
    # each intermediate subtotal in every bin, regardless of summation order.
    midpoint = cents[:-1, 0] + cents[:-1, 1]
    movement = np.abs(np.diff(midpoint)).sum()
    require(movement < 2**52, "excessive half-cent travel")
    integer_book = book.copy()
    integer_book[:, 1:3] = cents
    rebuilt, delayed, stats = books.build(times, integer_book, day)
    require(stats == clock, "changed receipt statistics")
    require(2 * rebuilt[:, 6].sum() == movement, "lost half-cent movement")
    rebuilt[:, 1:3] /= 100
    delayed[:, 1:3] /= 100
    require(np.array_equal(grid[:, :6], rebuilt[:, :6]), "changed endpoints")
    require(np.array_equal(marks, delayed, equal_nan=True), "changed marks")
    corrected = grid.copy()
    corrected[:, 6] = rebuilt[:, 6] / 100
    return corrected


def _prepare(job, dest):
    row = job.coverage
    venue, day = row["venue"], row["date"]
    relative = Path("grids") / venue / f"{day}.npz"
    grid, marks, info = _cache(job.cache / relative, job.digest)
    path = archives.filename(job.cache, venue, day)
    times, book, meta = _decode(path, venue, day, job.digest)
    original, delayed, clock = books.build(times, book, day)
    # Also compare signed zeros and the sentinel NaNs in unavailable marks.
    require(grid.tobytes() == original.tobytes(), "unreproduced original grid")
    require(marks.tobytes() == delayed.tobytes(), "unreproduced original marks")
    valid = int(features(original)[-1][121:-1].sum())
    require(valid >= 0.98 * (len(grid) - 122), "original coverage failed")
    expected = dict(clock, **meta, valid=valid, status="ok", venue=venue, date=day)
    require(
        info == expected
        and all(type(info[k]) is type(v) for k, v in expected.items())
        and row == {k: str(v) for k, v in expected.items()},
        "source metadata or coverage mismatch",
    )
    corrected = cent_grid(times, book, day, grid, marks, clock)
    for basis, array in (("directions", grid), ("cents", corrected)):
        target = dest / basis / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            np.savez(
                out,
                grid=array,
                marks=marks,
                info=json.dumps(dict(info, feature_basis=basis)),
                sha256=job.digest,
            )
        # Require the on-disk intervention tag. Without it the historical
        # loader treats an otherwise well-formed file as a binary64 control.
        saved, delayed, applied = _cache(target, job.digest)
        require(
            applied == dict(info, feature_basis=basis)
            and saved.tobytes() == array.tobytes()
            and delayed.tobytes() == marks.tobytes(),
            "intervention grid did not round-trip",
        )
    before, after = grid[:, 6], corrected[:, 6]
    return dict(
        split=job.split,
        venue=venue,
        date=day,
        status="ok",
        sha256=job.digest,
        bins=len(grid),
        travel_changed_f64=int(np.count_nonzero(before != after)),
        travel_changed_f32=int(
            np.count_nonzero(before.astype(np.float32) != after.astype(np.float32))
        ),
    )


def prepare(job, dest):
    try:
        return _prepare(job, dest)
    except (OSError, ValueError, KeyError, ArithmeticError) as err:
        row = job.coverage
        raise ValueError(f"{job.split} {row['venue']} {row['date']} | {err}") from err


def destination(cache, tilt_cache, dest):
    require(not dest.exists() and not dest.is_symlink(), "destination must be new")
    dest = dest.resolve()
    bases = [RESULTS, RESULTS / "venues", RESULTS / "tilt", ROOT / "src", ROOT / "scripts"]
    for folder in (cache, tilt_cache):
        require(folder.is_dir(), f"missing input cache {folder}")
        bases.append(folder)
        for branch in ("grids", "archives"):
            bases.append(folder / branch)
            bases.extend(folder / branch / v for v in archives.VENUES)
    for path in bases:
        require(not dest.is_relative_to(path.resolve()), "destination overlaps inputs or results")
    return dest


def run(cache, tilt_cache, dest, workers):
    target = destination(cache, tilt_cache, dest)
    tasks = list(jobs(cache, tilt_cache))
    require(tasks, "no accepted inputs")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Publish only after every worker has reproduced the original session.
    with TemporaryDirectory(dir=target.parent, prefix=".cent-") as tmp:
        stage = Path(tmp) / "bundle"
        task = partial(prepare, dest=stage)
        if workers == 1:
            rows = list(map(task, tasks))
        else:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                rows = list(pool.map(task, tasks))
        with (stage / "grid.csv").open("x", encoding="ascii", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        require(not target.exists() and not target.is_symlink(), "destination appeared during run")
        stage.rename(target)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cache", "tilt_cache", "dest"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    args = parser.parse_args()
    rows = run(args.cache, args.tilt_cache, args.dest, args.workers)
    print(f"Reproduced {len(rows)} eligible sessions in both grid trees.")
    for key in ("travel_changed_f64", "travel_changed_f32"):
        print(key, sum(r[key] for r in rows))


if __name__ == "__main__":
    main()
