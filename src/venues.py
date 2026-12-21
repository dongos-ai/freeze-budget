"""Fit and score each exchange separately. No cross-exchange clock alignment."""

import csv
import json
from pathlib import Path
import numpy as np

from .quotes import features
from .policy import make_tape, L, FIRST
from .forest import Forest
from .archives import BINS


def table(path, rows):
    with Path(path).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def sessions(out, split, venue):
    with (out / f"coverage_{split}.csv").open() as f:
        return [r["date"] for r in csv.DictReader(f) if r["status"] == "ok" and r["venue"] == venue]


def arrays(cache, venue, day):
    with np.load(cache / "grids" / venue / (day + ".npz")) as a:
        info = json.loads(str(a["info"]))
        if info["status"] != "ok":
            raise ValueError("ineligible date")
        grid = a["grid"]
        if grid.shape != (BINS, 7) or not np.isfinite(grid).all():
            raise ValueError("invalid grid")
        return grid, a["marks"], features(grid, basis=info.get("feature_basis", "binary64"))


def training(cache, venue, days):
    chunks = []
    for d in days:
        _, _, (x, y, _, _, v) = arrays(cache, venue, d)
        good = np.flatnonzero(np.lib.stride_tricks.sliding_window_view(v, L + 1).all(1))
        chunks.append((x[good], y[good[:, None] + np.arange(L + 1)]))
    return [np.concatenate(items) for items in zip(*chunks)]


def calibrated(cache, venue):
    with np.load(cache / (venue + "-forest.npz")) as a:
        return (Forest(a["nodes"], a["starts"], a["biases"]), a["coef"], a["offset"])


def session(cache, venue, day, model, coef, offset):
    grid, marks, (x, y, rate, load, valid) = arrays(cache, venue, day)
    scores, _ = model.score(x, "atomic")
    bank = scores[:, 3:, :]
    z = x[:, :2].astype(float) @ coef.T + offset
    ez = np.exp(z - z.max(1, keepdims=True))
    logit = ez / ez.sum(1, keepdims=True)
    tape = make_tape(day, x, y, rate, load, valid, bank, logit)
    if len(tape.load) != 3600 - L + 1 or FIRST != 121:
        raise ArithmeticError("timeline")
    return tape, (x, y, rate, bank, grid, marks)
