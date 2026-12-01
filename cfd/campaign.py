"""The CFD campaign of the revised manuscript (Sec. 5): every case, run in parallel.

Usage::

    python cfd/campaign.py --root /path/to/runs --workers 4

Case families
-------------
V  Validation: DSMA661 airfoil, Re = 1.2e6, alpha = 0 (NASA TMR 2DANW case),
   three geometrically similar meshes (f = 2, sqrt 2, 1) for the GCI and for
   comparison with the CFL3D and FUN3D SST reference solutions.
FW Front wing: inverted NACA 4412, c = 0.25 m, U = 50 m/s (Re = 8.6e5), in
   ground effect over a moving ground, alpha = 0..12 deg, h/c = 0.10..0.35.
RW Rear wing: the same section in free stream (no ground), alpha = 0..12 deg.
G  Grid convergence: low- and high-downforce front-wing and rear-wing cases
   on the coarse (f = 2) and fine (f = 1) meshes; the medium mesh (f = sqrt 2)
   is the production mesh.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from case import NU, CaseSpec, _latest_time, run_case, write_case

F_COARSE, F_MED, F_FINE = 2.0, math.sqrt(2.0), 1.0
ALPHAS = (0.0, 3.0, 6.0, 9.0, 12.0)
HEIGHTS = (0.10, 0.15, 0.22, 0.35)
WING = dict(naca="4412", chord=0.25, speed=50.0, inverted=True, iterations=3000)
TAG = {F_COARSE: "coarse", F_MED: "medium", F_FINE: "fine"}


def cases() -> list[CaseSpec]:
    out: list[CaseSpec] = []
    for f in (F_COARSE, F_MED, F_FINE):
        out.append(
            CaseSpec(
                name=f"V_dsma661_a0_{TAG[f]}",
                naca="file:geometry/dsma661_surface_tmr513.txt",
                chord=1.0,
                speed=1.2e6 * NU,
                alpha_deg=0.0,
                inverted=False,
                h_over_c=None,
                mesh_scale=f,
                turb_intensity=8.8e-4,
                visc_ratio=0.009,
                iterations=4000,
                meta={"family": "V", "wake_stations": [1.01, 1.05, 1.2, 1.4, 1.8, 2.19, 3.0]},
            )
        )
    # wake-resolution check: the fine validation mesh plus a thin wake band of 0.002 c
    out.append(
        CaseSpec(
            name="W_dsma661_a0_fine_wakeband",
            naca="file:geometry/dsma661_surface_tmr513.txt",
            chord=1.0,
            speed=1.2e6 * NU,
            alpha_deg=0.0,
            inverted=False,
            h_over_c=None,
            mesh_scale=F_FINE,
            turb_intensity=8.8e-4,
            visc_ratio=0.009,
            iterations=4000,
            meta={
                "family": "W",
                "wake_band": 0.002,
                "wake_stations": [1.01, 1.05, 1.2, 1.4, 1.8, 2.19, 3.0],
            },
        )
    )
    for a in ALPHAS:
        for h in HEIGHTS:
            out.append(
                CaseSpec(
                    name=f"FW_a{a:04.1f}_h{h:.2f}_medium",
                    alpha_deg=a,
                    h_over_c=h,
                    mesh_scale=F_MED,
                    meta={"family": "FW"},
                    **WING,
                )
            )
        out.append(
            CaseSpec(
                name=f"RW_a{a:04.1f}_medium",
                alpha_deg=a,
                h_over_c=None,
                mesh_scale=F_MED,
                meta={"family": "RW"},
                **WING,
            )
        )
    for a, h, fam in ((3.0, 0.22, "FW"), (9.0, 0.15, "FW"), (3.0, None, "RW"), (9.0, None, "RW")):
        for f in (F_COARSE, F_FINE):
            base = f"FW_a{a:04.1f}_h{h:.2f}" if fam == "FW" else f"RW_a{a:04.1f}"
            out.append(
                CaseSpec(
                    name=f"{base}_{TAG[f]}",
                    alpha_deg=a,
                    h_over_c=h,
                    mesh_scale=f,
                    meta={"family": "G", "of": fam},
                    **WING,
                )
            )
    return out


def _one(spec: CaseSpec, root: str) -> tuple[str, dict, float]:
    """Run a case, resuming it if an earlier run was interrupted after a solver write."""
    t0 = time.time()
    case = Path(root) / spec.name
    resumable = (case / "constant" / "polyMesh" / "faces").exists() and _latest_time(case) > 0
    if resumable:
        st = run_case(case, resume=True)
    else:
        case = write_case(spec, Path(root))
        st = run_case(case)
    return spec.name, st, time.time() - t0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    todo = [c for c in cases() if args.only in c.name]
    # longest first: fine meshes and validation
    todo.sort(key=lambda c: (c.mesh_scale, c.meta["family"] != "V"))
    Path(args.root).mkdir(parents=True, exist_ok=True)
    log = Path(args.root) / "campaign.jsonl"
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {
            ex.submit(_one, c, args.root): c.name
            for c in todo
            if not (Path(args.root) / c.name / "status.json").exists()
        }
        for fu in as_completed(futs):
            name, st, dt = fu.result()
            with open(log, "a") as fh:
                fh.write(json.dumps({"case": name, "status": st, "wall_s": round(dt, 1)}) + "\n")
            print(name, st, f"{dt:.0f}s", flush=True)


if __name__ == "__main__":
    main()
