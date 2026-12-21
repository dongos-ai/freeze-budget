"""Offline checks of the two tilt panels with Python 3.10+ and no site packages.

The daily records determine point estimates, deletion diagnostics and breach
counts. Interval endpoints are checked for consistency and used in the decision
rules. Run tilt.sh to regenerate the block resamples. Only the midpoint Tilted
receipt in each split permits exact replay of selected integer levels here.
FULL=1 bash tilt.sh reconstructs source data and all six sets of cuts per split.
"""

import argparse
from bisect import bisect_right, insort
from datetime import date, timedelta
from itertools import product
from math import fsum, isclose, isfinite
from pathlib import Path
from statistics import fmean, median

from verify_reserve import number, read_json, records, require

ROOT = Path(__file__).resolve().parent
M = 16384
Q = 10**7
D = Q * M
S = 8 * D * D
B = 99 * (S // 1_000_000)
POLICIES = ("average", "proposal", "fixed", "guarded", "separate", "tilted")
COLUMNS = ("r100", "r101", "r105", "r110", "r125", "r200")
RATIOS = ((1, 1), (101, 100), (21, 20), (11, 10), (5, 4), (2, 1))
CALENDARS = {"tilt": (date(2026, 10, 1), 76, 60), "bridge": (date(2025, 4, 1), 153, 120)}
RISKS = (*COLUMNS, "max_prefix")
DAMAGE = ("damage_1", "damage_9", "damage_45")
METRICS = (*RISKS, "worst9", "regret_9", *DAMAGE)
N = 3597
ROUNDING = 3.0001e-7
EXCLUSIONS = {
    "missing",
    "invalid_level",
    "empty_book",
    "identity",
    "sequence_gap",
    "format",
    "incomplete",
    "invalid_top",
    "clock",
    "coverage",
}


def close(a, b):
    return isclose(number(a), number(b), rel_tol=1e-12, abs_tol=1e-14)


def charges(base, proposal, k):
    """Direct before/after distances to each class, without the native expansion."""

    def cost(a, b, c):
        return sum(
            (x * M + (y - x) * k - (D if j == c else 0)) ** 2 - (x * M - (D if j == c else 0)) ** 2
            for j, (x, y) in enumerate(zip(a, b, strict=True))
        )

    return [[cost(a, b, c) for c in range(3)] for a, b in zip(base, proposal, strict=True)]


def score_at(rows, labels, start):
    return sum(row[labels[start + h]] for h, row in enumerate(rows))


def indices(n):
    return sorted(
        i
        for i in {0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 20, 21, 22, 23, 120, n // 2, n - 2, n - 1}
        if 0 <= i < n
    )


def worst(start, prior, current, known, shared=True):
    """Exhaust the current one-to-five unknown labels, including the final label.

    Older scores are sorted exactly once. This checker computes the full
    sorted tail of the unresolved scores for each completion, directly.
    """
    require(len(known) == max(0, start - 1), "future labels supplied to the checker")
    require(len(prior) == start, "wrong number of previous starts")
    split = max(0, start - 4)
    settled = sorted(
        (max(-10 * B, score_at(prior[j], known, j)) for j in range(split)), reverse=True
    )
    pending = prior[split:] + [current]
    u, v = divmod(10 * (start + 1), 11)
    # Everything beyond rank u+1 is irrelevant even if all pending values are small.
    # Python integers and an explicit sort remove the need for a native order statistic.
    prefix = max(0, u - len(pending))
    constant = 11 * sum(settled[:prefix])
    fringe = settled[prefix : u + 1]
    largest = None
    for future in product(range(3), repeat=(start + 4 - len(known) if shared else 0)):
        values = fringe.copy()
        for j, rows in enumerate(pending, split):
            charge = 0
            for h, per_class in enumerate(rows):
                pos = j + h
                if pos < len(known):
                    charge += per_class[known[pos]]
                elif shared:
                    charge += per_class[future[pos - len(known)]]
                else:
                    charge += max(per_class)
            values.append(max(-10 * B, charge))
        values.sort(reverse=True)
        cut = u - prefix
        risk = constant + 11 * sum(values[:cut]) + (v * values[cut] if v else 0)
        largest = risk if largest is None else max(risk, largest)
    return largest


def replay(cert, points=None, shared=True):
    base, target = cert["base"], cert["target"]
    y, steps = cert["labels"], cert["levels"]
    n = len(steps)
    require(0 < n == len(base) == len(target) and len(y) == n + 3, "malformed horizon")
    require(all(type(x) is int and 0 <= x < 3 for x in y), "label out of range")
    require(all(type(k) is int and 0 <= k <= M for k in steps), "invalid interpolation")
    for forecast in (base, target):
        for row in forecast:
            require(
                len(row) == 4
                and all(
                    len(v) == 3 and sum(v) == Q and all(type(a) is int and a >= 0 for a in v)
                    for v in row
                ),
                "invalid probability ticks",
            )
    rows = [charges(a, b, k) for a, b, k in zip(base, target, steps, strict=True)]
    selected = indices(n) if points is None else list(points)
    require(
        bool(selected)
        and selected == sorted(set(selected))
        and selected[0] >= 0
        and selected[-1] < n,
        "invalid verification cuts",
    )
    checks = []
    for i in selected:
        known = y[: max(0, i - 1)]
        unit = 10 * (i + 1)
        at = worst(i, rows[:i], rows[i], known, shared)
        require(at <= unit * B, f"unaffordable level at {i}")
        extra = None
        if steps[i] < M:
            trial = charges(base[i], target[i], steps[i] + 1)
            extra = worst(i, rows[:i], trial, known, shared)
            require(extra > unit * B, f"nonmaximal level at {i}")
        checks.append((i, at / (unit * S), -1.0 if extra is None else extra / (unit * S)))
    return checks, [score_at(row, y, i) for i, row in enumerate(rows)]


def witness(excess):
    """Sort, trim 327 and independently realize 1,090 schedules with exact counts."""
    require(len(excess) == 3597 and all(isfinite(x) for x in excess), "bad tape")
    keep = set(sorted(range(3597), key=lambda i: (-excess[i], i))[:3270])
    edges = []
    total = 0
    for i in range(3597):
        total += 3 * int(i in keep)
        edges.append(total)
    counts = [0] * 3597
    value = 0
    for shift in range(1090):
        row = [bisect_right(edges, shift + 1090 * j) for j in range(9)]
        require(all(b - a >= 5 for a, b in zip(row, row[1:])), "illegal placement")
        for k in row:
            counts[k] += 1
            value += excess[k]
    require(all(v == 3 * int(j in keep) for j, v in enumerate(counts)), "incorrect inclusion")
    require(value == 3 * sum(excess[j] for j in keep), "unattained tail")
    return value / (9810 * S)


def calendar(split, coverage, manifest):
    """Require every scheduled date, including exclusions. A failed gate is a valid outcome."""
    start, length, _ = CALENDARS[split]
    expected = [("bybit", (start + timedelta(days=i)).isoformat()) for i in range(length)]
    for rows in (coverage, manifest):
        require([(r["venue"], r["date"]) for r in rows] == expected, "incomplete or wrong calendar")
    days = []
    for r, p in zip(coverage, manifest, strict=True):
        digest = p["sha256"]
        missing = digest == "missing"
        require(
            missing or len(digest) == 64 and all(c in "0123456789abcdef" for c in digest),
            "malformed input digest",
        )
        status = r["status"]
        require(status == "ok" or status in EXCLUSIONS, "unknown coverage status")
        require((status == "missing") == missing, "missing input mismatch")
        if status in ("ok", "coverage"):
            valid = int(r["valid"])
            require(
                0 <= valid <= 3600 and (valid >= 3528) == (status == "ok"),
                "wrong coverage classification",
            )
        if status == "ok":
            days.append(r["date"])
    require(
        len(days) >= 2 and len({d[:7] for d in days}) >= 2, "insufficient data for deletion checks"
    )
    return days


def daily(days, rows):
    keys = [(d, p) for d in days for p in POLICIES]
    require([(r["date"], r["policy"]) for r in rows] == keys, "wrong day or policy order")
    by = {}
    for (d, name), r in zip(keys, rows, strict=True):
        fields = (*METRICS, "rounded_r110")
        require(set(r) == {"date", "policy", "fraction", *fields}, "daily schema")
        x = {k: number(r[k]) for k in fields}
        require(all(abs(v) <= 1 + 1e-12 for v in x.values()), "impossible loss")
        require(
            all(x[a] <= x[b] + 1e-13 for a, b in zip(COLUMNS, COLUMNS[1:]))
            and x["r110"] <= x["max_prefix"] + 1e-13,
            "inconsistent tail ordering",
        )
        require(abs(x["r110"] - x["rounded_r110"]) <= ROUNDING, "unexpected grid error")
        require(x["worst9"] + 1.1e-7 >= x["r200"], "unconstrained maximum too small")
        if name == "average":
            require(all(x[k] == 0 for k in (*RISKS, "worst9")), "nonzero Average excess")
        if name == "guarded":
            require(x["r100"] <= 0.0001, "Guarded uniform breach")
        if name in ("tilted", "separate"):
            require(
                x["max_prefix"] <= 0.0001 and x["rounded_r110"] <= 0.000099 + 1e-14, "prefix breach"
            )
        if name in POLICIES[-3:]:
            x["fraction"] = number(r["fraction"])
            units = x["fraction"] * M * N
            require(0 <= units <= M * N and abs(units - round(units)) < 1e-7, "invalid mean level")
        else:
            require(not r["fraction"], "unexpected mean level")
        by[d, name] = x
    return by


def paired(days, values, report, label):
    """Recover all non-bootstrap statistics. Endpoints must lie within the sample range."""
    lo, hi = min(values), max(values)
    s = fsum(values)
    leave = [(s - x) / (len(days) - 1) for x in values]
    months = [d[:7] for d in days]
    omit = [fmean(x for m, x in zip(months, values) if m != month) for month in set(months)]
    expected = dict(
        mean=fmean(values),
        median=median(values),
        minimum=lo,
        maximum=hi,
        min_date=days[values.index(lo)],
        max_date=days[values.index(hi)],
        positive=sum(x > 0 for x in values),
        negative=sum(x < 0 for x in values),
        loo_min=min(leave),
        loo_max=max(leave),
        lom_min=min(omit),
        lom_max=max(omit),
    )
    fields = {f"{k}{b}" for k in ("lo", "hi") for b in (7, 14, 28)}
    require(set(report) == set(expected) | fields, f"{label} paired fields")
    for key, value in expected.items():
        actual = report[key]
        if type(value) is float:
            ok = type(actual) in (float, int) and close(actual, value)
        else:
            ok = type(actual) is type(value) and actual == value
        require(ok, f"{label} {key}")
    for block in (7, 14, 28):
        a, b = report[f"lo{block}"], report[f"hi{block}"]
        require(
            type(a) in (int, float)
            and type(b) in (int, float)
            and lo - 1e-13 <= a <= b <= hi + 1e-13,
            f"{label} interval",
        )


def summary(split, days, by, report):
    require(
        set(report) == {"split", "sessions", "means", "breaches", "paired", "checks"}
        and report["split"] == split
        and type(report["sessions"]) is int
        and report["sessions"] == len(days),
        "wrong split or sessions",
    )
    for field in ("means", "breaches"):
        require(set(report[field]) == set(POLICIES), f"{field} policies")
    breaches = {}
    for p in POLICIES:
        panel = [by[d, p] for d in days]
        metrics = (*METRICS, "fraction") if p in POLICIES[-3:] else METRICS
        means = report["means"][p]
        require(
            set(means) == set(metrics)
            and all(
                type(means[k]) in (float, int) and close(means[k], fmean(row[k] for row in panel))
                for k in metrics
            ),
            f"{p} inconsistent daily mean",
        )
        breaches[p] = {k: sum(row[k] > 0.0001 for row in panel) for k in RISKS}
        actual = report["breaches"][p]
        require(
            actual == breaches[p] and all(type(n) is int for n in actual.values()),
            f"{p} wrong breach count",
        )
    pairs = dict(
        extra_regret=("tilted", "guarded", "regret_9"),
        lower_tilted_loss=("guarded", "tilted", "r110"),
        shared_fraction_gain=("tilted", "separate", "fraction"),
    )
    for policy in POLICIES[-3:]:
        pairs[policy + "_regret_saved"] = ("average", policy, "regret_9")
        for k in DAMAGE:
            pairs[policy + "_" + k] = (policy, "average", k)
    stats = report["paired"]
    require(set(stats) == set(pairs), "paired contrasts")
    for name, (a, b, key) in pairs.items():
        paired(days, [by[d, a][key] - by[d, b][key] for d in days], stats[name], name)
    reg = stats["tilted_regret_saved"]
    checks = dict(
        coverage=len(days) >= CALENDARS[split][2],
        original_fragile=5 * breaches["guarded"]["r110"] >= len(days),
        protection=breaches["tilted"]["max_prefix"] == 0,
        regret=reg["lo14"] > 0.005 if split == "tilt" else reg["mean"] > 0,
        damage=all(stats["tilted_" + k]["hi14"] < 0.0005 for k in DAMAGE),
    )
    actual = report["checks"]
    require(
        actual == checks and all(type(x) is bool for x in actual.values()), "wrong decision flags"
    )
    return checks


def cuts(days, rows, cert, checks):
    middle = days[len(days) // 2]
    expected = [
        (d, p, i)
        for d in sorted({days[0], middle, days[-1]})
        for p in ("separate", "tilted")
        for i in indices(N)
    ]
    require(
        [(r["date"], r["policy"], int(r["origin"])) for r in rows] == expected, "wrong cut grid"
    )
    proof = {i: (a, b) for i, a, b in checks}
    for (d, p, i), row in zip(expected, rows, strict=True):
        level = int(row["level"])
        a, b = number(row["accepted"]), number(row["successor"])
        require(
            0 <= level <= M
            and -0.00099 - 1e-15 <= a <= 0.000099 + 1e-15
            and (b == -1 if level == M else 0.000099 - 1e-15 <= b <= 1),
            "inconsistent cut",
        )
        if (d, p) == (middle, "tilted"):
            require(
                level == cert["levels"][i]
                and isclose(a, proof[i][0], rel_tol=1e-15)
                and isclose(b, proof[i][1], rel_tol=1e-15),
                f"midpoint cut {i}",
            )


def risk(path, p=11, q=10):
    ordered = sorted(path, reverse=True)
    u, v = divmod(q * len(path), p)
    return (p * fsum(ordered[:u]) + (v * ordered[u] if v else 0)) / (q * len(path))


def numerators(path):
    """Track the descending order directly. Integer inputs give exact prefix numerators."""
    ordered = []
    total = kept = 0
    for i, x in enumerate(path, 1):
        if kept and x > -ordered[kept - 1]:
            total += x + ordered[kept - 1]
        insort(ordered, -x)
        u, v = divmod(10 * i, 11)
        if u > kept:
            total -= ordered[kept]
            kept = u
        yield 11 * total - v * ordered[u]


def worst9(path):
    """Direct real-valued program, choosing exactly nine starts at least five apart."""
    previous = [0.0] * (len(path) + 1)
    for _ in range(9):
        current = [float("-inf")]
        for i, x in enumerate(path):
            current.append(max(current[-1], x + previous[max(0, i - 4)]))
        previous = current
    return previous[-1] / 9


def paths(day, rows, by, excess):
    require(
        len(rows) == len(excess) == N
        and all(r["date"] == day and int(r["origin"]) == i for i, r in enumerate(rows)),
        "wrong path grid",
    )
    actual = {p: [number(r[p]) for r in rows] for p in ("guarded", "tilted")}
    # L(Average) - L(rounded Average) is common to every policy at a start.
    delta = [z / S - x for z, x in zip(excess, actual["tilted"], strict=True)]
    require(
        max(map(abs, delta)) <= ROUNDING and close(risk(delta), by[day, "average"]["rounded_r110"]),
        "path rounding correction",
    )
    require(
        all(t <= 10 * i * B for i, t in enumerate(numerators(max(-10 * B, x) for x in excess), 1)),
        "clipped prefix exceeds integer budget",
    )
    for p, path in actual.items():
        row = by[day, p]
        require(
            all(close(risk(path, a, b), row[k]) for k, (a, b) in zip(COLUMNS, RATIOS)),
            f"{p} path tail",
        )
        peak = max(t / (10 * i) for i, t in enumerate(numerators(path), 1))
        require(close(peak, row["max_prefix"]), f"{p} peak prefix")
        require(
            close(risk([x + y for x, y in zip(path, delta)]), row["rounded_r110"]),
            f"{p} rounded risk",
        )
        # Production solves the placement problem on a 1e-7 grid and reports the raw mean.
        require(-1e-13 <= worst9(path) - row["worst9"] <= 1.0001e-7, f"{p} worst nine")
    total = 0.0
    for i, (x, y) in enumerate(zip(actual["guarded"], delta), 1):
        total += x + y
        require(total <= i * (0.000099 + 1e-14), "rounded Guarded uniform prefix")


def check_split(folder, split):
    days = calendar(
        split,
        list(records(folder / f"coverage_{split}.csv")),
        list(records(folder / f"inputs_{split}.csv")),
    )
    by = daily(days, list(records(folder / f"{split}_days.csv")))
    report = read_json(folder / f"{split}.json")
    flags = summary(split, days, by, report)
    cert = read_json(folder / "certificates" / f"{split}.json.gz")
    day = days[len(days) // 2]
    require(
        set(cert) == {"date", "labels", "levels", "base", "target"}
        and cert["date"] == day
        and len(cert["levels"]) == N,
        "wrong certificate identity",
    )
    checks, excess = replay(cert)
    cuts(days, list(records(folder / f"{split}_cuts.csv")), cert, checks)
    paths(day, list(records(folder / f"{split}_paths.csv")), by, excess)
    row = by[day, "tilted"]
    require(close(witness(excess), row["rounded_r110"]), "integer witness mismatch")
    require(close(sum(cert["levels"]) / (M * N), row["fraction"]), "wrong level mean")
    return len(days), flags, report["breaches"]["guarded"]["r110"], len(checks)


def check(folder):
    for split, (_, scheduled, minimum) in CALENDARS.items():
        count, flags, breaches, levels = check_split(Path(folder), split)
        status = "passed" if flags["coverage"] else "failed"
        print(
            f"{split} retained {count}/{scheduled}, coverage {status} (minimum {minimum}). "
            f"{breaches} Guarded breaches, {levels} exact midpoint cuts and 1,090 legal schedules."
        )
    print("Decision flags checked with the archived interval endpoints. Run tilt.sh to resample.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=ROOT / "results/tilt")
    check(parser.parse_args().path)
