"""Build the two-window offline marginal-sensitivity exhibit from archived losses."""

import argparse
import csv
from datetime import date
from html import escape
import json
from math import fsum, isclose, isfinite
from pathlib import Path
from statistics import fmean

N, K, GAP = 3597, 9, 5
KEEP, COPIES, SHIFTS = 3270, 3, 1090
LIMIT, MATERIAL = 0.0001, 0.005
CAPS = (100, 101, 105, 110, 125, 200)
COLUMNS = tuple(f"r{k}" for k in CAPS)
POLICIES = ("guarded", "tilted")
WINDOWS = {
    "tilt": ("Primary", "2026-10-01", "2026-12-15", 60),
    "bridge": ("Transfer", "2025-04-01", "2025-08-31", 120),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def close(a, b):
    return isclose(a, b, rel_tol=1e-11, abs_tol=1e-12)


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def risk(descending, cap):
    whole, rest = divmod(100 * len(descending), cap)
    extra = rest * descending[whole] if rest else 0.0
    return (cap * fsum(descending[:whole]) + extra) / (100 * len(descending))


def starts(kept, shift):
    """The chronological retained ranks have three tickets each."""
    require(len(kept) == KEEP and 0 <= shift < SHIFTS, "invalid schedule request")
    return [kept[(shift + j * SHIFTS) // COPIES] for j in range(K)]


def law(values, recorded):
    require(len(values) == N and all(map(isfinite, values)), "invalid start loss series")
    # Stable descending order agrees with the study's tie rule. Restore time
    # order after choosing the support, before systematic sampling.
    order = sorted(range(N), key=values.__getitem__, reverse=True)
    desc = [values[j] for j in order]
    for cap in CAPS:
        require(close(risk(desc, cap), recorded[f"r{cap}"]), f"wrong risk at {cap}")
    kept = sorted(order[:KEEP])
    hits = [0] * N
    means = []
    for shift in range(SHIFTS):
        ids = starts(kept, shift)
        require(all(b - a >= GAP for a, b in zip(ids, ids[1:])), "invalid stall separation")
        for i in ids:
            hits[i] += 1
        means.append(fmean(values[i] for i in ids))
    require(
        [hits[j] for j in order] == [COPIES] * KEEP + [0] * (N - KEEP), "incorrect inclusion count"
    )
    require(close(fmean(means), recorded["r110"]), "attainment failed")
    return dict(
        kept=kept,
        values=values,
        expected=recorded["r110"],
        uniform=recorded["r100"],
        above=sum(x > LIMIT for x in means),
        low=means.index(min(means)),
        high=means.index(max(means)),
    )


def panel(folder, split):
    summary = json.loads((folder / f"{split}.json").read_bytes())
    name, first, last, minimum = WINDOWS[split]
    require(summary["split"] == split, "wrong study window")
    days = [r["date"] for r in rows(folder / f"coverage_{split}.csv") if r["status"] == "ok"]
    scheduled = (date.fromisoformat(last) - date.fromisoformat(first)).days + 1
    require(
        len(days) == summary["sessions"] > 0
        and days == sorted(set(days))
        and all(first <= date.fromisoformat(d).isoformat() <= last for d in days),
        "invalid calendar",
    )
    daily = {d: {} for d in days}
    for row in rows(folder / f"{split}_days.csv"):
        d, p = row.pop("date"), row.pop("policy")
        require(d in daily and p in summary["means"] and p not in daily[d], "unexpected policy day")
        scores = {k: float(v) for k, v in row.items() if v}
        require(all(map(isfinite, scores.values())), "nonfinite daily score")
        require(
            all(scores[a] <= scores[b] + 1e-12 for a, b in zip(COLUMNS, COLUMNS[1:])),
            "risk falls with a looser cap",
        )
        daily[d][p] = scores
    for day in daily.values():
        require(day.keys() == summary["means"].keys(), "incomplete policy pairing")

    stats = {}
    for p in POLICIES:
        records = [daily[d][p] for d in days]
        means = summary["means"][p]
        for key, reported in means.items():
            require(close(fmean(r[key] for r in records), reported), f"mean mismatch {p} {key}")
        breach = summary["breaches"][p]
        for key in (*COLUMNS, "max_prefix"):
            require(
                sum(r[key] > LIMIT for r in records) == breach[key], f"breach mismatch {p} {key}"
            )
        stats[p] = dict(
            daily=[[r[key] for key in COLUMNS] for r in records],
            failed=[breach[k] for k in COLUMNS],
            means=[means[k] for k in COLUMNS],
            fraction=means["fraction"],
            regret=means["regret_9"],
            worst=means["worst9"],
        )

    def paired(key, a, b, metric):
        delta = fmean(row[a][metric] - row[b][metric] for row in daily.values())
        entry = summary["paired"][key]
        require(close(delta, entry["mean"]) and entry["lo14"] <= entry["hi14"], f"contrast {key}")
        return dict(mean=entry["mean"], lo=entry["lo14"], hi=entry["hi14"])

    saved = {p: paired(p + "_regret_saved", "average", p, "regret_9") for p in POLICIES}
    extra = paired("extra_regret", "tilted", "guarded", "regret_9")
    damage = [paired(f"tilted_damage_{k}", "tilted", "average", f"damage_{k}") for k in (1, 9, 45)]
    decision = summary["checks"]
    check = dict(
        coverage=len(days) >= minimum,
        original_fragile=5 * summary["breaches"]["guarded"]["r110"] >= len(days),
        protection=summary["breaches"]["tilted"]["max_prefix"] == 0,
        regret=(
            saved["tilted"]["lo"] > MATERIAL if split == "tilt" else saved["tilted"]["mean"] > 0
        ),
        damage=all(x["hi"] <= 0.0005 for x in damage),
    )
    require(check == decision, "decision mismatch")
    mid = days[len(days) // 2]
    traces = {p: [] for p in POLICIES}
    for i, r in enumerate(rows(folder / f"{split}_paths.csv")):
        require(r["date"] == mid and int(r["origin"]) == i, "middle-date path ordering")
        for p in POLICIES:
            traces[p].append(float(r[p]))
    paths = {p: law(traces[p], daily[mid][p]) for p in POLICIES}
    return dict(
        name=name,
        dates=days,
        scheduled=scheduled,
        minimum=minimum,
        mid=mid,
        stats=stats,
        saved=saved,
        extra=extra,
        damage=damage,
        checks=decision,
        paths=paths,
    )


def dataset(folder):
    return dict(
        n=N,
        k=K,
        gap=GAP,
        keep=KEEP,
        copies=COPIES,
        shifts=SHIFTS,
        limit=LIMIT,
        material=MATERIAL,
        caps=list(CAPS),
        panels={key: panel(folder, key) for key in WINDOWS},
    )


def figure(data):
    """Combine the six full-session breach counts with paired regret intervals."""
    ink, green, red, grey, rule = "#102e30", "#006d60", "#a33d24", "#496463", "#c4d4cd"
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="526" '
        'viewBox="0 0 1080 526" role="img" aria-labelledby="title desc">',
        '<title id="title">Which nine stalls count?</title>',
        '<desc id="desc">Dates above the expected loss limit under six inclusion caps, '
        "beside the nine-stall regret saved by each policy against Average.</desc>",
        '<rect width="1080" height="526" fill="#fbfbf6"/>',
        '<g font-family="Arial,Helvetica,sans-serif">',
    ]

    def label(x, y, s, size=16, c=ink, bold=False, anchor="start"):
        lines.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{c}" '
            f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">{escape(s)}</text>'
        )

    def line(x, y, x1, y1, color=rule, weight=1, dash=False):
        pattern = ' stroke-dasharray="6 5"' if dash else ""
        lines.append(
            f'<path d="M{x} {y}L{x1} {y1}" stroke="{color}" stroke-width="{weight}"{pattern}/>'
        )

    label(
        28, 32, "BYBIT BTCUSDT    /    NINE STALLS    /    PLACEMENT SENSITIVITY", 15, green, True
    )
    label(28, 77, "What if a start can be 10% more likely?", 35, ink, True)
    label(
        28,
        110,
        "The worst 1.10× distribution drops the 327 most favorable starts and gives equal inclusion to the other 3,270.",
        18,
        grey,
    )
    line(28, 132, 1052, 132)
    line(608, 151, 608, 456)
    label(28, 168, "Dates over the loss limit", 23, ink, True)
    label(28, 195, "Worst expected excess above 0.0001 at each cap", 16, grey)
    label(637, 168, "Regret saved against Average", 23, ink, True)
    label(637, 195, "Mean and 95% interval in half-Brier per miss", 16, grey)
    xs = [162 + 76 * j for j in range(len(CAPS))]
    for x, cap in zip(xs, CAPS):
        if cap == 110:
            lines.append(
                f'<rect x="{x - 36}" y="207" width="72" height="246" rx="4" fill="none" stroke="{ink}" stroke-width="2"/>'
            )
        label(x, 230, f"{cap / 100:.2f}×", 16, ink if cap == 110 else grey, True, "middle")

    panels = list(data["panels"].values())
    values = [e for p in panels for e in p["saved"].values()]
    low = min(0, min(v["lo"] for v in values))
    high = max(MATERIAL, max(v["hi"] for v in values)) * 1.08

    def place(v):
        return round(646 + (v - low) / (high - low) * 303, 2)

    line(place(0), 242, place(0), 344)
    line(place(0), 380, place(0), 452)
    line(place(MATERIAL), 242, place(MATERIAL), 344, red, 2, True)
    label(place(0), 230, "0", 15, grey, False, "middle")
    label(place(MATERIAL), 230, "0.005", 16, red, True, "middle")
    for j, panel_data in enumerate(panels):
        y = 261 + 109 * j
        when = "Oct–Dec 2026" if j == 0 else "Apr–Aug 2025"
        retained = len(panel_data["dates"])
        coverage = f"{retained}/{panel_data['scheduled']} dates"
        label(28, y, panel_data["name"] + " / " + when + " / " + coverage, 16, grey, True)
        if not panel_data["checks"]["coverage"]:
            label(637, y, f"Below {panel_data['minimum']} dates · descriptive only", 16, red, True)
        for r, p in enumerate(POLICIES):
            baseline = y + 36 + r * 38
            label(28, baseline, p.title(), 17, ink, True)
            for x, failed in zip(xs, panel_data["stats"][p]["failed"]):
                bg = "#f4dfd4" if failed else "#dcece4"
                lines.append(
                    f'<rect x="{x - 32}" y="{baseline - 23}" width="64" height="31" rx="2" fill="{bg}"/>'
                )
                label(x, baseline, str(failed), 18, red if failed else green, True, "middle")
            v = panel_data["saved"][p]
            a, b, m = map(place, (v["lo"], v["hi"], v["mean"]))
            shade = ink if p == "guarded" else green
            dy = baseline - 7
            line(a, dy, b, dy, shade, 3)
            for side in (a, b):
                line(side, dy - 6, side, dy + 6, shade, 2)
            lines.append(f'<circle cx="{m}" cy="{dy}" r="6.5" fill="{shade}"/>')
            label(1051, baseline, f"{v['mean']:+.6f}".replace("-", "−"), 17, shade, True, "end")
    line(28, 466, 1052, 466)
    label(
        28,
        490,
        "The 1.10× guarantee covers the expected loss of a distribution over legal schedules. Individual shifts can exceed the limit.",
        16,
        grey,
    )
    label(
        28,
        513,
        "Regret intervals use 14-day blocks. The primary lower endpoint must exceed 0.005. Transfer requires a positive mean.",
        16,
        grey,
    )
    return "\n".join([*lines, "</g></svg>", ""])


def build(folder, dest):
    data = dataset(folder)
    template = Path(__file__).with_name("tilt.html").read_text(encoding="utf-8")
    require(template.count("__TILT__") == 1, "expected a single data slot")
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    dest.write_text(template.replace("__TILT__", payload), encoding="utf-8", newline="\n")
    (folder / "figure.svg").write_text(figure(data), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    build(args.folder, args.dest)
