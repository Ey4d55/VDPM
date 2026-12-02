"""CFD figures of the revised manuscript, drawn from the solver output.

Usage::

    python cfd/figures.py --runs /path/to/runs --cfd results/cfd \
        --reference /path/to/su2code/VandV --out results/cfd/figures

Figures
-------
* ``fig_cfd_validation``: DSMA661 forces against the CFL3D/FUN3D SST grid
  families, surface pressure against CFL3D/FUN3D, wake profiles against the
  experiment (Nakayama) and CFL3D.
* ``fig_cfd_gci``: force coefficients of every three-mesh family against the
  representative cell size, with the Richardson-extrapolated value.
* ``fig_cfd_convergence``: residual and force histories of representative cases.
* ``fig_cfd_fields``: pressure coefficient and streamlines from the solved
  fields (front wing in ground effect, rear wing in free stream).

Field data are read from the ASCII fields of the latest solver write; cell
centres are written with ``postProcess -func writeCellCentres``.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.path import Path as MPath

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from case import _foam, _latest_time

from vdpm.research.figures import INK, apply_style, save

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
GREY = "#9aa3b0"


# --------------------------------------------------------------------------- #
# OpenFOAM ASCII readers
# --------------------------------------------------------------------------- #


def _list_block(text: str, start: int) -> tuple[np.ndarray, int]:
    m = re.compile(r"(\d+)\s*\(").search(text, start)
    assert m is not None
    n = int(m.group(1))
    i = m.end()
    j = i
    depth = 1
    while depth:
        ch = text[j]
        depth += (ch == "(") - (ch == ")")
        j += 1
    body = text[i : j - 1].replace("(", " ").replace(")", " ")
    arr = np.array(body.split(), dtype=float)
    return (arr.reshape(n, -1) if n and arr.size != n else arr), j


def read_field(path: Path, patch: str | None = None) -> np.ndarray:
    """Internal field (``patch=None``) or one patch's values of an ASCII field file."""
    t = path.read_text()
    if patch is None:
        k = t.index("internalField")
        if "nonuniform" not in t[k : k + 80]:
            raise ValueError(f"{path}: uniform internal field")
        return _list_block(t, k)[0]
    k = t.index("boundaryField")
    m = re.compile(rf"\n\s*{patch}\s*\n\s*\{{").search(t, k)
    assert m is not None, patch
    end = t.index("}", m.end())
    v = t.find("value", m.end(), end)
    if v >= 0:
        return _list_block(t, v)[0]
    # zeroGradient patch: the face value equals the value of the adjacent cell
    return read_field(path)[patch_owner_cells(path.parent.parent, patch)]


def patch_owner_cells(case: Path, patch: str) -> np.ndarray:
    """Indices of the cells adjacent to the faces of a boundary patch."""
    poly = case / "constant" / "polyMesh"
    btxt = (poly / "boundary").read_text()
    m = re.search(rf"\n\s*{patch}\s*\{{[^}}]*nFaces\s+(\d+);\s*startFace\s+(\d+);", btxt)
    assert m is not None, patch
    n, start = int(m.group(1)), int(m.group(2))
    owner = _list_block((poly / "owner").read_text(), 0)[0].astype(int)
    return owner[start : start + n]


def fields(case: Path) -> dict[str, np.ndarray]:
    tdir = case / f"{_latest_time(case):g}"
    if not (tdir / "C").exists():
        _foam(case, "postProcess -func writeCellCentres -latestTime", "log.writeCellCentres")
    return {
        "C": read_field(tdir / "C"),
        "p": read_field(tdir / "p"),
        "U": read_field(tdir / "U"),
        "Cw": read_field(tdir / "C", "wing"),
        "pw": read_field(tdir / "p", "wing"),
        "time": tdir.name,
    }


