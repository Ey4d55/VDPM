"""Point-mass quasi-steady-state lap time: the "simple lap-time" baseline.

The cheapest lap simulation in common use: the car is a point mass with the
VDPM grip law ``mu_eff (m g + k v^2)``, a circular friction limit shared
between lateral and longitudinal acceleration, drag ``c_w A rho v^2 / 2``,
rolling resistance and a constant wheel power. There is no load transfer,
no aero balance and no tyre load sensitivity, so it uses exactly the
information VDPM uses plus power and the speed trace it computes itself.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from numpy.typing import NDArray

__all__ = ["pointmass_lap"]


def pointmass_lap(
    kappa: NDArray[Any],
    ds: float,
    mass: float,
    mu: float,
    cw_a: float,
    cz_a: float,
    power: float,
    rho: float = 1.225,
    g: float = 9.81,
    f_roll: float = 0.03,
) -> float:
    """Closed-lap time, s."""
    kappa = np.abs(np.asarray(kappa, dtype=float))
    k = 0.5 * rho * cz_a
    kd = 0.5 * rho * cw_a
    roll = f_roll * mass * g
    # power-limited top speed
    lo, hi = 1.0, 200.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if (kd * mid * mid + roll) * mid <= power else (lo, mid)
    vtop = lo
    denom = mass * kappa - mu * k
    with np.errstate(divide="ignore", invalid="ignore"):
        vlim = np.where(denom > 0, np.sqrt(mu * mass * g / np.where(denom > 0, denom, 1.0)), np.inf)
    vlim = np.minimum(vlim, vtop)
    n = len(kappa)
    start = int(np.argmin(vlim))
    order = np.r_[start:n, 0:start]
    kap, vl = kappa[order], vlim[order]

    def spare(v: float, kp: float) -> float:
        grip = mu * (mass * g + k * v * v)
        lat = mass * v * v * kp
        return math.sqrt(max(grip * grip - lat * lat, 0.0))

    vf = np.empty(n + 1)
    vf[0] = vl[0]
    for i in range(n):
        v = vf[i]
        fx = min(spare(v, kap[i]), power / max(v, 1.0)) - kd * v * v - roll
        vf[i + 1] = min(math.sqrt(max(v * v + 2.0 * fx / mass * ds, 1.0)), vl[(i + 1) % n])
    vb = np.empty(n + 1)
    vb[n] = vl[0]
    for i in range(n, 0, -1):
        v = vb[i]
        dec = spare(v, kap[i % n]) + kd * v * v + roll
        vb[i - 1] = min(math.sqrt(v * v + 2.0 * dec / mass * ds), vl[i - 1])
    vv = np.minimum(vf, vb)
    return float(np.sum(2.0 * ds / (vv[:-1] + vv[1:])))
