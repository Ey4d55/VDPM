# VDPM-RaceTwin

Physics-constrained, circuit-aware screening of Formula 1 aerodynamic setups.

VDPM-RaceTwin is the software that accompanies the manuscript *VDPM: Vehicle Dynamics Performance Metric*. It turns the manuscript's model into two things:

- **`vdpm`**, a Python package with no runtime dependencies. It is the reference implementation of the model, the feasibility gate and the VDPM score, plus a research suite that regenerates every table and figure used as evidence.
- **The RaceTwin dashboard**, a static web application that runs an independent TypeScript implementation of the same model in the browser. Its seven views show the recommendation, the circuit, the forces at a single corner, the setups, what-if analysis, the verification evidence and the method. A 3D track twin (three.js) drives the selected setup around the lap and shows, at every corner, the grip available against the grip the corner demands.

**Live dashboard:** https://ey4d55.github.io/VDPM/ · **Source:** https://github.com/Ey4d55/VDPM

The two implementations agree bit for bit on 400 corner cases and 72 circuit rankings (29,080 values, maximum relative difference 0).

## Contents

```
src/vdpm/            Python reference implementation
  models.py          Vehicle, Environment, AeroSetup, Segment, Circuit
  physics.py         Eqs. 4.1 to 4.5 and their closed-form consequences
  scoring.py         Circuit evaluation, feasibility gate, VDPM score, ranking
  explain.py         Analytic margin sensitivities, weight flip point, findings
  baselines.py       Drag-only, downforce-only and efficiency-only rankings
  circuits.py        Reference circuits A, B, C and the segment CSV format
  cfd_io.py          OpenFOAM and Fluent force histories, wing-angle sweeps
  reference.py       Tables 1 and 2 of the manuscript
  golden.py          Cross-implementation test cases
  research/          Verification, timing, sensitivity, Monte Carlo, figures
  tracks.py          Real racing lines: resampling, curvature, corner segmentation
  reference_model/   Independent quasi-steady-state lap-time model (reference for H1/H2)
  revision/          Held-out experiments of the revised manuscript
  cli.py             The `vdpm` command
cfd/                 OpenFOAM/gmsh case generator, campaign driver, analysis, CFD figures
paper/               Revised manuscript and response sources, build script
tests/               105 tests, including property-based tests (Hypothesis)
golden/              Golden cases (Python) and the browser engine's outputs
results/             Output of `vdpm research`; results/cfd and results/revision: revision study
web/                 The RaceTwin dashboard (React, TypeScript, Vite)
data/                Example input files in every supported format
docs/                Method, reproducibility, data formats, tech stack
```

## Quick start

### Python

Python 3.10 or newer.

```bash
pip install -e ".[research]"     # numpy and matplotlib, needed only for figures
vdpm table2                      # recompute Table 2 of the manuscript
vdpm rank --circuit C            # rank the Table 1 setups on Circuit C
vdpm rank --circuit-csv data/circuits/example_circuit.csv --setups data/setups_manuscript.csv
vdpm research --out results      # regenerate every table, figure and the report
```

For development: `pip install -e ".[dev]"`, then `pytest`, `ruff check .` and `mypy`.

### Dashboard

Node.js 22.12 or newer.

```bash
cd web
npm ci
npm run dev        # local server with hot reload
npm test           # engine tests, including the golden cases
npm run build      # static site in web/dist
```

The built site is plain static files with relative paths. Opening `web/dist/index.html` straight from disk does not work, because browsers block JavaScript modules on `file://` pages; serve the folder instead, for example with `npm run preview` or `python -m http.server` inside `web/dist`. The live dashboard is rebuilt and published to GitHub Pages on every push to `main` (`.github/workflows/pages.yml`).

The built site can be served from any static host (GitHub Pages, Zenodo, a university server) or a sub-folder, and needs no backend: every calculation runs in the reader's browser and nothing is uploaded.

## The model in brief

At each corner, with speed `v` and radius `r`:

