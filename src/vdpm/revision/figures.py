"""Figures of the revised manuscript, drawn from the CSV outputs in ``results/``.

Every figure reads only files written by :mod:`vdpm.revision.experiments`,
:mod:`vdpm.revision.consistency` or ``cfd/analyze.py``; nothing is typed in.
Setup A/B keep the manuscript colours (blue/red); method comparisons
highlight VDPM in blue against grey alternatives; other categorical series
follow a fixed, colour-vision-deficiency-checked order.
"""

from __future__ import annotations

import contextlib
import csv
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from ..research.figures import INK, SETUP_COLOURS, apply_style, save
from . import consistency as cons

BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
)
SERIES = (BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED)
BLUE_RAMP = ("#84b9f3", "#338ced", "#1b64be", "#0e3d7e")
GREY = "#9aa3b0"
LIGHT = "#d9dde5"


def _read(path: Path) -> list[dict[str, Any]]:
    with open(path, newline="", encoding="utf8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        for k, v in r.items():
            with contextlib.suppress(TypeError, ValueError):
                r[k] = float(v)
    return rows


def _label(ax: Any, text: str) -> None:
    ax.text(-0.13, 1.03, text, transform=ax.transAxes, fontweight="bold", fontsize=10, color=INK)


def _clean(ax: Any) -> None:
    ax.spines[["top", "right"]].set_visible(False)


# --------------------------------------------------------------------------- #
# Points 18-22: corrected single-corner figures
# --------------------------------------------------------------------------- #


def fig_operating_points() -> tuple[Any, str]:
    """Forces at every speed used in the manuscript (pt 18) and the gate cases (pt 22)."""
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.3))
    v = np.linspace(10, 90, 300)
    ax = axes[0]
    for s in (cons.SETUP_A, cons.SETUP_B):
        fd = 0.5 * cons.RHO * v * v * cons.A * s.drag_coefficient / 1000
        ax.plot(v, fd, color=SETUP_COLOURS[s.name], label=s.name)
    for vv, lab in (
        (30.0, "30 m/s\n(Table 2)"),
        (cons.speed_from_drag(cons.SETUP_A, 2410.0), "57.3 m/s\n(Figs. 3, 6)"),
        (70.0, "70 m/s\n(Fig. 4 inlet)"),
    ):
        ax.axvline(vv, color=GREY, lw=0.8, ls="--")
        ax.text(vv + 1, 7.6, lab, fontsize=7, color=INK, va="top")
    ax.set(xlabel="Speed v (m/s)", ylabel="Drag $F_D$ (kN)", ylim=(0, 8))
    ax.legend(frameon=False, loc="center left")
    _label(ax, "(a)")
    ax = axes[1]
    for s in (cons.SETUP_A, cons.SETUP_B):
        fdf = 0.5 * cons.RHO * v * v * cons.A * s.downforce_coefficient / 1000
        ax.plot(v, fdf, color=SETUP_COLOURS[s.name], label=s.name)
    ax.set(xlabel="Speed v (m/s)", ylabel="Downforce $F_{DF}$ (kN)")
    ax.legend(frameon=False)
    _label(ax, "(b)")
    ax = axes[2]
    r = np.linspace(35, 80, 300)
    for s in (cons.SETUP_A, cons.SETUP_B):
        m = [cons.corner(s, 30.0, rr)["margin"] * 100 for rr in r]
        ax.plot(r, m, color=SETUP_COLOURS[s.name], label=s.name)
    ax.axhline(0, color=INK, lw=0.8)
    for rr, lab in ((40.0, "neither"), (46.0, "gate decides"), (60.0, "both")):
        ax.axvline(rr, color=GREY, lw=0.8, ls="--")
        ax.text(rr + 0.6, 38, lab, fontsize=7, rotation=90, va="top", color=INK)
        for s in (cons.SETUP_A, cons.SETUP_B):
            ax.plot(
                rr,
                cons.corner(s, 30.0, rr)["margin"] * 100,
                "o",
                ms=4.5,
                color=SETUP_COLOURS[s.name],
                mec="white",
                mew=1,
            )
    ax.set(xlabel="Corner radius r (m)", ylabel="Margin M (%) at v = 30 m/s", ylim=(-30, 40))
    ax.legend(frameon=False, loc="lower right")
    _label(ax, "(c)")
    for a in axes:
        _clean(a)
    fig.tight_layout()
    cap = (
        "Table 3 inputs (m = 800 kg, A = 1.5 m^2, rho = 1.225 kg/m^3, mu = 1.5). (a, b) Drag and downforce "
        "against speed; dashed lines mark every speed that appears in the original manuscript. (c) Margin at "
        "30 m/s against radius, with the three gate cases of Table 3."
    )
    return fig, cap


