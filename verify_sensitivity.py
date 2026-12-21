"""Reconcile both midpoint replays against the original daily statements.

Run midpoint.sh to regenerate the resampling intervals, or FULL=1 to
reconstruct prices and retrain. This audit needs no installed packages.
"""

import argparse
from collections import Counter
from hashlib import sha256
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory

import verify_midpoint as m
import verify_placement as p
import verify_reserve as r
import verify_tilt as t
import verify_venues as v
from scripts.cent_archive import BASES, restore
from verify_reserve import require, records, read_json

GRID_FIELDS = "split venue date status sha256 bins travel_changed_f64 travel_changed_f32".split()
TRAIN_ROWS = {"binance": 107901, "bybit": 107850}
GUARD_FLAGS = ("material", "all_damage_caps", "uniform_cap")


def grids(root):
    """Every independently usable venue-day, including unpaired joint dates."""
    grid = m.read(root / "midpoint/grid.csv", GRID_FIELDS)
    totals = Counter()
    for split in m.PANEL:
        old = root / ("tilt" if split in t.CALENDARS else "venues")
        coverage = records(old / f"coverage_{split}.csv")
        inputs = records(old / f"inputs_{split}.csv")
        for cover, item in zip(coverage, inputs, strict=True):
            if cover["status"] != "ok":
                continue
            row = next(grid, None)
            require(
                row and row["split"] == split and row["bins"] == "3722" and row["status"] == "ok",
                "missing or unordered grid",
            )
            require(
                all(row[k] == item[k] == cover[k] for k in ("date", "venue"))
                and row["sha256"] == item["sha256"],
                "wrong grid identity",
            )
            n64, n32 = (m.integer(row["travel_changed_" + unit]) for unit in ("f64", "f32"))
            require(n32 <= n64 <= 3722, "invalid travel count")
            totals.update(days=1, f64=n64, f32=n32)
    require(next(grid, None) is None, "trailing grid records")
    require(totals=={"days":1514,"f64":887160,"f32":2}, "changed travel audit")
    require(sha256((root/"midpoint/grid.csv").read_bytes()).hexdigest()==
            "6ff98b9607be2345afffd57f642f5fcc9a35d66d56a319018e3baeabd77f0ec4",
            "changed grid assignments")
    return totals


def check_fit(name, fit):
    """Check archived sample counts, classifier agreement and policy weights."""
    require(
        fit["venue"] == name
        and type(fit["train_rows"]) is int
        and fit["train_rows"] == TRAIN_ROWS[name]
        and type(fit["fit_dates"]) is int
        and fit["fit_dates"] == 31,
        f"{name} training calendar",
    )
    err = fit["max_abs_difference"]
    require(type(err) in (int, float) and 0 <= err < 1e-10, f"{name} classifier agreement")
    weights = fit["weights"]
    require(
        isinstance(weights, dict) and set(weights) == {"average", "guard", "envelope"},
        f"{name} fitted policies",
    )
    for policy, ages in weights.items():
        require(isinstance(ages, list) and len(ages) == 4, f"{name} {policy} ages")
        for w in ages:
            require(
                isinstance(w, list)
                and len(w) == 3
                and all(type(x) in (int, float) and 0 <= x <= 1 + 1e-12 for x in w)
                and abs(fsum(w) - 1) <= 1e-12,
                f"{name} {policy} simplex",
            )


def changes(original, folder, split):
    """Count altered venue-days in the same analysis population for both bases."""
    if split in ("joint", "forward"):
        file = f"venues/daily_{split}.csv"
    elif split in ("pilot", "reserve"):
        file = f"reserve/{split}_days.csv"
    else:
        file = f"tilt/{split}_days.csv"
    altered = set()
    for old, new in zip(records(original / file), records(folder / file), strict=True):
        require(
            old.keys() == new.keys()
            and all(old.get(k) == new.get(k) for k in ("venue", "date", "policy")),
            "misaligned intervention",
        )
        if old != new:
            altered.add((new.get("venue", "bybit"), new["date"]))
    if split == "joint":
        paired = set(v.coverage(original / "venues", split)[1])
        altered = {(ex, day) for ex, day in altered if day in paired}
    return altered


def tape_counts(days, original, replay, by, basis):
    """Check both the unordered loss distribution and order-sensitive diagnostics."""
    counts = {}
    for name, before, after in zip(p.POLICIES, original, replay, strict=True):
        unequal = retained = 0
        for day, x, y in zip(days, before, after, strict=True):
            row = by[day, name]
            label = f"{basis} {day} {name}"
            p.check_caps(y, p.rank(y), row, label)
            p.check_chronology(y, row, label)
            unequal += sum(a != b for a, b in zip(x, y, strict=True))
            retained += int(x == y)
        if basis == "directions":
            require(unequal == 0, "signs changed an unaffected placement tape")
        counts[name] = dict(equal_days=retained, changed_starts=unequal)
    return counts


