"""Write, run and post-process one steady 2D RANS (k-omega SST) case in OpenFOAM.

Every case directory is self-contained and keeps the logs that the manuscript
cites: ``log.gmshToFoam``, ``log.checkMesh``, ``log.simpleFoam`` and
``log.yPlus``, plus ``postProcessing/forceCoeffs`` (force history) and the
section geometry (``section.dat``, ``section.stl``).
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from geometry import naca4, place_section, write_selig, write_stl
from mesh import MeshSpec, build_mesh

FOAM_BASHRC = os.environ.get("VDPM_FOAM_BASHRC", os.path.expanduser("~/openfoam/etc/bashrc"))

#: Air at 25 deg C, 1 atm (paper Fig. 4 values: rho 1.225, mu 1.789e-5).
RHO = 1.225
MU = 1.789e-5
NU = MU / RHO

HEADER = """FoamFile
{{
    version     2.0;
    format      ascii;
    class       {cls};
    object      {obj};
}}
"""


@dataclass
class CaseSpec:
    name: str
    naca: str
    chord: float
    speed: float
    alpha_deg: float
    inverted: bool
    h_over_c: float | None  # None: free stream
    mesh_scale: float = 1.0
    first_cell: float = 0.0  # m; 0 -> computed for y+ ~ target_yplus at f = 1
    target_yplus: float = 0.5
    turb_intensity: float = 0.005
    visc_ratio: float = 1.0
    iterations: int = 6000
    span_m: float = 0.0  # extrusion depth; 0 -> 0.01 chord
    meta: dict = field(default_factory=dict)

    @property
    def reynolds(self) -> float:
        return self.speed * self.chord / NU


def first_cell_height(speed: float, chord: float, yplus: float) -> float:
    """Wall distance for a target y+ (flat-plate Schlichting skin-friction power law)."""
    re = speed * chord / NU
    cf = 0.026 / re ** (1.0 / 7.0)
    utau = speed * math.sqrt(cf / 2.0)
    return yplus * NU / utau


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8")


def write_case(spec: CaseSpec, root: Path) -> Path:
    case = root / spec.name
    if case.exists():
        shutil.rmtree(case)
    (case / "system").mkdir(parents=True)
    c = spec.chord
    if spec.naca.startswith("file:"):
        raw = np.loadtxt(Path(__file__).parent / spec.naca[5:])
        # reorder to TE -> upper -> LE -> lower, single TE point
        i_te = int(np.argmax(raw[:, 0]))
        raw = np.roll(raw, -i_te, axis=0)
        if raw[1, 1] < raw[-1, 1]:  # make the first leg the upper surface
            raw = np.vstack([raw[:1], raw[1:][::-1]])
        pts = raw
    else:
        pts = naca4(spec.naca)
    clearance = None if spec.h_over_c is None else spec.h_over_c * c
    xy = place_section(pts, c, spec.alpha_deg, spec.inverted, clearance)
    write_selig(
        case / "section.dat",
        f"NACA {spec.naca} chord {c} m alpha {spec.alpha_deg} deg "
        f"{'inverted' if spec.inverted else 'upright'} h/c {spec.h_over_c}",
        xy,
    )
    span = spec.span_m or 0.01 * c
    write_stl(case / "section.stl", f"naca{spec.naca}", xy, span)

    fc = spec.first_cell or first_cell_height(spec.speed, c, spec.target_yplus)
    ground = spec.h_over_c is not None
    mspec = MeshSpec(
        chord=c,
        first_cell=fc,
        domain="ground" if ground else "free",
        upstream=10.0 if ground else 50.0,
        downstream=20.0 if ground else 100.0,
        half_height=10.0 if ground else 50.0,
        span=span / c,
        scale=spec.mesh_scale,
        far_size=1.5 if ground else 4.0,
        te_fan=not spec.naca.startswith("file:"),
        wake_band_size=float(spec.meta.get("wake_band", 0.0)),
    )
    stats = build_mesh(xy, mspec, case / "mesh.msh")
    meta = {
        "spec": asdict(spec),
        "mesh": asdict(mspec),
        "gmsh": stats,
        "first_cell_m": fc,
        "reynolds": spec.reynolds,
        "nu": NU,
        "rho": RHO,
    }
    _w(case / "case.json", json.dumps(meta, indent=2))

    U = spec.speed
    k = 1.5 * (spec.turb_intensity * U) ** 2
    omega = k / (NU * spec.visc_ratio)
    area = span * c  # reference area for the 2D section: chord x depth
    # reference length = chord, lift direction +y for upright, -y for inverted (downforce positive)
    lift_dir = "(0 -1 0)" if spec.inverted else "(0 1 0)"

    sample_block = ""
    if spec.meta.get("wake_stations"):
        lines = "\n".join(
            f"            x{str(xs).replace('.', 'p')} {{ type uniform; axis y; start ({(xs - 0.25) * c} {-0.12 * c} {0.5 * span}); "
            f"end ({(xs - 0.25) * c} {0.12 * c} {0.5 * span}); nPoints 241; }}"
            for xs in spec.meta["wake_stations"]
        )
        sample_block = f"""    wake
    {{
        type            sets;
        libs            (sampling);
        writeControl    writeTime;
        interpolationScheme cellPoint;
        setFormat       csv;
        fields          (U);
        sets
        {{
{lines}
        }}
    }}"""
    _w(
        case / "system" / "controlDict",
        HEADER.format(cls="dictionary", obj="controlDict")
        + f"""
