"""Collect every number the manuscript and the response quote from the archived results.

Usage::

    python paper/values.py      # writes paper/values.json

Each ``{{key}}`` placeholder in ``manuscript.md`` and ``response.md`` is filled
from this file by ``paper/build.py``. Table bodies are generated here too, so a
table in the paper cannot drift from the CSV file it summarises.
"""

from __future__ import annotations

import csv
import json
import math
import platform
import statistics
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFD = ROOT / "results" / "cfd"
REV = ROOT / "results" / "revision"
PAPER = Path(__file__).resolve().parent


def rows(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf8") as fh:
        return list(csv.DictReader(fh))


def f(x: float, nd: int = 2) -> str:
    """Fixed decimals with a true minus sign."""
    s = f"{x:.{nd}f}"
    return s.replace("-", "−")


def pct(x: float, nd: int = 1) -> str:
    return f(100 * x, nd)


def fnum(x: float) -> str:
    """Thousands separator with a thin space, as in the text."""
    return f"{x:,.0f}".replace(",", " ")


def version(pkg: str) -> str:
    return metadata.version(pkg)


def mesh_rows(cases: list[dict[str, str]]) -> str:
    groups: dict[tuple[str, str], list[dict[str, str]]] = {}
    names = {"FW": "Front wing", "RW": "Rear wing", "V": "DSMA661", "W": "DSMA661"}
    for r in cases:
        fam = r["case"].split("_")[0]
        lvl = r["case"].split("_")[-1]
        if fam == "W":
            lvl = "fine + wake band"
        groups.setdefault((fam, lvl), []).append(r)
    order = [
        ("V", "coarse"),
        ("V", "medium"),
        ("V", "fine"),
        ("W", "fine + wake band"),
        ("FW", "coarse"),
        ("FW", "medium"),
        ("FW", "fine"),
        ("RW", "coarse"),
        ("RW", "medium"),
        ("RW", "fine"),
    ]
    out = []
    for key in order:
        g = groups.get(key)
        if not g:
            continue
        cells = [int(float(r["cells"])) for r in g]
        ncell = fnum(cells[0]) if len(set(cells)) == 1 else f"{fnum(min(cells))}–{fnum(max(cells))}"

        def mx(k: str, g: list[dict[str, str]] = g) -> float:
            return max(float(r[k]) for r in g)

        osc_l = max(float(r["cl_osc"]) / abs(float(r["cl"])) for r in g)
        osc_d = max(float(r["cd_osc"]) / abs(float(r["cd"])) for r in g)
        yavg = [float(r["yplus_avg"]) for r in g]
        ylo, yhi = f(min(yavg), 2), f(max(yavg), 2)
        yrange = ylo if ylo == yhi else f"{ylo}–{yhi}"
        out.append(
            f"| {names[key[0]]} | {key[1]} | {len(g)} | {ncell} | {f(mx('max_non_orthogonality_deg'), 1)} "
            f"| {f(mx('max_skewness'), 2)} | {yrange} | {f(mx('yplus_max'), 2)} "
            f"| {pct(osc_l, 2)} / {pct(osc_d, 2)} |"
        )
    return "\n".join(out)


def family_title(fam: str) -> str:
    if fam.startswith("FW"):
        a, h = fam.split("_")[1][1:], fam.split("_")[2][1:]
        return f"Front wing, {float(a):g}°, $h/c$ = {float(h):g}"
    if fam.startswith("RW"):
        return f"Rear wing, {float(fam.split('_')[1][1:]):g}°"
    return "DSMA661, 0°"


def gci_rows(g: list[dict[str, str]]) -> str:
    out = []
    for r in g:
        q = "$C_l$" if r["quantity"] == "cl" else "$C_d$"
        nd = 4 if r["quantity"] == "cl" else 5
        p = f(float(r["p"]), 2) if r["p"] else "–"
        celik = f"{pct(float(r['gci_fine']), 2)}" if r["gci_fine"] else "–"
        rule = (
            "Celik"
            if "Celik" in r["u_method"]
            else "Roache"
            if "Roache" in r["u_method"]
            else "Stern"
        )
        out.append(
            f"| {family_title(r['family'])} | {q} | {f(float(r['phi3']), nd)} | {f(float(r['phi2']), nd)} "
            f"| {f(float(r['phi1']), nd)} | {p} | {celik} | {pct(float(r['u_fine']), 2)} "
            f"| {pct(float(r['u_medium']), 2)} | {rule} |"
        )
    return "\n".join(out)


def main() -> None:
    v: dict[str, str] = {}
    s = json.loads((REV / "summary.json").read_text())
    cases = rows(CFD / "cases.csv")
    gci = rows(CFD / "gci.csv")
    val = rows(CFD / "validation.csv")
    cands = rows(REV / "candidates.csv")

    # --- software -----------------------------------------------------------------
    v["python_version"] = platform.python_version()
    for k, pkg in (
        ("numpy_version", "numpy"),
        ("scipy_version", "scipy"),
        ("mpl_version", "matplotlib"),
        ("gmsh_version", "gmsh"),
    ):
        v[k] = version(pkg)

    # --- CFD ----------------------------------------------------------------------
    wing = [r for r in cases if r["case"][:2] in ("FW", "RW")]
    v["n_cfd_cases"] = str(len([r for r in cases if not r["case"].startswith("W_")]))
    v["cfd_cpu_h"] = f(sum(float(r["cpu_s"]) for r in cases) / 3600, 1)
    v["tbl_mesh_rows"] = mesh_rows(cases)
    v["tbl_gci_rows"] = gci_rows(gci)
    wing_u = [r for r in gci if not r["family"].startswith("V_")]
    v["u_cl_max"] = pct(max(float(r["u_medium"]) for r in wing_u if r["quantity"] == "cl"), 1)
    v["u_cd_max"] = pct(max(float(r["u_medium"]) for r in wing_u if r["quantity"] == "cd"), 1)
    v["yplus_max_all"] = f(
        max(float(r["yplus_max"]) for r in wing + [r for r in cases if r["case"].startswith("V_")]),
        2,
    )
    # validation
    ours = {r["mesh"]: r for r in val if r["source"].startswith("OpenFOAM")}
    ref = {r["source"]: r for r in val if r["mesh"] == "2369x449"}
    of = ours["fine"]
    v["val_cl_fine"] = f(float(of["cl"]), 4)
    v["val_cd_fine"] = f(float(of["cd"]), 5)
    for code in ("CFL3D", "FUN3D"):
        v[f"val_cl_{code.lower()}"] = f(float(ref[code]["cl"]), 4)
        v[f"val_cd_{code.lower()}"] = f(float(ref[code]["cd"]), 5)
        v[f"val_dcl_{code.lower()}"] = pct(float(of["cl"]) / float(ref[code]["cl"]) - 1, 1)
        v[f"val_dcd_{code.lower()}"] = pct(float(of["cd"]) / float(ref[code]["cd"]) - 1, 1)
    vr = []
    for r in val:
        src = r["source"].replace(" (this study)", "")
        mesh = r["mesh"] if "x" in r["mesh"] else f"{r['mesh']}"
        vr.append(
            f"| {src} | {mesh} | {fnum(float(r['cells']))} | {f(float(r['cl']), 4)} | {f(float(r['cd']), 5)} "
            f"| {f(float(r['cd_pressure']), 5)} | {f(float(r['cd_viscous']), 5)} |"
        )
    v["tbl_validation_rows"] = "\n".join(vr)
    # wake: minimum u/U per station
    wk = {r["x_over_c"]: r for r in rows(CFD / "wake.csv")}
    for st, tag in (("1.01", "101"), ("1.05", "105"), ("1.4", "140"), ("3.0", "300")):
        for col in ("experiment", "cfl3d", "openfoam_fine", "openfoam_wakeband"):
            if col in wk[st]:
                v[f"wake_{col}_{tag}"] = f(float(wk[st][col]), 2)

    # --- candidates ---------------------------------------------------------------
    v["n_cand"] = str(len(cands))
    cd = [float(r["C_D"]) for r in cands]
    cdf = [float(r["C_DF"]) for r in cands]
    bal = [float(r["balance_front"]) for r in cands]
    v["cd_min"], v["cd_max"] = f(min(cd), 2), f(max(cd), 2)
    v["cdf_min"], v["cdf_max"] = f(min(cdf), 2), f(max(cdf), 2)
    v["bal_min"], v["bal_max"] = pct(min(bal), 1), pct(max(bal), 1)

    # --- plausibility, calibration ------------------------------------------------
    p = s["plausibility"]
    v["plaus_mae"] = f(p["mean_abs_error_pct"], 2)
    v["plaus_bias"] = f(p["mean_error_pct"], 2)
    v["plaus_max"] = f(p["max_abs_error_pct"], 2)
    v["plaus_r"] = f(p["pearson_r"], 4)
    mu = s["mu_eff"]
    v["mu_eff"] = f(mu["value"], 3)
    v["mu_q25"], v["mu_q75"] = f(mu["q25"], 3), f(mu["q75"], 3)
    v["mu_min"], v["mu_max"] = f(mu["min"], 3), f(mu["max"], 3)
    v["mu_n"] = str(mu["n_apexes"])
    w = s["weights"]
    v["theta0"], v["theta1"], v["wm_cal"] = f(w["theta0"], 2), f(w["theta1"], 2), f(w["w_M"], 1)
    v["train_tau"], v["train_regret"] = f(w["train_kendall_tau"], 3), f(w["train_regret_s"], 3)
    tracks = rows(REV / "tracks.csv")
    sf = [float(t["straight_fraction"]) for t in tracks]
    v["s_min"], v["s_max"] = f(min(sf), 2), f(max(sf), 2)
    wd = [
        (1 - w["w_M"]) * min(1, max(0, w["theta0"] + w["theta1"] * x)) for x in (min(sf), max(sf))
    ]
    v["wd_lo"], v["wd_hi"] = f(wd[0], 3), f(wd[1], 3)
    v["wg_lo"], v["wg_hi"] = f(1 - w["w_M"] - wd[1], 3), f(1 - w["w_M"] - wd[0], 3)
    v["test_tracks"] = ", ".join(s["split"]["test"])
    v["train_tracks"] = ", ".join(s["split"]["train"])

    # --- H1 -----------------------------------------------------------------------
    h1 = [r for r in rows(REV / "h1_feasibility.csv") if r["split"] == "test"]
    h1r = []
    for r in h1:
        kap = float(r["cohen_kappa"])
        h1r.append(
            f"| {float(r['lambda']):.2f} | {pct(float(r['reference_feasible_share']), 1)} | "
            f"{r['both_feasible']} | {r['both_infeasible']} | {r['vdpm_only_feasible']} | {r['reference_only_feasible']} | "
            f"{pct(float(r['agreement']), 1)} | {'–' if math.isnan(kap) else f(kap, 2)} | {pct(float(r['corner_agreement']), 1)} |"
        )
    v["tbl_h1_rows"] = "\n".join(h1r)
    ag = [float(r["agreement"]) for r in h1 if float(r["lambda"]) <= 1.0]
    v["h1_agree_lo"], v["h1_agree_hi"] = pct(min(ag), 0), pct(max(ag), 0)
    kap = [float(r["cohen_kappa"]) for r in h1 if not math.isnan(float(r["cohen_kappa"]))]
    v["h1_kappa_max"] = f(max(kap), 2)

    # --- H2 -----------------------------------------------------------------------
    h2 = {r["method"]: r for r in s["h2"]}
    vd = h2["VDPM (calibrated weights)"]
    v["h2_vdpm_tau"] = f(vd["kendall_tau_mean"], 2)
    v["h2_vdpm_tau_sd"] = f(vd["kendall_tau_sd"], 2)
    v["h2_vdpm_rho"] = f(vd["spearman_rho_mean"], 2)
    v["h2_vdpm_regret"] = f(vd["regret_mean_s"], 3)
    v["h2_vdpm_regret_max"] = f(vd["regret_max_s"], 3)
    v["h2_vdpm_top5"] = str(round(9 * vd["top5_hit_rate"]))
    pm = h2["Point-mass QSS lap time"]
    v["h2_pm_tau"], v["h2_pm_regret"] = f(pm["kendall_tau_mean"], 2), f(pm["regret_mean_s"], 3)
    dfo = h2["Downforce only"]
    v["h2_df_tau"], v["h2_df_regret"] = f(dfo["kendall_tau_mean"], 2), f(dfo["regret_mean_s"], 3)
    eff = h2["Efficiency (C_DF/C_D)"]
    v["h2_eff_tau"], v["h2_eff_regret"] = f(eff["kendall_tau_mean"], 2), f(eff["regret_mean_s"], 3)
    dr = h2["Drag only"]
    v["h2_drag_tau"], v["h2_drag_regret"] = f(dr["kendall_tau_mean"], 2), f(dr["regret_mean_s"], 2)
    de = h2["VDPM (manuscript default weights)"]
    v["h2_def_tau"], v["h2_def_regret"] = f(de["kendall_tau_mean"], 2), f(de["regret_mean_s"], 2)
    gd = {(r["lambda"], r["method"]): r for r in s["gated_decision"]}
    order = [
        "VDPM (calibrated weights)",
        "VDPM (manuscript default weights)",
        "Efficiency (C_DF/C_D)",
        "Downforce only",
        "Drag only",
        "Point-mass QSS lap time",
    ]
    label = {
        "VDPM (calibrated weights)": "VDPM, calibrated weights",
        "VDPM (manuscript default weights)": "VDPM, original weights",
        "Efficiency (C_DF/C_D)": "Efficiency $C_{DF}/C_D$",
        "Downforce only": "Downforce only",
        "Drag only": "Drag only",
        "Point-mass QSS lap time": "Point-mass QSS lap time",
    }
    h2r = []
    for m in order:
        r = h2[m]
        inf = gd[(1.0, f"{m} (no gate)")]["infeasible_pick_rate"]
        h2r.append(
            f"| {label[m]} | {f(r['kendall_tau_mean'], 2)} ± {f(r['kendall_tau_sd'], 2)} | {f(r['spearman_rho_mean'], 2)} "
            f"| {f(r['regret_mean_s'], 3)} | {f(r['regret_max_s'], 3)} | {round(9 * r['top5_hit_rate'])}/9 "
            f"| {round(9 * inf)}/9 |"
        )
    v["tbl_h2_rows"] = "\n".join(h2r)
    v["gate_l1_inf_vdpm"] = str(
        round(9 * gd[(1.0, "VDPM (calibrated weights) (no gate)")]["infeasible_pick_rate"])
    )
    v["gate_l1_inf_def"] = str(
        round(9 * gd[(1.0, "VDPM (manuscript default weights) (no gate)")]["infeasible_pick_rate"])
    )
    v["gate_096_inf_def"] = str(
        round(9 * gd[(0.96, "VDPM gated (manuscript default weights)")]["infeasible_pick_rate"])
    )
    v["gate_094_regret"] = f(gd[(0.94, "VDPM gated (calibrated weights)")]["regret_mean_s"], 3)
    v["gate_098_tau"] = f(gd[(0.98, "VDPM gated (calibrated weights)")]["kendall_tau_mean"], 2)
    lo = s["loocv"]
    v["loo_tau"], v["loo_tau_sd"] = f(lo["kendall_tau_mean"], 2), f(lo["kendall_tau_sd"], 2)
    v["loo_regret"], v["loo_top5"] = f(lo["regret_mean_s"], 3), str(round(18 * lo["top5_hit_rate"]))
    v["loo_def_tau"], v["loo_def_regret"] = (
        f(lo["default_kendall_tau_mean"], 2),
        f(lo["default_regret_mean_s"], 2),
    )
    v["loo_pm_tau"], v["loo_pm_regret"] = (
        f(lo["pointmass_kendall_tau_mean"], 2),
        f(lo["pointmass_regret_mean_s"], 3),
    )
    v["loo_mu_lo"], v["loo_mu_hi"] = f(lo["mu_eff_range"][0], 3), f(lo["mu_eff_range"][1], 3)
    # lap-time spread of the candidates on the test circuits
    sc = rows(REV / "candidate_scores.csv")
    spreads = []
    for t in s["split"]["test"]:
        laps = [float(r["reference_lap_s"]) for r in sc if r["track"] == t]
        spreads.append(max(laps) - min(laps))
    v["spread_mean"], v["spread_min"], v["spread_max"] = (
        f(statistics.mean(spreads), 2),
        f(min(spreads), 2),
        f(max(spreads), 2),
    )

    # --- ablation -----------------------------------------------------------------
    ab = rows(REV / "ablation.csv")
    abr = []
    for r in ab:
        abr.append(
            f"| {r['variant']} | {f(float(r['theta0']), 2)} | {f(float(r['theta1']), 1)} | {f(float(r['w_M']), 1)} "
            f"| {f(float(r['test_kendall_tau']), 3)} | {f(float(r['test_regret_unconstrained_s']), 3)} |"
        )
    v["tbl_ablation_rows"] = "\n".join(abr)

    # --- uncertainty --------------------------------------------------------------
    u = s["uncertainty"]
    v["mc_n"], v["mc_seed"] = str(u["mc_samples"]), str(u["mc_seed"])
    for k in (
        "test_kendall_tau",
        "test_regret_s",
        "same_pick_rate",
        "rank_tau_vs_nominal",
        "gate_flip_rate",
        "h1_agreement_lambda1",
    ):
        nd = 3 if "regret" in k else 2
        scale = 100 if k in ("same_pick_rate", "gate_flip_rate", "h1_agreement_lambda1") else 1
        conv = (lambda x: pct(x, 0)) if scale == 100 else (lambda x, nd=nd: f(x, nd))
        v[f"mc_{k}"] = conv(u[f"mc_{k}_mean"])
        v[f"mc_{k}_p05"] = conv(u[f"mc_{k}_p05"])
        v[f"mc_{k}_p95"] = conv(u[f"mc_{k}_p95"])
    oat = rows(REV / "sensitivity_oat.csv")
    names = {
        "mu_eff": "Friction $\\mu_{eff}$",
        "mass_kg": "Mass (kg)",
        "air_density": "Air density (kg/m³)",
        "section_cl_rel": "Section $C_l$ (relative)",
        "section_cd_rel": "Section $C_d$ (relative)",
        "endplate_factor": "End-plate factor $k_{ep}$",
        "oswald": "Span efficiency $e$",
        "speed_scale": "Segment speeds (factor)",
        "radius_scale": "Corner radii (factor)",
        "theta0_offset": "Weight offset $\\Delta\\theta_0$",
    }
    orr = []
    for r in oat:
        if r["parameter"] == "nominal":
            continue
        val_ = float(r["value"])
        vs = (
            f(100 * val_, 1) + " %"
            if "rel" in r["parameter"]
            else (f(val_, 3) if abs(val_) < 10 else f(val_, 0))
        )
        orr.append(
            f"| {names[r['parameter']]} | {vs} | {f(float(r['test_kendall_tau']), 3)} | {f(float(r['test_regret_s']), 3)} "
            f"| {pct(float(r['same_pick_rate']), 0)} % | {f(float(r['rank_tau_vs_nominal']), 3)} | {pct(float(r['gate_flip_rate']), 0)} % |"
        )
    v["tbl_oat_rows"] = "\n".join(orr)
    v["gci_bound_cl"] = pct(s["gci_bounds_used"]["cl"], 1)
    v["gci_bound_cd"] = pct(s["gci_bounds_used"]["cd"], 1)

    # --- run time -----------------------------------------------------------------
    rt = s["runtime"]
    v["rt_vdpm_ms"] = f(1e3 * rt["vdpm_package_s"], 1)
    v["rt_vdpm_vec_us"] = f(1e6 * rt["vdpm_vectorised_s"], 0)
    v["rt_pm_s"] = f(rt["pointmass_qss_s"], 2)
    v["rt_ref_s"] = f(rt["reference_qss_s"], 1)
    v["rt_ratio_pkg"] = fnum(rt["reference_qss_s"] / rt["vdpm_package_s"])
    v["rt_ratio_pm"] = fnum(rt["pointmass_qss_s"] / rt["vdpm_package_s"])
    v["rt_tracks"] = str(len(rows(REV / "runtime.csv")))

    # --- coverage table (point 23) ------------------------------------------------
    common = rows(REV / "candidates_common_conditions.csv")
    by = {r["candidate"]: r for r in cands}
    eff_ = {k: float(r["C_DF"]) / float(r["C_D"]) for k, r in by.items()}
    picks = [
        ("lowest $C_D$, $C_{DF}$ and $C_{DF}/C_D$", min(by, key=lambda k: float(by[k]["C_D"]))),
        ("highest $C_D$", max(by, key=lambda k: float(by[k]["C_D"]))),
        ("highest $C_{DF}$", max(by, key=lambda k: float(by[k]["C_DF"]))),
        ("highest $C_{DF}/C_D$", max(eff_, key=eff_.__getitem__)),
        ("central (baseline car)", "FW06.0-h0.22-RW06.0"),
        ("fastest on Monza", "FW09.0-h0.35-RW06.0"),
    ]
    lowest = picks[0][1]
    assert lowest == min(by, key=lambda k: float(by[k]["C_DF"])) == min(eff_, key=eff_.__getitem__)
    cov = []
    test = set(s["split"]["test"])
    for lab, k in picks:
        c = by[k]
        cc = {(r["speed_mps"], r["radius_m"]): r for r in common if r["candidate"] == k}
        m46 = float(cc[("30", "46")]["margin"])
        vmax100 = float(cc[("30", "100")]["v_max_mps"])
        mine = [r for r in sc if r["candidate"] == k and r["track"] in test]
        ranks = []
        for t in test:
            tr = sorted((r for r in sc if r["track"] == t), key=lambda r: float(r["score"]))
            ranks.append(1 + [r["candidate"] for r in tr].index(k))

        dl = statistics.mean(
            float(r["reference_lap_s"])
            - min(float(x["reference_lap_s"]) for x in sc if x["track"] == r["track"])
            for r in mine
        )
        fa, h, ra = (
            float(c["front_alpha_deg"]),
            float(c["front_h_over_c"]),
            float(c["rear_alpha_deg"]),
        )
        cov.append(
            f"| {lab} | {fa:g}°, {h:.2f}, {ra:g}° | {f(float(c['C_D']), 3)} | {f(float(c['C_DF']), 3)} | {pct(float(c['balance_front']), 1)} % "
            f"| {f(float(cc[('50', '46')]['drag_N']), 0)} | {f(float(cc[('50', '46')]['downforce_N']), 0)} "
            f"| {pct(m46, 1)} % | {'–' if math.isinf(vmax100) else f(vmax100, 1)} | {f(statistics.mean(ranks), 1)} | {f(dl, 3)} |"
        )
    v["tbl_coverage_rows"] = "\n".join(cov)

    (PAPER / "values.json").write_text(
        json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf8"
    )
    print(f"{len(v)} values written")


if __name__ == "__main__":
    main()
