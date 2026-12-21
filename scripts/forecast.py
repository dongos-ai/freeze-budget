"""Build the frozen bank of probability forecasts using only the 2022 samples."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

if __package__:
    from .fetch import SPLITS
else:
    from fetch import SPLITS

SEED = 820014
PARAM = dict(
    max_iter=75,
    max_leaf_nodes=15,
    min_samples_leaf=100,
    learning_rate=0.1,
    l2_regularization=2.0,
    early_stopping=False,
    random_state=SEED,
)
# All predictions from t-1 use precisely the same 28 causal features, whatever
# the blackout length. Model h targets the interval starting h grid steps later.


def fit(cache):
    rng = np.random.default_rng(SEED)
    samples = []
    for day in SPLITS["fit"]:
        with np.load(cache / "cache" / f"{day}.npz") as data:
            x, y, v = data["x"], data["y"], data["valid"]
        idx = np.flatnonzero(np.lib.stride_tricks.sliding_window_view(v, 5).all(axis=1))
        chosen = np.sort(rng.choice(idx, size=36_000, replace=False))
        samples.append((x[chosen], y[chosen[:, None] + np.arange(5)]))
    x, y = [np.concatenate(col) for col in zip(*samples)]
    logit = LogisticRegression(max_iter=400, C=1.0, tol=1e-7).fit(x[:, :2], y[:, 0])
    models = []
    for h in range(5):
        model = HistGradientBoostingClassifier(**PARAM).fit(x, y[:, h])
        assert list(model.classes_) == [0, 1, 2]
        models.append(model)
        print("Trained horizon", h, flush=True)
    return logit, models


def forecast(cache, output, splits, dates=None):
    output.mkdir(exist_ok=True, parents=True)
    (cache / "scores").mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    logit, models = fit(cache)
    timing = {"training_s": perf_counter() - start}
    for part in splits:
        start = perf_counter()
        for day in (dates or SPLITS)[part]:
            with np.load(cache / "cache" / f"{day}.npz") as data:
                x = data["x"]
            preds = np.stack([m.predict_proba(x) for m in models], axis=1)
            if not np.isfinite(preds).all() or not np.allclose(preds.sum(axis=2), 1):
                raise ArithmeticError("invalid probabilities")
            np.savez(
                cache / "scores" / f"{day}.npz", bank=preds, logit=logit.predict_proba(x[:, :2])
            )
            print(day, "scored", flush=True)
        timing[part + "_inference_s"] = perf_counter() - start
    (output / "model_timing.json").write_text(json.dumps(timing, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--split", nargs="+", choices=("tune", "test"), default=["tune", "test"])
    a = p.parse_args()
    forecast(a.cache, a.output, a.split)
