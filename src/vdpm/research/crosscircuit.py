"""Cross-circuit comparison on identical inputs, plus a reproducibility manifest.

Every setup is evaluated on circuits A, B and C with exactly the same vehicle,
environment, setup coefficients, corner demand ``a_ref``, gate and
normalisation. Only the circuit changes. The inputs are written out once and
hashed, so a reader can confirm that every row of the table used them.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .. import __version__, reference
from ..circuits import CASE_STUDY_LATERAL_ACCELERATION, REFERENCE_SUMMARIES, reference_circuit
from ..models import AeroSetup, Environment, Vehicle
from ..scoring import rank_setups

__all__ = [
    "OLD_SCREENSHOTS",
    "AuditRow",
    "CrossCircuitRow",
    "cross_circuit",
    "inputs_digest",
    "run_manifest",
    "screenshot_audit",
    "shared_inputs",
]


def shared_inputs(
    vehicle: Vehicle = reference.VEHICLE,
    environment: Environment = reference.ENVIRONMENT,
    setups: Sequence[AeroSetup] = (reference.SETUP_A, reference.SETUP_B),
    lateral_acceleration: float = CASE_STUDY_LATERAL_ACCELERATION,
    gate: str = "strict",
    normalisation: str = "ratio",
) -> dict[str, Any]:
    """The single input set used for every circuit, as plain data."""
    return {
        "vehicle": {
            "mass_kg": vehicle.mass,
            "reference_area_m2": vehicle.reference_area,
            "friction": vehicle.friction,
        },
        "environment": {
            "air_density_kgm3": environment.air_density,
            "gravity_mps2": environment.gravity,
        },
        "setups": [
            {"name": s.name, "C_D": s.drag_coefficient, "C_DF": s.downforce_coefficient}
            for s in setups
        ],
        "corner_demand_a_ref_mps2": lateral_acceleration,
        "gate": gate,
        "normalisation": normalisation,
        "weights_rule": "w_M = 0.2, w_D = 0.8 s, w_G = 0.8 (1 - s); s = circuit straight fraction",
        "circuits": {k: asdict(v) for k, v in REFERENCE_SUMMARIES.items()},
    }


def inputs_digest(inputs: dict[str, Any]) -> str:
    """SHA-256 of the canonical JSON form of ``inputs``."""
    blob = json.dumps(inputs, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class CrossCircuitRow:
    circuit: str
    character: str
    straight_fraction: float
    w_drag: float
    w_grip: float
    w_margin: float
    setup: str
    drag_exposure_n: float
    grip_capacity_n: float
    grip_ratio: float
    min_margin: float
    binding_corner: str
    corners_failed: int
    corners_total: int
    feasible: bool
    drag_penalty_d: float | None
    grip_penalty_q: float | None
    margin_penalty_z: float | None
    score: float | None
    rank: int | None
    ungated_rank: int | None
    inputs_sha256: str
    run_inputs_sha256: str


def cross_circuit(inputs: dict[str, Any] | None = None) -> list[CrossCircuitRow]:
    """Rank the shared setups on every reference circuit with the same inputs."""
    inp = inputs or shared_inputs()
    digest = inputs_digest(inp)
    v, e = inp["vehicle"], inp["environment"]
    vehicle = Vehicle(
        mass=v["mass_kg"], reference_area=v["reference_area_m2"], friction=v["friction"]
    )
    env = Environment(air_density=e["air_density_kgm3"], gravity=e["gravity_mps2"])
    setups = [AeroSetup(s["name"], s["C_D"], s["C_DF"]) for s in inp["setups"]]
    rows: list[CrossCircuitRow] = []
    for key in inp["circuits"]:
        circuit = reference_circuit(key, inp["corner_demand_a_ref_mps2"])
        ranking = rank_setups(
            vehicle,
            setups,
            circuit,
            environment=env,
            gate=inp["gate"],
            normalisation=inp["normalisation"],
        )
        ungated = rank_setups(
            vehicle,
            setups,
            circuit,
            environment=env,
            gate="none",
            normalisation=inp["normalisation"],
        )
        ungated_rank = {x.name: x.rank for x in ungated.entries}
        # Hash of the objects actually passed for this circuit (everything except the circuit).
        run_digest = inputs_digest(
            {
                "vehicle": [vehicle.mass, vehicle.reference_area, vehicle.friction],
                "environment": [env.air_density, env.gravity],
                "setups": [[s.name, s.drag_coefficient, s.downforce_coefficient] for s in setups],
                "a_ref": circuit.metadata["lateral_acceleration"],
                "gate": ranking.gate,
                "normalisation": ranking.normalisation,
            }
        )
        w = ranking.weights
        for entry in ranking.entries:
            ev = entry.evaluation
            rows.append(
                CrossCircuitRow(
                    circuit=circuit.name,
                    character=str(circuit.metadata.get("character", "")),
                    straight_fraction=circuit.straight_fraction,
                    w_drag=w.drag,
                    w_grip=w.grip,
                    w_margin=w.margin,
                    setup=entry.name,
                    drag_exposure_n=ev.drag_exposure,
                    grip_capacity_n=ev.grip_capacity,
                    grip_ratio=ev.grip_ratio,
                    min_margin=ev.min_margin,
                    binding_corner=ev.corner_label(ev.binding_corner),
                    corners_failed=len(ev.failed_corners),
                    corners_total=len(ev.corners),
                    feasible=ev.feasible,
                    drag_penalty_d=entry.drag_penalty,
                    grip_penalty_q=entry.grip_penalty,
                    margin_penalty_z=entry.margin_penalty,
                    score=entry.score,
                    rank=entry.rank,
                    ungated_rank=ungated_rank[entry.name],
                    inputs_sha256=digest,
                    run_inputs_sha256=run_digest,
                )
            )
    return rows


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
            cwd=Path(__file__).resolve().parent,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def _git_dirty() -> bool | None:
    """True if code, tests or golden data differ from the commit (results are ignored)."""
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain", "--", "src", "web/src", "tests", "scripts", "golden"],
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
            cwd=Path(__file__).resolve().parents[3],
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return bool(out.stdout.strip())


def _version(module: str) -> str | None:
    try:
        from importlib.metadata import version

        return version(module)
    except Exception:
        return None


def run_manifest(seed: int, samples: int, inputs: dict[str, Any]) -> dict[str, Any]:
    """Everything needed to reproduce a run: code version, environment, seed, inputs hash."""
    return {
        "vdpm_version": __version__,
        "git_commit": _git_commit(),
        "code_differs_from_commit": _git_dirty(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy": _version("numpy"),
        "matplotlib": _version("matplotlib"),
        "seed": seed,
        "monte_carlo_samples_per_circuit": samples,
        "inputs_sha256": inputs_digest(inputs),
        "command": f"vdpm research --seed {seed} --samples {samples}",
    }


# --------------------------------------------------------------------------- #
# Audit of the earlier dashboard screenshots (manuscript Figs 9-11)
# --------------------------------------------------------------------------- #

#: Inputs read from the three earlier dashboard screenshots. Fields not listed
#: were at the Table 1 values in those screenshots (mass 800 kg, area 1.5 m^2,
#: friction 1.5, gravity 9.81 m/s^2, w_M 0.2, ratio normalisation, strict gate).
OLD_SCREENSHOTS: dict[str, dict[str, Any]] = {
    "pic 1 (Circuit B)": {
        "circuit": "B",
        "a_ref": 18.5,
        "air_density": 1.075,
        "setup_a": (0.82, 3.00),
        "setup_b": (1.10, 3.50),
        "printed": {"Setup A": 0.0477, "Setup B": 0.0977},
    },
    "pic 2 (Circuit A)": {
        "circuit": "A",
        "a_ref": 15.0,
        "air_density": 1.225,
        "setup_a": (0.94, 1.55),
        "setup_b": (1.10, 3.50),
        "printed": {"Setup B": 0.0838, "Setup A": 0.1406},
    },
    "pic 3 (Circuit C)": {
        "circuit": "C",
        "a_ref": 15.0,
        "air_density": 1.225,
        "setup_a": (0.80, 2.50),
        "setup_b": (1.10, 3.50),
        "printed": {"Setup B": 0.0611, "Setup A": 0.0889},
    },
}

_TABLE1: dict[str, Any] = {
    "a_ref": CASE_STUDY_LATERAL_ACCELERATION,
    "air_density": reference.ENVIRONMENT.air_density,
    "setup_a": (reference.SETUP_A.drag_coefficient, reference.SETUP_A.downforce_coefficient),
    "setup_b": (reference.SETUP_B.drag_coefficient, reference.SETUP_B.downforce_coefficient),
}


@dataclass(frozen=True, slots=True)
class AuditRow:
    screenshot: str
    variant: str
    circuit: str
    a_ref_mps2: float
    air_density_kgm3: float
    setup_a_cd: float
    setup_a_cdf: float
    setup_b_cd: float
    setup_b_cdf: float
    score_setup_a: float | None
    score_setup_b: float | None
    recommended: str
    printed_setup_a: float | None
    printed_setup_b: float | None
    matches_printed: bool | None


def _score_pair(circuit: str, p: dict[str, Any]) -> tuple[float | None, float | None, str]:
    setups = [AeroSetup("Setup A", *p["setup_a"]), AeroSetup("Setup B", *p["setup_b"])]
    ranking = rank_setups(
        reference.VEHICLE,
        setups,
        reference_circuit(circuit, p["a_ref"]),
        environment=Environment(p["air_density"], reference.ENVIRONMENT.gravity),
    )
    by = {e.name: e.score for e in ranking.entries}
    best = ranking.best
    return by["Setup A"], by["Setup B"], best.name if best else "none eligible"


def screenshot_audit() -> list[AuditRow]:
    """Recompute each earlier screenshot, its Table 1 version and one change at a time.

    For each screenshot: ``as published`` (its own inputs, checked against the
    printed scores to 4 decimals), ``Table 1 inputs`` (same circuit, every input
    at Table 1) and one row per changed input, applied alone to Table 1.
    """
    rows: list[AuditRow] = []
    for label, shot in OLD_SCREENSHOTS.items():
        key = shot["circuit"]
        variants: list[tuple[str, dict[str, Any]]] = [
            ("as published", shot),
            ("Table 1 inputs", _TABLE1),
        ]
        for field in ("a_ref", "air_density", "setup_a", "setup_b"):
            if shot[field] == _TABLE1[field]:
                continue
            if field.startswith("setup_"):
                # Each coefficient alone, then both together.
                old, new = _TABLE1[field], shot[field]
                if old[0] != new[0]:
                    variants.append(
                        (f"only {field} C_D -> {new[0]}", _TABLE1 | {field: (new[0], old[1])})
                    )
                if old[1] != new[1]:
                    variants.append(
                        (f"only {field} C_DF -> {new[1]}", _TABLE1 | {field: (old[0], new[1])})
                    )
                if old[0] != new[0] and old[1] != new[1]:
                    variants.append((f"only {field} -> {new[0]}/{new[1]}", _TABLE1 | {field: new}))
            else:
                variants.append((f"only {field} -> {shot[field]}", _TABLE1 | {field: shot[field]}))
        for name, p in variants:
            sa, sb, best = _score_pair(key, p)
            printed = shot["printed"] if name == "as published" else None
            match = None
            if printed is not None:
                match = (
                    sa is not None
                    and sb is not None
                    and round(sa, 4) == printed["Setup A"]
                    and round(sb, 4) == printed["Setup B"]
                )
            rows.append(
                AuditRow(
                    screenshot=label,
                    variant=name,
                    circuit=f"Circuit {key}",
                    a_ref_mps2=p["a_ref"],
                    air_density_kgm3=p["air_density"],
                    setup_a_cd=p["setup_a"][0],
                    setup_a_cdf=p["setup_a"][1],
                    setup_b_cd=p["setup_b"][0],
                    setup_b_cdf=p["setup_b"][1],
                    score_setup_a=sa,
                    score_setup_b=sb,
                    recommended=best,
                    printed_setup_a=None if printed is None else printed["Setup A"],
                    printed_setup_b=None if printed is None else printed["Setup B"],
                    matches_printed=match,
                )
            )
    return rows