application     simpleFoam;
startFrom       latestTime;
startTime       0;
stopAt          endTime;
endTime         {spec.iterations};
deltaT          1;
writeControl    timeStep;
writeInterval   {min(500, spec.iterations)};
purgeWrite      1;
writeFormat     ascii;
writePrecision  10;
writeCompression off;
timeFormat      general;
timePrecision   8;
runTimeModifiable false;

functions
{{
    forceCoeffs
    {{
        type            forceCoeffs;
        libs            ("libforces.so");
        writeControl    timeStep;
        writeInterval   1;
        patches         (wing);
        rho             rhoInf;
        rhoInf          {RHO};
        log             false;
        liftDir         {lift_dir};
        dragDir         (1 0 0);
        CofR            ({0.25 * c} 0 0);
        pitchAxis       (0 0 1);
        magUInf         {U};
        lRef            {c};
        Aref            {area};
    }}
    forcesWing
    {{
        type            forces;
        libs            ("libforces.so");
        writeControl    timeStep;
        writeInterval   50;
        patches         (wing);
        rho             rhoInf;
        rhoInf          {RHO};
        log             false;
        CofR            ({0.25 * c} 0 0);
    }}
{sample_block}
    residuals
    {{
        type            solverInfo;
        libs            ("libutilityFunctionObjects.so");
        fields          (U p k omega);
        writeResidualFields no;
    }}
}}
""",
    )
    _w(
        case / "system" / "fvSchemes",
        HEADER.format(cls="dictionary", obj="fvSchemes")
        + """
ddtSchemes      { default steadyState; }
gradSchemes
{
    default         Gauss linear;
    grad(U)         cellLimited Gauss linear 1;
    grad(k)         cellLimited Gauss linear 1;
    grad(omega)     cellLimited Gauss linear 1;
}
divSchemes
{
    default         none;
    div(phi,U)      bounded Gauss linearUpwind grad(U);
    div(phi,k)      bounded Gauss linearUpwind grad(k);
    div(phi,omega)  bounded Gauss linearUpwind grad(omega);
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
    div(div(phi,U)) Gauss linear;
}
laplacianSchemes { default Gauss linear limited corrected 0.5; }
interpolationSchemes { default linear; }
snGradSchemes   { default limited corrected 0.5; }
wallDist        { method meshWave; }
""",
    )
    _w(
        case / "system" / "fvSolution",
        HEADER.format(cls="dictionary", obj="fvSolution")
        + """
