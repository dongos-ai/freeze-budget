"""Checked export of five numerical sklearn 1.6.1 models into a timed C++20 kernel."""

import ctypes as ct
from functools import lru_cache
from pathlib import Path

import numpy as np

LIB = Path(__file__).resolve().parents[1] / "build" / "forest.so"
MODES = ("atomic", "current_first", "progressive")
STAGES = (10, 25, 50, 75)


@lru_cache
def native(library=LIB):
    module = ct.CDLL(str(library))
    p, i = ct.c_void_p, ct.c_int
    module.create_forest.argtypes = [p, i, p, p]
    module.create_forest.restype = p
    module.free_forest.argtypes = [p]
    module.free_forest.restype = None
    module.score_forest.argtypes = [p, p, i, i, p, p]
    module.score_forest.restype = i
    return module


def export(models):
    """Use raw feature thresholds. Deliberately reject missing and categorical inputs."""
    if len(models) != 5:
        raise ValueError("five horizons required")
    starts = []
    chunks = []
    biases = []
    offset = 0
    for model in models:
        if (
            model.n_features_in_ != 28
            or model.n_iter_ != 75
            or list(model.classes_) != [0, 1, 2]
            or model.n_trees_per_iteration_ != 3
        ):
            raise ValueError("expected three-class 75-stage classifier")
        biases.append(model._baseline_prediction.ravel())
        for stage in model._predictors:
            for tree in stage:
                nodes = tree.nodes
                if np.any(nodes["is_categorical"]):
                    raise ValueError("categorical split not supported")
                leaf = nodes["is_leaf"].astype(bool)
                step = np.column_stack(
                    (
                        np.where(leaf, nodes["value"], nodes["num_threshold"]),
                        np.where(leaf, -1, nodes["feature_idx"]),
                        nodes["left"] + offset,
                        nodes["right"] + offset,
                    )
                )
                starts.append(offset)
                chunks.append(step)
                offset += len(nodes)
    return np.vstack(chunks), np.array(starts, dtype=np.int32), np.vstack(biases)


class Forest:
    """Explicit lifetime. No native buffer outlives this context manager."""

    def __init__(self, nodes, starts, biases, *, library=LIB):
        starts = np.asarray(starts)
        nodes = np.ascontiguousarray(nodes, dtype=np.float64)
        biases = np.ascontiguousarray(biases, dtype=np.float64)
        if (
            nodes.ndim != 2
            or nodes.shape[1] != 4
            or not 1125 <= len(nodes) <= 500000
            or starts.dtype.kind not in "iu"
            or starts.shape != (1125,)
            or biases.shape != (5, 3)
            or starts.min() < 0
            or starts.max() >= len(nodes)
        ):
            raise ValueError("wrong forest shape")
        starts = np.ascontiguousarray(starts, dtype=np.int32)
        self.lib = native(library)
        self.handle = self.lib.create_forest(
            nodes.ctypes.data, len(nodes), starts.ctypes.data, biases.ctypes.data
        )
        if not self.handle:
            raise ValueError("invalid forest arrays")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        if self.handle:
            self.lib.free_forest(self.handle)
            self.handle = None

    def score(self, x, mode):
        x = np.ascontiguousarray(x, np.float32)
        if (
            not self.handle
            or x.ndim != 2
            or x.shape[1] != 28
            or not 1 <= len(x) <= 1000000
            or not np.isfinite(x).all()
        ):
            raise ValueError("invalid feature block or closed model")
        mode_id = MODES.index(mode)
        p = np.full((len(x), 8, 3), np.nan)
        times = np.full((len(x), 5), -1, dtype=np.int64)
        if self.lib.score_forest(
            self.handle,
            x.ctypes.data,
            len(x),
            mode_id,
            p.ctypes.data,
            times.ctypes.data,
        ):
            raise RuntimeError("scoring failed")
        first = 0 if mode == "progressive" else 3
        if (
            not np.isfinite(p[:, first:]).all()
            or (np.diff(times[:, first:], axis=1) < 0).any()
            or (times[:, first:] < 0).any()
        ):
            raise ArithmeticError("nonfinite prediction or invalid service clock")
        return p, times


def by_deadline(scores, ns, ready, y, deadlines):
    """Score all rows, including late requests, for each simulated deadline."""
    n = len(y)
    if (
        scores.shape != (n, 8, 3)
        or ns.shape != (n, 5)
        or ready.shape != (n, 3)
        or not np.isfinite(ready).all()
        or not np.isfinite(scores[:, 3]).all()
    ):
        raise ValueError("bad timing trace")
    target = np.eye(3)[y]
    # Index zero is the fallback. Later columns are the 10, 25, 50, 75-stage outputs.
    losses = 0.5 * (
        (np.concatenate([ready[:, None, :], scores[:, :4]], axis=1) - target[:, None, :]) ** 2
    ).sum(2)
    out = []
    for us in deadlines:
        available = (ns[:, :4] >= 0) & (ns[:, :4] <= round(us * 1000))
        choice = np.max(available * np.arange(1, 5), axis=1)
        selected = losses[np.arange(n), choice]
        if not np.isfinite(selected).all():
            raise ArithmeticError("incomplete service trace")
        counts = np.bincount(choice, minlength=5)
        out.append(
            dict(
                deadline_us=us,
                loss=float(selected.mean()),
                fallback=int(counts[0]),
                stage10=int(counts[1]),
                stage25=int(counts[2]),
                stage50=int(counts[3]),
                full=int(counts[4]),
            )
        )
    return out