def mesh_faces_2d(case: Path) -> list[np.ndarray]:
    """Polygons (x, y) of the 2D cells: the faces of the ``frontAndBack`` patch at the lower z."""
    poly = case / "constant" / "polyMesh"
    pts = _list_block((poly / "points").read_text(), 0)[0]
    btxt = (poly / "boundary").read_text()
    m = re.search(r"frontAndBack\s*\{[^}]*nFaces\s+(\d+);\s*startFace\s+(\d+);", btxt)
    assert m is not None
    n_faces, start = int(m.group(1)), int(m.group(2))
    ftxt = (poly / "faces").read_text()
    body = ftxt[re.compile(r"\n(\d+)\s*\n\(").search(ftxt).end() :]  # type: ignore[union-attr]
    faces = re.findall(r"\d+\(([\d ]+)\)", body)[start : start + n_faces]
    z0 = pts[:, 2].min()
    out = []
    for f in faces:
        idx = np.array(f.split(), dtype=int)
        xyz = pts[idx]
        if np.allclose(xyz[:, 2], z0):
            out.append(xyz[:, :2])
    return out


def fig_mesh(runs: Path, case: str):  # type: ignore[no-untyped-def]
    from matplotlib.collections import PolyCollection

    polys = mesh_faces_2d(runs / case)
    spec = json.loads((runs / case / "case.json").read_text())
    c = spec["spec"]["chord"]
    sec = np.loadtxt(runs / case / "section.dat", skiprows=1)
    xc = sec[:, 0].mean()
    fig = plt.figure(figsize=(7.2, 5.4))
    mosaic = fig.subplot_mosaic([["a", "a"], ["b", "c"]], height_ratios=[1.0, 1.4])
    axes = [mosaic["a"], mosaic["b"], mosaic["c"]]
    views = (
        (None, "(a) Domain"),
        ((xc - 0.9 * c, xc + 1.6 * c, -0.02 * c, None), "(b) Section and ground"),
        ((sec[:, 0].max() - 0.06 * c, sec[:, 0].max() + 0.04 * c, None, None), "(c) Trailing edge"),
    )
    for ax, (win, title) in zip(axes, views, strict=True):
        ax.add_collection(PolyCollection(polys, facecolors="none", edgecolors=INK, linewidths=0.08))
        ax.fill(sec[:, 0], sec[:, 1], color="0.75", zorder=3)
        allp = np.vstack(polys)
        if win is None:
            ax.set_xlim(allp[:, 0].min(), allp[:, 0].max())
            ax.set_ylim(allp[:, 1].min(), allp[:, 1].max())
        else:
            x0, x1, y0, _ = win
            yte = sec[np.argmax(sec[:, 0]), 1]
            h = (x1 - x0) * 0.75
            ylo = y0 if y0 is not None else yte - 0.5 * h
            if title.startswith("(b)"):
                ylo = allp[:, 1].min() - 0.02 * c
            ax.set_xlim(x0, x1)
            ax.set_ylim(ylo, ylo + h)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(title, fontsize=8, loc="left")
    n = len(polys)
    cap = (
        f"Production (medium) mesh of the front wing at 6 deg and h/c = 0.22 ({n:,} cells): "
        "quadrilateral boundary-layer cells around the section, triangles elsewhere, refined "
        "at the leading and trailing edges, in the wake and above the moving ground."
    )
    fig.tight_layout()
    return fig, cap


# --------------------------------------------------------------------------- #
# Figures
# --------------------------------------------------------------------------- #


def _read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf8") as fh:
        return list(csv.DictReader(fh))


def _clean(ax) -> None:  # type: ignore[no-untyped-def]
    ax.spines[["top", "right"]].set_visible(False)


def _label(ax, s: str) -> None:  # type: ignore[no-untyped-def]
    ax.text(-0.14, 1.03, s, transform=ax.transAxes, fontweight="bold", fontsize=10, color=INK)


