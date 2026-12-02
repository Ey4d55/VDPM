"""Point 28 (identical inputs across circuits) and point 29 (verification bundle)."""

from __future__ import annotations

import copy

from vdpm.golden import build_golden_cases
from vdpm.research.bundle import compare_values
from vdpm.research.crosscircuit import cross_circuit, screenshot_audit, shared_inputs


def test_every_circuit_uses_the_same_inputs():
    rows = cross_circuit()
    assert len(rows) == 6
    assert {r.circuit for r in rows} == {"Circuit A", "Circuit B", "Circuit C"}
    assert len({r.inputs_sha256 for r in rows}) == 1
    assert len({r.run_inputs_sha256 for r in rows}) == 1


def test_inputs_are_table_1():
    inp = shared_inputs()
    assert inp["vehicle"] == {"mass_kg": 800.0, "reference_area_m2": 1.5, "friction": 1.5}
    assert inp["environment"] == {"air_density_kgm3": 1.225, "gravity_mps2": 9.81}
    assert inp["setups"] == [
        {"name": "Setup A", "C_D": 0.8, "C_DF": 2.5},
        {"name": "Setup B", "C_D": 1.1, "C_DF": 3.5},
    ]
    assert inp["corner_demand_a_ref_mps2"] == 15.0
    assert (inp["gate"], inp["normalisation"]) == ("strict", "ratio")


def test_selection_on_identical_inputs():
    best = {r.circuit: r.setup for r in cross_circuit() if r.rank == 1}
    assert best == {"Circuit A": "Setup A", "Circuit B": "Setup A", "Circuit C": "Setup B"}


def test_old_screenshots_reproduce_to_the_printed_digits():
    published = [r for r in screenshot_audit() if r.variant == "as published"]
    assert len(published) == 3
    assert all(r.matches_printed for r in published)


def test_circuit_a_selection_came_from_the_changed_setup_a():
    rows = {r.variant: r for r in screenshot_audit() if r.circuit == "Circuit A"}
    assert rows["as published"].recommended == "Setup B"
    assert rows["Table 1 inputs"].recommended == "Setup A"
    assert rows["only setup_a C_D -> 0.94"].recommended == "Setup A"
    assert rows["only setup_a C_DF -> 1.55"].recommended == "Setup A"
    assert rows["only setup_a -> 0.94/1.55"].recommended == "Setup B"


def test_compare_values_counts_and_detects_differences():
    ref = build_golden_cases()
    same = compare_values(ref, copy.deepcopy(ref))
    assert same["mismatches"] == 0
    assert same["max_rel_difference"] == 0.0
    assert same["corner_cases"] == len(ref["corner_cases"])
    other = copy.deepcopy(ref)
    other["corner_cases"][0]["output"]["drag"] *= 1 + 1e-6
    diff = compare_values(ref, other)
    assert diff["mismatches"] == 1
    assert diff["worst_value"].endswith("drag")
