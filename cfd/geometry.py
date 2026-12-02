"""Wing-section geometry for the CFD campaign.

NACA four-digit sections are generated from their closed-form definition
(Abbott & von Doenhoff, *Theory of Wing Sections*, 1959, Sec. 6.4), with the
closed trailing-edge variant of the thickness polynomial (last coefficient
-0.1036) so the section can be meshed without a blunt base. The coordinates
are the authoritative geometry of every case: they are written next to each
case as ``section.dat`` (Selig format) and as an extruded STL, which serve as
the CAD exports of the wing elements.

Coordinates are in chord units, leading edge at the origin, chord along +x.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

__all__ = ["naca4", "place_section", "write_selig", "write_stl"]


def naca4(code: str, n: int = 200) -> np.ndarray:
    """Closed contour of a NACA 4-digit section, TE -> upper -> LE -> lower -> TE.

    Points are cosine-clustered towards both edges. The TE point appears once.
    """
    if len(code) != 4 or not code.isdigit():
        raise ValueError("NACA code must have four digits")
    m = int(code[0]) / 100.0
    p = int(code[1]) / 10.0
    t = int(code[2:]) / 100.0
    beta = np.linspace(0.0, math.pi, n + 1)
    x = 0.5 * (1.0 - np.cos(beta))
    yt = (
        5.0 * t * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
    )
    if m == 0.0:
        yc = np.zeros_like(x)
        dyc = np.zeros_like(x)
    else:
        yc = np.where(
            x < p,
            m / p**2 * (2 * p * x - x**2),
            m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x**2),
        )
        dyc = np.where(x < p, 2 * m / p**2 * (p - x), 2 * m / (1 - p) ** 2 * (p - x))
    th = np.arctan(dyc)
    xu, yu = x - yt * np.sin(th), yc + yt * np.cos(th)
    xl, yl = x + yt * np.sin(th), yc - yt * np.cos(th)
    upper = np.column_stack([xu[::-1], yu[::-1]])  # TE -> LE
    lower = np.column_stack([xl[1:], yl[1:]])  # LE (excluded) -> TE
    pts = np.vstack([upper, lower[:-1]])  # drop duplicated TE
    return pts


def place_section(
    pts: np.ndarray, chord: float, alpha_deg: float, inverted: bool, ground_clearance: float | None
) -> np.ndarray:
    """Scale, invert, rotate and position a section.

    Args:
        pts: Contour in chord units.
        chord: Chord, m.
        alpha_deg: Incidence, deg. Positive increases downforce for an
            inverted section (nose down) and lift for an upright one.
        inverted: Mirror the section so that the suction side faces the ground.
        ground_clearance: Height of the lowest point above the ground (y = 0),
            m. ``None`` leaves the quarter-chord at the origin (free stream).
    """
    xy = pts.copy() * chord
    if inverted:
        xy[:, 1] = -xy[:, 1]
    a = math.radians(alpha_deg)
    # rotate about the quarter chord: nose up for upright (+alpha), nose down for inverted
    sgn = -1.0 if inverted else 1.0
    c, s = math.cos(sgn * a), math.sin(sgn * a)
    xq = 0.25 * chord
    x0, y0 = xy[:, 0] - xq, xy[:, 1]
    # positive rotation angle about +z turns the nose (x<0) down; lift-producing incidence for an
    # upright section is nose-up, i.e. rotation by -alpha
    xr = c * x0 + s * y0
    yr = -s * x0 + c * y0
    out = np.column_stack([xr, yr])
    if ground_clearance is not None:
        out[:, 1] += ground_clearance - out[:, 1].min()
    return out


def write_selig(path: Path, name: str, xy: np.ndarray) -> None:
    with open(path, "w", encoding="utf8") as fh:
        fh.write(name + "\n")
        for x, y in xy:
            fh.write(f"{x: .8f} {y: .8f}\n")


def write_stl(path: Path, name: str, xy: np.ndarray, span: float) -> None:
    """Extruded section as an ASCII STL (side walls only, ends open)."""
    n = len(xy)
    with open(path, "w", encoding="utf8") as fh:
        fh.write(f"solid {name}\n")
        for i in range(n):
            (x1, y1), (x2, y2) = xy[i], xy[(i + 1) % n]
            nx, ny = (y2 - y1), -(x2 - x1)
            norm = math.hypot(nx, ny) or 1.0
            nx, ny = nx / norm, ny / norm
            for tri in (
                ((x1, y1, 0), (x2, y2, 0), (x2, y2, span)),
                ((x1, y1, 0), (x2, y2, span), (x1, y1, span)),
            ):
                fh.write(f" facet normal {nx:.6e} {ny:.6e} 0\n  outer loop\n")
                for v in tri:
                    fh.write(f"   vertex {v[0]:.8e} {v[1]:.8e} {v[2]:.8e}\n")
                fh.write("  endloop\n endfacet\n")
        fh.write(f"endsolid {name}\n")