| Quantity | Equation |
| --- | --- |
| Drag | F_D = ½ ρ v² C_D A |
| Downforce | F_DF = ½ ρ v² C_DF A |
| Required lateral force | F_c = m v² / r |
| Available grip | F_grip = μ (m g + F_DF) |
| Safety margin | M = (F_grip − F_c) / F_c, feasible if M ≥ 0 |

A setup is eligible on a circuit only if it is feasible at every corner. Eligible setups are ranked by

S = w_D · d + w_G · q + w_M · z

where `d`, `q` and `z` are ratio-to-best penalties on lap drag exposure, cornering grip and the grip-to-demand ratio at the tightest corner, and the weights follow the circuit's straight fraction `s`: w_D = (1 − w_M) s, w_G = (1 − w_M)(1 − s), w_M = 0.2. The lowest score ranks first.

The full definition, the derived quantities and the assumptions are in [docs/method.md](docs/method.md).

## Verification

- **Table 2.** All ten published values are reproduced within their printed resolution; the recomputed values match an independent hand calculation to 1.2 × 10⁻¹⁶ (`vdpm table2`, `results/tables/verification_table2.csv`).
- **Unit and property tests.** 105 Python tests, including property-based tests of scaling laws and of every feasibility threshold (`pytest`).
- **Two implementations.** `vdpm golden` writes `golden/cases.json`. The TypeScript engine must reproduce every value (`npm test`), its outputs are compared value by value in the research report, and readers can rerun the comparison in the dashboard's Research view.

## Results

`results/REPORT.md` summarises the research suite: verification, processing time, one-at-a-time ranking robustness, Monte Carlo ranking stability with Wilson intervals, the comparison with single-criterion baselines (hypothesis H1 of the original manuscript) and a corner-demand sweep. Figures are written as PNG (300 dpi), SVG and PDF. All results use seed 20261122 and are regenerated with one command.

`results/tables/cross_circuit.csv` ranks both setups on Circuits A, B and C with one identical input set (Table 1), so only the circuit changes; `results/screenshots/` shows the dashboard with those inputs. `results/verification/` is the verification bundle (Python against TypeScript on 29,080 values, the Table 2 diff, runtimes, edge-case test output and a manifest); regenerate it with `scripts/verification_bundle.sh`. Implementation agreement is not physical validation. See `CHANGELOG.md`.

The evidence of the revised manuscript is in `results/cfd/` (the logged OpenFOAM study: case summary, aerodynamic map, grid convergence, validation, logs and figures) and `results/revision/` (candidates, reference laps, calibration, H1 and H2 tests, baselines, ablation, uncertainty, run time and figures). [docs/reproducibility.md](docs/reproducibility.md) gives the commands that regenerate them.

## Reference circuits

Circuits A, B and C are synthetic layouts that reproduce the summary statistics of Fig. 5b of the manuscript exactly (length, number of turns, straight fraction, mean corner radius). Segment radii, lengths and speeds are modelling assumptions, not measured track data; see [docs/method.md](docs/method.md#reference-circuits). Real circuits can be supplied as segment CSV files ([docs/data-formats.md](docs/data-formats.md)).

## Limitations

VDPM is a quasi-steady, point-mass screening model. It has no lap-time simulation, uses a single friction coefficient, and does not model load transfer, tyre load sensitivity, aero balance or elevation. In the held-out study of the revised manuscript, the calibrated ranking agrees well with an independent lap-time model, but it does not outperform ranking by downforce alone or a point-mass lap simulation, and the feasibility gate agrees with the reference model little better than chance. Use the gate as a diagnostic, not to exclude setups. See [docs/method.md](docs/method.md#assumptions-and-limitations).

## Citation and licence

Please cite the VDPM manuscript and state the software version (0.2.0) and the scenario file used. Citation metadata are in [CITATION.cff](CITATION.cff); the archive DOI will be added when version 0.2.0 is deposited on Zenodo.

The code is released under the [MIT licence](LICENSE). The project's own results and figures are released under CC BY 4.0, and third-party data keep their own licences; see [LICENSE-DATA.md](LICENSE-DATA.md).
