"""Experiments of the revised manuscript on real circuits (Sec. 7 and 8).

Design
------
* **Candidates.** 100 car-level aero configurations composed from the 2D
  wing-section CFD (:mod:`vdpm.revision.aeromap`): 5 front-wing angles x 4
  front-wing heights x 5 rear-wing angles.
* **Circuits.** The 18 F1 racing lines of the TUM racetrack database
  (:mod:`vdpm.tracks`).
* **Reference ("ground truth").** Lap time and the steady-state cornering
  limit at every apex from the independent quasi-steady-state model
  (:mod:`vdpm.reference_model`), which adds what VDPM omits: tyre load
  sensitivity, load transfer, front/rear aero balance, a friction ellipse,
  power-limited acceleration and four-wheel braking.
* **Split.** Tracks sorted by straight fraction and assigned alternately to
  training and test (9 + 9); additionally leave-one-track-out
  cross-validation over all 18.
* **Frozen calibration on training tracks only.** (i) ``mu_eff``: the median
  friction that makes the VDPM grip law reproduce the reference cornering
  limit of the baseline car at the grip-limited apexes; (ii) the score
  weights: ``w_D = (1 - w_M) sigma(s)``, ``w_G = (1 - w_M)(1 - sigma(s))``
  with ``sigma(s) = clip(theta0 + theta1 s, 0, 1)``, chosen by grid search to
  maximise the mean Kendall tau between the VDPM score and the reference
  lap time.
* **H1 (feasibility).** For corner-speed factors ``lambda``, agreement between
  the VDPM gate and the reference model on whether a candidate can hold every
  target apex speed ``lambda v_baseline``.
* **H2 (ranking).** On held-out tracks: Kendall tau and Spearman rho between
  score and reference lap time, top-1 regret (s) and top-5 hit rate; for the
  gated decision, regret against the fastest reference-feasible candidate.
* **Baselines.** Drag-only, downforce-only, efficiency (C_DF/C_D), the
  manuscript's uncalibrated default weights, ungated VDPM and a point-mass
  quasi-steady-state lap simulation.
* **Ablation.** Calibrated VDPM without the gate, without circuit-dependent
  weights, without the grip term and without the margin term.
* **Uncertainty.** One-at-a-time ranges and a Monte Carlo study of the VDPM
  inputs, with the reference truth held fixed.
* **Runtime.** Wall-clock time of VDPM, the point-mass model and the
  reference model on the same machine.
"""

from __future__ import annotations

import csv
import math
import os
import platform
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..models import Environment, Vehicle
from ..reference_model.lapsim import QSSVehicle, nominal_f1_vehicle, simulate_lap
from ..scoring import CircuitWeights, rank_setups
from ..tracks import F1_TRACKS, RacingLine, load_racing_line
from .aeromap import CENTRAL, Candidate, SectionMap, build_candidates, candidate_name
from .realcircuits import TrackLayout, apexes, layout, vdpm_circuit

LAMBDAS = (0.94, 0.96, 0.98, 1.00, 1.02)
CENTRAL_NAME = candidate_name(CENTRAL[0], CENTRAL[1], CENTRAL[2])
GRID_THETA0 = np.round(np.arange(-1.0, 1.0001, 0.05), 4)
GRID_THETA1 = np.round(np.arange(-2.0, 3.0001, 0.1), 4)
GRID_WM = (0.0, 0.1, 0.2, 0.3, 0.4)
GRIP_LIMITED = 0.98  # apex counts as grip-limited if v_ref < 0.98 v_top


# --------------------------------------------------------------------------- #
# Reference simulations
# --------------------------------------------------------------------------- #


@dataclass
class TrackData:
    name: str
    line: RacingLine
    layout: TrackLayout
    baseline_speed: NDArray[Any]
    apex_index: NDArray[Any]
    apex_radius: NDArray[Any]
    apex_speed: NDArray[Any]  # baseline apex speeds
    corner_len: NDArray[Any]
    straight_len: NDArray[Any]
    straight_speed: NDArray[Any]
    lap: dict[str, float] = field(default_factory=dict)  # candidate -> reference lap time
    vlim: dict[str, NDArray[Any]] = field(default_factory=dict)  # candidate -> ref limit at apexes
    pm_lap: dict[str, float] = field(default_factory=dict)  # candidate -> point-mass lap time

    @property
    def straight_fraction(self) -> float:
        return float(self.straight_len.sum() / (self.straight_len.sum() + self.corner_len.sum()))