def fig_validation(runs: Path, cfd: Path, ref: Path):  # type: ignore[no-untyped-def]
    base = ref / "rans" / "dsma661" / "plot_data" / "sst"
    val = _read_csv(cfd / "validation.csv")
    fig, axes = plt.subplots(1, 4, figsize=(13.5, 3.3))
    for j, (q, lab) in enumerate((("cl", "$C_l$"), ("cd", "$C_d$"))):
        ax = axes[j]
        for src, col, mk in (("CFL3D", BLUE, "o"), ("FUN3D", ORANGE, "s")):
            rows = [r for r in val if r["source"] == src]
            h = [1 / np.sqrt(float(r["cells"])) for r in rows]
            ax.plot(
                h, [float(r[q]) for r in rows], marker=mk, ms=3.5, color=col, label=f"{src} (SST)"
            )
        ours = [
            r for r in val if r["source"].startswith("OpenFOAM") and "wake band" not in r["mesh"]
        ]
        h = [1 / np.sqrt(float(r["cells"])) for r in ours]
        ax.plot(
            h,
            [float(r[q]) for r in ours],
            marker="D",
            ms=4.5,
            color=INK,
            label="OpenFOAM v2412 (this study)",
        )
        ax.set(xlabel="$N^{-1/2}$", ylabel=lab)
        ax.set_xlim(left=0)
        _clean(ax)
        _label(ax, f"({'ab'[j]})")
    axes[0].legend(frameon=False, fontsize=7)
    # surface Cp
    ax = axes[2]
    case = runs / "V_dsma661_a0_fine"
    f = fields(case)
    meta = json.loads((case / "case.json").read_text())
    U = meta["spec"]["speed"]
    x = f["Cw"][:, 0]
    xc = (x - x.min()) / (x.max() - x.min())
    cp = f["pw"] / (0.5 * U * U)
    ax.scatter(
        xc,
        cp,
        s=4,
        facecolors="none",
        edgecolors=INK,
        linewidths=0.4,
        label="OpenFOAM, fine mesh",
        zorder=2,
    )
    for name, col in (("CFL3D_cp.csv", BLUE), ("FUN3D_cp.csv", ORANGE)):
        rows = _read_csv(base / "surface_plots" / name)
        ax.plot(
            [float(r["x/c"]) for r in rows],
            [float(r["cp"]) if r["cp"] else np.nan for r in rows],  # gaps in the source file
            color=col,
            lw=1.1,
            zorder=3,
            label=name.split("_")[0],
        )
    ax.invert_yaxis()
    ax.set(xlabel="x/c", ylabel="$C_p$")
    ax.legend(frameon=False, fontsize=7)
    _clean(ax)
    _label(ax, "(c)")
    # wake profiles at three stations
    ax = axes[3]
    exp = _read_csv(base / "wake_profiles" / "experimental_data.csv")
    cfl = _read_csv(base / "wake_profiles" / "cfl3d_data.csv")
    stations = [1.01, 1.05, 1.2, 1.4, 1.8, 2.19, 3.0]
    shown = (1.05, 1.4, 3.0)
    wake_dir = sorted((case / "postProcessing" / "wake").iterdir(), key=lambda p: float(p.name))[-1]
    for k, xs in enumerate(shown):
        i = stations.index(xs) + 1
        off = 0.2 * k
        ey = [float(r[f"Y_{i}"]) / 24 for r in exp if r[f"Y_{i}"]]
        eu = [float(r[f"X_{i}"]) for r in exp if r[f"X_{i}"]]
        cy = [float(r[f"Y_{i}"]) for r in cfl if r[f"Y_{i}"]]
        cu = [float(r[f"X_{i}"]) for r in cfl if r[f"X_{i}"]]
        tag = str(xs).replace(".", "p")
        wf = next(wake_dir.glob(f"x{tag}_U*.csv"))
        w = np.genfromtxt(wf, delimiter=",", names=True)
        ax.plot(np.array(cu) + off, cy, color=BLUE, lw=1, label="CFL3D" if k == 0 else None)
        ax.plot(
            w[w.dtype.names[1]] / U + off,
            w["y"],
            color=INK,
            lw=1.2,
            label="OpenFOAM, fine mesh" if k == 0 else None,
        )
        ax.scatter(
            np.array(eu) + off,
            ey,
            s=10,
            marker="+",
            color=ORANGE,
            label="Experiment" if k == 0 else None,
        )
        wcase = runs / "W_dsma661_a0_fine_wakeband"
        if (wcase / "status.json").exists():
            wdir = sorted(
                (wcase / "postProcessing" / "wake").iterdir(), key=lambda p: float(p.name)
            )
            ww = np.genfromtxt(next(wdir[-1].glob(f"x{tag}_U*.csv")), delimiter=",", names=True)
            ax.plot(
                ww[ww.dtype.names[1]] / U + off,
                ww["y"],
                color=INK,
                lw=1.0,
                ls="--",
                label="OpenFOAM, wake band" if k == 0 else None,
            )
        ax.text(0.96 + off, 0.105, f"x/c = {xs}", fontsize=7, ha="center")
    ax.set(ylim=(-0.12, 0.12), xlabel="$u/U_\\infty$ (offset 0.2 per station)", ylabel="y/c")
    ax.legend(frameon=False, fontsize=7, loc="lower left")
    _clean(ax)
    _label(ax, "(d)")
    fig.tight_layout()
    return fig, (
        "DSMA661 airfoil, Re = 1.2e6, alpha = 0 (NASA TMR 2DANW): forces against the CFL3D and FUN3D "
        "SST grid families, surface pressure, and wake velocity against the experiment."
    )


