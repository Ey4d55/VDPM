"""Car-level aerodynamic candidates composed from the 2D wing-section CFD (Sec. 5).

The CFD campaign (``cfd/``) produces section coefficients of the front wing in
ground effect, ``Cl_f(alpha_f, h/c)`` and ``Cd_f(alpha_f, h/c)``, and of the
rear wing in free stream, ``Cl_r(alpha_r)`` and ``Cd_r(alpha_r)`` (``Cl`` is
positive downwards). A full-vehicle simulation is outside the scope of this
study, so car-level coefficients are composed by the declared reduced-order
model below. Every constant here is an assumption of the study and is varied
in the sensitivity analysis.

1. Finite-span correction (Prandtl lifting-line theory with an elliptic-like
   loading, e.g. Anderson, *Fundamentals of Aerodynamics*, Sec. 5.3): for a
   wing of aspect ratio ``AR`` with end plates, the effective aspect ratio is
   ``AR_e = k_ep * AR`` and

       Cl_3D = Cl_2D * AR_e / (AR_e + 2),
       Cd_3D = Cd_2D + Cl_3D^2 / (pi * e * AR_e).

   The slope factor ``AR_e / (AR_e + 2)`` is lifting-line theory with a 2D
   slope of ``2 pi``; it is applied to ``Cl_2D`` directly, which assumes the
   section operates in its linear range.
2. Incremental composition about a published baseline. The baseline car is
   the open F1 parameter set of Heilmeier et al. (2019) (``c_w*A = 1.56 m^2``,
   ``c_z,f*A = 2.20 m^2``, ``c_z,r*A = 2.68 m^2``), assigned to the central
   candidate (front wing 6 deg at h/c = 0.22, rear wing 6 deg). Each candidate
   differs from it only by the change in wing forces:

       c_z,f*A = 2.20 + S_f (Cl_f,3D - Cl_f,3D(central))
       c_z,r*A = 2.68 + S_r (Cl_r,3D - Cl_r,3D(central))
       c_w*A   = 1.56 + S_f (Cd_f,3D - Cd_f,3D(central)) + S_r (Cd_r,3D - Cd_r,3D(central))

   so the floor, body and wheels contribute the same forces to every
   candidate. Wing-wing and wing-body interference is not modelled.

The planform dimensions are representative of a 2017-2021 F1 car and are
assumptions, not measurements of a particular car.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from ..models import AeroSetup

__all__ = [
    "BASELINE_CAR",
    "CENTRAL",
    "FRONT_WING",
    "REAR_WING",
    "Candidate",
    "Planform",
    "SectionMap",
    "build_candidates",
    "finite_wing",
    "load_section_map",
]


@dataclass(frozen=True, slots=True)
class Planform:
    """Wing planform used for the finite-span correction."""

    span: float  # m
    chord: float  # m
    endplate_factor: float = 1.5  # AR_e / AR
    oswald: float = 0.9

    @property
    def area(self) -> float:
        return self.span * self.chord

    @property
    def aspect_ratio(self) -> float:
        return self.span / self.chord

    @property
    def effective_aspect_ratio(self) -> float:
        return self.endplate_factor * self.aspect_ratio


#: Front wing: 1.80 m span, 0.30 m mean chord (S = 0.54 m^2, AR = 6).
FRONT_WING = Planform(span=1.80, chord=0.30)
#: Rear wing: 0.95 m span, 0.45 m total chord (S = 0.43 m^2, AR = 2.1).
REAR_WING = Planform(span=0.95, chord=0.45)

#: Published baseline aero of the open F1 parameter set (m^2).
BASELINE_CAR = {"cw_A": 1.56, "czf_A": 2.20, "czr_A": 2.68}
#: Candidate that carries the baseline: (front alpha, rear alpha, front h/c).
CENTRAL = (6.0, 6.0, 0.22)


def finite_wing(cl2: float, cd2: float, planform: Planform) -> tuple[float, float]:
    """3D lift (downforce) and drag coefficients from 2D section values."""
    are = planform.effective_aspect_ratio
    cl3 = cl2 * are / (are + 2.0)
    cd3 = cd2 + cl3 * cl3 / (math.pi * planform.oswald * are)
    return cl3, cd3


@dataclass(frozen=True)
class SectionMap:
    """2D section coefficients from the CFD campaign."""

    front: dict[tuple[float, float], tuple[float, float]]  # (alpha, h/c) -> (cl, cd)
    rear: dict[float, tuple[float, float]]  # alpha -> (cl, cd)
    source: str = ""

    @property
    def front_alphas(self) -> list[float]:
        return sorted({a for a, _ in self.front})

    @property
    def heights(self) -> list[float]:
        return sorted({h for _, h in self.front})

    @property
    def rear_alphas(self) -> list[float]:
        return sorted(self.rear)

    def perturbed(
        self,
        dcl_front: float = 0.0,
        dcd_front: float = 0.0,
        dcl_rear: float = 0.0,
        dcd_rear: float = 0.0,
    ) -> SectionMap:
        """Relative perturbation of every coefficient (for the sensitivity study)."""
        return SectionMap(
            front={
                k: (cl * (1 + dcl_front), cd * (1 + dcd_front))
                for k, (cl, cd) in self.front.items()
            },
            rear={
                k: (cl * (1 + dcl_rear), cd * (1 + dcd_rear)) for k, (cl, cd) in self.rear.items()
            },
            source=self.source + " (perturbed)",
        )


def load_section_map(path: Path) -> SectionMap:
    """Read ``aeromap_2d.csv`` written by ``cfd/analyze.py``."""
    front: dict[tuple[float, float], tuple[float, float]] = {}
    rear: dict[float, tuple[float, float]] = {}
    with open(path, newline="", encoding="utf8") as fh:
        for row in csv.DictReader(fh):
            cl, cd, a = float(row["cl_downforce"]), float(row["cd"]), float(row["alpha_deg"])
            if row["element"] == "front":
                front[(a, float(row["h_over_c"]))] = (cl, cd)
            elif row["element"] == "rear":
                rear[a] = (cl, cd)
            else:
                raise ValueError(f"unknown element {row['element']!r}")
    return SectionMap(front=front, rear=rear, source=str(path))


@dataclass(frozen=True, slots=True)
class Candidate:
    """One car-level aerodynamic configuration."""

    name: str
    front_alpha: float
    rear_alpha: float
    h_over_c: float
    cw_a: float  # drag area, m^2
    czf_a: float  # front downforce area, m^2
    czr_a: float  # rear downforce area, m^2
    meta: dict[str, float] = field(default_factory=dict, compare=False)

    @property
    def cz_a(self) -> float:
        return self.czf_a + self.czr_a

    @property
    def balance_front(self) -> float:
        return self.czf_a / self.cz_a

    def setup(self, area: float) -> AeroSetup:
        """The candidate as a VDPM setup on reference area ``area``."""
        return AeroSetup(
            self.name,
            self.cw_a / area,
            self.cz_a / area,
            description=(
                f"FW {self.front_alpha:g} deg at h/c {self.h_over_c:g}, RW {self.rear_alpha:g} deg"
            ),
            front_wing_angle_deg=self.front_alpha,
            rear_wing_angle_deg=self.rear_alpha,
            source="2D CFD aero map, composed (revision.aeromap)",
        )


def candidate_name(front_alpha: float, rear_alpha: float, h: float) -> str:
    return f"FW{front_alpha:04.1f}-h{h:.2f}-RW{rear_alpha:04.1f}"


def build_candidates(
    sections: SectionMap,
    front: Planform = FRONT_WING,
    rear: Planform = REAR_WING,
    baseline: dict[str, float] | None = None,
    central: tuple[float, float, float] = CENTRAL,
    front_alphas: Iterable[float] | None = None,
    rear_alphas: Iterable[float] | None = None,
    heights: Iterable[float] | None = None,
) -> list[Candidate]:
    """Every combination of front-wing angle, front-wing height and rear-wing angle."""
    base = baseline or BASELINE_CAR
    fa_c, ra_c, h_c = central
    clf_c, cdf_c = finite_wing(*sections.front[(fa_c, h_c)], front)
    clr_c, cdr_c = finite_wing(*sections.rear[ra_c], rear)
    out = []
    for fa in front_alphas or sections.front_alphas:
        for h in heights or sections.heights:
            clf, cdf = finite_wing(*sections.front[(fa, h)], front)
            for ra in rear_alphas or sections.rear_alphas:
                clr, cdr = finite_wing(*sections.rear[ra], rear)
                czf = base["czf_A"] + front.area * (clf - clf_c)
                czr = base["czr_A"] + rear.area * (clr - clr_c)
                cw = base["cw_A"] + front.area * (cdf - cdf_c) + rear.area * (cdr - cdr_c)
                if min(czf, czr, cw) <= 0:
                    raise ValueError(f"non-physical composed coefficients for {(fa, h, ra)}")
                out.append(
                    Candidate(
                        candidate_name(fa, ra, h),
                        fa,
                        ra,
                        h,
                        cw,
                        czf,
                        czr,
                        meta={"cl3_front": clf, "cd3_front": cdf, "cl3_rear": clr, "cd3_rear": cdr},
                    )
                )
    return out
