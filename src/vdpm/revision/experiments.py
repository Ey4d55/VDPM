"""Run every experiment of the revision and write ``results/revision``.

Usage::

    python -m vdpm.revision.experiments --sections results/cfd/aeromap_2d.csv \
        --out results/revision --workers 4

See :mod:`vdpm.revision.study` for the design. All random draws use a fixed
seed, so the outputs are reproducible bit for bit on the same platform.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..reference_model.lapsim import simulate_lap
from ..tracks import F1_TRACKS
from .aeromap import FRONT_WING, REAR_WING, Planform, build_candidates, load_section_map
from .pointmass import pointmass_lap
from .study import (
    CENTRAL_NAME,
    LAMBDAS,
    Study,
    machine_info,
    penalties,
    selection_metrics,
    verify_against_scoring,
    write_csv,
)

SEED = 20261201
N_MC = 500
DEFAULT_W = {"theta0": 0.0, "theta1": 1.0, "w_M": 0.2}  # manuscript: w_D = 0.8 s, w_G = 0.8 (1 - s)


def _mean(xs: Sequence[Any]) -> float:
    v = [x for x in xs if x is not None and math.isfinite(x)]
    return float(np.mean(v)) if v else float("nan")


def _sd(xs: Sequence[Any]) -> float:
    v = [x for x in xs if x is not None and math.isfinite(x)]
    return float(np.std(v, ddof=1)) if len(v) > 1 else float("nan")


def cohen_kappa(tp: int, tn: int, fp: int, fn: int) -> float:
    n = tp + tn + fp + fn
    po = (tp + tn) / n
    pe = ((tp + fp) * (tp + fn) + (tn + fn) * (tn + fp)) / (n * n)
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


class Runner:
    def __init__(
        self,
        sections: Path,
        out: Path,
        workers: int,
        tracks: tuple[str, ...] = F1_TRACKS,
        n_mc: int = N_MC,
    ) -> None:
        self.out = out
        self.n_mc = n_mc
        self.st = Study(load_section_map(sections), out, workers=workers, tracks=tracks)
        self.summary: dict[str, Any] = {"machine": machine_info()}

    # ----------------------------------------------------------------- setup
    def setup(self) -> None:
        st = self.st
        st.load()
        self.mu, mus = st.calibrate_mu(st.train)
        self.mus_train = mus
        self.p = st.inputs(self.mu)
        write_csv(
            self.out / "candidates.csv",
            [
                {
                    "candidate": c.name,
                    "front_alpha_deg": c.front_alpha,
                    "front_h_over_c": c.h_over_c,
                    "rear_alpha_deg": c.rear_alpha,
                    "cw_A_m2": c.cw_a,
                    "czf_A_m2": c.czf_a,
                    "czr_A_m2": c.czr_a,
                    "C_D": c.cw_a / st.area,
                    "C_DF": c.cz_a / st.area,
                    "balance_front": c.balance_front,
                    **c.meta,
                }
                for c in st.cands
            ],
        )
        write_csv(
            self.out / "tracks.csv",
            [
                {
                    "track": t,
                    "split": "train" if t in st.train else "test",
                    "length_m": st.td[t].line.length,
                    "straight_fraction": st.td[t].straight_fraction,
                    "corners": len(st.td[t].apex_radius),
                    "min_apex_radius_m": float(st.td[t].apex_radius.min()),
                    "baseline_lap_s": st.td[t].lap[CENTRAL_NAME],
                }
                for t in st.tracks
            ],
        )
        rows: list[dict[str, Any]] = []
        for t in st.tracks:
            for n in st.names:
                rows.append({"track": t, "candidate": n, "reference_lap_s": st.td[t].lap[n]})
        write_csv(self.out / "reference_laps.csv", rows)
        # mu calibration detail (every track; training tracks define mu_eff)
        central = st.cands[st.names.index(CENTRAL_NAME)]
        rows = []
        for t in st.tracks:
            td = st.td[t]
            v = td.vlim[CENTRAL_NAME]
            k = 0.5 * st.rho * central.cz_a
            for i in range(len(v)):
                mu_i = (
                    st.mass * v[i] ** 2 / td.apex_radius[i] / (st.mass * st.base.g + k * v[i] ** 2)
                )
                rows.append(
                    {
                        "track": t,
                        "split": "train" if t in st.train else "test",
                        "corner": i + 1,
                        "apex_radius_m": td.apex_radius[i],
                        "reference_limit_mps": v[i],
                        "grip_limited": bool(v[i] < 0.98 * st.vtop),
                        "implied_mu": mu_i,
                    }
                )
        write_csv(self.out / "mu_calibration.csv", rows)
        q25, q75 = np.percentile(mus, [25, 75])
        self.summary["mu_eff"] = {
            "value": self.mu,
            "n_apexes": len(mus),
            "q25": float(q25),
            "q75": float(q75),
            "min": float(mus.min()),
            "max": float(mus.max()),
        }
        self.summary["split"] = {"train": st.train, "test": st.test}
        self.summary["v_top_mps"] = st.vtop

    # -------------------------------------------------------------------- H1
    def h1(self) -> None:
        st, p = self.st, self.p
        rows, agg = [], []
        for lam in LAMBDAS:
            tot = {"train": [0, 0, 0, 0, 0, 0], "test": [0, 0, 0, 0, 0, 0]}
            for t in st.tracks:
                _, _, _, ok = st.terms(t, p, lam)
                vd = np.asarray(ok.all(axis=1), dtype=bool)
                rf = st.ref_feasible(t, lam)
                rc = st.ref_corner_feasible(t, lam)
                tp = int(np.sum(vd & rf))
                tn = int(np.sum(~vd & ~rf))
                fp = int(np.sum(vd & ~rf))
                fn = int(np.sum(~vd & rf))
                corner_agree = int(np.sum(ok == rc))
                split = "train" if t in st.train else "test"
                rows.append(
                    {
                        "track": t,
                        "split": split,
                        "lambda": lam,
                        "candidates": len(vd),
                        "both_feasible": tp,
                        "both_infeasible": tn,
                        "vdpm_only_feasible": fp,
                        "reference_only_feasible": fn,
                        "agreement": (tp + tn) / len(vd),
                        "corner_agreement": corner_agree / ok.size,
                    }
                )
                tt = tot[split]
                tt[0] += tp
                tt[1] += tn
                tt[2] += fp
                tt[3] += fn
                tt[4] += corner_agree
                tt[5] += ok.size
            for split, (tp, tn, fp, fn, ca, cn) in tot.items():
                n = tp + tn + fp + fn
                agg.append(
                    {
                        "lambda": lam,
                        "split": split,
                        "decisions": n,
                        "both_feasible": tp,
                        "both_infeasible": tn,
                        "vdpm_only_feasible": fp,
                        "reference_only_feasible": fn,
                        "agreement": (tp + tn) / n,
                        "cohen_kappa": cohen_kappa(tp, tn, fp, fn),
                        "corner_agreement": ca / cn,
                        "reference_feasible_share": (tp + fn) / n,
                    }
                )
        write_csv(self.out / "h1_feasibility_by_track.csv", rows)
        write_csv(self.out / "h1_feasibility.csv", agg)
        self.summary["h1"] = [a for a in agg if a["split"] == "test"]

    # -------------------------------------------------------------------- H2
    def _pm_laps(self) -> None:
        st = self.st
        cache = self.out / "cache_pointmass.json"
        key = f"{self.mu:.12g}"
        data = json.loads(cache.read_text()) if cache.exists() else {}
        if data.get("mu") != key:
            data = {"mu": key, "laps": {}}
            for t in st.tracks:
                line = st.td[t].line
                data["laps"][t] = [
                    pointmass_lap(
                        line.kappa,
                        line.ds,
                        st.mass,
                        self.mu,
                        c.cw_a,
                        c.cz_a,
                        st.base.power,
                        st.rho,
                        st.base.g,
                        st.base.f_roll,
                    )
                    for c in st.cands
                ]
            cache.write_text(json.dumps(data))
        self.pm = {t: np.array(v) for t, v in data["laps"].items()}

    def method_scores(
        self, t: str, w: dict[str, float], gated_pens: NDArray[Any], ungated_pens: NDArray[Any]
    ) -> dict[str, NDArray[Any]]:
        st = self.st
        return {
            "VDPM (calibrated weights)": st.score(t, ungated_pens, w),
            "VDPM (manuscript default weights)": st.score(t, ungated_pens, DEFAULT_W),
            "Drag only": st.cd.copy(),
            "Downforce only": -st.cdf,
            "Efficiency (C_DF/C_D)": -st.cdf / st.cd,
            "Point-mass QSS lap time": self.pm[t],
        }

    def h2(self) -> None:
        st, p = self.st, self.p
        self._pm_laps()
        pens_u = st.penalty_table(st.tracks, p, 1.0, gated=False)
        self.w = st.grid_search(pens_u, st.train)
        self.summary["weights"] = self.w
        rows: list[dict[str, Any]] = []
        for t in st.tracks:
            sc = self.method_scores(t, self.w, None, pens_u[t][0])  # type: ignore[arg-type]
            for m, s in sc.items():
                r = selection_metrics(s, st.laps[t])
                rows.append(
                    {
                        "track": t,
                        "split": "train" if t in st.train else "test",
                        "method": m,
                        **{k: v for k, v in r.items() if k != "pick"},
                        "pick": st.names[int(r["pick"])],
                    }
                )
        write_csv(self.out / "h2_ranking_by_track.csv", rows)
        summ = []
        for m in dict.fromkeys(r["method"] for r in rows):
            for split in ("train", "test"):
                sel = [r for r in rows if r["method"] == m and r["split"] == split]
                summ.append(
                    {
                        "method": m,
                        "split": split,
                        "tracks": len(sel),
                        "kendall_tau_mean": _mean([r["kendall_tau"] for r in sel]),
                        "kendall_tau_sd": _sd([r["kendall_tau"] for r in sel]),
                        "spearman_rho_mean": _mean([r["spearman_rho"] for r in sel]),
                        "regret_mean_s": _mean([r["regret_s"] for r in sel]),
                        "regret_max_s": max(r["regret_s"] for r in sel),
                        "top5_hit_rate": _mean([r["top5_hit"] for r in sel]),
                    }
                )
        write_csv(self.out / "h2_ranking.csv", summ)
        self.summary["h2"] = [s for s in summ if s["split"] == "test"]
        # gated decision at every lambda: pick must hold the corner targets
        grows: list[dict[str, Any]] = []
        for lam in LAMBDAS:
            pens_g = st.penalty_table(st.tracks, p, lam, gated=True)
            for t in st.test:
                truth = st.ref_feasible(t, lam)
                pen_g, pool = pens_g[t]
                sc = self.method_scores(t, self.w, pen_g, pens_u[t][0])
                methods = {
                    "VDPM gated (calibrated weights)": (st.score(t, pen_g, self.w), pool),
                    "VDPM gated (manuscript default weights)": (
                        st.score(t, pen_g, DEFAULT_W),
                        pool,
                    ),
                }
                for m, s in sc.items():
                    methods[m + " (no gate)"] = (s, np.ones(len(s), bool))
                for m, (s, allowed) in methods.items():
                    r = selection_metrics(s, st.laps[t], allowed, truth)
                    grows.append(
                        {
                            "lambda": lam,
                            "track": t,
                            "method": m,
                            "reference_feasible": int(truth.sum()),
                            "allowed": int(allowed.sum()),
                            "regret_s": r["regret_s"],
                            "pick_feasible": r["pick_feasible"],
                            "kendall_tau": r["kendall_tau"],
                        }
                    )
        write_csv(self.out / "gated_decision_by_track.csv", grows)
        gs = []
        for lam in LAMBDAS:
            for m in dict.fromkeys(r["method"] for r in grows):
                sel = [r for r in grows if r["lambda"] == lam and r["method"] == m]
                gs.append(
                    {
                        "lambda": lam,
                        "method": m,
                        "tracks": len(sel),
                        "infeasible_pick_rate": 1.0 - _mean([r["pick_feasible"] for r in sel]),
                        "regret_mean_s": _mean([r["regret_s"] for r in sel]),
                        "kendall_tau_mean": _mean([r["kendall_tau"] for r in sel]),
                    }
                )
        write_csv(self.out / "gated_decision.csv", gs)
        self.summary["gated_decision"] = gs
        self.pens_u = pens_u

    # -------------------------------------------------------------- ablation
    def ablation(self) -> None:
        st, p = self.st, self.p
        pens_u = self.pens_u
        variants: dict[str, dict[str, float]] = {"Full VDPM": self.w}
        variants["No circuit-dependent weights"] = st.grid_search(pens_u, st.train, theta1s=(0.0,))
        variants["No grip term (w_G = 0)"] = st.grid_search(
            pens_u, st.train, theta0s=(1.0,), theta1s=(0.0,)
        )
        variants["No margin term (w_M = 0)"] = st.grid_search(pens_u, st.train, wms=(0.0,))
        variants["No drag term (w_D = 0)"] = st.grid_search(
            pens_u, st.train, theta0s=(0.0,), theta1s=(0.0,)
        )
        rows: list[dict[str, Any]] = []
        lam = 1.0
        pens_g = st.penalty_table(st.test, p, lam, gated=True)
        for name, w in variants.items():
            for gated in (True, False):
                if name != "Full VDPM" and not gated:
                    continue
                label = name if gated else "No feasibility gate"
                taus, regs, feas, regs_u = [], [], [], []
                for t in st.test:
                    truth = st.ref_feasible(t, lam)
                    if gated:
                        s = st.score(t, pens_g[t][0], w)
                        allowed = pens_g[t][1]
                    else:
                        s = st.score(t, pens_u[t][0], w)
                        allowed = np.ones(len(s), bool)
                    r = selection_metrics(s, st.laps[t], allowed, truth)
                    regs.append(r["regret_s"])
                    feas.append(r["pick_feasible"])
                    ru = selection_metrics(st.score(t, pens_u[t][0], w), st.laps[t])
                    taus.append(ru["kendall_tau"])
                    regs_u.append(ru["regret_s"])
                rows.append(
                    {
                        "variant": label,
                        **{k: w[k] for k in ("theta0", "theta1", "w_M")},
                        "test_kendall_tau": _mean(taus),
                        "test_regret_unconstrained_s": _mean(regs_u),
                        "test_regret_gated_lambda1_s": _mean(regs),
                        "test_infeasible_pick_rate_lambda1": 1.0 - _mean(feas),
                    }
                )
        write_csv(self.out / "ablation.csv", rows)
        self.summary["ablation"] = rows

    # ----------------------------------------------------------------- LOOCV
    def loocv(self) -> None:
        st = self.st
        rows: list[dict[str, Any]] = []
        for t in st.tracks:
            others = [x for x in st.tracks if x != t]
            mu, _ = st.calibrate_mu(others)
            p = st.inputs(mu)
            pens = st.penalty_table(st.tracks, p, 1.0, gated=False)
            w = st.grid_search(pens, others)
            s = st.score(t, pens[t][0], w)
            r = selection_metrics(s, st.laps[t])
            rd = selection_metrics(st.score(t, pens[t][0], DEFAULT_W), st.laps[t])
            line = st.td[t].line
            pm = np.array(
                [
                    pointmass_lap(
                        line.kappa,
                        line.ds,
                        st.mass,
                        mu,
                        c.cw_a,
                        c.cz_a,
                        st.base.power,
                        st.rho,
                        st.base.g,
                        st.base.f_roll,
                    )
                    for c in st.cands
                ]
            )
            rp = selection_metrics(pm, st.laps[t])
            rows.append(
                {
                    "held_out": t,
                    "mu_eff": mu,
                    **{k: w[k] for k in ("theta0", "theta1", "w_M")},
                    "kendall_tau": r["kendall_tau"],
                    "regret_s": r["regret_s"],
                    "top5_hit": r["top5_hit"],
                    "default_weights_kendall_tau": rd["kendall_tau"],
                    "default_weights_regret_s": rd["regret_s"],
                    "pointmass_kendall_tau": rp["kendall_tau"],
                    "pointmass_regret_s": rp["regret_s"],
                }
            )
        write_csv(self.out / "loocv.csv", rows)
        self.summary["loocv"] = {
            "kendall_tau_mean": _mean([r["kendall_tau"] for r in rows]),
            "kendall_tau_sd": _sd([r["kendall_tau"] for r in rows]),
            "regret_mean_s": _mean([r["regret_s"] for r in rows]),
            "top5_hit_rate": _mean([r["top5_hit"] for r in rows]),
            "default_kendall_tau_mean": _mean([r["default_weights_kendall_tau"] for r in rows]),
            "default_regret_mean_s": _mean([r["default_weights_regret_s"] for r in rows]),
            "pointmass_kendall_tau_mean": _mean([r["pointmass_kendall_tau"] for r in rows]),
            "pointmass_regret_mean_s": _mean([r["pointmass_regret_s"] for r in rows]),
            "mu_eff_range": [
                min(float(r["mu_eff"]) for r in rows),
                max(float(r["mu_eff"]) for r in rows),
            ],
        }

    # ----------------------------------------------------------- uncertainty
    def ranges(self) -> dict[str, tuple[float, float, float]]:
        """Parameter: (low, nominal, high). Justification in the manuscript, Sec. 8.4."""
        gci = self._gci_bounds()
        q25, q75 = self.summary["mu_eff"]["q25"], self.summary["mu_eff"]["q75"]
        return {
            "mu_eff": (q25, self.mu, q75),
            "mass_kg": (750.0, self.st.mass, 850.0),
            "air_density": (1.15, self.st.rho, 1.25),
            "section_cl_rel": (-gci["cl"], 0.0, gci["cl"]),
            "section_cd_rel": (-gci["cd"], 0.0, gci["cd"]),
            "endplate_factor": (1.2, FRONT_WING.endplate_factor, 1.8),
            "oswald": (0.8, FRONT_WING.oswald, 1.0),
            "speed_scale": (0.97, 1.0, 1.03),
            "radius_scale": (0.95, 1.0, 1.05),
            "theta0_offset": (-0.1, 0.0, 0.1),
        }

    def _gci_bounds(self) -> dict[str, float]:
        path = self.out.parent / "cfd" / "gci.csv"
        out = {"cl": 0.05, "cd": 0.10}
        if path.exists():
            with open(path, newline="") as fh:
                rows = [r for r in csv.DictReader(fh) if not r["family"].startswith("V_")]
            for q in ("cl", "cd"):
                # adopted uncertainty of the production (medium) mesh, cfd/analyze.py
                med = [float(r["u_medium"]) for r in rows if r["quantity"] == q and r["u_medium"]]
                if med:
                    out[q] = max(med)
            self.summary["gci_bounds_used"] = out
        else:
            self.summary["gci_bounds_used"] = {"note": "gci.csv missing; defaults used", **out}
        return out

    def evaluate_inputs(self, x: dict[str, float]) -> dict[str, float]:
        """Test-set metrics of VDPM with perturbed inputs; reference truth unchanged."""
        from scipy.stats import kendalltau

        from .study import VdpmInputs

        st = self.st
        fw = Planform(FRONT_WING.span, FRONT_WING.chord, x["endplate_factor"], x["oswald"])
        rw = Planform(REAR_WING.span, REAR_WING.chord, x["endplate_factor"], x["oswald"])
        sec = st.sections.perturbed(
            x["section_cl_rel"], x["section_cd_rel"], x["section_cl_rel"], x["section_cd_rel"]
        )
        cands = build_candidates(sec, fw, rw)
        cd = np.array([c.cw_a / st.area for c in cands])
        cdf = np.array([c.cz_a / st.area for c in cands])
        p = VdpmInputs(x["mass_kg"], x["mu_eff"], x["air_density"], st.base.g, st.area)
        w = dict(self.w)
        w["theta0"] = self.w["theta0"] + x["theta0_offset"]
        taus, regs, agree, same, rank_tau, flips, flips_near = [], [], [], [], [], [], []
        for t in st.test:
            D, G, R, ok = st.terms(
                t,
                p,
                1.0,
                cd=cd,
                cdf=cdf,
                speed_scale=x["speed_scale"],
                radius_scale=x["radius_scale"],
            )
            pen = penalties(D, G, R, np.ones(len(D), bool))
            score = st.score(t, pen, w)
            r = selection_metrics(score, st.laps[t])
            taus.append(r["kendall_tau"])
            regs.append(r["regret_s"])
            same.append(float(int(r["pick"]) == self.nominal_pick[t]))
            rank_tau.append(float(kendalltau(score, self.nominal_score[t]).statistic))
            gate = np.asarray(ok.all(axis=1), dtype=bool)
            agree.append(float(np.mean(gate == st.ref_feasible(t, 1.0))))
            flip = gate != self.nominal_gate[t]
            flips.append(float(np.mean(flip)))
            near = np.abs(self.nominal_margin[t]) < 0.05
            flips_near.append(float(np.mean(flip[near])) if near.any() else float("nan"))
        return {
            "test_kendall_tau": _mean(taus),
            "test_regret_s": _mean(regs),
            "h1_agreement_lambda1": _mean(agree),
            "same_pick_rate": _mean(same),
            "rank_tau_vs_nominal": _mean(rank_tau),
            "gate_flip_rate": _mean(flips),
            "gate_flip_rate_near_zero_margin": _mean(flips_near),
        }

    def uncertainty(self) -> None:
        st = self.st
        self.nominal_pick, self.nominal_score, self.nominal_gate, self.nominal_margin = (
            {},
            {},
            {},
            {},
        )
        for t in st.test:
            sc = st.score(t, self.pens_u[t][0], self.w)
            r = selection_metrics(sc, st.laps[t])
            self.nominal_pick[t] = int(r["pick"])
            self.nominal_score[t] = sc
            _, _, R, ok = st.terms(t, self.p, 1.0)
            self.nominal_gate[t] = np.asarray(ok.all(axis=1), dtype=bool)
            self.nominal_margin[t] = R - 1.0
        rng_def = self.ranges()
        nominal = {k: v[1] for k, v in rng_def.items()}
        base = self.evaluate_inputs(nominal)
        rows = [{"parameter": "nominal", "value": float("nan"), **base}]
        for k, (lo, _, hi) in rng_def.items():
            for val in (lo, hi):
                x = dict(nominal)
                x[k] = val
                rows.append({"parameter": k, "value": val, **self.evaluate_inputs(x)})
        write_csv(self.out / "sensitivity_oat.csv", rows)
        rng = np.random.default_rng(SEED)
        mc = []
        for i in range(self.n_mc):
            x = {k: float(rng.uniform(lo, hi)) for k, (lo, _, hi) in rng_def.items()}
            mc.append({"sample": i, **x, **self.evaluate_inputs(x)})
        write_csv(self.out / "montecarlo.csv", mc)
        self.summary["uncertainty"] = {
            "ranges": {k: list(v) for k, v in rng_def.items()},
            "nominal": base,
            "mc_samples": self.n_mc,
            "mc_seed": SEED,
            **{
                f"mc_{m}_{stat}": float(f(np.array([r[m] for r in mc])))
                for m in (
                    "test_kendall_tau",
                    "test_regret_s",
                    "h1_agreement_lambda1",
                    "same_pick_rate",
                    "rank_tau_vs_nominal",
                    "gate_flip_rate",
                    "gate_flip_rate_near_zero_margin",
                )
                for stat, f in (
                    ("mean", np.mean),
                    ("p05", lambda a: np.percentile(a, 5)),
                    ("p95", lambda a: np.percentile(a, 95)),
                )
            },
        }

    # --------------------------------------------------------------- runtime
    def runtime(self) -> None:
        st = self.st
        from ..models import Environment, Vehicle
        from ..scoring import CircuitWeights, rank_setups
        from .realcircuits import vdpm_circuit
        from .study import weights

        rows: list[dict[str, Any]] = []
        for t in ("Monza", "Budapest", "Spa"):
            td = st.td[t]
            line = td.line
            setups = [c.setup(st.area) for c in st.cands]
            circ = vdpm_circuit(line, td.baseline_speed, 1.0, td.layout)
            ww = weights(td.straight_fraction, self.w["theta0"], self.w["theta1"], self.w["w_M"])
            cw = CircuitWeights(float(ww[0]), float(ww[1]), 1.0 - float(ww[0]) - float(ww[1]))
            veh = Vehicle(st.mass, st.area, self.mu)
            env = Environment(st.rho, st.base.g)
            reps = 5
            t0 = time.perf_counter()
            for _ in range(reps):
                rank_setups(veh, setups, circ, cw, env)
            t_vdpm = (time.perf_counter() - t0) / reps
            t0 = time.perf_counter()
            for _ in range(reps):
                st.terms(t, self.p, 1.0)
            t_vec = (time.perf_counter() - t0) / reps
            t0 = time.perf_counter()
            for c in st.cands[:20]:
                pointmass_lap(
                    line.kappa,
                    line.ds,
                    st.mass,
                    self.mu,
                    c.cw_a,
                    c.cz_a,
                    st.base.power,
                    st.rho,
                    st.base.g,
                    st.base.f_roll,
                )
            t_pm = (time.perf_counter() - t0) / 20 * len(st.cands)
            t0 = time.perf_counter()
            from .study import _ref_vehicle

            for c in st.cands[:10]:
                simulate_lap(_ref_vehicle(c, st.base), line.kappa, line.ds)
            t_ref = (time.perf_counter() - t0) / 10 * len(st.cands)
            rows.append(
                {
                    "track": t,
                    "candidates": len(st.cands),
                    "corners": len(td.apex_radius),
                    "vdpm_package_s": t_vdpm,
                    "vdpm_vectorised_s": t_vec,
                    "pointmass_qss_s": t_pm,
                    "reference_qss_s": t_ref,
                }
            )
        write_csv(self.out / "runtime.csv", rows)
        self.summary["runtime"] = {
            k: _mean([r[k] for r in rows])
            for k in ("vdpm_package_s", "vdpm_vectorised_s", "pointmass_qss_s", "reference_qss_s")
        }

    def verify(self) -> None:
        st = self.st
        diffs = {t: verify_against_scoring(st, t, self.mu, 1.0, self.w) for t in st.tracks}
        self.summary["vectorised_vs_package_max_abs_diff"] = max(diffs.values())

    def coverage(self) -> None:
        """Every candidate under common conditions (point 23) and its score on every track."""
        from ..physics import critical_radius, downforce_factor, max_cornering_speed

        st = self.st
        rows: list[dict[str, Any]] = []
        for c, cd, cdf in zip(st.cands, st.cd, st.cdf, strict=True):
            k = downforce_factor(st.rho, cdf, st.area)
            for v in (30.0, 50.0, 70.0):
                q = 0.5 * st.rho * v * v * st.area
                for r in (46.0, 60.0, 100.0, 200.0):
                    fc = st.mass * v * v / r
                    grip = self.mu * (st.mass * st.base.g + q * cdf)
                    rows.append(
                        {
                            "candidate": c.name,
                            "speed_mps": v,
                            "radius_m": r,
                            "C_D": cd,
                            "C_DF": cdf,
                            "drag_N": q * cd,
                            "downforce_N": q * cdf,
                            "demand_N": fc,
                            "available_grip_N": grip,
                            "margin": (grip - fc) / fc,
                            "feasible": bool(grip >= fc),
                            "v_max_mps": max_cornering_speed(st.mass, r, self.mu, st.base.g, k),
                            "critical_radius_m": critical_radius(st.mass, self.mu, k),
                        }
                    )
        write_csv(self.out / "candidates_common_conditions.csv", rows)
        rows = []
        for t in st.tracks:
            D, G, R, ok = st.terms(t, self.p, 1.0)
            pen = self.pens_u[t][0]
            sc = st.score(t, pen, self.w)
            gate = np.asarray(ok.all(axis=1), dtype=bool)
            for i, n in enumerate(st.names):
                rows.append(
                    {
                        "track": t,
                        "candidate": n,
                        "drag_exposure_N": D[i],
                        "grip_capacity_N": G[i],
                        "grip_ratio": R[i],
                        "d": pen[i, 0],
                        "q": pen[i, 1],
                        "z": pen[i, 2],
                        "score": sc[i],
                        "vdpm_feasible_lambda1": bool(gate[i]),
                        "reference_feasible_lambda1": bool(st.ref_feasible(t, 1.0)[i]),
                        "reference_lap_s": st.laps[t][i],
                        "pointmass_lap_s": self.pm[t][i],
                    }
                )
        write_csv(self.out / "candidate_scores.csv", rows)

    def plausibility(self) -> None:
        from .plausibility import plausibility

        rows, stats = plausibility()
        write_csv(self.out / "plausibility.csv", rows)
        self.summary["plausibility"] = stats

    def figures(self) -> None:
        from .figures import write_all

        write_all(self.out.parent, study=self.st)

    def run(self) -> None:
        for step in (
            self.plausibility,
            self.setup,
            self.h1,
            self.h2,
            self.coverage,
            self.verify,
            self.ablation,
            self.loocv,
            self.uncertainty,
            self.runtime,
            self.figures,
        ):
            t0 = time.perf_counter()
            step()
            print(f"{step.__name__}: {time.perf_counter() - t0:.1f} s", flush=True)
            (self.out / "summary.json").write_text(
                json.dumps(self.summary, indent=2, default=float)
            )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sections", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--tracks", default="", help="comma-separated subset (testing only)")
    ap.add_argument("--mc", type=int, default=N_MC, help="Monte Carlo samples")
    a = ap.parse_args()
    tracks = tuple(a.tracks.split(",")) if a.tracks else F1_TRACKS
    Runner(a.sections, a.out, a.workers, tracks, a.mc).run()


if __name__ == "__main__":
    main()
