"""VDPM circuits built from real racing lines and baseline-car telemetry.

VDPM needs, for every segment, a length, an operating speed and (for corners)
a radius. On the real tracks of the TUM racetrack database these come from:

* geometry: the racing line split into straights and corners by
  :func:`vdpm.tracks.corner_runs` (``|kappa| >= 1/400 m`` is a corner);
* speeds: the speed trace of the *baseline* car (the central aero candidate)
  over that line. In practice this is logged telemetry of the current setup;
  here it is the lap of the reference model (``vdpm.reference_model``),
  computed once per track and shared by every candidate.

Each corner is represented by its apex, the sample of largest ``|kappa|``:
radius ``r = 1/|kappa_apex|`` and target speed ``v = lambda * v_baseline(apex)``.
``lambda = 1`` asks every candidate to hold the baseline car's apex speeds;
``lambda > 1`` asks for faster cornering. Straights carry the mean baseline
speed over their length.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..models import Circuit, Segment, SegmentKind
from ..tracks import MIN_RUN, R_CORNER, RacingLine

__all__ = ["CornerApex", "TrackLayout", "layout", "vdpm_circuit"]


@dataclass(frozen=True)
class CornerApex:
    index: int  # sample index of the apex on the racing line
    radius: float  # m
    length: float  # m
    baseline_speed: float  # m/s at the apex


@dataclass(frozen=True)
class TrackLayout:
    """Straight/corner decomposition of a racing line, in lap order."""

    name: str
    ds: float
    pieces: tuple[tuple[str, NDArray[Any]], ...]  # ("straight"|"corner", sample indices)

    @property
    def corners(self) -> list[NDArray[Any]]:
        return [ix for kind, ix in self.pieces if kind == "corner"]

    @property
    def straight_fraction(self) -> float:
        n = sum(len(ix) for _, ix in self.pieces)
        return sum(len(ix) for k, ix in self.pieces if k == "straight") / n


def layout(line: RacingLine, r_corner: float = R_CORNER, min_run: float = MIN_RUN) -> TrackLayout:
    """Split a racing line into alternating straights and corners (see :mod:`vdpm.tracks`)."""
    n = len(line.kappa)
    is_c = np.abs(line.kappa) >= 1.0 / r_corner
    if is_c.all() or not is_c.any():
        raise ValueError("track has no straight/corner structure at this threshold")
    s0 = int(np.argmin(is_c))  # a straight sample
    order = np.r_[s0:n, 0:s0]
    rolled = is_c[order]
    minpts = int(np.ceil(min_run / line.ds))
    runs: list[list[int]] = []
    i = 0
    while i < n:
        if rolled[i]:
            j = i
            while j < n and rolled[j]:
                j += 1
            if runs and i - runs[-1][1] < minpts:
                runs[-1][1] = j  # merge across a short straight
            else:
                runs.append([i, j])
            i = j
        else:
            i += 1
    runs = [r for r in runs if r[1] - r[0] >= minpts]
    pieces: list[tuple[str, NDArray[Any]]] = []
    pos = 0
    for a, b in runs:
        if a > pos:
            pieces.append(("straight", order[pos:a]))
        pieces.append(("corner", order[a:b]))
        pos = b
    if pos < n:
        pieces.append(("straight", order[pos:n]))
    return TrackLayout(line.name, line.ds, tuple(pieces))


def apexes(line: RacingLine, lay: TrackLayout, baseline_speed: NDArray[Any]) -> list[CornerApex]:
    out = []
    for ix in lay.corners:
        k = np.abs(line.kappa[ix])
        apex = int(ix[int(np.argmax(k))])
        out.append(
            CornerApex(
                apex,
                1.0 / float(np.abs(line.kappa[apex])),
                len(ix) * line.ds,
                float(baseline_speed[apex]),
            )
        )
    return out


def vdpm_circuit(
    line: RacingLine, baseline_speed: NDArray[Any], lam: float = 1.0, lay: TrackLayout | None = None
) -> Circuit:
    """The VDPM circuit of a racing line at corner-speed factor ``lam``."""
    lay = lay or layout(line)
    segs: list[Segment] = []
    c = 0
    for kind, ix in lay.pieces:
        length = len(ix) * line.ds
        if kind == "straight":
            segs.append(Segment(SegmentKind.STRAIGHT, length, float(np.mean(baseline_speed[ix]))))
        else:
            k = np.abs(line.kappa[ix])
            apex = int(ix[int(np.argmax(k))])
            c += 1
            segs.append(
                Segment(
                    SegmentKind.CORNER,
                    length,
                    lam * float(baseline_speed[apex]),
                    radius=1.0 / float(np.abs(line.kappa[apex])),
                    name=f"C{c}",
                )
            )
    return Circuit(
        line.name,
        tuple(segs),
        description=f"{line.name}, lambda = {lam:g}",
        provenance="TUMFTM racetrack-database racing line (e59595d); speeds from the "
        "baseline-car lap of the reference model",
    )
