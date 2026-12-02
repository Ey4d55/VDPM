"""Real circuits from the TUM racetrack database (manuscript Sec. 3 and 5).

Source: TUMFTM/racetrack-database, commit e59595d (LGPL-3.0), files
``racelines/<Track>.csv`` (minimum-curvature racing lines computed by the
dataset authors from OpenStreetMap centre lines and satellite track widths;
Heilmeier et al., Vehicle System Dynamics 58(10), 2020,
doi:10.1080/00423114.2019.1631455). The files are copied unmodified to
``data/tracks/tumftm/racelines``.

Processing (deterministic, no tuning per track):

1. The closed racing line is resampled every ``ds`` = 5 m along its arc length
   with a periodic cubic spline.
2. Signed curvature ``kappa = (x' y'' - y' x'') / (x'^2 + y'^2)^(3/2)`` is
   computed from the spline and smoothed with a centred moving average of
   ``smooth_m`` = 25 m (5 samples), which removes digitisation noise without
   moving apexes.
3. For VDPM, the lap is split into straights and corners. A point belongs to
   a corner when ``|kappa| >= 1 / R_corner`` with ``R_corner`` = 400 m. Runs of
   corner points shorter than 15 m are absorbed into the neighbouring straight;
   corners separated by less than 15 m of straight are merged. Each corner
   gets its apex radius ``1 / max |kappa|`` (the binding radius for a
   constant-speed corner) and its length.

Monaco is not part of the dataset, so it cannot be tested.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

__all__ = ["F1_TRACKS", "RacingLine", "corner_runs", "load_racing_line"]

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "tracks" / "tumftm" / "racelines"

#: Formula 1 circuits available in the dataset (Monaco is not included).
F1_TRACKS = (
    "Austin",
    "Budapest",
    "Catalunya",
    "Hockenheim",
    "Melbourne",
    "MexicoCity",
    "Montreal",
    "Monza",
    "Sakhir",
    "SaoPaulo",
    "Sepang",
    "Shanghai",
    "Silverstone",
    "Sochi",
    "Spa",
    "Spielberg",
    "Suzuka",
    "YasMarina",
)

R_CORNER = 400.0
MIN_RUN = 15.0


@dataclass(frozen=True)
class RacingLine:
    name: str
    ds: float
    kappa: NDArray[Any]  # signed curvature, 1/m, one value per sample
    x: NDArray[Any]
    y: NDArray[Any]

    @property
    def length(self) -> float:
        return self.ds * len(self.kappa)


def _periodic_spline(t: NDArray[Any], v: NDArray[Any]):  # type: ignore[no-untyped-def]
    from scipy.interpolate import CubicSpline

    return CubicSpline(t, v, bc_type="periodic")


def load_racing_line(
    name: str, ds: float = 5.0, smooth_m: float = 25.0, path: Path | None = None
) -> RacingLine:
    """Load, resample and compute the curvature of a closed racing line."""
    file = path or DATA_DIR / f"{name}.csv"
    pts: list[tuple[float, float]] = []
    with open(file, encoding="utf8") as fh:
        for row in csv.reader(fh):
            if not row or row[0].startswith("#"):
                continue
            pts.append((float(row[0]), float(row[1])))
    xy = np.array(pts)
    xy = np.vstack([xy, xy[:1]])  # close
    seg = np.hypot(np.diff(xy[:, 0]), np.diff(xy[:, 1]))
    t = np.r_[0.0, np.cumsum(seg)]
    sx, sy = _periodic_spline(t, xy[:, 0]), _periodic_spline(t, xy[:, 1])
    # arc-length reparametrisation (two fixed-point passes)
    total = t[-1]
    for _ in range(2):
        tt = np.linspace(0.0, total, 20001)
        dx, dy = sx(tt, 1), sy(tt, 1)
        sp = np.hypot(dx, dy)
        arc = np.r_[0.0, np.cumsum(0.5 * (sp[1:] + sp[:-1]) * np.diff(tt))]
        n = round(arc[-1] / ds)
        s_new = np.linspace(0.0, arc[-1], n, endpoint=False)
        t_new = np.interp(s_new, arc, tt)
        total_len = arc[-1]
    x1, y1, x2, y2 = sx(t_new, 1), sy(t_new, 1), sx(t_new, 2), sy(t_new, 2)
    kappa = (x1 * y2 - y1 * x2) / np.power(x1 * x1 + y1 * y1, 1.5)
    w = max(1, round(smooth_m / ds))
    if w > 1:
        kern = np.ones(w) / w
        kappa = np.convolve(np.r_[kappa[-w:], kappa, kappa[:w]], kern, mode="same")[w:-w]
    return RacingLine(name=name, ds=total_len / n, kappa=kappa, x=sx(t_new), y=sy(t_new))


def corner_runs(
    line: RacingLine, r_corner: float = R_CORNER, min_run: float = MIN_RUN
) -> list[tuple[int, int]]:
    """Index ranges ``[i0, i1)`` (on the unwrapped lap) of corner runs."""
    n = len(line.kappa)
    is_c = np.abs(line.kappa) >= 1.0 / r_corner
    if is_c.all() or not is_c.any():
        raise ValueError("track has no straight/corner structure at this threshold")
    # rotate so that index 0 is a straight point
    s0 = int(np.argmin(is_c))
    rolled = np.roll(is_c, -s0)
    runs: list[list[int]] = []
    i = 0
    while i < n:
        if rolled[i]:
            j = i
            while j < n and rolled[j]:
                j += 1
            runs.append([i, j])
            i = j
        else:
            i += 1
    minpts = int(np.ceil(min_run / line.ds))
    # merge corners separated by short straights
    merged: list[list[int]] = []
    for r in runs:
        if merged and r[0] - merged[-1][1] < minpts:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    kept = [r for r in merged if r[1] - r[0] >= minpts]
    return [((a + s0) % n, (b + s0) % n if (b + s0) % n != 0 else n) for a, b in kept]