def _ref_vehicle(c: Candidate, base: QSSVehicle) -> QSSVehicle:
    return base.with_aero(c.cw_a / base.area, c.cz_a / base.area, c.balance_front)


def _sim_track(
    args: tuple[str, list[Candidate], QSSVehicle],
) -> tuple[str, dict[str, Any], dict[str, Any], NDArray[Any]]:
    name, cands, base = args
    line = load_racing_line(name)
    laps, vl, speed = {}, {}, None
    lay = layout(line)
    apx = None
    for c in cands:
        r = simulate_lap(_ref_vehicle(c, base), line.kappa, line.ds)
        laps[c.name] = r.lap_time
        if c.name == CENTRAL_NAME:
            speed = r.speed
        if apx is None:
            apx = np.array([int(ix[int(np.argmax(np.abs(line.kappa[ix])))]) for ix in lay.corners])
        vl[c.name] = r.vmax_steady[apx]
    assert speed is not None
    return name, laps, vl, speed


def run_reference(
    cands: list[Candidate], base: QSSVehicle, tracks: Sequence[str], workers: int, cache: Path
) -> dict[str, TrackData]:
    """Reference lap time and apex limits for every candidate on every track (cached)."""
    cache.mkdir(parents=True, exist_ok=True)
    out: dict[str, TrackData] = {}
    todo = [t for t in tracks if not (cache / f"{t}.npz").exists()]
    if todo:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for name, laps, vl, speed in ex.map(_sim_track, [(t, cands, base) for t in todo]):
                np.savez(
                    cache / f"{name}.npz",
                    names=np.array(list(laps)),
                    laps=np.array([laps[k] for k in laps]),
                    vlim=np.array([vl[k] for k in laps]),
                    speed=speed,
                )
    for t in tracks:
        z = np.load(cache / f"{t}.npz")
        line = load_racing_line(t)
        lay = layout(line)
        speed = z["speed"]
        ap = apexes(line, lay, speed)
        st = [
            (len(ix) * line.ds, float(np.mean(speed[ix])))
            for k, ix in lay.pieces
            if k == "straight"
        ]
        td = TrackData(
            name=t,
            line=line,
            layout=lay,
            baseline_speed=speed,
            apex_index=np.array([a.index for a in ap]),
            apex_radius=np.array([a.radius for a in ap]),
            apex_speed=np.array([a.baseline_speed for a in ap]),
            corner_len=np.array([a.length for a in ap]),
            straight_len=np.array([s[0] for s in st]),
            straight_speed=np.array([s[1] for s in st]),
        )
        names = [str(n) for n in z["names"]]
        td.lap = dict(zip(names, z["laps"].tolist(), strict=True))
        td.vlim = {n: z["vlim"][i] for i, n in enumerate(names)}
        out[t] = td
    return out


# --------------------------------------------------------------------------- #
# Calibration of mu_eff
# --------------------------------------------------------------------------- #


def implied_mu(td: TrackData, cand: Candidate, base: QSSVehicle, vtop: float) -> NDArray[Any]:
    """Friction that makes ``mu (m g + k v^2) = m v^2 / r`` at the reference limit, per apex.

    Only grip-limited apexes (reference limit below ``GRIP_LIMITED * v_top``)
    are returned.
    """
    v = td.vlim[cand.name]
    k = 0.5 * base.rho * cand.cz_a
    m, g = base.mass, base.g
    mu = m * v * v / td.apex_radius / (m * g + k * v * v)
    return np.asarray(mu[v < GRIP_LIMITED * vtop])


# --------------------------------------------------------------------------- #
# Vectorised VDPM (verified against vdpm.scoring.rank_setups in the tests)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class VdpmInputs:
    mass: float
    mu: float
    rho: float
    g: float
    area: float


