"""Check the archived opening diagnostic with Python 3.10+ and no site packages.

The calendar and per-day losses are evidence here. Only source replay can verify
the raw timestamps, gap measurements, fitted forest and forecast calculations.
"""

import argparse
from collections import Counter
import csv
from math import isclose
from pathlib import Path
import re
from statistics import fmean

from verify_placement import ROOT, compare
from verify_reserve import read_json, records, require
from verify_tilt import CALENDARS, DAMAGE, METRICS, POLICIES, RISKS, calendar, daily, summary

# Recorded exceptions to the single-snapshot rule. An independent source replay
# is needed to establish that additional pre-midnight events actually occurred.
MULTIPLE = {"2025-04-27", "2025-05-03", "2025-05-14", "2025-05-20", "2025-05-21"}
COLUMNS = (
    "date",
    "original_status",
    "offset_ms",
    "group",
    "status",
    "valid",
    "max_gap_ms",
    "replayed",
    "source_sha256",
)


def partition(source, ledger):
    coverage = list(records(source / "coverage_bridge.csv"))
    manifest = list(records(source / "inputs_bridge.csv"))
    kept = calendar("bridge", coverage, manifest)
    # All 76 forward dates qualified. Every exclusion belongs to the
    # earlier window, including two files with nonnegative opening times.
    excluded = list(records(source / "exclusions.csv"))
    omitted = [r for r in coverage if r["status"] != "ok"]
    require(len(excluded) == len(omitted), "original exclusions")
    for row, old in zip(excluded, omitted, strict=True):
        require(
            row["split"] == "bridge"
            and row["first_record"] == "snapshot"
            and all(row[k] == old[k] for k in ("date", "status", "max_gap_ms", "valid"))
            and (old["status"] == "incomplete" or row["offset_ms"] == old["first_ms"]),
            f"{old['date']} original exclusion",
        )
    offsets = {r["date"]: r["offset_ms"] for r in excluded if r["status"] == "incomplete"}
    require(
        len(kept) == 119
        and MULTIPLE <= offsets.keys()
        and Counter(offsets.values()) == {"-1": 10, "-2": 21, "-3": 1},
        "original opening population",
    )
    require(len(ledger) == len(coverage), "calendar length")
    added, rejected = [], {}
    for old, ref, row in zip(coverage, manifest, ledger, strict=True):
        d, state = old["date"], old["status"]
        replay = d in offsets
        require(
            tuple(row) == COLUMNS
            and row["date"] == d
            and row["original_status"] == state
            and row["offset_ms"] == offsets.get(d, old["first_ms"])
            and row["source_sha256"] == ref["sha256"]
            and row["replayed"] == str(int(replay)),
            f"{d} ledger identity",
        )
        group = "retained" if state == "ok" else "excluded"
        valid, gap = old["valid"], old["max_gap_ms"]
        if d in MULTIPLE:
            state, valid, gap = "additional_pre_midnight_record", "", ""
        elif replay:
            # Initializing at midnight with every gap <= 30 s implies full validity.
            group, state, valid, gap = "added", "ok", "3600", row["max_gap_ms"]
            require(0 < int(gap) <= 30000, f"{d} replay gap")
            added.append(d)
        elif state != "ok":
            require(state == "coverage", f"{d} unexpected original exclusion")
        require(
            (row["group"], row["status"], row["valid"], row["max_gap_ms"])
            == (group, state, valid, gap),
            f"{d} ledger outcome",
        )
        if group == "excluded":
            rejected[d] = state
    require(len(added) == 27 and len(rejected) == 7, "expanded coverage")
    return kept, added, rejected


def estimates(days, by):
    """Rebuild every policy statistic and every within-day signed difference."""
    means, breaches = {}, {}
    contrasts = {
        "extra_regret": ("tilted", "guarded", "regret_9"),
        "lower_tilted_loss": ("guarded", "tilted", "r110"),
        "shared_fraction_gain": ("tilted", "separate", "fraction"),
    }
    for p in POLICIES:
        keys = list(METRICS)
        if p in ("guarded", "separate", "tilted"):
            keys.append("fraction")
            contrasts[p + "_regret_saved"] = "average", p, "regret_9"
            for k in DAMAGE:
                contrasts[p + "_" + k] = p, "average", k
        means[p] = {k: fmean(by[d, p][k] for d in days) for k in keys}
        breaches[p] = {k: sum(by[d, p][k] > 1e-4 for d in days) for k in RISKS}
    paired = {
        name: fmean(by[d, a][k] - by[d, b][k] for d in days)
        for name, (a, b, k) in contrasts.items()
    }
    return dict(sessions=len(days), means=means, breaches=breaches, paired_means=paired)


def verify(root=ROOT):
    source, folder = Path(root) / "tilt", Path(root) / "opening"
    kept, added, rejected = partition(source, list(records(folder / "calendar.csv")))
    by = daily(kept, list(records(source / "bridge_days.csv")))
    flags = summary("bridge", kept, by, read_json(source / "bridge.json"))
    require(flags["coverage"] is False, "original coverage must still fail")
    by.update(daily(added, list(records(folder / "additional_days.csv"))))
    old = estimates(kept, by)
    extra = estimates(added, by)
    expanded = estimates(sorted(kept + added), by)
    change = {}
    for k, base in old["paired_means"].items():
        change[k] = expanded["paired_means"][k] - base
        mix = (extra["paired_means"][k] - base) * len(added) / expanded["sessions"]
        require(isclose(change[k], mix, rel_tol=0, abs_tol=1e-15), f"{k} composition identity")

    report = read_json(folder / "summary.json")
    # There is no independent frozen forest digest in the original study.
    digest = report["forest_sha256"]
    require(re.fullmatch("[0-9a-f]{64}", digest), "malformed forest digest")
    _, scheduled, minimum = CALENDARS["bridge"]
    expected = dict(
        analysis="Post hoc midnight initialization. Descriptive only. Frozen decision unchanged.",
        scheduled=scheduled,
        replayed=len(added) + len(MULTIPLE),
        forest_sha256=digest,
        frozen_minimum_sessions=minimum,
        frozen_checks=flags,
        original=old,
        added=extra,
        expanded=expanded,
        expanded_minus_original_paired_means=change,
        excluded=rejected,
    )
    compare(report, expected, "opening")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="?", type=Path, default=ROOT)
    try:
        report = verify(parser.parse_args().results)
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, csv.Error) as exc:
        parser.exit(1, f"Opening verification failed: {exc}\n")
    print("Original coverage failed at 119 dates against a minimum of 120.")
    print("32 early openings checked, 27 added. The exploratory panel covers 146 of 153 dates.")
    for key in ("original", "added", "expanded"):
        panel = report[key]
        n = panel["sessions"]
        bad = panel["breaches"]["guarded"]["r110"]
        saved = panel["paired_means"]["tilted_regret_saved"]
        print(
            f"{key:8}  Guarded over limit at 1.10x on {bad}/{n}. Tilted regret saved {saved:+.8f}"
        )
    print("Daily records reconciled. Raw timestamps and model identity require separate checks.")


if __name__ == "__main__":
    main()
