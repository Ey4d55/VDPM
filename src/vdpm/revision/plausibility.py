"""Plausibility of the reference lap-time model against measured qualifying laps.

The reference model (:mod:`vdpm.reference_model`) with the open F1 parameter
set is run on every TUM racing line and compared with the fastest qualifying
lap of the 2018 season (2017 for Sepang, which left the calendar after 2017).
The car is set to the 2018 minimum mass including the driver (733 kg, FIA
2018 Formula One Technical Regulations, Art. 4.1) and an air density of
1.18 kg/m^3 (dry air at 101.325 kPa and 25 deg C). Nothing is tuned per track.

This is a sanity check of the ground truth, not a validation of VDPM.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from ..reference_model.lapsim import nominal_f1_vehicle, simulate_lap
from ..tracks import F1_TRACKS, load_racing_line

__all__ = ["plausibility"]

DATA = Path(__file__).resolve().parents[3] / "data" / "laptimes" / "qualifying_2014_2019.csv"
MASS_2018 = 733.0
RHO = 1.18


def measured(
    season: int = 2018, fallback: int = 2017, path: Path = DATA
) -> dict[str, tuple[int, float]]:
    with open(path, newline="", encoding="utf8") as fh:
        rows = list(csv.DictReader(fh))
    out: dict[str, tuple[int, float]] = {}
    for yr in (fallback, season):  # season overrides fallback
        for r in rows:
            if int(r["season"]) == yr:
                out[r["track"]] = (yr, float(r["fastest_qualifying_lap_s"]))
    return out


def plausibility() -> tuple[list[dict[str, object]], dict[str, float]]:
    veh = nominal_f1_vehicle(mass=MASS_2018, rho=RHO)
    meas = measured()
    rows: list[dict[str, object]] = []
    for t in F1_TRACKS:
        line = load_racing_line(t)
        sim = simulate_lap(veh, line.kappa, line.ds).lap_time
        yr, m = meas[t]
        rows.append(
            {
                "track": t,
                "season": yr,
                "measured_s": m,
                "simulated_s": sim,
                "error_s": sim - m,
                "error_pct": 100 * (sim - m) / m,
            }
        )
    err = np.array([r["error_pct"] for r in rows], dtype=float)
    sim_all = np.array([r["simulated_s"] for r in rows], dtype=float)
    mea = np.array([r["measured_s"] for r in rows], dtype=float)
    stats = {
        "tracks": len(rows),
        "mean_error_pct": float(err.mean()),
        "mean_abs_error_pct": float(np.abs(err).mean()),
        "max_abs_error_pct": float(np.abs(err).max()),
        "pearson_r": float(np.corrcoef(sim_all, mea)[0, 1]),
        "mass_kg": MASS_2018,
        "air_density": RHO,
    }
    return rows, stats