def vdpm_terms(
    td: TrackData,
    cd: NDArray[Any],
    cdf: NDArray[Any],
    p: VdpmInputs,
    lam: float,
    speed_scale: float = 1.0,
    radius_scale: float = 1.0,
) -> tuple[NDArray[Any], NDArray[Any], NDArray[Any], NDArray[Any]]:
    """Drag exposure D, grip capacity G, grip ratio R and corner-wise feasibility per candidate."""
    vc = lam * td.apex_speed * speed_scale
    vs = td.straight_speed * speed_scale
    q_s = 0.5 * p.rho * vs * vs
    q_c = 0.5 * p.rho * vc * vc
    lengths = np.r_[td.straight_len, td.corner_len]
    q_all = np.r_[q_s, q_c]
    D = cd * p.area * float(np.sum(lengths * q_all) / lengths.sum())
    grip = p.mu * (p.mass * p.g + np.outer(cdf, q_c) * p.area)  # cand x corner
    G = (grip * td.corner_len).sum(axis=1) / td.corner_len.sum()
    fc = p.mass * vc * vc / (td.apex_radius * radius_scale)
    ratio = grip / fc
    R = ratio.min(axis=1)
    return D, G, R, ratio >= 1.0


def penalties(
    D: NDArray[Any], G: NDArray[Any], R: NDArray[Any], pool: NDArray[Any]
) -> NDArray[Any]:
    """Ratio-to-best penalties (d, q, z), shape (n, 3); NaN outside the pool."""
    out = np.full((len(D), 3), np.nan)
    if pool.any():
        out[pool, 0] = 1.0 - D[pool].min() / D[pool]
        out[pool, 1] = 1.0 - G[pool] / G[pool].max()
        out[pool, 2] = 1.0 - R[pool] / R[pool].max()
    return out


def weights(s: float, theta0: float, theta1: float, wm: float) -> NDArray[Any]:
    sig = min(1.0, max(0.0, theta0 + theta1 * s))
    return np.array([(1 - wm) * sig, (1 - wm) * (1 - sig), wm])


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #


def kendall(x: NDArray[Any], y: NDArray[Any]) -> float:
    from scipy.stats import kendalltau

    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3:
        return float("nan")
    return float(kendalltau(x[ok], y[ok]).statistic)


def spearman(x: NDArray[Any], y: NDArray[Any]) -> float:
    from scipy.stats import spearmanr

    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3:
        return float("nan")
    return float(spearmanr(x[ok], y[ok]).statistic)


def selection_metrics(
    score: NDArray[Any],
    laps: NDArray[Any],
    allowed: NDArray[Any] | None = None,
    truth_pool: NDArray[Any] | None = None,
) -> dict[str, float]:
    """Rank agreement and decision quality of a score (lower = better) against lap time.

    ``allowed`` marks candidates the method may pick (its own gate);
    ``truth_pool`` marks candidates the truth may pick (reference feasibility).
    """
    n = len(score)
    allowed = np.ones(n, bool) if allowed is None else allowed
    truth_pool = np.ones(n, bool) if truth_pool is None else truth_pool
    s = np.where(allowed, score, np.nan)
    out = {"kendall_tau": kendall(s, laps), "spearman_rho": spearman(s, laps)}
    if not allowed.any() or not truth_pool.any():
        out.update(
            {"regret_s": float("nan"), "top5_hit": float("nan"), "pick_feasible": float("nan")}
        )
        return out
    pick = int(np.nanargmin(s))
    best = float(np.min(laps[truth_pool]))
    out["regret_s"] = float(laps[pick] - best)
    top5 = np.argsort(np.where(truth_pool, laps, np.inf))[:5]
    out["top5_hit"] = float(pick in top5)
    out["pick_feasible"] = float(truth_pool[pick])
    out["pick"] = pick
    return out


# --------------------------------------------------------------------------- #
# The study
# --------------------------------------------------------------------------- #


