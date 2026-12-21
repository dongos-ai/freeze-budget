"""Maximal safe issue under a delayed stream of final labels."""

import ctypes as ct
from functools import lru_cache
from operator import index
from pathlib import Path

import numpy as np

from .reserve import DEN, GRID, Guarded, L, STEPS, _observed, quantize


@lru_cache(maxsize=1)
def _native():
    f = ct.CDLL(str(Path(__file__).resolve().parents[1] / "build" / "late.so")).late_ticket
    p, i = ct.c_void_p, ct.c_int
    f.argtypes = [p,p,p,i,i,i,p,p]
    f.restype = i
    return f


def _range(x, upper):
    if isinstance(x, (bool,np.bool_)) or not isinstance(x,(int,np.integer)) or not 0<=x<=upper:
        raise ValueError(f"expected an integer from 0 to {upper}")
    return index(x)


def from_ticks(base, target, labels, floor_ppm=49, delay=1):
    """Replay integer-grid forecasts directly, without requantizing saved tapes.

    Labels use the original slot indices. -1 means never revealed. Supply one
    explicit label or -1 per slot, even for the unconsumed tail.
    """
    floor_ppm,delay = _range(floor_ppm,99),_range(delay,L)
    def ticks(p):
        a=np.array(_observed(p),order="C",copy=True)
        if (a.ndim!=3 or a.shape[1:]!=(L,3) or not 1<=len(a)<=3_000_000
            or a.dtype.kind not in "iu" or a.min()<0 or a.max()>GRID
            or (a.sum(axis=2)!=GRID).any()):
            raise ValueError("invalid simplex on the integer grid")
        return a.astype(np.int64,copy=False)
    base,target=ticks(base),ticks(target)
    n=len(base)
    y=np.array(_observed(labels),order="C",copy=True)
    if (base.shape!=target.shape or y.shape!=(n+L-1,) or y.dtype.kind not in "iu"
            or int(y.min())< -1 or int(y.max())>2):
        raise ValueError("mismatched inputs or invalid settlement")
    y=y.astype(np.int32,copy=False)
    levels=np.empty(n,dtype=np.int32)
    charges=np.empty((n,2),dtype=np.float64)
    status=_native()(base.ctypes.data,target.ctypes.data,y.ctypes.data,n,floor_ppm,delay,
                     levels.ctypes.data,charges.ctypes.data)
    if status:
        raise ArithmeticError(f"late account rejected at status {status}")
    predictions=(base*STEPS+(target-base)*levels[:,None,None])/DEN
    return Guarded(levels,predictions,charges,base,target)


def protect_late(base,proposal,labels,floor_ppm=49,delay=1):
    """At start i the last due label is i-2-delay. Unknowns stay unknown."""
    return from_ticks(quantize(base),quantize(proposal),labels,floor_ppm,delay)
