"""Train ordinary and one-bin-early Bybit forecasts for the paired Ticket replay.

The caller preflights the instrument, cent grids and manifests before train().
Only the June and July splits are opened here. Evaluation supplies its own grid.
"""

from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from src.archives import BINS
from src.forest import Forest, export
from src.quotes import features

FIRST = 122
STOP = BINS - 4
N = STOP - FIRST
TRIM = 3  # Three more starts for the common, fully observed warm-up sensitivity.


def _early_examples(x, y, valid):
    """One day's origins only. All six slots from origin through horizon 5 must pass."""
    windows = np.lib.stride_tricks.sliding_window_view(valid, 6)
    origins = np.flatnonzero(windows.all(axis=1))
    return x[origins], y[origins[:, None] + np.arange(1, 6)]


def _early_training(stage, days):
    from src.venues import arrays

    blocks = []
    for day in days:
        _, _, (x, y, _, _, valid) = arrays(stage, "bybit", day)
        blocks.append(_early_examples(x, y, valid))
    return tuple(np.concatenate(col) for col in zip(*blocks, strict=True))


def _paired(bank, rate, y, lead):
    """Pair the same target slots with two different origins, never shifting truth."""
    # At i-1-lead the five heads target i-1 through i+3 under either clock.
    # Carry repeats the first head. Ahead uses heads 1..4, one per missing slot.
    origin = slice(FIRST - 1 - lead, STOP - 1 - lead)
    ahead = bank[origin, 1:]
    carry = np.broadcast_to(bank[origin, :1], ahead.shape)
    recent = np.broadcast_to(rate[origin, None], ahead.shape)
    actions = np.stack((carry, recent, ahead), axis=2)
    truth = y[FIRST:-1]  # y[-1] has no endpoint
    if actions.shape != (N, 4, 3, 3) or truth.shape != (N + 3,):
        raise ValueError("incomplete paired session")
    return actions, truth


def _history(valid, *, warmup):
    """Audit complete windows offline. Do not condition individual actions on future validity."""
    if warmup and (len(valid) != BINS or not valid[FIRST + TRIM - 2 : STOP + 3].all()):
        raise ValueError("missing observation in the common warm-up or scoring window")
    return TRIM if warmup else 0


def _gram(actions, truth):
    """Use the same per-age contractions and reduction order as policy.make_tape."""
    labels = np.eye(3)[truth]
    n = len(actions)
    gram = np.empty((n, 4, 3, 3))
    for age in range(4):
        err = actions[:, age] - labels[age : age + n, None]
        gram[:, age] = np.einsum("nij,nkj->nik", err, err) * 0.5
    return gram


def _forecast(model, weights, grid, lead, *, warmup=False):
    from src.reserve import blend, capped, protect_tail, rate_fraction, score

    if grid.shape != (BINS, 7) or not np.isfinite(grid).all():
        raise ValueError("expected a complete Bybit grid")
    x, y, rate, _, valid = features(grid, basis="cents")
    trim = _history(valid, warmup=warmup)
    scores, _ = model.score(x, "atomic")
    actions, truth = _paired(scores[:, 3:], rate, y, lead)
    actions, truth = actions[trim:], truth[trim:]
    base = blend(actions, weights)
    recent = actions[:, :, 1]
    # Histories reset at 122 (125 in the warm-up replay). At ordinary row j, the rolling fit
    # ends at j-5. The preceding fit therefore ends at j-6 and uses no label
    # beyond j-3. Never feed the discarded start into either fit.
    gain = rate_fraction(base, recent, truth)
    if lead:
        gain = np.r_[0.0, gain[:-1]]
    preferred = base + gain[:, None, None] * (recent - base)
    proposal = protect_tail(base, capped(actions, preferred, 0.20), 0.50)
    experts = np.diagonal(_gram(actions, truth), axis1=2, axis2=3).mean(axis=1)
    controls = np.column_stack((score(base, truth), experts))
    return base, proposal, truth, controls


def _calibration(stage, days, lead, models, native, original, *, warmup=False):
    """Compare every July prediction, including early rows outside the paired sample."""
    from src.policy import natural
    from src.venues import arrays

    delta = 0.0
    tapes = []
    for day in days:
        _, _, (x, y, rate, _, valid) = arrays(stage, "bybit", day)
        trim = _history(valid, warmup=warmup)
        scores, _ = native.score(x, "atomic")
        bank = scores[:, 3:]
        reference = np.stack([model.predict_proba(x) for model in models], axis=1)
        error = float(np.max(np.abs(bank - reference)))
        if not error < 1e-10:
            raise ArithmeticError(f"{day} lead {lead} classifier mismatch")
        delta = max(delta, error)
        if lead or warmup:
            actions, truth = _paired(bank, rate, y, lead)
            # natural() needs only each date's Gram blocks. It gives every
            # July day equal mass, then equal mass to each paired start.
            tapes.append(SimpleNamespace(gram=_gram(actions[trim:], truth[trim:])))
    weights = (
        natural(tapes)
        if lead or warmup
        else np.asarray(original["weights"]["average"], dtype=float)
    )
    if (
        weights.shape != (4, 3)
        or not np.isfinite(weights).all()
        or weights.min() < 0
        or not np.allclose(weights.sum(1), 1, atol=1e-12, rtol=0)
    ):
        raise ValueError("invalid July weights")
    return weights, delta


@contextmanager
def train(stage, folder, *, warmup=False):
    """Yield predict(grid, lead) and serializable fit metadata for one instrument."""
    from sklearn.ensemble import HistGradientBoostingClassifier

    from scripts.forecast import PARAM
    from src.venues import sessions, training

    stage, folder = Path(stage), Path(folder)
    original = json.loads((folder / "bybit-fit.json").read_text(encoding="utf8"))
    june = sessions(folder, "train", "bybit")
    july = sessions(folder, "fit", "bybit")
    if (
        original["venue"] != "bybit"
        or min(len(june), len(july)) < 20
        or original["fit_dates"] != len(july)
    ):
        raise ValueError("inconsistent Bybit fit coverage")

    banks, info = {}, {}
    with ExitStack() as stack:
        for lead in (0, 1):
            if lead:
                x, targets = _early_training(stage, june)
            else:
                x, targets = training(stage, "bybit", june)
                if len(x) != original["train_rows"]:
                    raise ValueError("ordinary training count changed")
            models = [
                HistGradientBoostingClassifier(**PARAM).fit(x, targets[:, k]) for k in range(5)
            ]
            native = stack.enter_context(Forest(*export(models)))
            weights, error = _calibration(
                stage, july, lead, models, native, original, warmup=warmup
            )
            banks[lead] = native, weights
            info[str(lead)] = dict(
                horizons=list(range(lead, lead + 5)),
                train_dates=len(june),
                train_rows=len(x),
                fit_dates=len(july),
                fit_starts_per_date=N - TRIM if warmup else (N if lead else N + 1),
                weights=weights.tolist(),
                max_abs_difference=error,
            )
            del models, x, targets

        def predict(grid, lead):
            if (
                isinstance(lead, (bool, np.bool_))
                or not isinstance(lead, (int, np.integer))
                or lead not in banks
            ):
                raise ValueError("lead must be 0 or 1")
            return _forecast(*banks[lead], grid, int(lead), warmup=warmup)

        yield predict, info
