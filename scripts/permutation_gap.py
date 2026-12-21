"""Recover permutation columns for the eight equal-ticket breach lotteries.

Run python -S verify_breach.py and python -S verify_fractional.py first.
This demonstration uses their certified prices. It checks the incidence
graph and every recovered row without expanding the weighted lotteries.
"""

import argparse
from collections import Counter, deque
import csv
import gzip
from itertools import pairwise
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_fractional import FIELDS, GAP, K, M, ROOT, rational
from verify_reserve import records, require


def _matching(graph):
    """One perfect matching by iterative Hopcroft-Karp on dense vertex IDs."""
    n = len(graph)
    # Index n represents a free endpoint. A stack holds a path of left
    # vertices. The current matching identifies the intervening right IDs.
    left, right = [n] * n, [n] * n
    while True:
        roots = [u for u in range(n) if left[u] == n]
        if not roots:
            return left
        depth = [n + 1] * (n + 1)
        queue = deque(roots)
        for u in roots:
            depth[u] = 0
        while queue:
            u = queue.popleft()
            if depth[u] >= depth[n]:
                continue
            for v in graph[u]:
                peer = right[v]
                if depth[peer] == n + 1:
                    depth[peer] = depth[u] + 1
                    if peer != n:
                        queue.append(peer)
        require(depth[n] <= n, "no perfect matching")

        # Find disjoint shortest augmenting paths. Retire completed and
        # exhausted vertices so this phase scans each edge at most once.
        edges = [iter(row) for row in graph]
        for root in roots:
            path = [root]
            while path:
                u = path[-1]
                for v in edges[u]:
                    peer = right[v]
                    if depth[peer] != depth[u] + 1:
                        continue
                    if peer == n:
                        for node in reversed(path):
                            right[v] = node
                            left[node], v = v, left[node]
                            depth[node] = n + 1
                        path.clear()
                    else:
                        path.append(peer)
                    break
                else:
                    depth[path.pop()] = n + 1


def decompose(rows):
    """Return k permutation columns for an n-by-k regular ticket array.

    Each start must appear in k different rows. Tickets may repeat. At
    positive degree d, q rows touch at least q starts by counting the dq
    incident edges. Hall's theorem gives a perfect matching. Its removal
    leaves another regular graph of degree d-1. Slot order is arbitrary.
    """
    tickets = [tuple(row) for row in rows]
    require(tickets and tickets[0], "empty ticket array")
    k = len(tickets[0])
    for row in tickets:
        require(len(row) == k and all(type(v) is int and v >= 0 for v in row), "invalid row")
        require(len(set(row)) == k, "repeated start within ticket")
    counts = Counter(v for row in tickets for v in row)
    require(len(counts) == len(tickets) and set(counts.values()) == {k}, "unequal degrees")
    ids = sorted(counts)
    index = {v: j for j, v in enumerate(ids)}
    graph = [sorted(index[v] for v in row) for row in tickets]
    columns = []
    for _ in range(k):
        match = _matching(graph)
        column = tuple(ids[j] for j in match)
        require(sorted(column) == ids, "invalid permutation")
        columns.append(column)
        for row, j in zip(graph, match, strict=True):
            row.remove(j)
    for before, after in zip(tickets, zip(*columns, strict=True), strict=True):
        require(sorted(before) == sorted(after), "ticket changed in round trip")
    return tuple(columns)


def compare(root=ROOT, day=None):
    """Check the requested date or all eight. Prices are in M times probability."""
    root = Path(root)
    old = list(records(root / "breach/daily.csv"))
    new = list(records(root / "fractional/daily.csv"))
    days = [r["date"] for r in old if r["exact"] == "0"]
    require(len(days) == len(set(days)) == 8, "expected eight open dates")
    require(
        [r["date"] for r in new] == days and all(tuple(r) == FIELDS for r in new),
        "fractional dates or schema",
    )
    require(day is None or day in days, "choose one of " + ", ".join(days))
    selected = {r["date"]: r for r in new if day is None or r["date"] == day}
    results = {}
    with gzip.open(root / "breach/tickets.csv.gz", "rt", newline="", encoding="ascii") as f:
        archive = csv.reader(f, strict=True)
        header = ["date", "ticket", *(f"start_{j}" for j in range(K))]
        require(next(archive, []) == header, "equal-ticket header")
        for entry in old:
            date = entry["date"]
            tickets = []
            for i in range(M):
                row = next(archive, [])
                require(len(row) == K + 2 and row[:2] == [date, str(i)], "ticket order or count")
                if date in selected:
                    ids = tuple(map(int, row[2:]))
                    require(all(b - a >= GAP for a, b in pairwise(ids)), date + " spacing")
                    tickets.append(ids)
            if date in selected:
                equal = int(entry["breaches"])
                require(
                    entry["discrete_exact"] == "1" and int(entry["discrete_lower"]) == equal,
                    date + " unproved equal-ticket minimum",
                )
                lower, upper = (rational(selected[date][key]) for key in ("lower", "upper"))
                require(
                    rational(entry["lower"]) < lower <= upper <= equal <= M,
                    date + " inconsistent comparison",
                )
                results[date] = (equal, lower, upper, decompose(tickets))
        require(next(archive, None) is None, "trailing tickets")
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT, help="results folder")
    parser.add_argument("--date", help="one of the eight dates, YYYY-MM-DD")
    parser.add_argument("--write", type=Path, help="create a new CSV of columns for --date")
    args = parser.parse_args(argv)
    if args.write and not args.date:
        parser.error("--write requires --date")
    try:
        results = compare(args.root, args.date)
        if args.write:
            columns = results[args.date][-1]
            with args.write.open("x", newline="", encoding="ascii") as f:
                out = csv.writer(f, lineterminator="\n")
                out.writerow(["date", "ticket", *(f"slot_{j}" for j in range(K))])
                for i, row in enumerate(zip(*columns, strict=True)):
                    out.writerow([args.date, i, *row])
    except (OSError, ValueError, KeyError, EOFError, csv.Error) as exc:
        parser.error(str(exc))
    print(f"Reconstructed {M} tickets from {K} permutation columns on each listed date.")
    print("Check the reported prices separately with verify_breach.py and verify_fractional.py.")
    print(f"Units are {M} times breach probability. The upper endpoint is attained.")
    print("Date        Equal minimum    Arbitrary minimum [lower, upper]    Proven saving")
    for date, (equal, lower, upper, _) in results.items():
        print(f"{date}  {equal:>13}    [{lower}, {upper}]    >= {equal - upper}")


if __name__ == "__main__":
    main()
