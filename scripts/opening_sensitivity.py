"""Post hoc Bybit opening sensitivity after FULL=1 bash tilt.sh.

Use a single snapshot 1–3 ms early as the midnight state. It counts as a
midnight update in the first half-second, with age measured from midnight.
All subsequent timestamps, FIFO order, eligibility and scoring stay fixed.
Only the 32 previously incomplete prefixes are decoded. The original 119
daily results are reused, so this comparison cannot revise the frozen gate.
Use the unchanged cache from the full replay. The forest hash identifies
the local model used here. The deposited results contain no separate model
digest to check it against.
"""

import argparse
from collections import Counter
import csv
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from statistics import fmean
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from src.archives import filename, midnight  # noqa: E402
from src.books import BadSession, build, decode  # noqa: E402
from src.quotes import features  # noqa: E402
from verify_reserve import read_json, records, require  # noqa: E402
from verify_tilt import DAMAGE, METRICS, POLICIES, RISKS, calendar, daily, summary  # noqa: E402


def panel(tilt):
    """Bind the candidate list and original estimates to the deposited calendar."""

    def archived(name):
        rows = list(records(tilt / name))
        require(rows == list(records(ROOT / "results/tilt" / name)), f"{name} changed")
        return rows

    manifest = archived("inputs_bridge.csv")
    coverage = archived("coverage_bridge.csv")
    days = calendar("bridge", coverage, manifest)
    exclusions = [x for x in archived("exclusions.csv") if x["split"] == "bridge"]
    rejected = [(r["date"], r["status"]) for r in coverage if r["status"] != "ok"]
    require([(x["date"], x["status"]) for x in exclusions] == rejected, "exclusion mismatch")
    openings = {x["date"]: int(x["offset_ms"]) for x in exclusions if x["status"] == "incomplete"}
    require(
        len(days) == 119 and Counter(openings.values()) == {-1: 10, -2: 21, -3: 1},
        "unexpected bridge population",
    )
    for x in exclusions:
        if x["date"] in openings:
            require(x["first_record"] == "snapshot", "unexpected opening")
        else:
            require(x["status"] == "coverage" and int(x["offset_ms"]) >= 0, "unexpected exclusion")
    rows = archived("bridge_days.csv")
    by = daily(days, rows)
    flags = summary("bridge", days, by, read_json(tilt / "bridge.json"))
    return days, by, flags, coverage, manifest, openings, list(rows[0])


def prepare_opening(path, day, expected_sha, offset):
    """Hash and decode the same immutable gzip bytes. Never rewrite the archive."""
    blob = path.read_bytes()
    with gzip.open(BytesIO(blob), "rb") as source:
        first = source.readline()
        digest = sha256(first)
        while block := source.read(1 << 20):
            digest.update(block)
    require(digest.hexdigest() == expected_sha, f"{day} input changed")
    record = json.loads(first)
    start = midnight(day)
    require(
        offset in (-3, -2, -1)
        and record["type"] == "snapshot"
        and type(record["ts"]) is int
        and record["ts"] == start + offset,
        f"{day} opening mismatch",
    )
    # All 32 prefixes precede the August depth change. The decoder checks
    # instrument, book levels and every delta's update ID in archive order.
    times, book, meta = decode("bybit", BytesIO(blob), depth=500)
    require(times[0] == record["ts"], f"{day} decoder mismatch")
    if np.any(times[1:] < start):
        raise BadSession("additional_pre_midnight_record")
    times[0] = start
    grid, marks, info = build(times, book, day)
    valid = int(features(grid)[-1][121:-1].sum())
    status = "ok" if valid >= 0.98 * (len(grid) - 122) else "coverage"
    info.update(meta, valid=valid, status=status)
    return grid, marks, info


