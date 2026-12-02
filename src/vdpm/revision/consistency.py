"""Recompute every quantity the reviewer questioned (points 17-22).

All values follow from Table 1 and Eqs. (4.1)-(4.5) with the speed and radius
stated explicitly in each row. Nothing here is fitted.
"""

from __future__ import annotations

import math
from typing import Any

from ..models import AeroSetup, Environment, Vehicle
from ..physics import max_cornering_speed
from ..reference import SETUP_A as SETUP_A
from ..reference import SETUP_B as SETUP_B
from ..reference import VEHICLE as TABLE1_VEHICLE

G = 9.81
RHO = 1.225
A = 1.5
M = 800.0
MU = 1.5


def forces(setup: AeroSetup, v: float) -> tuple[float, float]:
    q = 0.5 * RHO * v * v * A
    return q * setup.drag_coefficient, q * setup.downforce_coefficient


def corner(setup: AeroSetup, v: float, r: float) -> dict[str, float]:
    fd, fdf = forces(setup, v)
    fc = M * v * v / r
    grip = MU * (M * G + fdf)
    return {
        "speed_mps": v,
        "radius_m": r,
        "drag_N": fd,
        "downforce_N": fdf,
        "demand_N": fc,
        "grip_N": grip,
        "reserve_N": grip - fc,
        "margin": (grip - fc) / fc,
        "a_req_g": v * v / r / G,
        "a_max_g": grip / M / G,
        "a_reserve_g": (grip - fc) / M / G,
        "feasible": float(grip >= fc),
    }


def speed_from_drag(setup: AeroSetup, drag_n: float) -> float:
    return math.sqrt(drag_n / (0.5 * RHO * A * setup.drag_coefficient))


def vmax(setup: AeroSetup, r: float) -> float:
    k = 0.5 * RHO * setup.downforce_coefficient * A
    return max_cornering_speed(M, r, MU, G, k)


def point18_forces() -> list[dict[str, Any]]:
    """Forces of both setups at every speed that appears in the manuscript."""
    rows = []
    implied = speed_from_drag(SETUP_A, 2410.0)
    for label, v in (
        ("Table 2 / case study", 30.0),
        ("speed implied by Fig. 3/6 drag 2.41 kN", implied),
        ("Fig. 4 inlet speed", 70.0),
    ):
        for s in (SETUP_A, SETUP_B):
            fd, fdf = forces(s, v)
            rows.append(
                {
                    "source": label,
                    "setup": s.name,
                    "speed_mps": v,
                    "speed_kmh": v * 3.6,
                    "C_D": s.drag_coefficient,
                    "C_DF": s.downforce_coefficient,
                    "drag_N": fd,
                    "downforce_N": fdf,
                }
            )
    return rows


def point19_lateral() -> list[dict[str, Any]]:
    """Lateral force for the accelerations printed in Fig. 7, and the model's own values."""
    rows = []
    for s, a_g, v_kmh in ((SETUP_A, 1.65, 215.0), (SETUP_B, 2.46, 262.0)):
        rows.append(
            {
                "setup": s.name,
                "fig7_a_g": a_g,
                "fig7_force_kN": {"Setup A": 6.91, "Setup B": 10.29}[s.name],
                "correct_force_kN": M * a_g * G / 1000.0,
                "fig7_speed_kmh": v_kmh,
                "model_a_max_g_at_fig7_speed": MU * (G + forces(s, v_kmh / 3.6)[1] / M) / G,
                "model_a_max_g_at_30mps": MU * (G + forces(s, 30.0)[1] / M) / G,
                "radius_for_fig7_speed_at_limit_m": None,
            }
        )
        # radius at which the Fig. 7 speed is exactly the grip limit
        v = v_kmh / 3.6
        a_lim = MU * (G + forces(s, v)[1] / M)
        rows[-1]["radius_for_fig7_speed_at_limit_m"] = v * v / a_lim
    return rows


def point20_margins() -> list[dict[str, Any]]:
    out = []
    for s in (SETUP_A, SETUP_B):
        c = corner(s, 30.0, 60.0)
        fig8 = {"Setup A": (0.63, 2.36, 0.65), "Setup B": (0.92, 4.78, 1.45)}[s.name]
        out.append(
            {
                "setup": s.name,
                "table2_margin": c["margin"],
                "fig8_margin": fig8[0],
                "reserve_kN": c["reserve_N"] / 1000,
                "fig8_reserve_kN": fig8[1],
                "a_reserve_g": c["a_reserve_g"],
                "fig8_a_reserve_g": fig8[2],
                "a_reserve_implied_by_fig8_force_g": fig8[1] * 1000 / M / G,
            }
        )
    return out


def point21_speed_sweep(r: float = 60.0) -> list[dict[str, Any]]:
    rows = []
    for v_kmh in range(60, 301, 5):
        v = v_kmh / 3.6
        row: dict[str, Any] = {"speed_kmh": v_kmh, "radius_m": r}
        for s in (SETUP_A, SETUP_B):
            c = corner(s, v, r)
            row[f"margin_{s.name[-1]}"] = c["margin"]
            row[f"a_max_g_{s.name[-1]}"] = c["a_max_g"]
            row["a_req_g"] = c["a_req_g"]
        rows.append(row)
    return rows


def point21_vmax(
    radii: tuple[float, ...] = (20, 30, 46, 60, 80, 100, 150, 200, 300),
) -> list[dict[str, Any]]:
    rows = []
    for r in radii:
        row: dict[str, Any] = {"radius_m": r}
        for s in (SETUP_A, SETUP_B):
            vm = vmax(s, r)
            row[f"vmax_kmh_{s.name[-1]}"] = vm * 3.6 if math.isfinite(vm) else math.inf
        rows.append(row)
    return rows


def point22_gate_cases() -> list[dict[str, Any]]:
    """Both feasible (r = 60 m), gate decides (r = 46 m), neither feasible (r = 40 m), at 30 m/s."""
    rows = []
    for label, r in (
        ("both feasible", 60.0),
        ("gate changes the decision", 46.0),
        ("neither feasible", 40.0),
    ):
        for s in (SETUP_A, SETUP_B):
            c = corner(s, 30.0, r)
            rows.append({"case": label, "setup": s.name, **c})
    return rows


def critical_radius_rows() -> list[dict[str, Any]]:
    out = []
    for s in (SETUP_A, SETUP_B):
        k = 0.5 * RHO * s.downforce_coefficient * A
        out.append({"setup": s.name, "k_kg_per_m": k, "critical_radius_m": M / (MU * k)})
    return out


def check_inputs() -> None:
    assert (
        TABLE1_VEHICLE.mass == M
        and TABLE1_VEHICLE.reference_area == A
        and TABLE1_VEHICLE.friction == MU
    )
    assert Environment().air_density == RHO
    assert isinstance(TABLE1_VEHICLE, Vehicle)
