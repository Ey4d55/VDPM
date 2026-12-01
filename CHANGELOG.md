# Changelog

All notable changes to VDPM–RaceTwin. Versions follow [Semantic Versioning](https://semver.org/).

## [0.2.0] – 2026-12-01

Revision in response to the full reviewer report (points 1–30). The tag `v0.2.0` and the
Zenodo archive are to be created after the authors approve the revised manuscript.

### Added

- **Logged CFD study (points 6–10, 17).** `cfd/` generates, runs and analyses a two-dimensional
  OpenFOAM v2412 k–ω SST campaign: front wing in ground effect (5 angles × 4 heights), rear
  wing in free stream (5 angles), three-mesh families for the grid-convergence study and the
  NASA DSMA661 validation case, plus a wake-resolution check. `cfd/analyze.py` writes
  `results/cfd/` (case summary, aerodynamic map, GCI with the adopted uncertainty rule,
  validation and wake tables, logs and solver dictionaries); `cfd/figures.py` the CFD figures.
- **Independent reference lap-time model (points 5, 14, 25).** `vdpm.reference_model`: a
  quasi-steady-state lap simulation with load-sensitive tyres, aerodynamic balance, load
  transfer, a friction ellipse, power-limited traction and four-wheel braking, checked
  against measured 2018 qualifying laps.
- **Held-out experiment pipeline (points 12, 16, 23–27).** `vdpm.revision`: 100 car-level
  candidates composed from the CFD map, the 18 circuits of the TUM racetrack database, a
  frozen train/test split and leave-one-circuit-out cross-validation, H1 and H2 tests,
  five baselines including a point-mass lap simulation, ablation, one-at-a-time and Monte
  Carlo uncertainty, run time. `python -m vdpm.revision.experiments` writes
  `results/revision/`.
- **Manuscript build.** `paper/values.py` collects every number of the revised manuscript
  from the archived results; `paper/build.py` fills the text, numbers figures and tables and
  builds the manuscript and the response to the reviewer as Word files with pandoc.
- **Licences and citation.** `LICENSE` (MIT, code), `LICENSE-DATA.md` (CC BY 4.0 for the
  project's own results; third-party licences listed), `CITATION.cff` and `.zenodo.json`.

The following were added earlier for points 28 and 29:

- **Identical inputs across circuits (point 28).** `vdpm research` now ranks every setup on
  Circuits A, B and C with one shared input set (Table 1, default corner demand, strict gate,
  ratio normalisation). It writes `results/inputs.json`, `results/tables/cross_circuit.csv`
  (D, G, R, d, q, z, weights, score, rank and ungated rank per setup and circuit) and a
  SHA-256 of the inputs on every row, so it is visible that only the circuit changes.
- **Screenshot audit (point 28).** `results/tables/screenshot_audit.csv` recomputes the three
  earlier dashboard screenshots from their own inputs (all reproduce the printed scores to
  four decimals). It then reruns each with Table 1 inputs and with each changed input alone.
- **Verification bundle (point 29).** `scripts/verification_bundle.sh` and `vdpm verify` write
  `results/verification/`. The bundle holds:
  - the golden-case report: 400 corners, 72 rankings and 29,080 values compared, with the
    maximum absolute and relative difference;
  - the Table 2 reproduction diff;
  - measured Python and TypeScript runtimes;
  - the full pytest and vitest output;
  - a manifest with the git commit, versions, seed, OS and CPU.
- **Edge-case tests in both implementations.** `tests/test_edge_cases.py` and
  `web/src/engine/edge.test.ts` cover:
  - every setup fails;
  - exact ties;
  - a single setup;
  - zero downforce;
  - a margin of exactly zero;
  - the critical-radius boundary;
  - an empty circuit;
  - invalid inputs.
- New dashboard screenshots of Circuits A, B and C with identical Table 1 inputs, with the
  input values read back from the page (`results/screenshots/`).

### Fixed

- The TypeScript `rankSetups` now validates the vehicle, environment, setups and circuit
  itself. Before, an empty circuit or a negative mass passed through silently in the browser
  engine. The Python engine already rejected these when the objects were constructed.

## [0.1.0] – 2026-11-22

First public version: Python reference engine, React dashboard with the 3D track twin,
research suite, and cross-implementation golden cases.