@dataclass
class Study:
    sections: SectionMap
    out: Path
    workers: int = 2
    mass: float = 800.0
    area: float = 1.5
    rho: float = 1.225
    tracks: Sequence[str] = F1_TRACKS
    log: Callable[[str], None] = print

    def __post_init__(self) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        self.base = nominal_f1_vehicle(self.mass, self.area, self.rho)
        self.cands = build_candidates(self.sections)
        self.names = [c.name for c in self.cands]
        self.cd = np.array([c.cw_a / self.area for c in self.cands])
        self.cdf = np.array([c.cz_a / self.area for c in self.cands])
        from ..reference_model.lapsim import top_speed

        self.vtop = top_speed(self.base)

    # ------------------------------------------------------------------ data
    def load(self) -> None:
        t0 = time.perf_counter()
        self.td = run_reference(
            self.cands, self.base, self.tracks, self.workers, self.out / "cache_reference"
        )
        self.log(f"reference laps ready ({time.perf_counter() - t0:.0f} s)")
        order = sorted(self.tracks, key=lambda t: self.td[t].straight_fraction)
        self.train = [t for i, t in enumerate(order) if i % 2 == 0]
        self.test = [t for i, t in enumerate(order) if i % 2 == 1]
        self.laps = {t: np.array([self.td[t].lap[n] for n in self.names]) for t in self.tracks}

    def calibrate_mu(self, tracks: Sequence[str]) -> tuple[float, NDArray[Any]]:
        central = self.cands[self.names.index(CENTRAL_NAME)]
        mus = np.concatenate(
            [implied_mu(self.td[t], central, self.base, self.vtop) for t in tracks]
        )
        return float(np.median(mus)), mus

    def inputs(self, mu: float) -> VdpmInputs:
        return VdpmInputs(self.mass, mu, self.rho, self.base.g, self.area)

    def terms(
        self,
        t: str,
        p: VdpmInputs,
        lam: float,
        cd: NDArray[Any] | None = None,
        cdf: NDArray[Any] | None = None,
        speed_scale: float = 1.0,
        radius_scale: float = 1.0,
    ) -> tuple[NDArray[Any], NDArray[Any], NDArray[Any], NDArray[Any]]:
        return vdpm_terms(
            self.td[t],
            self.cd if cd is None else cd,
            self.cdf if cdf is None else cdf,
            p,
            lam,
            speed_scale,
            radius_scale,
        )

    def ref_feasible(self, t: str, lam: float) -> NDArray[Any]:
        """Reference: can each candidate hold every apex target ``lam * v_baseline``?"""
        td = self.td[t]
        target = lam * td.apex_speed
        # tolerance: the bisection resolution of the reference limit (well below 0.01 m/s)
        return np.array([bool(np.all(td.vlim[n] >= target - 1e-3)) for n in self.names])

    def ref_corner_feasible(self, t: str, lam: float) -> NDArray[Any]:
        td = self.td[t]
        return np.array([td.vlim[n] >= lam * td.apex_speed - 1e-3 for n in self.names])

    # -------------------------------------------------------------- weights
    def penalty_table(
        self, tracks: Sequence[str], p: VdpmInputs, lam: float, gated: bool, **kw: object
    ) -> dict[str, tuple[NDArray[Any], NDArray[Any]]]:
        out = {}
        for t in tracks:
            D, G, R, ok = self.terms(t, p, lam, **kw)  # type: ignore[arg-type]
            pool = np.asarray(ok.all(axis=1), dtype=bool) if gated else np.ones(len(D), bool)
            out[t] = (penalties(D, G, R, pool), pool)
        return out

    def grid_search(
        self,
        pens: dict[str, tuple[NDArray[Any], NDArray[Any]]],
        tracks: Sequence[str],
        theta0s: Sequence[float] = tuple(GRID_THETA0),
        theta1s: Sequence[float] = tuple(GRID_THETA1),
        wms: Sequence[float] = GRID_WM,
    ) -> dict[str, float]:
        """Best (theta0, theta1, w_M) by mean Kendall tau, ties by mean regret."""
        from scipy.stats import rankdata

        best: tuple[float, float, dict[str, float]] | None = None
        th0 = np.asarray(theta0s)[:, None]
        th1 = np.asarray(theta1s)[None, :]
        acc_tau = {wm: np.zeros((len(theta0s), len(theta1s))) for wm in wms}
        acc_reg = {wm: np.zeros((len(theta0s), len(theta1s))) for wm in wms}
        for t in tracks:
            P, pool = pens[t]
            s = self.td[t].straight_fraction
            sig = np.clip(th0 + th1 * s, 0.0, 1.0)  # (a, b)
            laps = self.laps[t][pool]
            Pp = P[pool]
            lap_rank = rankdata(laps)
            for wm in wms:
                # scores for every (a, b): (a, b, n)
                sc = (1 - wm) * (
                    sig[..., None] * Pp[:, 0] + (1 - sig[..., None]) * Pp[:, 1]
                ) + wm * Pp[:, 2]
                acc_tau[wm] += _kendall_grid(sc, laps, lap_rank)
                pick = np.argmin(sc, axis=-1)
                acc_reg[wm] += laps[pick] - laps.min()
        for wm in wms:
            tau = acc_tau[wm] / len(tracks)
            reg = acc_reg[wm] / len(tracks)
            key = np.lexsort((reg.ravel(), -tau.ravel()))[0]
            a, b = np.unravel_index(key, tau.shape)
            cand = (
                float(tau[a, b]),
                -float(reg[a, b]),
                {
                    "theta0": float(theta0s[a]),
                    "theta1": float(theta1s[b]),
                    "w_M": float(wm),
                    "train_kendall_tau": float(tau[a, b]),
                    "train_regret_s": float(reg[a, b]),
                },
            )
            if best is None or (cand[0], cand[1]) > (best[0], best[1]):
                best = cand
        assert best is not None
        return best[2]

    def score(self, t: str, pen: NDArray[Any], w: dict[str, float]) -> NDArray[Any]:
        ww = weights(self.td[t].straight_fraction, w["theta0"], w["theta1"], w["w_M"])
        return np.asarray(pen @ ww)