def decisions(folder):
    """Read the archived gates independently of their expected direction."""
    venue = read_json(folder / "venues/summary.json")
    guard = read_json(folder / "reserve/reserve.json")
    flags = {k: venue[k] for k in ("supports_regret", "clears_deployment")}
    for split in ("joint", "forward"):
        panel = venue[split]
        flags.update({f"{split}.{k}": panel[k] for k in ("material", "economic")})
        flags.update({f"{split}.{k}": panel["passed"][k] for k in v.LIMITS})
    flags.update({f"guarded.{k}": guard[k] for k in GUARD_FLAGS})
    for split in t.CALENDARS:
        checks = read_json(folder / f"tilt/{split}.json")["checks"]
        flags.update({f"{split}.{k}": value for k, value in checks.items()})
    require(all(type(x) is bool for x in flags.values()), "nonboolean decision flag")
    return flags


def decision_changes(original, replay):
    require(original.keys() == replay.keys(), "decision set changed")
    return {k: (x, replay[k]) for k, x in original.items() if x != replay[k]}


def audit_price(root, trial, basis, index, misses):
    venue = trial / "venues"
    report = read_json(venue / "summary.json")
    panels = {}
    changed = {}
    for split in ("joint", "forward", "pilot", "reserve", "tilt", "bridge"):
        altered = changes(root, trial, split)
        if basis == "directions":
            possible = {(ex, day) for panel, ex, day, _ in m.CASES if panel == split}
            require(altered <= possible, f"unexpected repricing on {split}")
        changed[split] = len(altered)
    for name in v.VENUES:
        check_fit(name, read_json(venue / f"{name}-fit.json"))
        if basis == "directions":
            a, b = index[f"venues/{name}-fit.json"]
            require(a == b, "direction control changed the fit")
    for split in ("joint", "forward"):
        eligible, days = v.coverage(root / "venues", split)
        sources = v.sessions(venue, split, eligible, misses)
        groups = {"forward": ("bybit",)}
        if split == "joint":
            groups = {"joint": v.VENUES, "binance": ("binance",), "bybit": ("bybit",)}
        for name, members in groups.items():
            panels[name] = v.panel(venue, name, members, days, sources, report[name])
    supported = all(panels[s]["material"] for s in ("joint", "forward")) and all(
        panels[name]["mean"] > 0 for name in v.VENUES
    )
    deploy = supported and all(not panels[s]["failed"] for s in ("joint", "forward"))
    require(
        report["supports_regret"] is supported and report["clears_deployment"] is deploy,
        "envelope decision",
    )
    guard = read_json(trial / "reserve/reserve.json")
    r.summary(guard, r.daily(trial / "reserve"))
    curves = {}
    for split in t.CALENDARS:
        days, _ = p.inputs(root / "tilt", split)
        by = t.daily(days, list(records(trial / f"tilt/{split}_days.csv")))
        record = read_json(trial / f"tilt/{split}.json")
        flags = t.summary(split, days, by, record)
        original = p.tapes(root / f"placement/{split}.npz", days)
        replay = p.tapes(trial / f"placement/{split}.npz", days)
        counts = tape_counts(days, original, replay, by, basis)
        curves[split] = dict(
            checks=flags, guarded_101=record["breaches"]["guarded"]["r101"], counts=counts
        )
    return dict(
        changed=changed,
        panels=panels,
        deploy=deploy,
        guard_relative=guard["relative"],
        guard_flags=[guard[k] for k in GUARD_FLAGS],
        curves=curves,
        decision_changes=decision_changes(decisions(root), decisions(trial)),
    )


def verify(root=p.ROOT):
    root = Path(root)
    v.frozen(root / "venues")
    m.verify(root)
    totals = grids(root)
    misses = v.timing(root / "venues")
    report = {}
    with TemporaryDirectory() as temp:
        for basis in BASES:
            folder = Path(temp) / basis
            index = restore(root, root / "midpoint" / (basis + ".zip"), basis, folder)
            report[basis] = audit_price(root, folder, basis, index, misses)
    return totals, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=p.ROOT)
    totals, results = verify(parser.parse_args().root)
    print(
        f"{totals['days']:,} grid sessions, {totals['f64']:,} travel changes "
        f"({totals['f32']:,} after per-bin float32 cast)."
    )
    for name, summary in results.items():
        print(name, "changed venue-days on retained dates", summary["changed"])
        for split in ("joint", "forward"):
            row = summary["panels"][split]
            print(f"  {split} Envelope gain {row['fraction']:.8%}, failed {row['failed']}")
        print(
            f"  Guarded gain {summary['guard_relative']:.8%}, "
            f"benefit/damage/uniform {summary['guard_flags']}"
        )
        for split, row in summary["curves"].items():
            print(
                " ", split, "Guarded at 1.01", row["guarded_101"], "Tilted", row["checks"], row["counts"]
            )
        if summary["decision_changes"]:
            for key, (old, new) in summary["decision_changes"].items():
                print(f"  {key} changed from {old} to {new}.")
        else:
            print("  All compared decision flags match the original reports.")
    print("Use midpoint.sh to resample both interventions.")


if __name__ == "__main__":
    main()
