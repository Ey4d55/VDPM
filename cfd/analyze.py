"""Post-process the CFD campaign: convergence, force coefficients, y+, mesh statistics and GCI.

Writes into ``<out>``:

* ``cases.csv`` - one row per case: cells, mesh-quality figures, iterations,
  final residuals, mean C_L and C_D over the last 500 iterations and their
  oscillation (max-min), pressure/viscous drag split, y+ statistics;
* ``aeromap_2d.csv`` - production (medium-mesh) section coefficients for the
  front-wing (in ground effect) and rear-wing (free stream) families;
* ``gci.csv`` - Grid Convergence Index (Celik et al. 2008) for C_L and C_D of
  every three-mesh family;
* ``validation.csv`` - DSMA661 forces against the CFL3D and FUN3D SST solutions;
* ``logs/<case>/`` - the solver, mesh and y+ logs and the force history.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import re
import shutil
from pathlib import Path

import numpy as np

AVG_WINDOW = 500


def _time_dirs(d: Path) -> list[Path]:
    return sorted((p for p in d.iterdir() if p.is_dir()), key=lambda p: float(p.name))


def _coeffs(case: Path) -> np.ndarray:
    """Force-coefficient history; restarts are joined, later runs overriding repeated iterations."""
    parts = [
        np.atleast_2d(np.loadtxt(t / "coefficient.dat", comments="#"))
        for t in _time_dirs(case / "postProcessing" / "forceCoeffs")
    ]
    data: dict[float, np.ndarray] = {}
    for arr in parts:
        for row in arr:
            data[float(row[0])] = row
    return np.array([data[k] for k in sorted(data)])


def _solver_logs(case: Path) -> list[Path]:
    logs = [case / "log.simpleFoam"]
    logs += sorted(case.glob("log.simpleFoam.*"), key=lambda p: int(p.suffix[1:]))
    return [p for p in logs if p.exists()]


def _forces(case: Path) -> tuple[float, float] | None:
    """Pressure and viscous drag (x) from the forces function object, last write."""
    root = case / "postProcessing" / "forcesWing"
    if not root.exists():
        return None
    f = _time_dirs(root)[-1] / "force.dat"
    if not f.exists():
        return None
    rows = [ln for ln in f.read_text().splitlines() if ln and not ln.startswith("#")]
    last = rows[-1].replace("(", " ").replace(")", " ").split()
    vals = [float(v) for v in last[1:]]
    # total(3) pressure(3) viscous(3)
    return vals[3], vals[6]


def _checkmesh(case: Path) -> dict:
    t = (case / "log.checkMesh").read_text()

    def grab(pat: str, cast=float):
        m = re.search(pat, t)
        return cast(m.group(1)) if m else None

    return {
        "cells": grab(r"cells:\s+(\d+)", int),
        "max_non_orthogonality_deg": grab(r"non-orthogonality Max:\s+([\d.eE+-]+)"),
        "avg_non_orthogonality_deg": grab(
            r"non-orthogonality Max:\s+[\d.eE+-]+\s+average:\s+([\d.eE+-]+)"
        ),
        "max_skewness": grab(r"Max skewness =\s+([\d.eE+-]+)"),
        "max_aspect_ratio": grab(r"Max aspect ratio =\s+([\d.eE+-]+)"),
        "failed_checks": grab(r"Failed (\d+) mesh checks", int) or 0,
    }


def _yplus(case: Path) -> dict:
    files = list((case / "postProcessing" / "yPlus").glob("*/yPlus.dat"))
    if not files:
        return {}
    rows = [ln.split() for ln in files[0].read_text().splitlines() if ln and not ln.startswith("#")]
    for r in rows:
        if r[1] == "wing":
            return {"yplus_min": float(r[2]), "yplus_max": float(r[3]), "yplus_avg": float(r[4])}
    return {}


def _residuals(case: Path) -> dict:
    logs = _solver_logs(case)
    t = logs[-1].read_text()
    iters = re.findall(r"^Time = (\d+)", t, re.M)
    out = {
        "iterations": int(iters[-1]) if iters else 0,
        "converged_by_residual": "SIMPLE solution converged" in t,
    }
    for fld in ("Ux", "Uy", "p", "k", "omega"):
        m = re.findall(rf"Solving for {fld}, Initial residual = ([\d.eE+-]+)", t)
        if m:
            out[f"res_{fld}"] = float(m[-1])
    cpu = 0.0
    for lg in logs:  # each restart reports its own execution time
        ex = re.findall(r"ExecutionTime = ([\d.]+) s", lg.read_text())
        cpu += float(ex[-1]) if ex else 0.0
    out["cpu_s"] = cpu
    out["restarts"] = len(logs) - 1
    return out


def summarise(case: Path) -> dict:
    meta = json.loads((case / "case.json").read_text())
    spec = meta["spec"]
    c = _coeffs(case)
    w = c[-AVG_WINDOW:]
    row = {
        "case": case.name,
        "family": spec["meta"].get("family"),
        "of": spec["meta"].get("of", ""),
        "section": spec["naca"],
        "alpha_deg": spec["alpha_deg"],
        "h_over_c": spec["h_over_c"],
        "mesh_scale": spec["mesh_scale"],
        "reynolds": meta["reynolds"],
        "speed_mps": spec["speed"],
        "chord_m": spec["chord"],
        "first_cell_m": meta["first_cell_m"] * spec["mesh_scale"],
        "cl": float(w[:, 4].mean()),
        "cd": float(w[:, 1].mean()),
        "cl_osc": float(w[:, 4].max() - w[:, 4].min()),
        "cd_osc": float(w[:, 1].max() - w[:, 1].min()),
        "cm": float(w[:, 7].mean()),
    }
    row.update(_checkmesh(case))
    row.update(_residuals(case))
    row.update(_yplus(case))
    fv = _forces(case)
    if fv is not None:
        q = (
            0.5
            * meta["rho"]
            * spec["speed"] ** 2
            * spec["chord"]
            * (spec["span_m"] or 0.01 * spec["chord"])
        )
        row["cd_pressure"], row["cd_viscous"] = fv[0] / q, fv[1] / q
    # representative cell size for 2D GCI: h = sqrt(domain area / N)
    return row


def gci(f1: float, f2: float, f3: float, h1: float, h2: float, h3: float) -> dict:
    """Celik et al. (2008) three-grid GCI; 1 = fine, 3 = coarse."""
    r21, r32 = h2 / h1, h3 / h2
    e21, e32 = f2 - f1, f3 - f2
    out = {"r21": r21, "r32": r32, "phi1": f1, "phi2": f2, "phi3": f3}
    if e21 == 0 or e32 == 0 or e32 / e21 < 0:
        oscillatory = bool(e21 and e32 and e32 / e21 < 0)
        out.update(
            {
                "convergence": "oscillatory" if oscillatory else "exact",
                "p": None,
                "phi_ext": None,
                "e_a21": abs(e21 / f1) if f1 else None,
                "gci_fine": None,
            }
        )
        if oscillatory:
            # Oscillatory convergence: numerical uncertainty U = (max - min) / 2 over the
            # three meshes (Stern et al. 2001, J. Fluids Eng. 123:793), relative to phi1.
            out["gci_fine"] = 0.5 * (max(f1, f2, f3) - min(f1, f2, f3)) / abs(f1)
        return out
    s = math.copysign(1.0, e32 / e21)
    p = 1.0
    for _ in range(200):
        q = math.log((r21**p - s) / (r32**p - s))
        p_new = abs(math.log(abs(e32 / e21)) + q) / math.log(r21)
        if abs(p_new - p) < 1e-10:
            break
        p = p_new
    phi_ext = (r21**p * f1 - f2) / (r21**p - 1.0)
    e_a = abs((f1 - f2) / f1)
    gci_fine = 1.25 * e_a / (r21**p - 1.0)
    out.update(
        {
            "convergence": "monotonic",
            "p": p,
            "phi_ext": phi_ext,
            "e_a21": e_a,
            "e_ext21": abs((phi_ext - f1) / phi_ext),
            "gci_fine": gci_fine,
        }
    )
    return out


#: Formal order of the discretisation (second-order schemes, Table 4).
P_FORMAL = 2.0


def adopted_uncertainty(res: dict, f2: float, f3: float) -> dict:
    """Discretisation uncertainty of the fine and the medium (production) solution.

    * Monotonic convergence with an observed order 1 <= p <= P_FORMAL: the GCI of
      Celik et al. (2008), safety factor 1.25 and the observed order.
    * Monotonic convergence with an observed order outside that range: the observed
      order is not credible (the solutions are not in the asymptotic range), so the
      conservative estimate of Roache (1994) is used, safety factor 3 with the formal
      order: U = 3 |eps| / (r^P_FORMAL - 1).
    * Oscillatory convergence: half the range of the three solutions (Stern et al.
      2001), relative to the solution concerned.
    """
    f1 = res["phi1"]
    e21, e32 = abs((res["phi2"] - f1) / f1), abs((f3 - f2) / f2)
    if res["convergence"] == "oscillatory":
        half = 0.5 * (max(f1, f2, f3) - min(f1, f2, f3))
        return {
            "u_method": "half range (Stern 2001)",
            "u_fine": half / abs(f1),
            "u_medium": half / abs(f2),
        }
    p = res.get("p")
    if p is not None and 1.0 <= p <= P_FORMAL:
        return {
            "u_method": "GCI, observed p (Celik 2008)",
            "u_fine": res["gci_fine"],
            "u_medium": 1.25 * e32 / (res["r32"] ** p - 1.0),
        }
    return {
        "u_method": "GCI, Fs = 3, formal p = 2 (Roache 1994)",
        "u_fine": 3.0 * e21 / (res["r21"] ** P_FORMAL - 1.0),
        "u_medium": 3.0 * e32 / (res["r32"] ** P_FORMAL - 1.0),
    }


WAKE_STATIONS = (1.01, 1.05, 1.2, 1.4, 1.8, 2.19, 3.0)


def _wake_min(case: Path) -> list[float] | None:
    """Minimum u/U at every wake station of the last sampled iteration."""
    root = case / "postProcessing" / "wake"
    if not (case / "status.json").exists() or not root.exists():
        return None
    last = sorted(root.iterdir(), key=lambda p: float(p.name))[-1]
    speed = json.loads((case / "case.json").read_text())["spec"]["speed"]
    out = []
    for xs in WAKE_STATIONS:
        f = next(last.glob(f"x{str(xs).replace('.', 'p')}_U*.csv"))
        w = np.genfromtxt(f, delimiter=",", names=True)
        out.append(float(np.min(w[w.dtype.names[1]])) / speed)
    return out


def write_wake(runs: Path, ref: Path, out: Path) -> None:
    """Minimum wake velocity per station: experiment, CFL3D, FUN3D (finest grid) and this study."""
    base = ref / "rans" / "dsma661" / "plot_data" / "sst" / "wake_profiles"
    with open(base / "experimental_data.csv", newline="") as fh:
        exp = list(csv.DictReader(fh))
    cols: dict[str, list[float]] = {
        "experiment": [
            min(float(r[f"X_{i}"]) for r in exp if r[f"X_{i}"])
            for i in range(1, len(WAKE_STATIONS) + 1)
        ]
    }
    for code in ("cfl3d", "fun3d"):
        with open(base / f"{code}_minvel.csv", newline="") as fh:
            finest = max(csv.DictReader(fh), key=lambda r: int(r["N"]))
        cols[code] = [float(finest[f"x{i}"]) for i in range(1, len(WAKE_STATIONS) + 1)]
    for key, name in (
        ("openfoam_fine", "V_dsma661_a0_fine"),
        ("openfoam_wakeband", "W_dsma661_a0_fine_wakeband"),
    ):
        vals = _wake_min(runs / name)
        if vals is not None:
            cols[key] = vals
    with open(out / "wake.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["x_over_c", *cols])
        for j, xs in enumerate(WAKE_STATIONS):
            wr.writerow([xs, *(f"{cols[k][j]:.4f}" for k in cols)])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reference", default="")  # SU2 V&V checkout for CFL3D/FUN3D data
    a = ap.parse_args()
    runs, out = Path(a.runs), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [
        summarise(c)
        for c in sorted(runs.iterdir())
        if (c / "status.json").exists() and (c / "postProcessing").exists()
    ]
    keys = sorted(
        {k for r in rows for k in r}, key=lambda k: list(rows[0]).index(k) if k in rows[0] else 999
    )
    with open(out / "cases.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=keys)
        wr.writeheader()
        wr.writerows(rows)
    by = {r["case"]: r for r in rows}
    # production aero map
    with open(out / "aeromap_2d.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(
            ["element", "alpha_deg", "h_over_c", "cl_downforce", "cd", "cl_osc", "cd_osc", "case"]
        )
        for r in rows:
            if r["family"] in ("FW", "RW") and abs(r["mesh_scale"] - math.sqrt(2)) < 1e-9:
                wr.writerow(
                    [
                        "front" if r["family"] == "FW" else "rear",
                        r["alpha_deg"],
                        r["h_over_c"] if r["h_over_c"] is not None else "",
                        r["cl"],
                        r["cd"],
                        r["cl_osc"],
                        r["cd_osc"],
                        r["case"],
                    ]
                )
    # GCI families
    fams = {}
    for r in rows:
        m = re.search(r"_(coarse|medium|fine)$", r["case"])
        if m is None:  # single cases outside a mesh family (e.g. the wake-band check)
            continue
        fams.setdefault(r["case"][: m.start()], {})[m.group(1)] = r
    with open(out / "gci.csv", "w", newline="") as fh:
        wr = None
        for base, f in sorted(fams.items()):
            if not all(k in f for k in ("coarse", "medium", "fine")):
                continue
            for qty in ("cl", "cd"):
                h = [1.0 / math.sqrt(f[k]["cells"]) for k in ("fine", "medium", "coarse")]
                res = gci(f["fine"][qty], f["medium"][qty], f["coarse"][qty], *h)
                res.update(
                    {
                        "family": base,
                        "quantity": qty,
                        "cells_fine": f["fine"]["cells"],
                        "cells_medium": f["medium"]["cells"],
                        "cells_coarse": f["coarse"]["cells"],
                        "gci_medium_est": None,
                    }
                )
                # GCI of the medium (production) mesh: 1.25 |e32| / (r32^p - 1)
                if res.get("p"):
                    res["gci_medium_est"] = (
                        1.25
                        * abs((f["coarse"][qty] - f["medium"][qty]) / f["medium"][qty])
                        / (res["r32"] ** res["p"] - 1)
                    )
                res.update(adopted_uncertainty(res, f["medium"][qty], f["coarse"][qty]))
                if wr is None:
                    wr = csv.DictWriter(fh, fieldnames=list(res))
                    wr.writeheader()
                wr.writerow(res)
    # validation against CFL3D / FUN3D
    if a.reference:
        ref = Path(a.reference) / "rans" / "dsma661" / "plot_data" / "sst" / "force_convergence"
        with open(out / "validation.csv", "w", newline="") as fh:
            wr = csv.writer(fh)
            wr.writerow(["source", "mesh", "cells", "cl", "cd", "cd_pressure", "cd_viscous"])
            for code in ("cfl3d", "fun3d"):
                with open(ref / f"{code}_forces.csv", newline="") as fr:
                    ref_rows = list(csv.DictReader(fr))
                for line in ref_rows:
                    wr.writerow(
                        [
                            code.upper(),
                            line["Mesh"],
                            line["N"],
                            line["Cl"],
                            line["Cd"],
                            line["Cdp"],
                            line["Cdv"],
                        ]
                    )
            for k in ("coarse", "medium", "fine"):
                r = by.get(f"V_dsma661_a0_{k}")
                if r:
                    wr.writerow(
                        [
                            "OpenFOAM v2412 (this study)",
                            k,
                            r["cells"],
                            r["cl"],
                            r["cd"],
                            r.get("cd_pressure"),
                            r.get("cd_viscous"),
                        ]
                    )
            r = by.get("W_dsma661_a0_fine_wakeband")
            if r:
                wr.writerow(
                    [
                        "OpenFOAM v2412 (this study)",
                        "fine + wake band",
                        r["cells"],
                        r["cl"],
                        r["cd"],
                        r.get("cd_pressure"),
                        r.get("cd_viscous"),
                    ]
                )
        write_wake(runs, Path(a.reference), out)
    # copy logs
    for r in rows:
        src = runs / r["case"]
        dst = out / "logs" / r["case"]
        dst.mkdir(parents=True, exist_ok=True)
        for f in (
            "log.gmshToFoam",
            "log.checkMesh",
            "log.potentialFoam",
            "log.yPlus",
            "case.json",
            "status.json",
            "restarts.json",
            "section.dat",
            "section.stl",
        ):
            if (src / f).exists():
                shutil.copy2(src / f, dst / f)
        for lg in _solver_logs(src):
            shutil.copy2(lg, dst / lg.name)
        for sub in ("forceCoeffs", "forcesWing", "residuals", "yPlus", "wake"):
            if (src / "postProcessing" / sub).exists():
                shutil.copytree(
                    src / "postProcessing" / sub, dst / "postProcessing" / sub, dirs_exist_ok=True
                )
        for d in ("system", "constant", "0"):
            if (src / d).exists():
                shutil.copytree(
                    src / d,
                    dst / "case" / d,
                    dirs_exist_ok=True,
                    # 0/U and 0/phi hold the potentialFoam initial field (several MB per case);
                    # they are regenerated by cfd/case.py and potentialFoam, so they are not copied
                    ignore=shutil.ignore_patterns("polyMesh", *(("U", "phi") if d == "0" else ())),
                )
        # compress the large text files (solver logs, force and residual histories)
        for big in [q for q in dst.rglob("*") if q.is_file() and q.suffix != ".gz"]:
            if big.stat().st_size > 200_000:
                with open(big, "rb") as fi, gzip.GzipFile(f"{big}.gz", "wb", mtime=0) as fo:
                    shutil.copyfileobj(fi, fo)
                big.unlink()
    print(f"{len(rows)} cases summarised")


if __name__ == "__main__":
    main()