def _family_title(fam: str) -> str:
    m = re.match(r"FW_a([\d.]+)_h([\d.]+)", fam)
    if m:
        return f"Front wing, {float(m.group(1)):g}°, h/c = {float(m.group(2)):g}"
    m = re.match(r"RW_a([\d.]+)", fam)
    if m:
        return f"Rear wing, {float(m.group(1)):g}°"
    return "DSMA661, 0°"


def fig_gci(cfd: Path):  # type: ignore[no-untyped-def]
    rows = _read_csv(cfd / "gci.csv")
    fams = list(dict.fromkeys(r["family"] for r in rows))
    fig, axes = plt.subplots(2, len(fams), figsize=(7.2, 3.9), squeeze=False)
    for j, fam in enumerate(fams):
        for i, q in enumerate(("cl", "cd")):
            r = next(x for x in rows if x["family"] == fam and x["quantity"] == q)
            ax = axes[i, j]
            n = [float(r["cells_fine"]), float(r["cells_medium"]), float(r["cells_coarse"])]
            h = [1e3 / np.sqrt(v) for v in n]
            phi = [float(r["phi1"]), float(r["phi2"]), float(r["phi3"])]
            u = [float(r["u_fine"]) * abs(phi[0]), float(r["u_medium"]) * abs(phi[1])]
            ax.plot(h, phi, marker="o", ms=3, color=BLUE, lw=1)
            ax.errorbar(h[:2], phi[:2], yerr=u, fmt="none", ecolor=BLUE, elinewidth=0.8, capsize=2)
            celik = r["u_method"].startswith("GCI, observed")
            if celik and r["phi_ext"]:
                ax.plot(0, float(r["phi_ext"]), marker="*", ms=6, color=ORANGE)
                ax.plot([0, h[0]], [float(r["phi_ext"]), phi[0]], ls=":", color=ORANGE, lw=0.8)
            p_txt = f"p = {float(r['p']):.2f}" if r["p"] else r["convergence"]
            rule = "Celik" if celik else ("Roache" if "Roache" in r["u_method"] else "Stern")
            txt = f"{p_txt}\n$U_{{med}}$ = {100 * float(r['u_medium']):.1f}% ({rule})"
            ax.text(
                0.03,
                0.97,
                txt,
                transform=ax.transAxes,
                ha="left",
                va="top",
                fontsize=5.5,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.5, "alpha": 0.8},
            )
            ax.set_xlim(-0.3, 1.08 * max(h))
            ax.tick_params(labelsize=5.5)
            if i == 1:
                ax.set_xlabel("$10^3\\,N^{-1/2}$", fontsize=6.5)
            if j == 0:
                ax.set_ylabel(("$C_l$" if q == "cl" else "$C_d$"), fontsize=7)
            if i == 0:
                ax.set_title(_family_title(fam), fontsize=6.5)
            _clean(ax)
    fig.tight_layout(w_pad=0.6, h_pad=0.6)
    return fig, (
        "Grid convergence of the five three-mesh families (coarse, medium, fine; refinement ratio "
        "about 1.36 in N^-1/2). Error bars: adopted discretisation uncertainty of the fine and the "
        "medium (production) solution; stars: Richardson extrapolation where the observed order p "
        "lies between 1 and 2."
    )


