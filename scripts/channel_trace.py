"""Capture raw scheduled offsets or independently re-summarize a saved run."""

import argparse
import json
from pathlib import Path
import numpy as np
from src.channel import MODES, WALL, capture, sender, summary
from src.policy import FIRST
from src.venues import arrays, sessions, table
from src.archives import VENUES


def run(cache, out, wall, archive=None):
    modes = WALL if wall else MODES
    name = "wall" if wall else "channel"
    timestamps = {}
    if archive is not None:
        with np.load(archive / (name + ".npz")) as z:
            timestamps = {k: z[k] for k in z.files}
    rows = []
    rng = np.random.default_rng(90121)
    for v in VENUES:
        days = sessions(out, "fit", v)
        if wall:
            days = days[:1]
        for m in modes:
            if archive is None:
                timestamps[v + "_" + m] = np.empty((len(days), 256 if wall else 3600, 3), np.int64)
        if archive is None:
            with sender(cache / (v + "-forest.npz")) as model:
                for i, d in enumerate(days):
                    _, _, (x, *_) = arrays(cache, v, d)
                    for m in rng.permutation(list(modes)):
                        req = x[FIRST : FIRST + 256] if wall else x[FIRST:-1]
                        print("measuring", v, d, m, len(req), flush=True)
                        timestamps[v + "_" + m][i] = capture(model, req, modes[m])
        for m, spec in modes.items():
            data = timestamps[v + "_" + m]
            if data.shape != (len(days), 256 if wall else 3600, 3):
                raise ValueError("missing trace")
            for d, t in zip(days, data, strict=True):
                rows.append(dict(venue=v, date=d, mode=m, **summary(t, spec)))
            # Preserve session boundaries. Do not join adjacent runs across files.
    table(out / (name + ".csv"), rows)
    combined = {}
    for v in VENUES:
        for m, spec in modes.items():
            raw = timestamps[v + "_" + m]
            h = summary(raw.reshape(-1, 3), spec)
            here = [r for r in rows if r["venue"] == v and r["mode"] == m]
            for key in ("incidents", "after_four", "intentional"):
                h[key] = sum(r[key] for r in here)
            h["max_run"] = max(r["max_run"] for r in here)
            combined[v + "_" + m] = dict(
                period_ns=spec[0], deadline_ns=spec[1], pause_ns=spec[2], **h
            )
    if archive is None:
        np.savez_compressed(out / (name + ".npz"), **timestamps)
    (out / (name + ".json")).write_text(json.dumps(combined, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--wall", action="store_true")
    p.add_argument("--archive", type=Path)
    a = p.parse_args()
    run(a.cache, a.out, a.wall, a.archive)