solvers
{
    p
    {
        solver          GAMG;
        smoother        GaussSeidel;
        tolerance       1e-9;
        relTol          0.05;
    }
    Phi
    {
        solver          GAMG;
        smoother        GaussSeidel;
        tolerance       1e-8;
        relTol          0.01;
    }
    "(U|k|omega)"
    {
        solver          smoothSolver;
        smoother        symGaussSeidel;
        tolerance       1e-10;
        relTol          0.1;
    }
}
potentialFlow
{
    nNonOrthogonalCorrectors 6;
}
SIMPLE
{
    nNonOrthogonalCorrectors 1;
    consistent      yes;
    residualControl { p 1e-7; U 1e-8; "(k|omega)" 1e-8; }
}
relaxationFactors
{
    equations { U 0.6; k 0.5; omega 0.5; }
    fields    { p 1.0; }
}
""",
    )
    _w(
        case / "constant" / "transportProperties",
        HEADER.format(cls="dictionary", obj="transportProperties")
        + f"\ntransportModel  Newtonian;\nnu              {NU:.8e};\n",
    )
    _w(
        case / "constant" / "turbulenceProperties",
        HEADER.format(cls="dictionary", obj="turbulenceProperties")
        + "\nsimulationType RAS;\nRAS\n{\n    RASModel kOmegaSST;\n    turbulence on;\n    printCoeffs on;\n}\n",
    )

    if ground:
        bU = f"""    inlet  {{ type fixedValue; value uniform ({U} 0 0); }}
    outlet {{ type inletOutlet; inletValue uniform (0 0 0); value uniform ({U} 0 0); }}
    top    {{ type slip; }}
    ground {{ type movingWallVelocity; value uniform ({U} 0 0); }}
    wing   {{ type noSlip; }}
    frontAndBack {{ type empty; }}"""
        bp = """    inlet  { type zeroGradient; }
    outlet { type fixedValue; value uniform 0; }
    top    { type slip; }
    ground { type zeroGradient; }
    wing   { type zeroGradient; }
    frontAndBack { type empty; }"""

        def bturb(name: str, val: float, wall_wing: str, wall_ground: str) -> str:
            return f"""    inlet  {{ type fixedValue; value uniform {val}; }}
    outlet {{ type inletOutlet; inletValue uniform {val}; value uniform {val}; }}
    top    {{ type slip; }}
    ground {{ {wall_ground} }}
    wing   {{ {wall_wing} }}
    frontAndBack {{ type empty; }}"""

        bnut = """    inlet  { type calculated; value uniform 0; }
    outlet { type calculated; value uniform 0; }
    top    { type slip; }
    ground { type nutkWallFunction; value uniform 0; }
    wing   { type nutLowReWallFunction; value uniform 0; }
    frontAndBack { type empty; }"""
        bk = bturb(
            "k",
            k,
            "type fixedValue; value uniform 1e-14;",
            f"type kqRWallFunction; value uniform {k};",
        )
        bo = bturb(
            "omega",
            omega,
            f"type omegaWallFunction; value uniform {omega};",
            f"type omegaWallFunction; value uniform {omega};",
        )
    else:
        bU = f"""    inlet  {{ type fixedValue; value uniform ({U} 0 0); }}
    outlet {{ type inletOutlet; inletValue uniform (0 0 0); value uniform ({U} 0 0); }}
    "(top|lower)" {{ type slip; }}
    wing   {{ type noSlip; }}
    frontAndBack {{ type empty; }}"""
        bp = """    inlet  { type zeroGradient; }
    outlet { type fixedValue; value uniform 0; }
    "(top|lower)" { type slip; }
    wing   { type zeroGradient; }
    frontAndBack { type empty; }"""
        bk = f"""    inlet  {{ type fixedValue; value uniform {k}; }}
    outlet {{ type inletOutlet; inletValue uniform {k}; value uniform {k}; }}
    "(top|lower)" {{ type slip; }}
    wing   {{ type fixedValue; value uniform 1e-14; }}
    frontAndBack {{ type empty; }}"""
        bo = f"""    inlet  {{ type fixedValue; value uniform {omega}; }}
    outlet {{ type inletOutlet; inletValue uniform {omega}; value uniform {omega}; }}
    "(top|lower)" {{ type slip; }}
    wing   {{ type omegaWallFunction; value uniform {omega}; }}
    frontAndBack {{ type empty; }}"""
        bnut = """    inlet  { type calculated; value uniform 0; }
    outlet { type calculated; value uniform 0; }
    "(top|lower)" { type slip; }
    wing   { type nutLowReWallFunction; value uniform 0; }
    frontAndBack { type empty; }"""

    def field(name: str, cls: str, dims: str, internal: str, bf: str) -> None:
        _w(
            case / "0" / name,
            HEADER.format(cls=cls, obj=name)
            + f"\ndimensions      {dims};\ninternalField   {internal};\nboundaryField\n{{\n{bf}\n}}\n",
        )

    field("U", "volVectorField", "[0 1 -1 0 0 0 0]", f"uniform ({U} 0 0)", bU)
    field("p", "volScalarField", "[0 2 -2 0 0 0 0]", "uniform 0", bp)
    field("k", "volScalarField", "[0 2 -2 0 0 0 0]", f"uniform {k}", bk)
    field("omega", "volScalarField", "[0 0 -1 0 0 0 0]", f"uniform {omega}", bo)
    field("nut", "volScalarField", "[0 2 -1 0 0 0 0]", "uniform 0", bnut)
    return case


def _foam(case: Path, cmd: str, log: str) -> int:
    full = f"source {FOAM_BASHRC} >/dev/null 2>&1; export PATH={Path(FOAM_BASHRC).parents[1]}/bin:$PATH; cd '{case}' && {cmd} > {log} 2>&1"
    return subprocess.run(
        ["bash", "-c", full], env={**os.environ, "OMP_NUM_THREADS": "1"}
    ).returncode


def _fix_boundary(case: Path) -> None:
    """gmshToFoam writes every patch as 'patch'; set wall and empty types."""
    bfile = case / "constant" / "polyMesh" / "boundary"
    txt = bfile.read_text()

    def settype(name: str, typ: str, extra: str = "") -> None:
        nonlocal txt
        txt = re.sub(
            rf"(\n\s*{name}\s*\n\s*\{{\s*\n\s*type\s+)\w+;(\s*\n\s*physicalType\s+\w+;)?",
            rf"\g<1>{typ};{extra}",
            txt,
        )

    settype("frontAndBack", "empty")
    settype("wing", "wall")
    if "ground" in txt:
        settype("ground", "wall")
    bfile.write_text(txt)


def _latest_time(case: Path) -> float:
    times = [
        float(d.name) for d in case.iterdir() if d.is_dir() and re.fullmatch(r"[0-9.eE+-]+", d.name)
    ]
    return max(times, default=0.0)


def run_case(case: Path, resume: bool = False) -> dict:
    """Mesh, initialise and solve one case.

    The solver writes every 500 iterations and starts from the latest written
    time, so an interrupted case is resumed with ``resume=True``: the mesh and
    initialisation are kept and simpleFoam continues, logging to
    ``log.simpleFoam.<n>``.
    """
    status: dict = {}
    if resume:
        prev = (
            json.loads((case / "restarts.json").read_text())
            if (case / "restarts.json").exists()
            else []
        )
        prev.append(_latest_time(case))
        _w(case / "restarts.json", json.dumps(prev))
        status["restarted_from"] = prev
        status["simpleFoam"] = _foam(case, "simpleFoam", f"log.simpleFoam.{len(prev)}")
    else:
        status["gmshToFoam"] = _foam(case, "gmshToFoam mesh.msh", "log.gmshToFoam")
        _fix_boundary(case)
        status["checkMesh"] = _foam(case, "checkMesh -allGeometry -allTopology", "log.checkMesh")
        status["potentialFoam"] = _foam(case, "potentialFoam -writephi", "log.potentialFoam")
        status["simpleFoam"] = _foam(case, "simpleFoam", "log.simpleFoam")
    status["yPlus"] = _foam(case, "simpleFoam -postProcess -func yPlus -latestTime", "log.yPlus")
    (case / "mesh.msh").unlink(missing_ok=True)  # regenerated deterministically from case.json
    _w(case / "status.json", json.dumps(status))
    return status