def _residuals(case: Path) -> dict[str, np.ndarray]:
    root = case / "postProcessing" / "residuals"
    data: dict[float, list[float]] = {}
    header: list[str] = []
    for t in sorted(root.iterdir(), key=lambda p: float(p.name)):
        f = t / "solverInfo.dat"
        for line in f.read_text().splitlines():
            if line.startswith("# Time"):
                header = line[1:].split()
            elif line and not line.startswith("#"):
                vals = line.split()
                data[float(vals[0])] = vals  # type: ignore[assignment]
    out = {}
    for name in ("Ux_initial", "Uy_initial", "p_initial", "k_initial", "omega_initial"):
        if name in header:
            idx = header.index(name)
            out[name.split("_")[0]] = np.array(
                [[k, float(data[k][idx])] for k in sorted(data) if data[k][idx] not in ("N/A",)]
            )
    return out


def fig_convergence(runs: Path, cases: list[str]):  # type: ignore[no-untyped-def]
    sys.path.insert(0, str(Path(__file__).parent))
    from analyze import _coeffs

    fig, axes = plt.subplots(2, len(cases), figsize=(3.6 * len(cases), 5.4), squeeze=False)
    cols = {"Ux": BLUE, "Uy": ORANGE, "p": AQUA, "k": YELLOW, "omega": GREY}
    for j, c in enumerate(cases):
        res = _residuals(runs / c)
        ax = axes[0, j]
        for k, arr in res.items():
            ax.semilogy(arr[:, 0], arr[:, 1], color=cols[k], lw=0.9, label=k)
        ax.set_title(c.replace("_", " "), fontsize=8)
        ax.set(xlabel="Iteration", ylabel="Initial residual")
        _clean(ax)
        co = _coeffs(runs / c)
        ax = axes[1, j]
        ax.plot(co[:, 0], co[:, 4], color=BLUE, lw=1, label="$C_l$")
        ax2 = ax.inset_axes([0.45, 0.45, 0.5, 0.45])
        ax2.plot(co[-500:, 0], co[-500:, 4], color=BLUE, lw=0.8)
        ax2.tick_params(labelsize=6)
        ax2.set_title("last 500 it.", fontsize=6)
        ax.set(xlabel="Iteration", ylabel="$C_l$")
        _clean(ax)
    axes[0, 0].legend(frameon=False, fontsize=7, ncol=2)
    fig.tight_layout()
    return (
        fig,
        "Residual and lift-coefficient histories; forces are averaged over the last 500 iterations.",
    )


def _airfoil_path(case: Path) -> MPath:
    pts = np.loadtxt(case / "section.dat", skiprows=1)
    return MPath(pts)


