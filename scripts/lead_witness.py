"""Recover twelve exact R49 regret witnesses per session from the paired tapes.

python -m scripts.lead_witness results witnesses.json.gz

Expert ids 0..2 are ordinary Carry, Rate, Ahead, followed by their early
counterparts 3..5. One expert applies to the entire ticket. The nine ids
are zero-based offsets in the paired panel (add 122 for original grid ids).
The signed half-Brier difference is price / unit, including the average
over nine starts. The displayed binary64 value is never used for ranking.
"""

import argparse
import gzip
from hashlib import sha256
import json
from math import lcm
from pathlib import Path

import numpy as np

from scripts.ticket_study import schedule
from verify_lead import RECEIPTS
from verify_reserve import require
from verify_ticket import PANELS, TAPES, panel_dates, tape_digest

GRID, LEVELS = 10_000_000, 16_384
SCALE = 8 * (GRID * LEVELS) ** 2
N = 3596


def _read(path, layout, digest=None):
    """Check the layouts and bind the Lead payloads to their deposited receipt."""
    require(0 < path.stat().st_size <= 1 << 20, "archive size")
    if digest is not None:
        digest.update(path.name.encode("ascii"))
    with np.load(path, allow_pickle=False) as data:
        require(sorted(data.files) == sorted(layout), "archive members")
        arrays = {}
        for key in sorted(layout):
            a = data[key]
            require((a.dtype.str, a.shape) == layout[key] and a.flags.c_contiguous, key + " layout")
            if digest is not None:
                digest.update(key.encode("ascii"))
                digest.update(sha256(a.tobytes()).digest())
            arrays[key] = a
    return arrays


def _third(pair, total):
    """A forecast sums to GRID. A change in the forecast sums to zero."""
    pair = pair.astype(np.int64)
    return np.concatenate((pair, total - pair.sum(axis=-1, keepdims=True)), axis=-1)


def _issued(base, proposal, levels, truth):
    for p in (base, proposal):
        require(np.all(p >= 0) and np.all(p.sum(axis=-1) == GRID), "invalid forecast simplex")
    require(np.all((0 <= levels) & (levels <= LEVELS)), "invalid level")
    k = levels.astype(np.int64)[:, None, None]
    forecast = base * (LEVELS - k) + proposal * k
    # At one age let u,v be the weights on the two incorrect classes.
    # The correct-class error is -(u+v). Square only after promotion to
    # Python integers because even one squared weight can exceed 2**63.
    wrong = (truth[:, :, None] + np.array([1, 2])) % 3
    errors = np.take_along_axis(forecast, wrong, axis=2).tolist()
    return [sum(u * u + v * v + (u + v) ** 2 for u, v in row) for row in errors]


def _day(date, ticket, lead):
    # Both clocks skip the first Ticket start and share the remaining labels.
    # Only the base and the original proposal come from Ticket. Each issued
    # level and the two proposal corrections come from the new experiment.
    labels = ticket["labels"][1:]
    require(np.all(labels <= 2), "invalid class")
    truth = np.lib.stride_tricks.sliding_window_view(labels, 4)
    ordinary = ticket["base"][1:].astype(np.int64)
    target = ticket["target"][1:].astype(np.int64) + _third(lead["ordinary"], 0)
    early = _third(lead["early"], GRID)
    changed = early + _third(lead["change"], 0)
    issued = (
        _issued(ordinary, target, lead["levels"][:, 0], truth),
        _issued(early, changed, lead["levels"][:, 1], truth),
    )

    # Use one denominator for both clocks. Include Average in the grid
    # calculation for compatibility with the lead audit, never as an expert.
    controls = np.column_stack((ticket["controls"][1:], lead["controls"]))
    require(np.all((0 <= controls) & (controls <= 1)), "invalid control loss")
    ratios = [[v.as_integer_ratio() for v in col] for col in controls.T.tolist()]
    scale = lcm(SCALE, max(d for col in ratios for _, d in col))
    peers = [[a * (scale // d) for a, d in ratios[j]] for j in (1, 2, 3, 5, 6, 7)]
    out = dict(date=date, unit=str(9 * scale))
    for clock, path in zip(("ordinary", "early"), issued, strict=True):
        loss = [v * (scale // SCALE) for v in path]
        entries = []
        for expert, rival in enumerate(peers):
            price, ids = schedule([x - y for x, y in zip(loss, rival, strict=True)])
            entries.append(dict(expert=expert, price=str(price), value=price / (9 * scale), ids=ids))
        out[clock] = entries
    return out


def build(root, folder=None):
    """Replay existing decisions. No refitting or search over new forecasters."""
    root = Path(root)
    folder = Path(folder) if folder is not None else root / "lead"
    original = {
        "base": ("<i4", (N + 1, 4, 3)),
        "target": ("<i4", (N + 1, 4, 3)),
        "labels": ("|u1", (N + 4,)),
        "levels": ("<u2", (N + 1, 5)),
        "controls": ("<f8", (N + 1, 4)),
    }
    paired = {
        "ordinary": ("<i4", (N, 4, 2)),
        "early": ("<i4", (N, 4, 2)),
        "change": ("<i4", (N, 4, 2)),
        "levels": ("<u2", (N, 2)),
        "controls": ("<f8", (N, 4)),
    }
    panels = {}
    for symbol in PANELS:
        ticket, lead = root / "ticket" / symbol, folder / symbol
        days = panel_dates(ticket, "tilt")
        require(len(days) == 76 and tape_digest(ticket, days) == TAPES[symbol], "Ticket receipt")
        require(sorted(p.stem for p in (lead / "tapes").glob("*.npz")) == days, "Lead calendar")
        digest = sha256()
        for name in ("fit.json", "probes.csv"):
            digest.update((lead / name).read_bytes())
        rows = []
        for date in days:
            path = Path("tapes") / (date + ".npz")
            rows.append(_day(date, _read(ticket / path, original), _read(lead / path, paired, digest)))
        require(digest.hexdigest() == RECEIPTS[symbol], "Lead receipt")
        panels[symbol] = rows
    return panels


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--folder", type=Path)
    a = p.parse_args()
    ledger = build(a.root, a.folder)
    raw = json.dumps(ledger, separators=(",", ":"), sort_keys=True, allow_nan=False)
    a.out.write_bytes(gzip.compress((raw + "\n").encode("ascii"), mtime=0))
