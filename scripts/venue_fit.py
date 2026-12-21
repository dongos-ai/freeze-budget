"""Train the causal forecast bank in June and each decision rule in July."""

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

if __package__:
    from .forecast import PARAM
else:
    from forecast import PARAM
from src.forest import export
from src.archives import VENUES
from src.venues import sessions, training, calibrated, session
from src.policy import natural, robust
from src.envelope import envelope


def fit(cache, out, venue):
    x, y = training(cache, venue, sessions(out, "train", venue))
    print("train", venue, len(x), flush=True)
    log = LogisticRegression(C=1.0, max_iter=400, tol=1e-7).fit(x[:, :2], y[:, 0])
    models = [HistGradientBoostingClassifier(**PARAM).fit(x, y[:, h]) for h in range(5)]
    nodes, starts, biases = export(models)
    np.savez(
        cache / (venue + "-forest.npz"),
        nodes=nodes,
        starts=starts,
        biases=biases,
        coef=log.coef_,
        offset=log.intercept_,
    )
    tapes = []
    delta = 0.0
    model, coef, offset = calibrated(cache, venue)
    with model:
        for d in sessions(out, "fit", venue):
            t, (xf, _, _, bank, _, _) = session(cache, venue, d, model, coef, offset)
            exact = np.stack([m.predict_proba(xf) for m in models], axis=1)
            delta = max(delta, float(np.max(np.abs(bank - exact))))
            if not delta < 1e-10:
                raise ArithmeticError("classifier mismatch")
            tapes.append(t)
    avg = natural(tapes)
    guard, trace = robust(tapes, avg, k=9)
    joint, bounds = envelope(tapes, verbose=True)
    weights = {"average": avg.tolist(), "guard": guard.tolist(), "envelope": joint.tolist()}
    result = dict(
        venue=venue,
        train_rows=len(x),
        fit_dates=len(tapes),
        max_abs_difference=delta,
        weights=weights,
        guard_trace=trace,
        envelope=bounds,
    )
    (out / (venue + "-fit.json")).write_text(json.dumps(result, indent=2) + "\n")
    print(venue, "final gaps", trace[-1]["gap"], bounds["trace"][-1]["gap"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--venue", choices=VENUES)
    a = p.parse_args()
    for venue in [a.venue] if a.venue else VENUES:
        fit(a.cache, a.out, venue)