# --------------------------------------------------------------------------- #
# Real circuits and aero map
# --------------------------------------------------------------------------- #


_TRACK_LABELS = {"SaoPaulo": "São Paulo", "MexicoCity": "Mexico City", "YasMarina": "Yas Marina"}


def track_label(name: str) -> str:
    """Circuit name for display (the database uses names without spaces)."""
    return _TRACK_LABELS.get(name, name)


def fig_tracks(study: Any) -> tuple[Any, str]:
    names = list(study.tracks)
    fig, axes = plt.subplots(3, 6, figsize=(11, 6.2))
    for ax, t in zip(axes.ravel(), names, strict=False):
        td = study.td[t]
        x, y = td.line.x, td.line.y
        ax.plot(np.r_[x, x[0]], np.r_[y, y[0]], color=LIGHT, lw=1.6)
        for kind, ix in td.layout.pieces:
            if kind == "corner":
                ax.plot(x[ix], y[ix], color=BLUE, lw=1.6, solid_capstyle="round")
        ax.set_aspect("equal", adjustable="datalim")
        ax.axis("off")
        split = "train" if t in study.train else "test"
        ax.set_title(
            f"{track_label(t)}\ns = {td.straight_fraction:.2f}, {len(td.apex_radius)} corners, {split}",
            fontsize=7.5,
            color=INK,
        )
    fig.tight_layout()
    cap = (
        "The 18 F1 racing lines of the TUM racetrack database (commit e59595d). Blue: corner runs "
        "(|kappa| >= 1/400 m^-1); grey: straights. s is the straight fraction; 'train'/'test' is the split."
    )
    return fig, cap


def fig_aeromap(sections_csv: Path, candidates_csv: Path) -> tuple[Any, str]:
    sec = _read(sections_csv)
    cand = _read(candidates_csv)
    fig, axes = plt.subplots(1, 3, figsize=(10.8, 3.4))
    heights = sorted({r["h_over_c"] for r in sec if r["element"] == "front"})
    for j, (qty, lab) in enumerate(
        (
            ("cl_downforce", "Section downforce coefficient $C_l$"),
            ("cd", "Section drag coefficient $C_d$"),
        )
    ):
        ax = axes[j]
        for i, h in enumerate(heights):
            pts = sorted(
                (r["alpha_deg"], r[qty])
                for r in sec
                if r["element"] == "front" and r["h_over_c"] == h
            )
            ax.plot(
                *zip(*pts, strict=True),
                marker="o",
                ms=3.5,
                color=BLUE_RAMP[i % 4],
                label=f"front, h/c = {h:.2f}",
            )
        pts = sorted((r["alpha_deg"], r[qty]) for r in sec if r["element"] == "rear")
        ax.plot(
            *zip(*pts, strict=True), marker="s", ms=3.5, color=ORANGE, label="rear (free stream)"
        )
        ax.set(xlabel="Angle of attack (deg)", ylabel=lab)
        _clean(ax)
        _label(ax, f"({'ab'[j]})")
    axes[0].legend(frameon=False, fontsize=7)
    ax = axes[2]
    sc = ax.scatter(
        [r["C_D"] for r in cand],
        [r["C_DF"] for r in cand],
        c=[r["balance_front"] for r in cand],
        cmap="Blues",
        s=16,
        edgecolors=INK,
        linewidths=0.3,
        vmin=0.3,
        vmax=0.6,
    )
    cb = fig.colorbar(sc, ax=ax, pad=0.02)
    cb.set_label("Front aero balance", fontsize=8)
    for s in (cons.SETUP_A, cons.SETUP_B):
        ax.plot(
            s.drag_coefficient,
            s.downforce_coefficient,
            "D",
            color=SETUP_COLOURS[s.name],
            ms=6,
            mec="white",
            mew=1,
        )
        left = s is cons.SETUP_B
        ax.annotate(
            s.name,
            (s.drag_coefficient, s.downforce_coefficient),
            textcoords="offset points",
            xytext=(-6, -3) if left else (6, -3),
            ha="right" if left else "left",
            fontsize=7,
            color=INK,
        )
    ax.set(xlabel="$C_D$ (on A = 1.5 m$^2$)", ylabel="$C_{DF}$ (on A = 1.5 m$^2$)")
    _clean(ax)
    _label(ax, "(c)")
    fig.tight_layout()
    cap = (
        "(a, b) 2D section coefficients from the OpenFOAM campaign (inverted NACA 4412, Re = 8.6e5, medium "
        "mesh). (c) The 100 composed car-level candidates, coloured by front aero balance; diamonds: the "
        "prescribed Setups A and B of Table 3."
    )
    return fig, cap