def _kendall_grid(sc: NDArray[Any], laps: NDArray[Any], lap_rank: NDArray[Any]) -> NDArray[Any]:
    """Kendall tau-b of every score vector in ``sc`` (..., n) against ``laps`` (n,)."""
    n = laps.shape[0]
    iu = np.triu_indices(n, 1)
    dl = np.sign(laps[iu[0]] - laps[iu[1]])
    flat = sc.reshape(-1, n)
    out = np.empty(flat.shape[0])
    n_l = np.count_nonzero(dl)
    for k in range(0, flat.shape[0], 256):
        blk = flat[k : k + 256]
        ds = np.sign(blk[:, iu[0]] - blk[:, iu[1]])
        conc = (ds * dl).sum(axis=1)
        n_s = np.count_nonzero(ds, axis=1)
        out[k : k + 256] = conc / np.sqrt(np.maximum(n_s * n_l, 1))
    del lap_rank
    return out.reshape(sc.shape[:-1])


def machine_info() -> dict[str, str]:
    cpu = ""
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu": cpu,
        "logical_cpus": str(os.cpu_count()),
    }


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    keys: list[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="", encoding="utf8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


def verify_against_scoring(
    study: Study, t: str, mu: float, lam: float, w: dict[str, float]
) -> float:
    """Max |score difference| between the vectorised VDPM and :func:`rank_setups` on one track."""
    td = study.td[t]
    circ = vdpm_circuit(td.line, td.baseline_speed, lam, td.layout)
    veh = Vehicle(mass=study.mass, reference_area=study.area, friction=mu)
    env = Environment(air_density=study.rho, gravity=study.base.g)
    ww = weights(td.straight_fraction, w["theta0"], w["theta1"], w["w_M"])
    cw = CircuitWeights(
        drag=float(ww[0]), grip=float(ww[1]), margin=1.0 - float(ww[0]) - float(ww[1])
    )
    setups = [c.setup(study.area) for c in study.cands]
    rk = rank_setups(veh, setups, circ, cw, env, "ratio", "strict")
    D, G, R, ok = study.terms(t, study.inputs(mu), lam)
    pool = np.asarray(ok.all(axis=1), dtype=bool)
    sc = penalties(D, G, R, pool) @ ww
    diffs = []
    for i, e in enumerate(rk.entries):
        if e.eligible != bool(pool[i]):
            return math.inf
        if e.score is not None:
            diffs.append(abs(e.score - sc[i]))
    return max(diffs) if diffs else 0.0


__all__ = [
    "LAMBDAS",
    "Study",
    "TrackData",
    "VdpmInputs",
    "machine_info",
    "penalties",
    "selection_metrics",
    "vdpm_terms",
    "verify_against_scoring",
    "weights",
    "write_csv",
]
