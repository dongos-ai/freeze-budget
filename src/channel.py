"""Unix packet socket publication benchmark and trace reader."""

import ctypes as ct
from pathlib import Path
from itertools import groupby
import numpy as np
from .forest import Forest

LIB = Path(__file__).resolve().parents[1] / "build" / "channel.so"
# Period, deadline, intentional pause (all ns), discard work already late.
MODES = {
    "paced": (250_000, 200_000, 0, False),
    "burst": (25_000, 20_000, 0, False),
    "paused": (250_000, 200_000, 1_000_000, False),
    "coalesced": (250_000, 200_000, 1_000_000, True),
}
WALL = {
    "wall": (500_000_000, 20_000_000, 0, False),
    "fault": (500_000_000, 20_000_000, 2_000_000_000, False),
}


def sender(path):
    with np.load(path) as a:
        return Forest(a["nodes"], a["starts"], a["biases"], library=LIB)


def capture(model, x, spec):
    x = np.ascontiguousarray(x, dtype=np.float32)
    if (
        not model.handle
        or x.ndim != 2
        or x.shape[1] != 28
        or not 0 < len(x) <= 1000000
        or not np.isfinite(x).all()
    ):
        raise ValueError("invalid rows")
    ptr, i, ns = ct.c_void_p, ct.c_int, ct.c_int64
    fn = model.lib.publish_trace
    fn.argtypes = [ptr, ptr, i, ns, ns, ns, i, ptr, ptr]
    fn.restype = i
    t = np.empty((len(x), 3), np.int64)
    pred = np.full((len(x), 5, 3), np.nan)
    expected = model.score(x, "atomic")[0][:, 3:]
    status = fn(model.handle, x.ctypes.data, len(x), *spec, t.ctypes.data, pred.ctypes.data)
    if status:
        raise RuntimeError(f"channel error {status}")
    sent = t[:, 0] >= 0
    if (
        (t[~sent] != -1).any()
        or (not spec[3] and not sent.all())
        or (np.diff(t[sent], axis=1) < 0).any()
        or (np.diff(t[sent, 2] + np.flatnonzero(sent) * spec[0]) < 0).any()
    ):
        raise ArithmeticError("timing or sequence inconsistency")
    np.testing.assert_array_equal(pred[sent], expected[sent])
    if not np.isnan(pred[~sent]).all():
        raise ArithmeticError("unrequested score")
    return t


def missed(t, spec):
    if t.ndim != 2 or t.shape[1] != 3 or t.dtype.kind != "i":
        raise ValueError("invalid timing data")
    return (t[:, 2] < 0) | (t[:, 2] > spec[1])


def summary(t, spec):
    misses = missed(t, spec)
    runs = [len(list(v)) for flag, v in groupby(misses) if flag]
    valid = t[t[:, 0] >= 0]
    row = dict(
        slots=len(t),
        late=int(misses.sum()),
        skipped=len(t) - len(valid),
        incidents=len(runs),
        max_run=max(runs, default=0),
        after_four=sum(max(0, n - 4) for n in runs),
        intentional=sum(1 for _ in range(200, len(t), 400)) if spec[2] else 0,
    )
    if len(valid) == 0:
        raise ArithmeticError("empty service")
    for label, z in (
        ("start", valid[:, 0]),
        ("kernel", valid[:, 1] - valid[:, 0]),
        ("delivery", valid[:, 2] - valid[:, 1]),
        ("total", valid[:, 2]),
    ):
        for pct in [50, 95, 99, 100]:
            row[f"{label}_p{pct}_ns"] = int(np.percentile(z, pct, method="higher"))
    return row