def fig_mu(path: Path, mu_eff: float) -> tuple[Any, str]:
    rows = [r for r in _read(path) if r["grip_limited"] == "True"]
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    for split, col in (("train", BLUE), ("test", ORANGE)):
        sel = [r for r in rows if r["split"] == split]
        ax.scatter(
            [r["reference_limit_mps"] * 3.6 for r in sel],
            [r["implied_mu"] for r in sel],
            s=14,
            color=col,
            edgecolors="white",
            linewidths=0.5,
            label=f"{split} tracks ({len(sel)} apexes)",
        )
    ax.axhline(mu_eff, color=INK, lw=1, ls="--")
    ax.text(
        ax.get_xlim()[0] + 3, mu_eff + 0.01, f"calibrated $\\mu_{{eff}}$ = {mu_eff:.3f}", fontsize=8
    )
    ax.set(xlabel="Reference cornering limit at apex (km/h)", ylabel="Implied friction $\\mu_i$")
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    _clean(ax)
    fig.tight_layout()
    cap = (
        "Friction that makes the VDPM grip law reproduce the reference model's steady-state cornering "
        "limit of the baseline car at every grip-limited apex. The fall with speed is the tyre load "
        "sensitivity that a constant mu cannot represent."
    )
    return fig, cap


# --------------------------------------------------------------------------- #
# H1, H2, gated decision, ablation, uncertainty, runtime, plausibility
# --------------------------------------------------------------------------- #


def fig_h1(path: Path) -> tuple[Any, str]:
    rows = [r for r in _read(path) if r["split"] == "test"]
    lam = [r["lambda"] for r in rows]
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.4))
    ax = axes[0]
    parts = (
        ("both_feasible", "both feasible", BLUE),
        ("both_infeasible", "both infeasible", AQUA),
        ("vdpm_only_feasible", "VDPM feasible, reference not", ORANGE),
        ("reference_only_feasible", "reference feasible, VDPM not", YELLOW),
    )
    bottom = np.zeros(len(rows))
    x = np.arange(len(rows))
    for key, lab, col in parts:
        val = np.array([r[key] / r["decisions"] for r in rows])
        ax.bar(
            x, val, bottom=bottom, color=col, width=0.62, label=lab, edgecolor="white", linewidth=1
        )
        bottom += val
    ax.set_xticks(x, [f"{v:.2f}" for v in lam])
    ax.set(
        xlabel="Corner-speed factor $\\lambda$",
        ylabel="Share of candidate-track decisions",
        ylim=(0, 1),
    )
    ax.legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2)
    _label(ax, "(a)")
    ax = axes[1]
    ax.plot(
        lam,
        [r["agreement"] for r in rows],
        marker="o",
        color=BLUE,
        label="setup level (all corners)",
    )
    ax.plot(
        lam, [r["corner_agreement"] for r in rows], marker="s", color=ORANGE, label="corner level"
    )
    ax.set(
        xlabel="Corner-speed factor $\\lambda$", ylabel="Agreement with reference", ylim=(0, 1.02)
    )
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    _label(ax, "(b)")
    for a in axes:
        _clean(a)
    fig.tight_layout()
    cap = (
        "H1 on the nine held-out tracks: does the VDPM gate agree with the independent reference model on "
        "whether each of the 100 candidates can hold every apex speed lambda * v_baseline?"
    )
    return fig, cap