def describe(days, by):
    """Equal weight per session. Pair policies within day before averaging."""
    if not days:
        return {"sessions": 0}
    means, breaches = {}, {}
    for p in POLICIES:
        rows = [by[d, p] for d in days]
        metrics = (*METRICS, "fraction") if p in POLICIES[-3:] else METRICS
        means[p] = {k: fmean(r[k] for r in rows) for k in metrics}
        breaches[p] = {k: sum(r[k] > 0.0001 for r in rows) for k in RISKS}

    def delta(a, b, key):
        return fmean(by[d, a][key] - by[d, b][key] for d in days)

    pairs = dict(
        extra_regret=delta("tilted", "guarded", "regret_9"),
        lower_tilted_loss=delta("guarded", "tilted", "r110"),
        shared_fraction_gain=delta("tilted", "separate", "fraction"),
    )
    for p in POLICIES[-3:]:
        pairs[p + "_regret_saved"] = delta("average", p, "regret_9")
        for k in DAMAGE:
            pairs[p + "_" + k] = delta(p, "average", k)
    return dict(sessions=len(days), means=means, breaches=breaches, paired_means=pairs)


def destination(out, *inputs):
    path = out.resolve()
    for source in (*inputs, ROOT / "results"):
        require(not path.is_relative_to(source.resolve()), "output overlaps an input")
    path.mkdir(parents=True, exist_ok=True)
    require(not any(path.iterdir()), "output must be empty")
    return path


def write_rows(path, fields, rows):
    with path.open("x", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(cache, venues, tilt, out):
    out = destination(out, cache, venues, tilt)
    days, by, flags, coverage, manifest, openings, fields = panel(tilt)
    fit = read_json(venues / "bybit-fit.json")
    require(fit == read_json(ROOT / "results/venues/bybit-fit.json"), "Bybit fit changed")
    weight = np.asarray(fit["weights"]["average"])
    forest = cache / "bybit-forest.npz"
    forest_sha = sha256(forest.read_bytes()).hexdigest()

    from scripts.tilt_study import one_day
    from src.venues import calibrated

    added, rows, ledger = [], [], []
    model, coef, offset = calibrated(cache, "bybit")
    with model, TemporaryDirectory(dir=out) as scratch:
        folder = Path(scratch) / "grids/bybit"
        folder.mkdir(parents=True)
        for original, source in zip(coverage, manifest, strict=True):
            day = original["date"]
            info = original
            group = "retained" if day in days else "excluded"
            if day in openings:
                try:
                    grid, marks, info = prepare_opening(
                        filename(cache, "bybit", day), day, source["sha256"], openings[day]
                    )
                except BadSession as exc:
                    info = {"status": str(exc)}
                if info["status"] == "ok":
                    np.savez(folder / (day + ".npz"), grid=grid, marks=marks, info=json.dumps(info))
                    extra, _, _, _ = one_day(Path(scratch), model, coef, offset, day, weight, False)
                    rows.extend(extra)
                    added.append(day)
                    group = "added"
                print(day, info["status"], flush=True)
            ledger.append(
                dict(
                    date=day,
                    original_status=original["status"],
                    offset_ms=openings.get(day, original["first_ms"]),
                    group=group,
                    status=info["status"],
                    valid=info.get("valid", ""),
                    max_gap_ms=info.get("max_gap_ms", ""),
                    replayed=int(day in openings),
                    source_sha256=source["sha256"],
                )
            )
    by.update(daily(added, rows))
    original = describe(days, by)
    expanded = describe(sorted(days + added), by)
    change = {k: v - original["paired_means"][k] for k, v in expanded["paired_means"].items()}
    report = dict(
        analysis="Post hoc midnight initialization. Descriptive only. Frozen decision unchanged.",
        scheduled=len(ledger),
        replayed=len(openings),
        forest_sha256=forest_sha,
        frozen_minimum_sessions=120,
        frozen_checks=flags,
        original=original,
        added=describe(added, by),
        expanded=expanded,
        expanded_minus_original_paired_means=change,
        excluded={r["date"]: r["status"] for r in ledger if r["group"] == "excluded"},
    )
    write_rows(out / "calendar.csv", list(ledger[0]), ledger)
    write_rows(out / "additional_days.csv", fields, rows)
    (out / "summary.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "venues", "tilt", "new_out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = run(args.cache, args.venues, args.tilt, args.new_out)
    print("Post hoc sessions", result["expanded"]["sessions"], "of", result["scheduled"])
