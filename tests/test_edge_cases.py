"""Edge cases, mirrored one for one in web/src/engine/edge.test.ts."""

from __future__ import annotations

import math

import pytest

from vdpm.models import AeroSetup, Circuit, Environment, Segment, SegmentKind, Vehicle
from vdpm.physics import critical_radius, downforce_factor, evaluate_corner
from vdpm.scoring import CircuitWeights, rank_setups

A = AeroSetup("Setup A", 0.80, 2.50)
B = AeroSetup("Setup B", 1.10, 3.50)


def circuit(corners: list[tuple[float, float]], straight: bool = True) -> Circuit:
    segments: list[Segment] = []
    for i, (r, v) in enumerate(corners):
        segments.append(Segment(SegmentKind.CORNER, 100.0, v, r, name=f"T{i + 1}"))
        if straight:
            segments.append(Segment(SegmentKind.STRAIGHT, 300.0, 60.0, name=f"S{i + 1}"))
    return Circuit("Test", tuple(segments))


def test_every_setup_fails(vehicle, env):
    c = circuit([(20.0, 40.0)])  # 80 m/s^2 demand, far above the available grip
    r = rank_setups(vehicle, [A, B], c, environment=env)
    assert all(not e.eligible and e.score is None and e.rank is None for e in r.entries)
    assert r.best is None
    ungated = rank_setups(vehicle, [A, B], c, environment=env, gate="none")
    assert all(e.score is not None for e in ungated.entries)


def test_exact_ties_share_the_rank(vehicle, env):
    copy = AeroSetup("Setup A copy", A.drag_coefficient, A.downforce_coefficient)
    r = rank_setups(vehicle, [A, copy], circuit([(60.0, 30.0)]), environment=env)
    assert [e.rank for e in r.entries] == [1, 1]
    assert [e.score for e in r.entries] == [0.0, 0.0]


def test_single_setup(vehicle, env):
    e = rank_setups(vehicle, [B], circuit([(60.0, 30.0)]), environment=env).entries[0]
    assert (e.rank, e.score, e.drag_penalty, e.grip_penalty, e.margin_penalty) == (1, 0, 0, 0, 0)


def test_zero_downforce(vehicle, env):
    c = evaluate_corner(vehicle, AeroSetup("Flat", 0.8, 0.0), 30.0, 60.0, env)
    assert c.downforce == 0.0
    assert c.available_grip == 1.5 * 800 * 9.81
    assert c.critical_radius == math.inf
    assert c.grip_limited


def test_margin_exactly_zero_is_feasible():
    # m v^2 / r = 1000 * 10^2 / 10 = 10 000 N = mu m g with mu = 1, g = 10, no downforce.
    veh, env = Vehicle(1000.0, 1.0, 1.0), Environment(1.0, 10.0)
    flat = AeroSetup("Flat", 1.0, 0.0)
    c = evaluate_corner(veh, flat, 10.0, 10.0, env)
    assert c.required_force == 10000.0
    assert c.available_grip == 10000.0
    assert c.margin == 0.0
    assert c.feasible
    assert rank_setups(veh, [flat], circuit([(10.0, 10.0)]), environment=env).entries[0].eligible


def test_critical_radius_boundary():
    # k = 0.5 rho C_DF A = 1, so r* = m / (mu k) = 1000 m exactly.
    veh, env = Vehicle(1000.0, 2.0, 1.0), Environment(1.0, 10.0)
    s = AeroSetup("S", 1.0, 1.0)
    assert downforce_factor(1.0, 1.0, 2.0) == 1.0
    assert critical_radius(1000.0, 1.0, 1.0) == 1000.0
    at = evaluate_corner(veh, s, 50.0, 1000.0, env)
    assert at.critical_radius == 1000.0
    assert not at.grip_limited
    assert at.max_cornering_speed == math.inf
    below = evaluate_corner(veh, s, 50.0, 999.0, env)
    assert below.grip_limited
    assert math.isfinite(below.max_cornering_speed)


def test_empty_circuit_rejected():
    with pytest.raises(ValueError, match="at least one segment"):
        Circuit("Empty", ())
    with pytest.raises(ValueError, match="at least one corner"):
        Circuit("Drag strip", (Segment(SegmentKind.STRAIGHT, 400.0, 60.0, name="S1"),))


@pytest.mark.parametrize(
    "build",
    [
        lambda: Vehicle(-1.0, 1.5, 1.5),
        lambda: Vehicle(800.0, 0.0, 1.5),
        lambda: Environment(math.nan, 9.81),
        lambda: AeroSetup("X", -0.1, 2.5),
        lambda: AeroSetup("X", 0.8, -1.0),
        lambda: circuit([(-5.0, 30.0)]),
        lambda: circuit([(60.0, 0.0)]),
        lambda: CircuitWeights(0.5, 0.5, 0.5),
    ],
)
def test_invalid_inputs_rejected(build):
    with pytest.raises(ValueError):
        build()


def test_invalid_rankings_rejected(vehicle, env):
    c = circuit([(60.0, 30.0)])
    with pytest.raises(ValueError, match="at least one setup"):
        rank_setups(vehicle, [], c, environment=env)
    with pytest.raises(ValueError, match="unique"):
        rank_setups(vehicle, [A, A], c, environment=env)
    with pytest.raises(ValueError):
        evaluate_corner(vehicle, A, math.inf, 60.0, env)