SHORT = {
    "VDPM (calibrated weights)": "VDPM, calibrated",
    "VDPM (manuscript default weights)": "VDPM, default weights",
    "Drag only": "Drag only",
    "Downforce only": "Downforce only",
    "Efficiency (C_DF/C_D)": "$C_{DF}/C_D$",
    "Point-mass QSS lap time": "Point-mass QSS",
}


def fig_h2(path: Path) -> tuple[Any, str]:
    rows = [r for r in _read(path) if r["split"] == "test"]
    methods = list(dict.fromkeys(r["method"] for r in rows))
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    for ax, key, lab in (
        (axes[0], "kendall_tau", "Kendall $\\tau$ with reference lap time"),
        (axes[1], "regret_s", "Top-1 lap-time regret (s)"),
    ):
        for i, m in enumerate(methods):
            vals = [r[key] for r in rows if r["method"] == m]
            col = BLUE if m.startswith("VDPM (cal") else GREY
            ax.barh(i, np.mean(vals), color=col, height=0.6)
            ax.scatter(
                vals,
                np.full(len(vals), i) + np.linspace(-0.18, 0.18, len(vals)),
                s=9,
                color=INK,
                zorder=3,
            )
        ax.set_yticks(range(len(methods)), [SHORT.get(m, m) for m in methods])
        ax.invert_yaxis()
        ax.set_xlabel(lab)
        ax.axvline(0, color=INK, lw=0.8)
        _clean(ax)
    _label(axes[0], "(a)")
    _label(axes[1], "(b)")
    fig.tight_layout()
    cap = (
        "H2 on the nine held-out tracks, 100 candidates each. Bars: mean; dots: individual tracks. Regret "
        "is the reference lap time of the selected candidate minus that of the fastest candidate."
    )
    return fig, cap


def fig_gated(path: Path) -> tuple[Any, str]:
    rows = _read(path)
    keep = [
        "VDPM gated (calibrated weights)",
        "VDPM gated (manuscript default weights)",
        "Drag only (no gate)",
        "Efficiency (C_DF/C_D) (no gate)",
        "Point-mass QSS lap time (no gate)",
    ]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    for i, m in enumerate(keep):
        sel = sorted((r for r in rows if r["method"] == m), key=lambda r: r["lambda"])
        lam = [r["lambda"] for r in sel]
        axes[0].plot(
            lam,
            [r["infeasible_pick_rate"] for r in sel],
            marker="o",
            ms=4,
            color=SERIES[i],
            label=m.replace(" (C_DF/C_D)", ""),
        )
        axes[1].plot(lam, [r["regret_mean_s"] for r in sel], marker="o", ms=4, color=SERIES[i])
    axes[0].set(
        xlabel="Corner-speed factor $\\lambda$",
        ylabel="Share of picks infeasible in reference",
        ylim=(-0.02, 1.02),
    )
    axes[1].set(xlabel="Corner-speed factor $\\lambda$", ylabel="Regret vs fastest feasible (s)")
    axes[1].axhline(0, color=INK, lw=0.8)
    axes[0].legend(frameon=False, fontsize=7)
    for a, lab in zip(axes, ("(a)", "(b)"), strict=True):
        _clean(a)
        _label(a, lab)
    fig.tight_layout()
    cap = (
        "Constrained selection on the held-out tracks: the pick must hold every apex target in the "
        "reference model. Negative regret means an infeasible, nominally faster candidate was picked."
    )
    return fig, cap


