"""Modules added for the revised manuscript: single-corner corrections, aero map,
point-mass and reference lap models, real circuits, study statistics and the GCI."""

from __future__ import annotations

import importlib.util
import itertools
import math
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
pytest.importorskip("scipy")

import numpy as np

from vdpm.reference import SETUP_A, SETUP_B
from vdpm.reference_model.lapsim import nominal_f1_vehicle, simulate_lap, steady_state_vmax
from vdpm.revision import consistency as cons
from vdpm.revision.aeromap import (
    BASELINE_CAR,
    FRONT_WING,
    REAR_WING,
    SectionMap,
    build_candidates,
    finite_wing,
    load_section_map,
)
from vdpm.revision.pointmass import pointmass_lap
from vdpm.revision.study import kendall, penalties, selection_metrics, spearman, weights

ROOT = Path(__file__).resolve().parents[1]


def _analyze_module():
    spec = importlib.util.spec_from_file_location("cfd_analyze", ROOT / "cfd" / "analyze.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.path.insert(0, str(ROOT / "cfd"))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(ROOT / "cfd"))
    return mod


# --------------------------------------------------------------------------- #
# Reviewer points 19-22: values quoted in Section 6.1
# --------------------------------------------------------------------------- #


def test_point19_force_for_stated_accelerations():
    # 800 kg at 1.65 g and 2.46 g
    assert pytest.approx(12_949, abs=1) == 800 * 1.65 * 9.81
    assert pytest.approx(19_306, abs=1) == 800 * 2.46 * 9.81
    a = cons.corner(SETUP_A, 30.0, 60.0)
    b = cons.corner(SETUP_B, 30.0, 60.0)
    assert a["a_max_g"] == pytest.approx(1.895, abs=5e-4)
    assert b["a_max_g"] == pytest.approx(2.053, abs=5e-4)


def test_point20_margins_and_reserves():
    a = cons.corner(SETUP_A, 30.0, 60.0)
    b = cons.corner(SETUP_B, 30.0, 60.0)
    assert a["margin"] == pytest.approx(0.239, abs=5e-4)
    assert b["margin"] == pytest.approx(0.343, abs=5e-4)
    assert a["reserve_N"] == pytest.approx(2873, abs=1)
    assert b["reserve_N"] == pytest.approx(4113, abs=1)
    assert a["a_reserve_g"] == pytest.approx(0.366, abs=5e-4)
    assert b["a_reserve_g"] == pytest.approx(0.524, abs=5e-4)


def test_point21_margin_decreases_with_speed_and_vmax_is_root():
    for setup in (SETUP_A, SETUP_B):
        margins = [cons.corner(setup, v, 60.0)["margin"] for v in np.linspace(10, 90, 41)]
        assert all(m2 < m1 for m1, m2 in itertools.pairwise(margins))
        vm = cons.vmax(setup, 60.0)
        assert cons.corner(setup, vm, 60.0)["margin"] == pytest.approx(0.0, abs=1e-12)
    assert cons.vmax(SETUP_A, 60.0) * 3.6 == pytest.approx(124.2, abs=0.05)
    assert cons.vmax(SETUP_B, 60.0) * 3.6 == pytest.approx(133.9, abs=0.05)


def test_point21_critical_radius():
    rows = {r["setup"]: r["critical_radius_m"] for r in cons.critical_radius_rows()}
    assert rows[SETUP_A.name] == pytest.approx(232.2, abs=0.05)
    assert rows[SETUP_B.name] == pytest.approx(165.9, abs=0.05)
    # beyond r*, the simplified model has no grip-limited speed
    assert math.isinf(cons.vmax(SETUP_B, 200.0))


def test_point22_gate_cases():
    rows = {(r["case"], r["setup"]): r for r in cons.point22_gate_cases()}
    a46 = rows[("gate changes the decision", SETUP_A.name)]
    b46 = rows[("gate changes the decision", SETUP_B.name)]
    assert a46["demand_N"] == pytest.approx(15_652, abs=1)
    assert a46["margin"] == pytest.approx(-0.0498, abs=5e-5)
    assert b46["margin"] == pytest.approx(0.0294, abs=5e-5)
    assert not a46["feasible"] and b46["feasible"]
    assert all(rows[("both feasible", s.name)]["feasible"] for s in (SETUP_A, SETUP_B))
    assert not any(rows[("neither feasible", s.name)]["feasible"] for s in (SETUP_A, SETUP_B))


def test_point18_speed_from_drag():
    assert cons.speed_from_drag(SETUP_A, 2410.0) == pytest.approx(57.26, abs=0.005)
    v = cons.speed_from_drag(SETUP_A, 2410.0)
    assert cons.forces(SETUP_B, v)[0] == pytest.approx(3313.8, abs=0.1)


# --------------------------------------------------------------------------- #
# Aero map and car-level candidates
# --------------------------------------------------------------------------- #


def _section_map(scale: float = 1.0) -> SectionMap:
    front = {
        (a, h): (scale * (0.5 + 0.1 * a + 0.4 * (0.35 - h)), 0.01 + 0.001 * a)
        for a in (0.0, 6.0, 12.0)
        for h in (0.15, 0.22, 0.35)
    }
    rear = {a: (scale * (0.45 + 0.1 * a), 0.01 + 0.0012 * a) for a in (0.0, 6.0, 12.0)}
    return SectionMap(front=front, rear=rear, source="synthetic")


def test_finite_wing_lifting_line():
    are = FRONT_WING.effective_aspect_ratio
    cl3, cd3 = finite_wing(1.2, 0.02, FRONT_WING)
    assert cl3 == pytest.approx(1.2 * are / (are + 2))
    assert cd3 == pytest.approx(0.02 + cl3**2 / (math.pi * FRONT_WING.oswald * are))
    assert FRONT_WING.area == pytest.approx(0.54) and REAR_WING.area == pytest.approx(0.4275)


def test_central_candidate_is_the_baseline_car():
    cands = build_candidates(_section_map())
    assert len(cands) == 27
    central = next(
        c for c in cands if (c.front_alpha, c.rear_alpha, c.h_over_c) == (6.0, 6.0, 0.22)
    )
    assert central.cw_a == pytest.approx(BASELINE_CAR["cw_A"])
    assert central.czf_a == pytest.approx(BASELINE_CAR["czf_A"])
    assert central.czr_a == pytest.approx(BASELINE_CAR["czr_A"])
    # more wing angle gives more downforce and more drag
    by = {(c.front_alpha, c.rear_alpha, c.h_over_c): c for c in cands}
    assert by[(12.0, 12.0, 0.22)].cz_a > central.cz_a > by[(0.0, 0.0, 0.22)].cz_a
    assert by[(12.0, 12.0, 0.22)].cw_a > central.cw_a > by[(0.0, 0.0, 0.22)].cw_a
    assert 0 < central.balance_front < 1
    s = central.setup(1.5)
    assert s.drag_coefficient == pytest.approx(1.56 / 1.5)
    assert s.downforce_coefficient == pytest.approx(4.88 / 1.5)


def test_non_physical_composition_is_rejected():
    sm = _section_map()
    bad = SectionMap(
        front={k: (v[0] - 10.0 if k[0] == 0.0 else v[0], v[1]) for k, v in sm.front.items()},
        rear=sm.rear,
        source="bad",
    )
    with pytest.raises(ValueError, match="non-physical"):
        build_candidates(bad)


def test_load_section_map_roundtrip(tmp_path):
    p = tmp_path / "aeromap_2d.csv"
    p.write_text(
        "element,alpha_deg,h_over_c,cl_downforce,cd,cl_osc,cd_osc,case\n"
        "front,6.0,0.22,1.30,0.020,0,0,FW\n"
        "rear,6.0,,1.10,0.018,0,0,RW\n",
        encoding="utf8",
    )
    sm = load_section_map(p)
    assert sm.front[(6.0, 0.22)] == (1.30, 0.020)
    assert sm.rear[6.0] == (1.10, 0.018)
    p.write_text(
        "element,alpha_deg,h_over_c,cl_downforce,cd,cl_osc,cd_osc,case\nbody,6.0,,1.0,0.1,0,0,X\n",
        encoding="utf8",
    )
    with pytest.raises(ValueError, match="unknown element"):
        load_section_map(p)


# --------------------------------------------------------------------------- #
# Lap models
# --------------------------------------------------------------------------- #


def test_pointmass_on_a_circle_matches_closed_form():
    r, ds, n = 80.0, 5.0, 101
    mass, mu, cz_a = 800.0, 1.6, 4.0
    kappa = np.full(n, 1.0 / r)
    k = 0.5 * 1.225 * cz_a
    vmax = math.sqrt(mu * mass * 9.81 / (mass / r - mu * k))
    # without resistances the car holds the grip-limited speed of Eq. (3) all the way round
    t0 = pointmass_lap(kappa, ds, mass, mu, cw_a=1e-12, cz_a=cz_a, power=700e3, f_roll=0.0)
    assert t0 == pytest.approx(n * ds / vmax, rel=1e-9)
    # with drag, the friction circle leaves no force to overcome it at the limit, so it is slower
    t = pointmass_lap(kappa, ds, mass, mu, cw_a=1.5, cz_a=cz_a, power=700e3)
    assert n * ds / vmax < t < 1.01 * n * ds / vmax


def test_pointmass_on_a_straight_runs_at_power_limited_top_speed():
    n, ds = 400, 5.0
    t = pointmass_lap(np.zeros(n), ds, 800.0, 1.6, cw_a=1.5, cz_a=4.0, power=700e3)
    # top speed solves (0.5 rho cwA v^2 + f_r m g) v = P
    lo, hi = 1.0, 200.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        lo, hi = (
            (mid, hi)
            if (0.5 * 1.225 * 1.5 * mid**2 + 0.03 * 800 * 9.81) * mid <= 700e3
            else (lo, mid)
        )
    assert t == pytest.approx(n * ds / lo, rel=1e-6)


def test_reference_model_constant_radius_and_downforce_monotonicity():
    veh = nominal_f1_vehicle()
    kappa = np.full(200, 1.0 / 120.0)
    lap = simulate_lap(veh, kappa, 5.0)
    vss = steady_state_vmax(veh, kappa)
    assert np.allclose(lap.speed[: len(kappa)], vss, rtol=1e-6)
    more = veh.with_aero(veh.cd, veh.cz * 1.2, veh.aero_balance_front)
    assert simulate_lap(more, kappa, 5.0).lap_time < lap.lap_time


# --------------------------------------------------------------------------- #
# Study statistics
# --------------------------------------------------------------------------- #


def test_rank_statistics_reference_values():
    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    assert kendall(x, x) == pytest.approx(1.0)
    assert kendall(x, -x) == pytest.approx(-1.0)
    assert spearman(x, x**3) == pytest.approx(1.0)
    # one discordant pair of ten: tau = (9 - 1) / 10
    assert kendall(x, np.array([1.0, 2.0, 3.0, 5.0, 4.0])) == pytest.approx(0.8)
    assert math.isnan(kendall(x[:2], x[:2]))


def test_penalties_are_ratio_to_best_over_the_pool():
    D = np.array([100.0, 120.0, 90.0])
    G = np.array([10.0, 12.0, 8.0])
    R = np.array([1.2, 1.5, 0.9])
    pool = R >= 1.0
    p = penalties(D, G, R, pool)
    assert np.isnan(p[2]).all()
    assert p[0, 0] == 0.0 and p[1, 0] == pytest.approx(1 - 100 / 120)
    assert p[1, 1] == 0.0 and p[0, 1] == pytest.approx(1 - 10 / 12)
    assert p[1, 2] == 0.0 and p[0, 2] == pytest.approx(1 - 1.2 / 1.5)


def test_weights_sum_to_one_and_clip():
    for s in (0.0, 0.3, 0.9):
        for th0, th1, wm in ((0.0, 1.0, 0.2), (-0.5, 2.0, 0.0), (0.4, -1.0, 0.4)):
            w = weights(s, th0, th1, wm)
            assert w.sum() == pytest.approx(1.0) and (w >= 0).all()
    assert weights(0.3, 0.0, 1.0, 0.2) == pytest.approx([0.24, 0.56, 0.2])
    assert weights(0.9, 0.5, 1.0, 0.0) == pytest.approx([1.0, 0.0, 0.0])


def test_selection_metrics_regret_and_gate():
    laps = np.array([80.0, 79.5, 81.0, 79.0])
    score = np.array([0.3, 0.1, 0.5, 0.2])
    m = selection_metrics(score, laps)
    assert m["pick"] == 1 and m["regret_s"] == pytest.approx(0.5)
    # the gate forbids candidate 1; the truth pool forbids candidate 3
    allowed = np.array([True, False, True, True])
    pool = np.array([True, True, True, False])
    g = selection_metrics(score, laps, allowed, pool)
    assert g["pick"] == 3 and g["pick_feasible"] == 0.0
    assert g["regret_s"] == pytest.approx(79.0 - 79.5)  # negative: infeasible pick


# --------------------------------------------------------------------------- #
# Grid Convergence Index (Celik et al. 2008)
# --------------------------------------------------------------------------- #


def test_gci_recovers_order_and_extrapolated_value():
    gci = _analyze_module().gci
    r, p, phi0, c = math.sqrt(2.0), 2.0, 1.0, 0.05
    h1, h2, h3 = 1.0, r, r * r
    f = [phi0 + c * h**p for h in (h1, h2, h3)]
    out = gci(*f, h1, h2, h3)
    assert out["convergence"] == "monotonic"
    assert out["p"] == pytest.approx(2.0, abs=1e-8)
    assert out["phi_ext"] == pytest.approx(phi0, abs=1e-10)
    assert out["gci_fine"] == pytest.approx(1.25 * abs((f[0] - f[1]) / f[0]) / (r**2 - 1))


def test_gci_oscillatory_uses_half_range():
    gci = _analyze_module().gci
    out = gci(1.00, 1.02, 0.99, 1.0, 1.4, 2.0)
    assert out["convergence"] == "oscillatory"
    assert out["gci_fine"] == pytest.approx(0.5 * (1.02 - 0.99) / 1.00)


def test_adopted_uncertainty_rules():
    mod = _analyze_module()
    r = math.sqrt(2.0)
    # credible observed order: Celik GCI is kept
    f = [1.0 + 0.05 * h**1.5 for h in (1.0, r, r * r)]
    res = mod.gci(*f, 1.0, r, r * r)
    u = mod.adopted_uncertainty(res, f[1], f[2])
    assert u["u_fine"] == res["gci_fine"] and "Celik" in u["u_method"]
    # observed order far below the formal order: Roache, Fs = 3, p = 2
    f = [1.000, 1.010, 1.0199]
    res = mod.gci(*f, 1.0, r, r * r)
    assert res["p"] < 1.0
    u = mod.adopted_uncertainty(res, f[1], f[2])
    assert u["u_fine"] == pytest.approx(3 * 0.010 / (r**2 - 1))
    assert u["u_medium"] == pytest.approx(3 * abs(f[2] - f[1]) / f[1] / (r**2 - 1))
    # oscillatory: half range
    res = mod.gci(1.00, 1.02, 0.99, 1.0, r, r * r)
    u = mod.adopted_uncertainty(res, 1.02, 0.99)
    assert u["u_fine"] == pytest.approx(0.015)
