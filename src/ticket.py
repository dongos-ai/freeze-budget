"""Run the delayed all-schedule safeguard using the native integer account."""

import ctypes as ct
from functools import lru_cache
from operator import index
from pathlib import Path

import numpy as np

from .reserve import DEN, Guarded, STEPS, _native_labels, quantize


@lru_cache(maxsize=1)
def _call():
    f = ct.CDLL(str(Path(__file__).resolve().parents[1]/"build"/"ticket.so")).ticket
    p, i = ct.c_void_p, ct.c_int
    f.argtypes = [p,p,p,i,i,p,p]
    f.restype = i
    return f


def protect_ticket(base, proposal, labels, floor_ppm=49):
    """Return all levels, forecasts and the account's settled and reserved costs.

    Each cost is a total over up to nine legal starts, not a per-stall mean.
    Inputs are in publication order. At start i only label i-2 becomes available.
    """
    base, target = quantize(base), quantize(proposal)
    n = len(base)
    if (base.shape!=target.shape or n>3_000_000
        or isinstance(floor_ppm,(bool,np.bool_)) or not isinstance(floor_ppm,(int,np.integer))
        or not 0<=floor_ppm<=99):
        raise ValueError("invalid ticket inputs")
    y = _native_labels(labels, n)
    levels = np.empty(n,np.int32)
    account = np.empty((n,2),np.float64)
    status = _call()(base.ctypes.data, target.ctypes.data, y.ctypes.data, n,
                     index(floor_ppm), levels.ctypes.data, account.ctypes.data)
    if status:
        raise ArithmeticError(f"native ticket failure {status}")
    out = (base*STEPS+(target-base)*levels[:,None,None])/DEN
    return Guarded(levels,out,account,base,target)