def fig_ablation(path: Path) -> tuple[Any, str]:
    rows = _read(path)
    labels = [r["variant"] for r in rows]
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.0), sharey=True)
    for ax, key, lab in (
        (axes[0], "test_kendall_tau", "Kendall $\\tau$ (held out)"),
        (axes[1], "test_regret_unconstrained_s", "Regret, unconstrained (s)"),
        (axes[2], "test_infeasible_pick_rate_lambda1", "Infeasible picks at $\\lambda$ = 1"),
    ):
        ax.barh(
            range(len(rows)),
            [r[key] for r in rows],
            color=[BLUE if i == 0 else GREY for i in range(len(rows))],
            height=0.6,
        )
        ax.set_xlabel(lab)
        ax.axvline(0, color=INK, lw=0.8)
        _clean(ax)
    axes[0].set_yticks(range(len(rows)), labels)
    axes[0].invert_yaxis()
    fig.tight_layout()
    cap = "Ablation on the nine held-out tracks; every variant is recalibrated on the training tracks."
    return fig, cap


PARAM_LABEL = {
    "mu_eff": "$\\mu_{eff}$ (IQR of calibration)",
    "mass_kg": "Mass 750-850 kg",
    "air_density": "$\\rho$ 1.15-1.25 kg/m$^3$",
    "section_cl_rel": "Section $C_l$ $\\pm$ GCI",
    "section_cd_rel": "Section $C_d$ $\\pm$ GCI",
    "endplate_factor": "End-plate factor 1.2-1.8",
    "oswald": "Span efficiency 0.8-1.0",
    "speed_scale": "Segment speeds $\\pm$3%",
    "radius_scale": "Corner radii $\\pm$5%",
    "theta0_offset": "Weight $\\theta_0$ $\\pm$0.1",
}


def fig_uncertainty(oat: Path, mc: Path) -> tuple[Any, str]:
    o = _read(oat)
    nominal = next(r for r in o if r["parameter"] == "nominal")
    params = list(dict.fromkeys(r["parameter"] for r in o if r["parameter"] != "nominal"))
    m = _read(mc)
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.6), gridspec_kw={"width_ratios": [1.5, 1, 1]})
    ax = axes[0]
    key = "test_regret_s"
    spans = []
    for p in params:
        lo, hi = (r[key] for r in o if r["parameter"] == p)
        spans.append((p, lo, hi))
    spans.sort(key=lambda t: abs(t[2] - t[1]))
    for i, (_, lo, hi) in enumerate(spans):
        ax.barh(i, lo - nominal[key], left=nominal[key], color=BLUE, height=0.6)
        ax.barh(i, hi - nominal[key], left=nominal[key], color=ORANGE, height=0.6)
    ax.axvline(nominal[key], color=INK, lw=0.8)
    ax.set_yticks(range(len(spans)), [PARAM_LABEL.get(s[0], s[0]) for s in spans], fontsize=7.5)
    ax.set_xlabel("Mean held-out regret (s); blue low, orange high")
    _label(ax, "(a)")
    ax = axes[1]
    ax.hist([r["test_kendall_tau"] for r in m], bins=25, color=BLUE, edgecolor="white")
    ax.axvline(nominal["test_kendall_tau"], color=INK, lw=1, ls="--")
    ax.set(xlabel="Held-out Kendall $\\tau$ (Monte Carlo)", ylabel="Samples")
    _label(ax, "(b)")
    ax = axes[2]
    ax.hist(
        [r["same_pick_rate"] for r in m], bins=np.linspace(0, 1, 11), color=BLUE, edgecolor="white"
    )
    ax.set(xlabel="Share of tracks keeping the nominal pick", ylabel="Samples")
    _label(ax, "(c)")
    for a in axes:
        _clean(a)
    fig.tight_layout()
    cap = (
        "Uncertainty of the VDPM inputs with the reference truth fixed. (a) One-at-a-time ranges; (b, c) "
        "Monte Carlo with all inputs drawn uniformly from the same ranges."
    )
    return fig, cap