def fig_fields(runs: Path, cases: list[tuple[str, str]]):  # type: ignore[no-untyped-def]
    from matplotlib.colors import TwoSlopeNorm
    from matplotlib.tri import Triangulation
    from scipy.interpolate import griddata

    fig, axes = plt.subplots(1, len(cases), figsize=(7.2, 2.5), squeeze=False)
    norm = TwoSlopeNorm(vmin=-3.0, vcenter=0.0, vmax=1.0)
    for k, (ax, (c, title)) in enumerate(zip(axes[0], cases, strict=True)):
        case = runs / c
        meta = json.loads((case / "case.json").read_text())
        U0, ch = meta["spec"]["speed"], meta["spec"]["chord"]
        f = fields(case)
        x, y = f["C"][:, 0] / ch, f["C"][:, 1] / ch
        win = (
            (x > -0.6)
            & (x < 1.4)
            & (y > -0.5 if meta["spec"]["h_over_c"] is None else y > -1)
            & (y < 0.6)
        )
        x, y = x[win], y[win]
        cp = f["p"][win] / (0.5 * U0 * U0)
        u, v = f["U"][win, 0] / U0, f["U"][win, 1] / U0
        poly = _airfoil_path(case)
        verts = poly.vertices / ch
        tri = Triangulation(x, y)
        cx, cy = x[tri.triangles].mean(axis=1), y[tri.triangles].mean(axis=1)
        inside = MPath(verts).contains_points(np.c_[cx, cy])
        edge = np.max(
            np.hypot(
                np.diff(x[tri.triangles][:, [0, 1, 2, 0]], axis=1),
                np.diff(y[tri.triangles][:, [0, 1, 2, 0]], axis=1),
            ),
            axis=1,
        )
        tri.set_mask(inside | (edge > 0.08))
        lev = np.linspace(-3.0, 1.0, 41)
        cs = ax.tricontourf(
            tri, np.clip(cp, lev[0], lev[-1]), levels=lev, cmap="RdBu_r", norm=norm, extend="both"
        )
        gx, gy = np.meshgrid(np.linspace(-0.55, 1.35, 220), np.linspace(y.min(), 0.55, 160))
        gu = griddata((x, y), u, (gx, gy), method="linear")
        gv = griddata((x, y), v, (gx, gy), method="linear")
        mask = MPath(verts).contains_points(np.c_[gx.ravel(), gy.ravel()]).reshape(gx.shape)
        gu[mask] = np.nan
        gv[mask] = np.nan
        ax.streamplot(
            gx,
            gy,
            gu,
            gv,
            color="k",
            linewidth=0.3,
            density=1.1,
            arrowstyle="-",
        )
        ax.fill(verts[:, 0], verts[:, 1], color="#444444", zorder=4)
        if meta["spec"]["h_over_c"] is not None:
            ax.axhspan(gy.min() - 1, y.min(), color="#666666", zorder=4)
        ax.set_aspect("equal")
        ax.set(xlim=(-0.55, 1.35), ylim=(max(y.min(), -0.5), 0.55), xlabel="x/c", ylabel="y/c")
        ax.set_title(f"({'abc'[k]}) {title}", fontsize=7, loc="left")
        ax.grid(False)
        ax.tick_params(labelsize=6)
        ax.xaxis.label.set_size(7)
        ax.yaxis.label.set_size(7)
    fig.tight_layout(rect=(0, 0, 0.93, 1))
    cax = fig.add_axes((0.94, 0.2, 0.012, 0.6))
    cb = fig.colorbar(cs, cax=cax, ticks=[-3, -2, -1, 0, 1])
    cb.set_label("$C_p$", fontsize=7)
    cb.ax.tick_params(labelsize=6)
    return fig, (
        "Pressure coefficient and streamlines from the converged OpenFOAM fields (medium mesh). The "
        "dark band is the moving ground."
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True, type=Path)
    ap.add_argument("--cfd", required=True, type=Path)
    ap.add_argument("--reference", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    apply_style()
    a.out.mkdir(parents=True, exist_ok=True)
    caps = {}
    for stem, (fig, cap) in (
        ("fig_cfd_validation", fig_validation(a.runs, a.cfd, a.reference)),
        ("fig_cfd_gci", fig_gci(a.cfd)),
        ("fig_cfd_mesh", fig_mesh(a.runs, "FW_a06.0_h0.22_medium")),
        (
            "fig_cfd_convergence",
            fig_convergence(
                a.runs,
                [
                    "V_dsma661_a0_fine",
                    "FW_a06.0_h0.22_medium",
                    "FW_a12.0_h0.10_medium",
                    "RW_a06.0_medium",
                ],
            ),
        ),
        (
            "fig_cfd_fields",
            fig_fields(
                a.runs,
                [
                    ("FW_a06.0_h0.22_medium", "Front wing, 6 deg, h/c = 0.22"),
                    ("FW_a12.0_h0.10_medium", "Front wing, 12 deg, h/c = 0.10"),
                    ("RW_a06.0_medium", "Rear wing, 6 deg, free stream"),
                ],
            ),
        ),
    ):
        # the mesh plot has ~100 000 polygons: an SVG would be ~40 MB, so PNG and PDF only
        save(fig, a.out, stem, ("png", "pdf") if stem == "fig_cfd_mesh" else ("png", "svg", "pdf"))
        plt.close(fig)
        caps[stem] = cap
    (a.out / "captions.json").write_text(json.dumps(caps, indent=2))


if __name__ == "__main__":
    main()
