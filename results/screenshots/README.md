# Dashboard screenshots with identical inputs (reviewer point 28)

`dashboard-circuit-A.png`, `-B.png` and `-C.png` were captured by `scripts/dashboard_screenshots.cjs`
at 2560 × 1440 CSS pixels, device scale factor 2, light theme. Each one starts in a fresh browser
with no saved state, so every input is at the Table 1 value. The only action is choosing the circuit.

`dashboard-inputs.json` holds every input field read back from each page. The three sets are
identical: a_ref 15 m/s², m 800 kg, A 1.5 m², μ 1.5, ρ 1.225 kg/m³, g 9.81 m/s²,
Setup A 0.8 / 2.5, Setup B 1.1 / 3.5, w_M 0.2, ratio normalisation, strict gate.
No console errors were logged. The `.txt` files hold each page's visible text.

| Circuit | Recommended | Score A | Score B |
| --- | --- | ---: | ---: |
| A (high-speed) | Setup A | 0.0721 | 0.1571 |
| B (balanced) | Setup A | 0.0920 | 0.1047 |
| C (technical) | Setup B | 0.0889 | 0.0611 |

These values match `results/tables/cross_circuit.csv` from the Python engine.