def fig_runtime(path: Path) -> tuple[Any, str]:
    rows = _read(path)
    keys = (
        ("vdpm_vectorised_s", "VDPM (vectorised)"),
        ("vdpm_package_s", "VDPM (package API)"),
        ("pointmass_qss_s", "Point-mass QSS"),
        ("reference_qss_s", "Reference QSS"),
    )
    fig, ax = plt.subplots(figsize=(5.6, 2.6))
    vals = [np.mean([r[k] for r in rows]) for k, _ in keys]
    ax.barh(range(len(keys)), vals, color=[BLUE, BLUE, GREY, GREY], height=0.6)
    for i, v in enumerate(vals):
        ax.text(v * 1.15, i, f"{v:.3g} s", va="center", fontsize=8)
    ax.set_xscale("log")
    ax.set_yticks(range(len(keys)), [k[1] for k in keys])
    ax.invert_yaxis()
    ax.set_xlabel("Wall-clock time for 100 candidates on one track (s, log scale)")
    ax.set_xlim(min(vals) / 3, max(vals) * 20)
    _clean(ax)
    fig.tight_layout()
    cap = "Mean over Monza, Budapest and Spa on one core of the machine described in Sec. 3."
    return fig, cap


def fig_plausibility(path: Path) -> tuple[Any, str]:
    rows = _read(path)
    fig, ax = plt.subplots(figsize=(4.6, 4.2))
    meas = np.array([r["measured_s"] for r in rows])
    sim = np.array([r["simulated_s"] for r in rows])
    lo, hi = math.floor(min(meas.min(), sim.min()) - 2), math.ceil(max(meas.max(), sim.max()) + 2)
    ax.plot([lo, hi], [lo, hi], color=GREY, lw=1)
    ax.fill_between(
        [lo, hi], [lo * 0.97, hi * 0.97], [lo * 1.03, hi * 1.03], color=LIGHT, alpha=0.6, lw=0
    )
    ax.scatter(meas, sim, s=18, color=BLUE, edgecolors="white", linewidths=0.6, zorder=3)
    for r in rows:
        if abs(r["error_pct"]) > 2.5:
            ax.annotate(
                track_label(r["track"]),
                (r["measured_s"], r["simulated_s"]),
                textcoords="offset points",
                xytext=(4, -9),
                fontsize=7,
            )
    ax.set(
        xlim=(lo, hi),
        ylim=(lo, hi),
        xlabel="Fastest qualifying lap, 2018 (s)",
        ylabel="Reference model lap (s)",
    )
    ax.set_aspect("equal")
    _clean(ax)
    fig.tight_layout()
    cap = "Reference lap-time model against measured qualifying laps (shaded: +/-3%)."
    return fig, cap


def write_all(results: Path, study: Any | None = None) -> list[Path]:
    """Draw every revision figure into ``results/revision/figures``."""
    apply_style()
    rev = results / "revision"
    out = rev / "figures"
    out.mkdir(parents=True, exist_ok=True)
    import json

    summ = json.loads((rev / "summary.json").read_text())
    made: list[Path] = []
    captions: dict[str, str] = {}
    jobs = [
        ("fig_r_operating_points", fig_operating_points, ()),
        (
            "fig_r_aeromap",
            fig_aeromap,
            (results / "cfd" / "aeromap_2d.csv", rev / "candidates.csv"),
        ),
        ("fig_r_mu_calibration", fig_mu, (rev / "mu_calibration.csv", summ["mu_eff"]["value"])),
        ("fig_r_h1", fig_h1, (rev / "h1_feasibility.csv",)),
        ("fig_r_h2", fig_h2, (rev / "h2_ranking_by_track.csv",)),
        ("fig_r_gated", fig_gated, (rev / "gated_decision.csv",)),
        ("fig_r_ablation", fig_ablation, (rev / "ablation.csv",)),
        (
            "fig_r_uncertainty",
            fig_uncertainty,
            (rev / "sensitivity_oat.csv", rev / "montecarlo.csv"),
        ),
        ("fig_r_runtime", fig_runtime, (rev / "runtime.csv",)),
        ("fig_r_plausibility", fig_plausibility, (rev / "plausibility.csv",)),
    ]
    if study is not None:
        jobs.append(("fig_r_tracks", fig_tracks, (study,)))
    for stem, fn, args in jobs:
        fig, cap = fn(*args)  # type: ignore[operator]
        made += save(fig, out, stem)
        plt.close(fig)
        captions[stem] = cap
    (out / "captions.json").write_text(json.dumps(captions, indent=2))
    return made
