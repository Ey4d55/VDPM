# Changelog

All notable changes to VDPM–RaceTwin. Versions follow [Semantic Versioning](https://semver.org/).

## [0.2.0] – proposed, not tagged yet

Proposed tag: `v0.2.0` on the merge commit of the `racetwin-review` branch. The tag is to be
created only after the authors approve the revised manuscript.

Changes made in response to reviewer points 28 and 29.

### Added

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
