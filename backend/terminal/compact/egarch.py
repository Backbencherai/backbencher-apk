"""EGARCH loops from egarch.c, with the same arguments as the Numba versions."""
from __future__ import annotations

import ctypes as ct
import logging
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
LIB = Path(__file__).with_name("libegarch.so")  # built by scripts/vercel_bundle.sh
_D = ct.POINTER(ct.c_double)


def _load():
    try:
        lib = ct.CDLL(str(LIB))
    except OSError as e:  # another processor type, for example: same answers, about fifty times slower
        log.warning("compiled EGARCH loops unavailable, using Python: %s", e)
        return None
    lib.eg_filter.argtypes = [_D, _D, _D, ct.c_long, ct.c_long, ct.c_double, ct.c_double, _D]
    lib.eg_simulate.argtypes = [_D, ct.c_double, _D, _D, ct.c_long, ct.c_double, _D, ct.c_long, ct.c_long, _D]
    lib.eg_filter.restype = lib.eg_simulate.restype = None
    return lib


_lib = _load()


def _a(x) -> np.ndarray:
    return np.ascontiguousarray(x, dtype=np.float64)


def _p(x: np.ndarray):
    return x.ctypes.data_as(_D)


def filter_(p, r, x, lv0, eabs, lv) -> None:
    p, r, x = _a(p), _a(r), _a(x)
    if _lib:
        _lib.eg_filter(_p(p), _p(r), _p(x), len(r), x.shape[1], lv0, eabs, _p(lv))
        return
    mu, om, al, ga, be = p[:5].tolist()
    drive, v = (x @ p[5:]).tolist(), float(lv0)
    out = [v]
    for ret, d in zip(r.tolist(), drive, strict=True):
        z = (ret - mu) * np.exp(-0.5 * v)
        v = min(max(om + be * v + al * (abs(z) - eabs) + ga * z + d, -20.0), 20.0)
        out.append(v)
    lv[:] = out


def simulate(p, lv1, xT, rho, eabs, z) -> np.ndarray:
    p, xT, rho, z = _a(p), _a(xT), _a(rho), _a(z)
    n, h = z.shape
    if _lib:
        mean = np.empty(h)
        _lib.eg_simulate(_p(p), lv1, _p(xT), _p(rho), len(xT), eabs, _p(z), n, h, _p(mean))
        return mean
    lv, mean = np.full(n, float(lv1)), np.empty(h)
    for s in range(h):
        mean[s] = np.exp(lv).mean()
        lv = np.clip(p[1] + p[4] * lv + p[2] * (np.abs(z[:, s]) - eabs) + p[3] * z[:, s] + float((p[5:] * xT * rho ** (s + 1)).sum()), -20, 20)
    return mean
