"""2D hybrid meshes with gmsh: quad boundary layer on the section, triangles elsewhere.

The planar mesh is extruded by one cell in z (prisms and hexahedra) so that
OpenFOAM can solve it as a 2D problem with ``empty`` front and back patches.

Two domain types:

* ``ground``: rectangle with a moving ground at y = 0 (front-wing cases).
* ``free``: rectangle with free-stream boundaries on all sides (rear-wing and
  validation cases).

A single scale factor ``f`` multiplies every length scale of the mesh
(surface, wake, far-field sizes and the first boundary-layer cell), which gives
a geometrically similar family for the grid-convergence study.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import gmsh
import numpy as np

__all__ = ["MeshSpec", "build_mesh"]


@dataclass(frozen=True)
class MeshSpec:
    chord: float
    first_cell: float  # first BL cell height at f = 1, m
    growth: float = 1.2  # BL growth ratio
    bl_thickness: float = 0.04  # BL region thickness, chord units
    surf_size: float = 0.004  # surface size at mid chord, chord units
    le_te_size: float = 0.0012  # size at LE and TE, chord units
    wake_size: float = 0.01  # wake refinement size, chord units
    far_size: float = 1.5  # far-field size, chord units
    domain: str = "free"  # "free" or "ground"
    upstream: float = 20.0  # chord units
    downstream: float = 40.0
    half_height: float = 20.0  # free: +- ; ground: top at this height
    span: float = 0.01  # extrusion depth, chord units
    scale: float = 1.0  # family factor f
    te_fan: bool = True  # boundary-layer fan at the trailing edge
    wake_band_size: float = 0.0  # chord units; > 0 adds a thin refined band along the wake


def build_mesh(
    xy: np.ndarray, spec: MeshSpec, out_msh: Path, out_geo_log: Path | None = None
) -> dict:
    """Mesh the region around the closed contour ``xy`` (metres) and write a .msh (v2.2)."""
    c = spec.chord
    f = spec.scale
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.option.setNumber("General.NumThreads", 1)
    gmsh.model.add("section")
    occ = gmsh.model.geo

    # section as a closed B-spline split at LE and TE for size control
    i_le = int(np.argmin(xy[:, 0]))
    pts = [occ.addPoint(float(x), float(y), 0.0) for x, y in xy]
    upper = occ.addSpline(pts[: i_le + 1])
    lower = occ.addSpline([*pts[i_le:], pts[0]])
    loop_wing = occ.addCurveLoop([upper, lower])

    x0, x1 = -spec.upstream * c, spec.downstream * c
    if spec.domain == "ground":
        y0, y1 = 0.0, spec.half_height * c
    else:
        y0, y1 = -spec.half_height * c, spec.half_height * c
    p1, p2 = occ.addPoint(x0, y0, 0), occ.addPoint(x1, y0, 0)
    p3, p4 = occ.addPoint(x1, y1, 0), occ.addPoint(x0, y1, 0)
    l_bot, l_out = occ.addLine(p1, p2), occ.addLine(p2, p3)
    l_top, l_in = occ.addLine(p3, p4), occ.addLine(p4, p1)
    loop_out = occ.addCurveLoop([l_bot, l_out, l_top, l_in])
    surf = occ.addPlaneSurface([loop_out, loop_wing])
    occ.synchronize()

    # --- size fields ---------------------------------------------------------
    fld = gmsh.model.mesh.field
    # distance to section curves -> fine near surface
    fd = fld.add("Distance")
    fld.setNumbers(fd, "CurvesList", [upper, lower])
    fld.setNumber(fd, "Sampling", 400)
    ft = fld.add("Threshold")
    fld.setNumber(ft, "InField", fd)
    fld.setNumber(ft, "SizeMin", spec.surf_size * c * f)
    fld.setNumber(ft, "SizeMax", spec.far_size * c * f)
    fld.setNumber(ft, "DistMin", 0.02 * c)
    fld.setNumber(ft, "DistMax", 6.0 * c)
    # LE / TE points
    xte = xy[0]
    xle = xy[i_le]
    fpt = fld.add("Distance")
    # These two built-in-kernel points are not used, but they are kept so that a mesh
    # regenerated from case.json is identical to the archived one (entity tags).
    gmsh.model.geo.addPoint(float(xle[0]), float(xle[1]), 0)
    gmsh.model.geo.addPoint(float(xte[0]), float(xte[1]), 0)
    occ.synchronize()
    fld.setNumbers(fpt, "PointsList", [pts[i_le], pts[0]])
    fpt_t = fld.add("Threshold")
    fld.setNumber(fpt_t, "InField", fpt)
    fld.setNumber(fpt_t, "SizeMin", spec.le_te_size * c * f)
    fld.setNumber(fpt_t, "SizeMax", spec.far_size * c * f)
    fld.setNumber(fpt_t, "DistMin", 0.005 * c)
    fld.setNumber(fpt_t, "DistMax", 0.25 * c)
    # wake box (rotated by nothing; generous) and ground-gap box
    xmin, xmax = float(xy[:, 0].min()), float(xy[:, 0].max())
    ymin, ymax = float(xy[:, 1].min()), float(xy[:, 1].max())
    fb = fld.add("Box")
    fld.setNumber(fb, "VIn", spec.wake_size * c * f)
    fld.setNumber(fb, "VOut", spec.far_size * c * f)
    fld.setNumber(fb, "XMin", xmin - 0.3 * c)
    fld.setNumber(fb, "XMax", xmax + 3.0 * c)
    fld.setNumber(fb, "YMin", (y0 if spec.domain == "ground" else ymin - 0.5 * c))
    fld.setNumber(fb, "YMax", ymax + 0.5 * c)
    fld.setNumber(fb, "Thickness", 3.0 * c)
    # global gradation limit: size <= surf + 0.15 * distance (avoids abrupt size jumps)
    fgr = fld.add("MathEval")
    fld.setString(fgr, "F", f"{spec.surf_size * c * f} + 0.15 * F{fd}")
    fmin = fld.add("Min")
    fld.setNumbers(fmin, "FieldsList", [ft, fpt_t, fb, fgr])
    if spec.domain == "ground":
        # resolve the ground under the wing (moving wall, wall functions)
        fg = fld.add("Box")
        fld.setNumber(fg, "VIn", min(spec.wake_size, 0.006) * c * f)
        fld.setNumber(fg, "VOut", spec.far_size * c * f)
        fld.setNumber(fg, "XMin", xmin - 0.5 * c)
        fld.setNumber(fg, "XMax", xmax + 2.0 * c)
        fld.setNumber(fg, "YMin", 0.0)
        fld.setNumber(fg, "YMax", ymin)
        fld.setNumber(fg, "Thickness", 1.0 * c)
        fld.setNumbers(fmin, "FieldsList", [ft, fpt_t, fb, fg, fgr])
    if spec.wake_band_size > 0:
        # thin band along the wake centre line, from the trailing edge to 2.2 c downstream
        # (used only by the wake-resolution check of the validation case)
        i_te = int(np.argmax(xy[:, 0]))
        fw = fld.add("Box")
        fld.setNumber(fw, "VIn", spec.wake_band_size * c * f)
        fld.setNumber(fw, "VOut", spec.far_size * c * f)
        fld.setNumber(fw, "XMin", xmax - 0.02 * c)
        fld.setNumber(fw, "XMax", xmax + 2.2 * c)
        fld.setNumber(fw, "YMin", float(xy[i_te, 1]) - 0.06 * c)
        fld.setNumber(fw, "YMax", float(xy[i_te, 1]) + 0.06 * c)
        fld.setNumber(fw, "Thickness", 0.05 * c)
        current = list(fld.getNumbers(fmin, "FieldsList"))
        fld.setNumbers(fmin, "FieldsList", [int(t) for t in current] + [fw])
    fld.setAsBackgroundMesh(fmin)
    gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.option.setNumber("Mesh.MeshSizeFromPoints", 0)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 0)

    # boundary layer on the section
    bl = fld.add("BoundaryLayer")
    fld.setNumbers(bl, "CurvesList", [upper, lower])
    fld.setNumber(bl, "Size", spec.first_cell * f)
    fld.setNumber(bl, "Ratio", spec.growth)
    fld.setNumber(bl, "Thickness", spec.bl_thickness * c)
    fld.setNumber(bl, "SizeFar", spec.surf_size * c * f)
    fld.setNumber(bl, "Quads", 1)
    if spec.te_fan:
        fld.setNumbers(bl, "FanPointsList", [pts[0]])
    fld.setNumber(bl, "IntersectMetrics", 0)
    fld.setAsBoundaryLayer(bl)

    gmsh.option.setNumber("Mesh.Algorithm", 6)  # Frontal-Delaunay
    gmsh.model.mesh.generate(2)

    # extrude one layer for OpenFOAM
    depth = spec.span * c
    ext = gmsh.model.geo.extrude([(2, surf)], 0, 0, depth, numElements=[1], recombine=True)
    gmsh.model.geo.synchronize()
    gmsh.model.mesh.generate(3)
    # ext: [top surface, volume, lateral surfaces in curve order of surface boundary]
    top = ext[0][1]
    vol = ext[1][1]
    lateral = [e[1] for e in ext[2:]]
    # boundary curves order: l_bot, l_out, l_top, l_in, upper, lower
    s_bot, s_out, s_top, s_in, s_up, s_lo = lateral
    gmsh.model.addPhysicalGroup(3, [vol], name="fluid")
    gmsh.model.addPhysicalGroup(2, [s_in], name="inlet")
    gmsh.model.addPhysicalGroup(2, [s_out], name="outlet")
    if spec.domain == "ground":
        gmsh.model.addPhysicalGroup(2, [s_bot], name="ground")
        gmsh.model.addPhysicalGroup(2, [s_top], name="top")
    else:
        gmsh.model.addPhysicalGroup(2, [s_bot], name="lower")
        gmsh.model.addPhysicalGroup(2, [s_top], name="top")
    gmsh.model.addPhysicalGroup(2, [s_up, s_lo], name="wing")
    gmsh.model.addPhysicalGroup(2, [surf, top], name="frontAndBack")
    gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
    gmsh.option.setNumber("Mesh.SaveAll", 0)
    gmsh.write(str(out_msh))
    stats = {"nodes": len(gmsh.model.mesh.getNodes()[0])}
    _, tags, _ = gmsh.model.mesh.getElements(3)
    stats["cells"] = int(sum(len(t) for t in tags))
    gmsh.finalize()
    return stats
