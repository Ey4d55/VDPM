"""Quasi-steady-state lap-time simulation (independent reference model).

Notation: x forward, y left, z up. Wheel order FL, FR, RL, RR.

Tyre force potential of wheel w with vertical load ``Fz_w``::

    Fx_pot = mu_track * (mu_x + dmu_x/dFz * (Fz_w - Fz0)) * Fz_w
    Fy_pot = mu_track * (mu_y + dmu_y/dFz * (Fz_w - Fz0)) * Fz_w

with ``dmu/dFz < 0`` (load sensitivity). Combined use is limited by the
friction ellipse ``(Fx/Fx_pot)^n + (Fy/Fy_pot)^n <= 1``.

Wheel loads::

    Fz_FL = m g lr/(2L) - a_x m h/(2L) - a_y m (lr/L) h/t_f + 0.5 * 0.5 rho Cz_f A v^2
    Fz_FR = m g lr/(2L) - a_x m h/(2L) + a_y m (lr/L) h/t_f + 0.5 * 0.5 rho Cz_f A v^2
    Fz_RL = m g lf/(2L) + a_x m h/(2L) - a_y m (lf/L) h/t_r + 0.5 * 0.5 rho Cz_r A v^2
    Fz_RR = m g lf/(2L) + a_x m h/(2L) + a_y m (lf/L) h/t_r + 0.5 * 0.5 rho Cz_r A v^2

(positive ``a_y`` = left turn, loading the right-hand wheels). Steady-state
axle lateral forces are ``m a_y lr/L`` (front) and ``m a_y lf/L`` (rear).

Solver: (1) the largest steady-state speed at every point of the racing line
(``a_x`` = 0 with the rear axle supplying drag and rolling resistance), (2) a
forward pass limited by power and rear-tyre traction, (3) a backward pass
limited by four-wheel braking, both with the ellipse and load transfer, and
(4) the point-wise minimum. The lap is closed by starting both passes at the
slowest apex.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from numpy.typing import NDArray

__all__ = ["LapResult", "QSSVehicle", "nominal_f1_vehicle", "simulate_lap", "steady_state_vmax"]


@dataclass(frozen=True)
class QSSVehicle:
    """Parameters of the reference vehicle (SI units)."""

    mass: float
    lf: float  # CoG to front axle
    lr: float  # CoG to rear axle
    h_cog: float
    track_f: float
    track_r: float
    area: float  # aerodynamic reference area A
    cd: float  # drag coefficient on A
    cz_f: float  # front downforce coefficient on A
    cz_r: float  # rear downforce coefficient on A
    rho: float
    g: float
    power: float  # power at the driven wheels, W
    f_roll: float
    mux_f: float
    muy_f: float
    mux_r: float
    muy_r: float
    fz0: float
    dmux_dfz: float
    dmuy_dfz: float
    ellipse_n: float = 2.0
    mu_track: float = 1.0

    @property
    def wheelbase(self) -> float:
        return self.lf + self.lr

    @property
    def cz(self) -> float:
        return self.cz_f + self.cz_r

    @property
    def aero_balance_front(self) -> float:
        return self.cz_f / self.cz

    def with_aero(self, cd: float, cz: float, balance_front: float) -> QSSVehicle:
        return replace(self, cd=cd, cz_f=cz * balance_front, cz_r=cz * (1.0 - balance_front))


def nominal_f1_vehicle(mass: float = 800.0, area: float = 1.5, rho: float = 1.225) -> QSSVehicle:
    """Open F1 parameter set of Heilmeier et al. (2019), file ``F1_Shanghai.ini``.

    Geometry, tyres, rolling resistance and aero balance are taken from that
    parameter set. Mass, reference area and air density are those of the
    manuscript (Table 1) so that both models share every common input.
    The published aero data are ``c_w*A = 1.56 m^2``, ``c_z,f*A = 2.20 m^2``,
    ``c_z,r*A = 2.68 m^2``; they are expressed here on ``A``.
    Wheel power: (575 kW engine + 120 kW electric) x 0.96 gearbox efficiency.
    """
    return QSSVehicle(
        mass=mass,
        lf=1.968,
        lr=1.632,
        h_cog=0.335,
        track_f=1.6,
        track_r=1.6,
        area=area,
        cd=1.56 / area,
        cz_f=2.20 / area,
        cz_r=2.68 / area,
        rho=rho,
        g=9.81,
        power=(575e3 + 120e3) * 0.96,
        f_roll=0.03,
        mux_f=1.65,
        muy_f=1.85,
        mux_r=1.95,
        muy_r=2.15,
        fz0=3000.0,
        dmux_dfz=-5.0e-5,
        dmuy_dfz=-5.0e-5,
        ellipse_n=2.0,
    )


# --------------------------------------------------------------------------- #
# Tyre loads and potentials (vectorised over points)
# --------------------------------------------------------------------------- #


def _loads(
    veh: QSSVehicle, v: NDArray[Any], ax: NDArray[Any], ay: NDArray[Any]
) -> tuple[NDArray[Any], ...]:
    m, g, L, h = veh.mass, veh.g, veh.wheelbase, veh.h_cog
    q = 0.5 * veh.rho * v * v * veh.area
    stat_f = 0.5 * m * g * veh.lr / L
    stat_r = 0.5 * m * g * veh.lf / L
    lon = 0.5 * m * h / L * ax
    lat_f = m * (veh.lr / L) * h / veh.track_f * ay
    lat_r = m * (veh.lf / L) * h / veh.track_r * ay
    aero_f = 0.5 * q * veh.cz_f
    aero_r = 0.5 * q * veh.cz_r
    fl = stat_f - lon - lat_f + aero_f
    fr = stat_f - lon + lat_f + aero_f
    rl = stat_r + lon - lat_r + aero_r
    rr = stat_r + lon + lat_r + aero_r
    return tuple(np.maximum(x, 30.0) for x in (fl, fr, rl, rr))


def _pots(veh: QSSVehicle, fz: NDArray[Any], front: bool) -> tuple[NDArray[Any], NDArray[Any]]:
    mux = veh.mux_f if front else veh.mux_r
    muy = veh.muy_f if front else veh.muy_r
    fx = veh.mu_track * (mux + veh.dmux_dfz * (fz - veh.fz0)) * fz
    fy = veh.mu_track * (muy + veh.dmuy_dfz * (fz - veh.fz0)) * fz
    return np.maximum(fx, 0.0), np.maximum(fy, 0.0)


def _resist(veh: QSSVehicle, v: NDArray[Any]) -> NDArray[Any]:
    return np.asarray(0.5 * veh.rho * v * v * veh.area * veh.cd + veh.f_roll * veh.mass * veh.g)


def _steady_feasible(veh: QSSVehicle, v: NDArray[Any], kappa: NDArray[Any]) -> NDArray[Any]:
    """True where steady cornering at speed v and curvature kappa is possible (a_x = 0)."""
    ay = v * v * kappa
    fl, fr, rl, rr = _loads(veh, v, np.zeros_like(v), ay)
    _, fy_fl = _pots(veh, fl, True)
    _, fy_fr = _pots(veh, fr, True)
    fx_rl, fy_rl = _pots(veh, rl, False)
    fx_rr, fy_rr = _pots(veh, rr, False)
    L = veh.wheelbase
    need_f = veh.mass * np.abs(ay) * veh.lr / L
    need_r = veh.mass * np.abs(ay) * veh.lf / L
    need_x = _resist(veh, v)  # supplied by the rear axle (RWD)
    cap_fy_f = fy_fl + fy_fr
    cap_fx_r = fx_rl + fx_rr
    cap_fy_r = fy_rl + fy_rr
    n = veh.ellipse_n
    ok_f = need_f <= cap_fy_f
    with np.errstate(divide="ignore", invalid="ignore"):
        use_r = (need_x / cap_fx_r) ** n + (need_r / cap_fy_r) ** n
    ok_r = use_r <= 1.0
    ok_p = need_x * v <= veh.power
    return np.asarray(ok_f & ok_r & ok_p)


def top_speed(veh: QSSVehicle) -> float:
    """Power-limited top speed on a straight: P = (F_D + F_roll) v."""
    lo, hi = 1.0, 200.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if float(_resist(veh, np.array([mid]))[0]) * mid <= veh.power:
            lo = mid
        else:
            hi = mid
    return lo


def steady_state_vmax(
    veh: QSSVehicle,
    kappa: NDArray[Any],
    v_cap: float | None = None,
    n_scan: int = 160,
    n_bisect: int = 40,
) -> NDArray[Any]:
    """Largest speed reachable from rest with steady cornering possible all the way.

    For every curvature the speed is scanned upward from 2 m/s; the first
    infeasible level brackets the limit, which is then bisected. Speeds are
    capped at the power-limited top speed.
    """
    kappa = np.abs(np.asarray(kappa, dtype=float))
    vtop = v_cap if v_cap is not None else top_speed(veh)
    levels = np.linspace(2.0, vtop, n_scan)
    vmax = np.full_like(kappa, vtop)
    lo = np.full_like(kappa, levels[0])
    found = np.zeros(kappa.shape, dtype=bool)
    hi = np.full_like(kappa, vtop)
    for vl in levels[1:]:
        feas = _steady_feasible(veh, np.full_like(kappa, vl), kappa)
        newly = (~feas) & (~found)
        hi = np.where(newly, vl, hi)
        found |= newly
        lo = np.where(~found, vl, lo)
    for _ in range(n_bisect):
        mid = 0.5 * (lo + hi)
        feas = _steady_feasible(veh, mid, kappa)
        lo = np.where(found & feas, mid, lo)
        hi = np.where(found & ~feas, mid, hi)
    vmax = np.where(found, lo, vtop)
    return vmax


def _ax_accel(veh: QSSVehicle, v: float, kappa: float, ax_guess: float) -> float:
    """Longitudinal acceleration available when accelerating (power and rear traction)."""
    ax = ax_guess
    va = np.array([v])
    for _ in range(3):
        ay = v * v * kappa
        _, _, rl, rr = _loads(veh, va, np.array([ax]), np.array([ay]))
        fx_rl, fy_rl = _pots(veh, rl, False)
        fx_rr, fy_rr = _pots(veh, rr, False)
        need_r = veh.mass * abs(ay) * veh.lf / veh.wheelbase
        cap_y = float(fy_rl[0] + fy_rr[0])
        cap_x = float(fx_rl[0] + fx_rr[0])
        use = min(1.0, (need_r / cap_y) ** veh.ellipse_n) if cap_y > 0 else 1.0
        fx_tyre = cap_x * (1.0 - use) ** (1.0 / veh.ellipse_n)
        fx_pow = veh.power / max(v, 1.0)
        fx = min(fx_tyre, fx_pow)
        ax = (fx - float(_resist(veh, va)[0])) / veh.mass
    return ax


def _ax_brake(veh: QSSVehicle, v: float, kappa: float, ax_guess: float) -> float:
    """Magnitude of deceleration available when braking (four wheels, drag helps)."""
    ax = ax_guess  # negative
    va = np.array([v])
    for _ in range(3):
        ay = v * v * kappa
        fl, fr, rl, rr = _loads(veh, va, np.array([ax]), np.array([ay]))
        L = veh.wheelbase
        dec = 0.0
        for (w1, w2), front, share in (((fl, fr), True, veh.lr / L), ((rl, rr), False, veh.lf / L)):
            fx1, fy1 = _pots(veh, w1, front)
            fx2, fy2 = _pots(veh, w2, front)
            need = veh.mass * abs(ay) * share
            cap_y = float(fy1[0] + fy2[0])
            cap_x = float(fx1[0] + fx2[0])
            use = min(1.0, (need / cap_y) ** veh.ellipse_n) if cap_y > 0 else 1.0
            dec += cap_x * (1.0 - use) ** (1.0 / veh.ellipse_n)
        decel = (dec + float(_resist(veh, va)[0])) / veh.mass
        ax = -decel
    return -ax


@dataclass(frozen=True)
class LapResult:
    lap_time: float
    speed: NDArray[Any]  # m/s at each point
    vmax_steady: NDArray[Any]
    ds: float


def simulate_lap(veh: QSSVehicle, kappa: NDArray[Any], ds: float) -> LapResult:
    """Closed-lap QSS simulation on a racing line sampled every ``ds`` metres."""
    kappa = np.asarray(kappa, dtype=float)
    n = len(kappa)
    vlim = steady_state_vmax(veh, kappa)
    start = int(np.argmin(vlim))
    order = np.r_[start:n, 0:start]
    k_o = kappa[order]
    vl_o = vlim[order]
    # forward pass
    vf = np.empty(n + 1)
    vf[0] = vl_o[0]
    ax = 0.0
    for i in range(n):
        ax = _ax_accel(veh, vf[i], abs(k_o[i]), ax)
        v2 = vf[i] ** 2 + 2.0 * ax * ds
        vnext = math.sqrt(max(v2, 1.0))
        vf[i + 1] = min(vnext, vl_o[(i + 1) % n])
    # backward pass
    vb = np.empty(n + 1)
    vb[n] = vl_o[0]
    axb = -10.0
    for i in range(n, 0, -1):
        dec = _ax_brake(veh, vb[i], abs(k_o[i % n]), axb)
        axb = -dec
        v2 = vb[i] ** 2 + 2.0 * dec * ds
        vb[i - 1] = min(math.sqrt(v2), vl_o[i - 1])
    v_o = np.minimum(vf, vb)[:n]
    v = np.empty(n)
    v[order] = v_o
    vv = np.r_[v, v[0]]
    lap = float(np.sum(2.0 * ds / (vv[:-1] + vv[1:])))
    return LapResult(lap_time=lap, speed=v, vmax_steady=vlim, ds=ds)
