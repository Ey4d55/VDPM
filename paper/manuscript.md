---
title: "Evaluation and Selection of Formula 1 Aerodynamic Setups with a Feasibility-Gated, Circuit-Aware Vehicle Dynamics Performance Metric (VDPM)"
---

# Abstract

Choosing an aerodynamic setup for a Formula 1 circuit means trading drag against downforce, subject to the requirement that the car can hold the speeds the circuit demands in its corners. Lap-time simulation answers this question but needs a calibrated vehicle model and a speed-profile solution for every candidate and circuit. This paper presents and tests the Vehicle Dynamics Performance Metric (VDPM), a closed-form method that ranks predefined setups. A feasibility gate first rejects any setup that cannot supply the lateral force required at some corner; the remaining setups are scored with circuit-weighted, dimensionless drag, grip and margin penalties. The {{n_cand}} candidate setups are composed from a logged two-dimensional OpenFOAM v2412 k–ω SST study of an inverted front wing in ground effect and a rear wing in free stream. The study is verified with three-mesh grid-convergence estimates and validated against the NASA DSMA661 benchmark, where the drag agrees with the CFL3D and FUN3D reference solutions within 1 % and the lift is 7–8 % higher. VDPM is tested against an independent quasi-steady-state lap-time model with tyre load sensitivity, aerodynamic balance, load transfer and combined slip, which reproduces measured 2018 qualifying lap times on 18 Formula 1 circuits with a mean absolute error of {{plaus_mae}} %. The friction coefficient and the score weights are calibrated on nine circuits and frozen before testing on the nine others. On the held-out circuits, the calibrated VDPM score ranks the candidates with a mean Kendall τ of {{h2_vdpm_tau}} against the reference lap times, and its first choice is on average {{h2_vdpm_regret}} s slower than the fastest candidate. With the original, uncalibrated weights τ is {{h2_def_tau}}. VDPM does not outperform simple alternatives: ranking by downforce alone gives τ = {{h2_df_tau}} with a regret of {{h2_df_regret}} s, and a point-mass lap simulation gives τ = {{h2_pm_tau}} and {{h2_pm_regret}} s. The feasibility hypothesis is not supported. For speed factors up to 1, the gate agrees with the reference on {{h1_agree_lo}}–{{h1_agree_hi}} % of decisions, but with a Cohen's κ of at most {{h1_kappa_max}}, because a constant friction coefficient cannot represent tyre load sensitivity and most decisions lie within a few per cent of the threshold. VDPM evaluates 100 candidates on a circuit in {{rt_vdpm_ms}} ms, against {{rt_pm_s}} s for the point-mass model and {{rt_ref_s}} s for the reference model. Its Python and browser (RaceTwin) implementations agree on all 29,080 values of a cross-implementation test set.

**Keywords:** Formula 1; aerodynamic setup selection; vehicle dynamics; lap-time simulation; computational fluid dynamics; feasibility constraint; grid convergence; validation

# 1. Introduction

Aerodynamic drag and downforce act on a Formula 1 car in opposite directions of benefit. Drag limits acceleration and top speed on the straights. Downforce raises the normal load on the tyres and therefore the lateral force they can supply in corners [@katz2006; @toet2013]. The setup chosen for a circuit is a compromise between these two effects, and the best compromise depends on the circuit: long straights reward low drag, while tight corners reward high downforce.

The established way to make this choice quantitatively is lap-time simulation. Quasi-steady-state (QSS) simulators compute the speed profile around a racing line from the steady-state cornering limit and the acceleration and braking limits of a vehicle model [@siegler2000; @heilmeier2019]. Optimal-control formulations solve the minimum-lap-time problem with a transient vehicle model and a free trajectory [@casanova2000; @kelly2010; @perantoni2014; @lot2014; @dalbianco2019]. Both account for drag, downforce and tyre-force limits, and both are more complete than any closed-form metric. Their cost is the input they require (a calibrated tyre model, mass distribution, aerodynamic balance, power unit and brake data) and their run time. A QSS lap takes seconds and an optimal-control lap minutes to hours, for every candidate on every circuit.

The present work asks a narrower question. Can a closed-form metric that uses only the inputs available at the start of setup work rank a set of predefined setups nearly as well as a lap-time model? Those inputs are mass, reference area, drag and downforce coefficients, an effective friction coefficient, and the corner radii and speeds of the circuit. If it can, the metric is useful for screening: it can reduce a large candidate set to a short list before detailed simulation. If it cannot, it should not be used for that purpose. The testable advantage is therefore comparable selection accuracy at a fraction of the computational cost and input effort. Both halves of that claim are measured here against an independent reference.

The Vehicle Dynamics Performance Metric (VDPM) has two parts. A feasibility gate excludes a setup if, at any corner, the lateral force required to hold the target speed exceeds the grip available under a simplified Newtonian grip law. The remaining setups are scored with a weighted sum of three dimensionless penalties: drag exposure over the lap, grip capacity over the corners, and grip margin at the binding corner. The weights depend on a measurable circuit property, the straight fraction. VDPM optimises nothing. It evaluates and ranks the setups it is given, and the title reflects this.

This revision replaces the illustrative two-setup example of the original manuscript with a complete experimental study.

1. *Aerodynamic inputs from logged CFD.* A two-dimensional OpenFOAM study of front- and rear-wing sections (Section 5.2) is verified by a three-mesh grid-convergence study. It is also validated against the DSMA661 benchmark of the NASA Turbulence Modeling Resource. The study supplies the aerodynamic map from which {{n_cand}} car-level candidates are composed (Section 5.3).
2. *An independent reference.* VDPM is tested against a QSS lap-time model with a load-sensitive tyre model, aerodynamic balance, load transfer and combined slip (Section 5.5). The reference is checked against measured qualifying lap times on 18 real circuits.
3. *Held-out validation, baselines, ablation and uncertainty.* Calibration is frozen on training circuits before evaluation on held-out circuits (Section 5.6). VDPM is compared with five baselines and five ablated variants. Its sensitivity to every uncertain input is quantified.
4. *Corrected single-corner analysis.* The forces, accelerations, margins and speed dependence reported in the original Figures 3–8 are recomputed at explicitly stated operating points. A case in which the feasibility gate changes the decision is added (Section 6.1).
5. *Software.* The Python reference implementation and the browser-based RaceTwin dashboard are described, verified against each other and archived (Section 7).

# 2. Related work

## 2.1 CFD of race-car aerodynamics

RANS simulation with the k–ω SST model [@menter1994] is the standard industrial tool for external race-car aerodynamics. Its known weaknesses are separated flow and wakes, which is why industry pairs it with wind-tunnel testing [@toet2013]. Wings in ground effect have been studied extensively, both experimentally and computationally. Downforce rises as the ground clearance falls until boundary-layer separation on the suction surface causes a force reduction at small heights [@zerihan2000; @zhang2006]. Katz [@katz2006] reviews the aerodynamics of race cars, including the interaction of wings, body, wheels and ground. Credible CFD requires an estimate of discretisation error. The Grid Convergence Index (GCI) [@roache1994; @celik2008] is the accepted procedure, with the approach of Stern et al. [@stern2001] for oscillatory convergence.

## 2.2 Tyre-force models

The lateral force a tyre can supply depends on its normal load, slip angle, slip ratio, camber, temperature and wear. The Magic Formula [@pacejka2012] is the most widely used empirical model. The friction coefficient falls with increasing normal load (load sensitivity). As a result, the axle with more load transfer loses grip, and downforce raises grip less than in proportion [@milliken1995]. Combined longitudinal and lateral slip is commonly limited by a friction ellipse. A constant friction coefficient, as in VDPM, is the simplest possible model. Sections 6.4 and 6.5 quantify how much it costs.

## 2.3 Lap-time simulation

Steady-state, quasi-steady-state and transient lap simulations were compared by Siegler et al. [@siegler2000]. QSS methods compute the speed limit at every point of a fixed racing line from the steady-state cornering capability, then integrate forward under traction and power limits and backward under braking limits. Heilmeier et al. [@heilmeier2019] published an open QSS formulation with load-sensitive tyres, aerodynamic balance and an electrified power unit. Their parameter set for a Formula 1 car is used for the reference model here. The racing lines are those of Heilmeier et al. [@heilmeier2020], computed by minimum-curvature optimisation.

## 2.4 Optimal control

Minimum-lap-time optimal control determines the trajectory and the control inputs together with a transient vehicle model. Casanova [@casanova2000] solved the problem by direct methods. Kelly and Sharp [@kelly2010] emulated the ideal driver. Perantoni and Limebeer [@perantoni2014] optimised a Formula 1 car including setup parameters. Lot and Biral [@lot2014] introduced a curvilinear-abscissa formulation, and Dal Bianco et al. [@dalbianco2019] compared direct and indirect solution methods. These methods give the most complete answer, at the highest cost in model detail and computation.

## 2.5 Position of VDPM

Table {tbl:methods} compares the methods. VDPM sits at the opposite end from optimal control. It needs no tyre model beyond one friction coefficient, no mass distribution, no power-unit model and no speed-profile solution, and its cost is negligible. What it gives up, and whether its rankings remain useful, is the subject of this paper.

Table {tbl:methods}. Methods for relating aerodynamic setup to circuit performance.

| Method | Example references | Vehicle model | Inputs required | Typical cost per candidate and circuit | Main limitation |
|---|---|---|---|---|---|
| Single coefficient ($C_D$, $C_{DF}$ or $C_{DF}/C_D$) | common practice | none | two coefficients | negligible | ignores circuit and grip limit |
| VDPM (this work) | — | point mass, constant μ, steady corners | coefficients, mass, area, μ, corner radii and speeds | sub-millisecond | no lap time; no load sensitivity, balance or transients |
| Steady-state / QSS lap simulation | [@siegler2000; @heilmeier2019] | point mass to two-track, steady cornering, traction and braking limits | full vehicle and tyre parameters, racing line | seconds | fixed racing line; quasi-static |
| Transient lap simulation | [@siegler2000] | multibody or two-track with tyre dynamics | full vehicle, tyre and driver model | minutes | driver model; calibration |
| Minimum-time optimal control | [@casanova2000; @kelly2010; @perantoni2014; @lot2014; @dalbianco2019] | two-track or higher, transient | full vehicle and tyre parameters, track boundaries | minutes to hours | model effort; convergence |
| RANS CFD of the full car | [@katz2006; @toet2013; @zhang2006] | aerodynamics only | CAD geometry | hours to days | needs a vehicle model to give lap time |

# 3. Research gap and hypotheses

A weighted score of aerodynamic quantities can rank a low-drag setup first even when that setup cannot supply the lateral force a corner demands. A feasibility gate removes such setups. However, showing that a gate removes the setups it defines as infeasible proves nothing, because that outcome is automatic. The questions that need evidence are whether the gate's verdicts agree with a more complete vehicle model, and whether the gated, weighted score ranks setups the way that model's lap times do. Both hypotheses are therefore tested against the independent reference model of Section 5.5, not against VDPM's own equations.

**H1 (feasibility).** For a set of target apex speeds, the VDPM gate agrees with the reference model on whether each candidate setup can hold every target. Agreement is measured as the share of candidate–circuit decisions on which both models agree, and as Cohen's κ, on held-out circuits.

**H2 (ranking).** On held-out circuits, the VDPM score ranks candidates in the same order as the reference lap times, with Kendall τ and Spearman ρ clearly above zero. The setup it selects has a small lap-time regret. VDPM is compared with drag-only, downforce-only, efficiency ($C_{DF}/C_D$), uncalibrated-weight and ungated scores and with a point-mass QSS lap simulation, on identical candidates and circuits.

The objectives are to:

1. compute aerodynamic coefficients for a systematic set of wing configurations with verified and validated CFD;
2. state the VDPM equations, aggregation, gate and tie rules completely;
3. calibrate the friction coefficient and the circuit weights on training circuits, freeze them, and test H1 and H2 on held-out circuits;
4. identify which components of VDPM contribute to its accuracy (ablation);
5. quantify the sensitivity of the selection to every uncertain input; and
6. measure the run time of VDPM against that of lap-time simulation.

# 4. Materials, data and software

Table {tbl:software} lists every tool, data set and input file used. All computations were run on one machine, a cloud virtual machine with four logical cores of an Intel Xeon processor at 2.30 GHz, 15 GB of memory and Ubuntu 24.04.5 LTS. No proprietary software was used.

Table {tbl:software}. Software, data and inputs actually used.

| Item | What was used | Version / source | Where in the archive |
|---|---|---|---|
| CFD solver | OpenFOAM, `simpleFoam` (steady incompressible RANS, SIMPLEC), k–ω SST [@menter1994; @menter2003] | OpenFOAM v2412 (openfoam.com), conda-forge build `openfoam-2412` [@weller1998] | `cfd/case.py`; solver dictionaries for every case in `results/cfd/logs/<case>/case/` |
| Mesh generator | gmsh, Python API: hybrid mesh with a quadrilateral boundary layer, extruded one cell for 2D | gmsh {{gmsh_version}} [@geuzaine2009] | `cfd/mesh.py` |
| Geometry ("CAD") | Section geometry generated analytically: NACA 4412 (inverted) for both wings, DSMA661 surface for validation, exported as Selig `.dat` and STL per case | DSMA661 surface: NASA TMR grid (via su2code/VandV, commit 86a7f94) | `results/cfd/logs/<case>/section.dat`, `section.stl` |
| Validation data | DSMA661 airfoil near-wake case (2DANW): experiment [@nakayama1985]; CFL3D and FUN3D k–ω SST forces, surface pressure and wake profiles | NASA Turbulence Modeling Resource [@tmr2dANW]; data files from su2code/VandV, commit 86a7f94 [@economon2016] | `results/cfd/validation.csv` |
| Circuits | Minimum-curvature racing lines of 18 Formula 1 circuits [@heilmeier2020] | TUMFTM/racetrack-database, commit e59595d, LGPL-3.0 | `data/tracks/tumftm/` |
| Measured lap times | Fastest qualifying laps, 2014–2019 | TUMFTM/f1-timing-database, commit 9eaad9c (Ergast-based), CC BY-NC-SA 3.0 | `data/laptimes/` |
| Vehicle parameters | Open Formula 1 parameter set of the TUM lap-time simulation (geometry, tyres, power unit, aerodynamic balance) [@heilmeier2019] | file `F1_Shanghai.ini` of TUMFTM/laptime-simulation | `src/vdpm/reference_model/lapsim.py` |
| Regulation era | 2017–2021 Formula 1 technical regulations (wing planforms, minimum mass 733 kg in 2018) | FIA Formula One Technical Regulations | Section 5.3, 6.3 |
| Analysis software | Python, NumPy, SciPy, matplotlib | Python {{python_version}}; NumPy {{numpy_version}}; SciPy {{scipy_version}}; matplotlib {{mpl_version}} | `src/vdpm/`, `pyproject.toml` |
| Dashboard | RaceTwin: React/TypeScript browser application with its own VDPM engine | Node v22.23.5; see `docs/tech-stack` | `web/` |
| Input files | Every numerical input as CSV/JSON: section aero map, candidates, circuits, reference laps, calibration | — | `results/cfd/`, `results/revision/` |

The full-vehicle CAD model, the 24.8-million-cell mesh and the three-dimensional CFD results shown in Figures 2–4 of the original manuscript cannot be traced to solver files, logs or meshes. They are therefore withdrawn, together with every number derived from them. The setups called A and B in Table {tbl:setups} are prescribed coefficient pairs used to illustrate the equations. They are not CFD results, and they are labelled as such throughout. All CFD results in this revision come from the study of Section 5.2, whose logs are archived.

Table {tbl:setups}. Inputs of the illustrative Setups A and B (prescribed coefficient pairs, not CFD results).

| Input | Setup A (low drag) | Setup B (high downforce) | Unit |
|---|---|---|---|
| Mass $m$ | 800 | 800 | kg |
| Reference area $A$ | 1.50 | 1.50 | m² |
| Air density $\rho$ | 1.225 | 1.225 | kg/m³ |
| Effective friction $\mu$ | 1.50 | 1.50 | – |
| Gravity $g$ | 9.81 | 9.81 | m/s² |
| Drag coefficient $C_D$ | 0.80 | 1.10 | – |
| Downforce coefficient $C_{DF}$ | 2.50 | 3.50 | – |

# 5. Methodology

## 5.1 The VDPM model

### 5.1.1 Corner model

For a vehicle of mass $m$, reference area $A$ and effective tyre–road friction coefficient $\mu$, in air of density $\rho$ under gravity $g$, a setup with drag coefficient $C_D$ and downforce coefficient $C_{DF}$ ($C_{DF} > 0$ for downforce) taking a corner of radius $r$ at speed $v$ has

$$F_D = \tfrac{1}{2}\rho v^2 C_D A, \qquad F_{DF} = \tfrac{1}{2}\rho v^2 C_{DF} A, \tag{1}$$

$$F_c = \frac{m v^2}{r}, \qquad F_{grip} = \mu\,(m g + F_{DF}), \qquad M = \frac{F_{grip} - F_c}{F_c}. \tag{2}$$

The corner is feasible if $M \ge 0$. Writing $k = \tfrac{1}{2}\rho C_{DF} A$, so that $F_{DF} = k v^2$, the condition $m v^2 / r \le \mu (m g + k v^2)$ gives two closed-form results. If $r < r^* = m/(\mu k)$, the largest feasible speed is

$$v_{max} = \sqrt{\frac{\mu m g}{m/r - \mu k}}. \tag{3}$$

If $r \ge r^*$, the inequality holds at every speed. Downforce then grows as fast as the cornering demand, and the simplified model sets no grip-limited speed. This $r^*$ is the critical radius. The model is planar and quasi-steady. It has a single friction coefficient, all downforce loads the tyres, and there is no load transfer, aerodynamic balance, banking, grade or transient.

### 5.1.2 Circuit aggregation

A circuit is an ordered list of segments $i$, each a straight or a corner, with length $L_i$ and target speed $v_i$; corners also have a radius $r_i$. For setup $j$, VDPM computes three raw quantities.

*Drag exposure* (N, lower is better), the length-weighted mean drag over the lap:
$$D_j = \frac{\sum_i L_i\, F_{D,j}(v_i)}{\sum_i L_i}. \tag{4}$$

*Grip capacity* (N, higher is better), the length-weighted mean available grip over the corners:
$$G_j = \frac{\sum_{i \in \mathcal{C}} L_i\, F_{grip,j}(v_i)}{\sum_{i \in \mathcal{C}} L_i}. \tag{5}$$

*Grip ratio* (dimensionless, higher is better) at the binding corner:
$$R_j = \min_{i \in \mathcal{C}} \frac{F_{grip,j}(v_i)}{F_{c,i}} = 1 + \min_{i \in \mathcal{C}} M_{ij}. \tag{6}$$

Here $\mathcal{C}$ is the set of corners. $R_j \ge 1$ if and only if setup $j$ is feasible at every corner. The corner where the minimum is attained is the binding corner.

### 5.1.3 Feasibility gate, penalties and score

Setup $j$ is *eligible* if $R_j \ge 1$. Ineligible setups receive no score or rank and are reported with their binding corner and margin. Over the set $\mathcal{E}$ of eligible setups, each raw quantity is converted into a dimensionless penalty in $[0, 1)$ that is zero for the best eligible setup (ratio-to-best normalisation):

$$d_j = 1 - \frac{\min_{k\in\mathcal{E}} D_k}{D_j}, \qquad q_j = 1 - \frac{G_j}{\max_{k\in\mathcal{E}} G_k}, \qquad z_j = 1 - \frac{R_j}{\max_{k\in\mathcal{E}} R_k}. \tag{7}$$

The score, lower being better, is

$$S_j = w_D\, d_j + w_G\, q_j + w_M\, z_j, \qquad w_D, w_G, w_M \ge 0, \quad w_D + w_G + w_M = 1. \tag{8}$$

The weights depend on the straight fraction $s$ of the circuit, the share of the lap length on straights:

$$w_D = (1 - w_M)\,\sigma(s), \qquad w_G = (1 - w_M)\,(1 - \sigma(s)), \qquad \sigma(s) = \operatorname{clip}(\theta_0 + \theta_1 s,\, 0,\, 1). \tag{9}$$

The original manuscript's weights correspond to $\theta_0 = 0$, $\theta_1 = 1$, $w_M = 0.2$. In this revision, $(\theta_0, \theta_1, w_M)$ are calibrated on training circuits and then frozen (Section 5.6).

*Mass penalty removed.* The original formulation contained a mass-related term. Every candidate in this study has the same mass, so a consistently normalised mass penalty is zero for all of them and cannot change a ranking. It has been removed. The third term $z_j$ is the grip-margin penalty. It rewards a setup whose tightest corner has the larger reserve.

*Ties and degenerate cases.* Setups whose scores differ by at most $10^{-12}$ share a rank (standard competition ranking, "1224"). A single eligible setup scores 0. If a quantity is identical for every eligible setup, its penalty is zero for all of them. If no setup is eligible, VDPM returns no ranking. It reports every setup as ineligible with its binding corner and the margin by which it fails, so the user can see which setup comes closest. Inputs are validated: mass, area, friction, density, lengths, speeds and radii must be finite and positive, a circuit needs at least one corner, and setup names must be unique.

### 5.1.4 Pseudocode

Algorithm 1 is the ranking procedure implemented in Python (`vdpm.scoring.rank_setups`) and in TypeScript (`web/src/engine`). The two implementations agree to the last bit on the test set of Section 7.

```
Algorithm 1  VDPM ranking of setups J on circuit (segments i = 1..n)
Input: m, A, mu, rho, g; setups j with (C_D,j, C_DF,j); segments (L_i, v_i, r_i if corner);
       weights (w_D, w_G, w_M) or (theta0, theta1, w_M); gate in {strict, none}
 1  validate inputs (finite, positive, >= 1 corner, unique names)
 2  s <- sum of straight lengths / sum of all lengths
 3  if weights not given: sigma <- clip(theta0 + theta1*s, 0, 1)
 4      w_D <- (1 - w_M)*sigma ; w_G <- (1 - w_M)*(1 - sigma)
 5  for each setup j:
 6      for each segment i:  F_D,ij <- 0.5*rho*v_i^2*C_D,j*A
 7      for each corner i:   F_DF,ij <- 0.5*rho*v_i^2*C_DF,j*A
 8                           F_c,i   <- m*v_i^2/r_i
 9                           F_grip,ij <- mu*(m*g + F_DF,ij) ; M_ij <- F_grip,ij/F_c,i - 1
10      D_j <- sum_i L_i*F_D,ij / sum_i L_i                       (exact summation)
11      G_j <- sum_corners L_i*F_grip,ij / sum_corners L_i
12      R_j <- 1 + min_corners M_ij ; binding_j <- argmin_corners M_ij
13  E <- { j : R_j >= 1 } if gate = strict else J
14  if E is empty: return "no eligible setup", with (binding_j, M at binding_j) for every j
15  for j in E:  d_j <- 1 - min_E D / D_j ; q_j <- 1 - G_j / max_E G ; z_j <- 1 - R_j / max_E R
16               S_j <- w_D*d_j + w_G*q_j + w_M*z_j
17  rank E by S ascending; scores within 1e-12 share a rank ("1224")
18  return ranks, scores, penalties, and for every j: feasibility, binding corner, margins
```

### 5.1.5 Worked example

Circuit C of Section 7 has straight fraction $s = 0.28$. With the original weights, $w_D = 0.8 \times 0.28 = 0.224$, $w_G = 0.8 \times 0.72 = 0.576$ and $w_M = 0.2$. With the Table {tbl:setups} inputs and the corner speeds of Section 7, Eqs. (4)–(6) give the following values. Setup A: $D_A = 1596.53$ N, $G_A = 18\,551.16$ N, $R_A = 1.23940$. Setup B: $D_B = 2195.23$ N, $G_B = 21\,262.82$ N, $R_B = 1.34276$. Both setups are eligible. By Eq. (7):

- $d_A = 0$, $d_B = 1 - 1596.53/2195.23 = 0.27273$, which equals $1 - 0.80/1.10$ because both setups see the same speeds;
- $q_A = 1 - 18\,551.16/21\,262.82 = 0.12753$, $q_B = 0$;
- $z_A = 1 - 1.23940/1.34276 = 0.07698$, $z_B = 0$.

By Eq. (8), $S_A = 0.576 \times 0.12753 + 0.2 \times 0.07698 = 0.08885$ and $S_B = 0.224 \times 0.27273 = 0.06109$. Setup B ranks first. These are the scores the RaceTwin dashboard displays for Circuit C (Section 7.2).

## 5.2 CFD of the wing sections

### 5.2.1 Cases

Three case families were solved, with the settings of Table {tbl:cfd}. The *front wing* is an inverted NACA 4412 section of chord $c = 0.25$ m in ground effect over a moving ground at $U_\infty = 50$ m/s ($Re = 8.6 \times 10^5$). Its angle of attack is $\alpha_f \in \{0, 3, 6, 9, 12\}^\circ$ and its height $h/c \in \{0.10, 0.15, 0.22, 0.35\}$, measured from the ground to the lowest point of the section. The *rear wing* is the same section in free stream at $\alpha_r \in \{0, 3, 6, 9, 12\}^\circ$. The *validation* case is the DSMA661 airfoil at $Re = 1.2 \times 10^6$ and $\alpha = 0^\circ$, the near-wake case 2DANW of the NASA Turbulence Modeling Resource [@tmr2dANW]. The solved flow is incompressible. Positive section lift coefficient $C_l$ denotes downforce for the inverted wings. Force coefficients use the chord and the unit-depth planform as reference.

Table {tbl:cfd}. CFD settings (identical for all cases unless stated).

| Setting | Value |
|---|---|
| Equations | steady incompressible RANS, k–ω SST in the 2003 form of OpenFOAM's `kOmegaSST` [@menter1994; @menter2003], 2D (one cell, `empty` front/back) |
| Solver | `simpleFoam`, SIMPLEC (consistent), 1 non-orthogonal corrector; relaxation U 0.6, k and ω 0.5 |
| Schemes | convection: bounded Gauss linearUpwind (second order) for U, k, ω; gradients: Gauss linear with cell limiter on U, k, ω; Laplacian: limited corrected 0.5 |
| Linear solvers | p: GAMG with Gauss–Seidel smoother (tolerance $10^{-9}$, relTol 0.05); U, k, ω: smoothSolver with symmetric Gauss–Seidel smoother (tolerance $10^{-10}$, relTol 0.1) |
| Initialisation | potential-flow solution (`potentialFoam`) |
| Inlet | fixed velocity $U_\infty$; turbulence intensity 0.5 % and $\nu_t/\nu = 1$ (wings); for DSMA661 the far-field values of the TMR k–ω SST specification, $k_\infty = 9 \times 10^{-9} a_\infty^2$ at $M = 0.088$ (intensity 0.088 %) and $\nu_t/\nu = 0.009$ |
| Outlet | fixed static pressure $p = 0$; inletOutlet for U, k, ω |
| Far field | free stream: slip top and bottom at $\pm 50c$, inlet $50c$ upstream, outlet $100c$ downstream; ground effect: slip top at $10c$, inlet $10c$ upstream, outlet $20c$ downstream |
| Wing surface | no slip; wall-resolved, low-Reynolds treatment ($k \approx 0$ and $\nu_t = 0$ at the wall, ω from `omegaWallFunction`, which returns the viscous-sublayer value at $y^+ < 1$); first cell sized for $y^+ \approx 0.5$ |
| Ground (front wing) | moving wall at $U_\infty$ (rolling road), wall functions |
| Wheels | not represented (2D section study) |
| Convergence | stop when the initial residuals fall below $10^{-7}$ (p) and $10^{-8}$ (U, k, ω), or after 3000 iterations (wings) or 4000 iterations (DSMA661); forces are averaged over the last 500 iterations and the oscillation range over that window is reported |
| Mesh families | geometrically similar coarse, medium and fine meshes, every length scale multiplied by $f = 2, \sqrt{2}, 1$ (refinement ratio $\sqrt{2}$); medium is the production mesh |

The meshes are hybrid. Quadrilateral boundary-layer cells (growth ratio 1.2, 0.04$c$ thick) surround the section, and triangles fill the domain, refined at the leading and trailing edges, in a wake box that extends $3c$ behind the section and $0.5c$ above and below it (cell size $0.01c$ on the fine mesh), and, for the front wing, in a band between the section and the ground. Figure {fig:mesh} shows the production mesh of a front-wing case. Mesh quality, cell counts and $y^+$ statistics are reported in Section 6.2 and, for every case, in `results/cfd/cases.csv`. Each case directory holds the gmsh, `checkMesh`, `potentialFoam`, `simpleFoam` and $y^+$ logs, the force-coefficient and residual histories, and the solver dictionaries.

![Production (medium) mesh of the front wing at 6° and $h/c$ = 0.22. (a) Whole domain. (b) Section and moving ground, with the wake and ground refinement. (c) Boundary layer and fan at the trailing edge.](figures/fig_cfd_mesh.png){#fig:mesh width=100%}

### 5.2.2 Verification and validation procedure

Discretisation uncertainty is estimated with the three-grid GCI of Celik et al. [@celik2008], using the representative cell size $h = N^{-1/2}$ for 2D meshes of $N$ cells and a safety factor of 1.25. Where the three solutions converge oscillatorily, the uncertainty is taken as half the range of the three solutions, following Stern et al. [@stern2001]. The GCI with the observed order $p$ is reliable only when the solutions are in the asymptotic range. When $p$ lies outside the interval from 1 to the formal order of 2, the conservative estimate of Roache [@roache1994] is adopted instead: the formal order $p = 2$ with a safety factor of 3. The adopted uncertainty $U$ is reported for the fine mesh and for the medium (production) mesh; the latter uses the medium and coarse solutions with the same rule. The GCI families cover a low-load and a high-load configuration of each wing: front wing at 3° and $h/c = 0.22$ and at 9° and $h/c = 0.15$, and rear wing at 3° and 9°. GCI is computed for both $C_l$ and $C_d$. The DSMA661 forces are compared with the CFL3D and FUN3D k–ω SST solutions on the TMR grid family. The surface pressure is compared with the CFL3D and FUN3D distributions, and the wake velocity profiles with the experiment of Nakayama [@nakayama1985] and CFL3D at seven stations from $x/c = 1.01$ to $3.0$. The production meshes were designed for surface forces and have wake cells of $0.01c$. To test whether the wake profiles are limited by this resolution, the fine DSMA661 mesh was solved once more with an additional band of $0.002c$ cells along the wake centre line, from the trailing edge to $2.2c$ downstream and $\pm 0.06c$ wide (listed in Section 6.2 as "fine + wake band").

## 5.3 Car-level candidates from the section map

A full-vehicle simulation is outside the scope of this study, so car-level coefficients are composed from the section results by a declared reduced-order model. It has two steps.

*Finite span.* For a wing of span $b$, chord $c_w$, aspect ratio $AR = b/c_w$ and end plates, the effective aspect ratio is $AR_e = k_{ep}\, AR$ with $k_{ep} = 1.5$. Lifting-line theory with a section lift slope of $2\pi$ [@anderson2017] gives

$$C_{L,3D} = C_{l}\,\frac{AR_e}{AR_e + 2}, \qquad C_{D,3D} = C_{d} + \frac{C_{L,3D}^2}{\pi e\, AR_e}, \qquad e = 0.9. \tag{10}$$

*Incremental composition about a published baseline.* The central candidate is the front wing at 6° and $h/c = 0.22$ with the rear wing at 6°. It is assigned the aerodynamic data of the open Formula 1 parameter set [@heilmeier2019]: $c_w A = 1.56$ m², $c_{z,f} A = 2.20$ m², $c_{z,r} A = 2.68$ m². Every other candidate differs from it only by the change in wing forces:

$$c_{z,f}A = 2.20 + S_f\,\Delta C_{L,3D,f}, \quad c_{z,r}A = 2.68 + S_r\,\Delta C_{L,3D,r}, \quad c_w A = 1.56 + S_f\,\Delta C_{D,3D,f} + S_r\,\Delta C_{D,3D,r}. \tag{11}$$

Here $\Delta$ is the difference from the central candidate. The planforms are representative of the 2017–2021 regulations: front wing $b = 1.80$ m, $c_w = 0.30$ m ($S_f = 0.54$ m², $AR = 6$); rear wing $b = 0.95$ m, $c_w = 0.45$ m ($S_r = 0.43$ m², $AR = 2.1$). The floor, body and wheels therefore contribute the same forces to every candidate. Wing–wing and wing–body interference is not modelled. The full grid of 5 front-wing angles × 4 heights × 5 rear-wing angles gives {{n_cand}} candidates, each with $C_D$ and $C_{DF}$ on $A = 1.5$ m² and a front aerodynamic balance $c_{z,f}/(c_{z,f}+c_{z,r})$. VDPM uses only $C_D$ and $C_{DF}$, while the reference model also uses the balance. The constants $k_{ep}$ and $e$ and the section coefficients are varied in the uncertainty analysis.

## 5.4 Circuits

*Real circuits.* The 18 Formula 1 racing lines of the TUM racetrack database [@heilmeier2020] are resampled every 5 m along their arc length with a periodic cubic spline. Monaco is not part of the database and could not be tested. Curvature is computed from the spline and smoothed with a 25 m centred moving average. A point belongs to a corner if $|\kappa| \ge 1/400$ m⁻¹. Corner runs shorter than 15 m are absorbed into the neighbouring straight, and corners separated by less than 15 m of straight are merged. Each corner is represented by its apex, the point of largest $|\kappa|$, with radius $r_i = 1/|\kappa_{apex}|$ and length equal to the run length. The straight fraction $s$ is the share of the lap length on straights. Segment-level curvature, radii, lengths and speeds for every circuit are archived (`results/revision/`), and Figure {fig:tracks} shows the layouts.

![The 18 racing lines of the TUM racetrack database. Blue: corner segments ($|\kappa| \ge 1/400$ m⁻¹); grey: straights. $s$ is the straight fraction, and train/test is the circuit split of Section 5.6.](figures/fig_r_tracks.png){#fig:tracks width=100%}

*Target speeds.* VDPM needs a target speed for every segment. Here the targets come from the speed trace of the baseline car, the central candidate, over the racing line, as computed by the reference model. In practice the same role is played by logged telemetry of the current setup. Straights carry the mean baseline speed over their length. Each corner carries the target $v_i = \lambda\, v_{base}(apex)$. With $\lambda = 1$, every candidate is asked to hold the baseline car's apex speeds; $\lambda > 1$ asks for faster cornering. The values $\lambda \in \{0.94, 0.96, 0.98, 1.00, 1.02\}$ are tested.

*Constructed circuits.* Circuits A, B and C of the original manuscript are constructed scenarios, not measured tracks. Their summary statistics (length, number of turns, straight fraction, mean corner radius, lap time) were chosen by the authors to represent high-speed, balanced and technical circuits. Their elevation profiles were illustrative and are withdrawn. They are retained only for the RaceTwin demonstration of Section 7, where the segment layout is generated deterministically from those statistics.

## 5.5 Independent reference: quasi-steady-state lap-time model

The reference model is a QSS lap simulation formulated after Heilmeier et al. [@heilmeier2019] and implemented independently (`vdpm.reference_model`). Its tyre force potentials are load-sensitive,

$$F_{x,pot} = (\mu_x + \tfrac{d\mu_x}{dF_z}(F_z - F_{z0}))\,F_z, \qquad F_{y,pot} = (\mu_y + \tfrac{d\mu_y}{dF_z}(F_z - F_{z0}))\,F_z, \tag{12}$$

per wheel. Wheel loads include static distribution, longitudinal and lateral load transfer, and front and rear downforce from the candidate's own aerodynamic balance. Combined slip is limited by a friction ellipse. Acceleration is limited by wheel power and rear-axle traction (rear-wheel drive), and braking by all four wheels. The solver computes the steady-state cornering limit at every point of the racing line. It then integrates forward under the traction limits and backward under the braking limits, starting at the slowest apex, and takes the point-wise minimum. Vehicle parameters are those of the open Formula 1 set: wheelbase 3.6 m, centre of gravity 1.968 m behind the front axle at 0.335 m height, track 1.6 m, $\mu_{x,f}/\mu_{y,f} = 1.65/1.85$, $\mu_{x,r}/\mu_{y,r} = 1.95/2.15$, $F_{z0} = 3$ kN, $d\mu/dF_z = -5 \times 10^{-5}$ N⁻¹, rolling resistance coefficient 0.03, and wheel power (575 + 120) kW × 0.96. Mass, reference area and air density are those of Table {tbl:setups} (800 kg, 1.5 m², 1.225 kg/m³), so that VDPM and the reference share every common input. For each candidate on each circuit, the reference provides the lap time and the steady-state cornering limit at every apex.

The reference is independent of VDPM in the sense that matters for H1 and H2. It uses a different, more complete vehicle model, and none of its outputs enter VDPM except the baseline speed trace that sets the targets. That trace is the same for every candidate. It is not a measurement, and its own accuracy is checked against measured lap times in Section 6.3.

## 5.6 Experimental design

*Split.* The 18 circuits are sorted by straight fraction and assigned alternately to a training set and a test set of nine circuits each, so both sets span the full range of $s$. In addition, leave-one-circuit-out cross-validation repeats the whole calibration 18 times, each time holding out one circuit.

*Frozen calibration.* Two quantities are calibrated on the training circuits only and then frozen. (i) The friction coefficient $\mu_{eff}$ is the median, over all grip-limited apexes of the training circuits, of the value that makes Eq. (2) reproduce the reference model's cornering limit for the baseline car. (ii) The weight parameters $(\theta_0, \theta_1, w_M)$ are chosen by grid search ($\theta_0 \in [-1, 1]$ in steps of 0.05, $\theta_1 \in [-2, 3]$ in steps of 0.1, $w_M \in \{0, 0.1, 0.2, 0.3, 0.4\}$) to maximise the mean Kendall τ between the VDPM score and the reference lap time over the training circuits, with ties broken by the mean regret. The search cannot see the test circuits.

*H1.* For each $\lambda$, circuit and candidate, the VDPM gate verdict ($R_j \ge 1$ at the targets $\lambda v_{base}$) is compared with the reference verdict (reference cornering limit $\ge \lambda v_{base}$ at every apex). Agreement and Cohen's κ are reported for the setup-level verdicts, and agreement for the corner-level verdicts.

*H2.* On each test circuit, the ungated VDPM score of every candidate is compared with its reference lap time. The metrics are Kendall τ$_b$, Spearman ρ, the top-1 regret (reference lap time of the selected candidate minus the fastest reference lap time) and the top-5 hit rate (whether the selected candidate is among the five fastest). For the gated decision, the selected candidate must hold every target, and its regret is measured against the fastest candidate that the reference model finds feasible. A negative regret then means that a nominally faster but infeasible candidate was picked, and such picks are counted separately as infeasible selections.

*Baselines.* Drag-only (lowest $C_D$), downforce-only (highest $C_{DF}$), efficiency (highest $C_{DF}/C_D$), VDPM with the original uncalibrated weights, ungated VDPM, and a point-mass QSS lap simulation. The point-mass model uses the VDPM grip law with $\mu_{eff}$, a circular friction limit, drag, rolling resistance and the same wheel power, but no load transfer, balance or load sensitivity. All methods see identical candidates and circuits.

*Ablation.* Full VDPM is compared with variants without the gate, without circuit-dependent weights ($\theta_1 = 0$), without the grip term ($w_G = 0$), without the margin term ($w_M = 0$) and without the drag term ($w_D = 0$). Each variant's remaining weights are recalibrated on the training circuits.

*Uncertainty.* The inputs of VDPM are perturbed while the reference truth is held fixed. The ranges are: $\mu_{eff}$ over the interquartile range of its calibration sample; mass 750–850 kg, covering the minimum-mass car with low fuel up to a race fuel load; air density 1.15–1.25 kg/m³, the range for dry air at sea level from 5 to 35 °C; section $C_l$ and $C_d$ ± the largest adopted uncertainty $U_{medium}$ of the wing families (Section 6.2); end-plate factor $k_{ep}$ 1.2–1.8; span efficiency $e$ 0.8–1.0; segment speeds ±3 %, a typical telemetry or target error; corner radii ±5 %; and weight offset $\theta_0$ ± 0.1. One-at-a-time ranges are followed by a Monte Carlo study with {{mc_n}} samples drawn uniformly over all ranges together (seed {{mc_seed}}). Reported outputs are the held-out Kendall τ and regret, the share of circuits that keep the nominal selection, the rank correlation with the nominal ranking (rank reversals), and the share of gate verdicts that flip, both overall and for candidates within 5 % of zero margin.

*Run time.* Wall-clock time to evaluate 100 candidates on a circuit with VDPM (package API and vectorised), the point-mass QSS model and the reference model, on one core of the machine described in Section 4.

# 6. Results

## 6.1 Single-corner analysis with explicit operating points

Table {tbl:setups} gives the inputs of the two illustrative setups of the original manuscript. Table {tbl:forces} gives their forces at every speed that appears in the original Figures 3–8. Every value follows from Eqs. (1)–(3) with the stated speed and radius.


Table {tbl:forces}. Forces of Setups A and B at every speed used in the original manuscript (reference area 1.5 m², coefficients of Table {tbl:setups}).

| Operating point | Speed | Drag A (N) | Drag B (N) | Downforce A (N) | Downforce B (N) |
|---|---|---|---|---|---|
| Case study of the original Table 2 | 30 m/s (108 km/h) | 661.5 | 909.6 | 2067.2 | 2894.1 |
| Speed that reproduces the 2.41 kN drag of the original Figs. 3 and 6 | 57.26 m/s (206.1 km/h) | 2410.0 | 3313.8 | 7531.3 | 10 543.8 |
| Inlet speed of the original Fig. 4 | 70 m/s (252 km/h) | 3601.5 | 4952.1 | 11 254.7 | 15 756.6 |

*Operating points of the forces.* The 2.41 and 3.31 kN drag values of the original Figures 3 and 6 are the Table {tbl:setups} coefficients evaluated at 57.26 m/s, not at the 30 m/s of the original Table 2. The original Figure 4 used a third speed, 70 m/s. The original figures stated none of these speeds. With the reference area and the coefficient convention of Eq. (1) held fixed, all values in Table {tbl:forces} are consistent. Figure {fig:op}(a, b) plots drag and downforce against speed and marks the three operating points.

*Aerodynamic curves.* The wing-angle curves of the original Figures 3 and 6 peaked at a downforce coefficient of about 1.5–1.7, while Setup A has $C_{DF} = 2.50$. These curves cannot be traced to solver data, so they are withdrawn together with the pressure contours and streamlines of those figures. They are replaced by the section coefficients of the logged CFD study and by pressure and streamline plots generated from the solved fields (Section 6.2). The car-level candidates composed from the section map span $C_{DF}$ = {{cdf_min}}–{{cdf_max}} on $A = 1.5$ m², a range that lies between Setup A ($C_{DF}$ = 2.50) and Setup B ($C_{DF}$ = 3.50).

*Lateral forces and accelerations.* For an 800 kg car, lateral accelerations of 1.65 g and 2.46 g require 12.95 kN and 19.31 kN, not the 6.91 kN and 10.29 kN printed in the original Figure 7. The model gives a different acceleration at each operating point, so the operating point must be stated. At 30 m/s the maximum lateral accelerations are $a_{lat,max} = \mu(g + F_{DF}/m)$ = 1.895 g (A) and 2.053 g (B). At the cornering speeds printed in the original Figure 7 (215 and 262 km/h) they are 3.07 g and 4.76 g. Those speeds are the grip limit on radii of 118.6 m (A) and 113.5 m (B), not on the 150 m radius drawn in that figure. The grip-limited cornering speed from Eq. (3) is 124.2 km/h (A) and 133.9 km/h (B) at $r = 60$ m, and 104.6 and 110.2 km/h at $r = 46$ m. The critical radii are $r^* = 232.2$ m (A) and 165.9 m (B). Beyond them, the simplified model has no grip-limited speed (Figure {fig:curves}b), and the speed is limited by power and drag, which VDPM does not model.

*Margins and force reserves.* At 30 m/s and $r = 60$ m, the margins are 23.9 % (A) and 34.3 % (B), as in the original Table 2. The margins of 63 % and 92 % in the original Figure 8 do not follow from the original Table 1 at any stated operating point and are withdrawn. The force reserves are $\Delta F$ = 2.873 kN (A) and 4.113 kN (B), equivalent to acceleration reserves of $\Delta F/(m g)$ = 0.366 g and 0.524 g. The printed pairs (2.36 kN, 0.65 g) and (4.78 kN, 1.45 g) are mutually inconsistent, since 2.36 kN and 4.78 kN correspond to 0.301 g and 0.609 g.

*Speed dependence of the margin.* At a fixed radius with constant $\mu$ and $C_{DF}$, $R = 1 + M = \mu r (g/v^2 + k/m)$ decreases monotonically with speed. The demand grows as $v^2$, while the grip grows only through the $v^2$ part of the downforce. The margin therefore falls with speed, contrary to the original Figure 8(b). Figure {fig:curves} regenerates the curves from Eqs. (1)–(3), and panel (c) shows the fall at $r = 150$ m. At $r = 60$ m the margin falls from 244 % (A) and 254 % (B) at 60 km/h to −61 % (A) and −51 % (B) at 300 km/h, crossing zero at $v_{max}$.

*Gate cases.* Table {tbl:gate} adds the three gate cases at 30 m/s. At $r = 60$ m both setups are feasible. At $r = 46$ m the demand is 15.65 kN: Setup A fails with $M = -4.98$ % while Setup B passes with $M = +2.94$ %, so the gate removes Setup A even though its lower drag would win the unconstrained comparison. At $r = 40$ m neither setup is feasible, and VDPM reports no ranking. It lists both setups with their deficits, and Setup B comes closer ($M = -10.5$ % against −17.4 %).

Table {tbl:gate}. Gate cases at $v$ = 30 m/s (Table {tbl:setups} inputs).

| Radius | Demand $F_c$ (kN) | Grip A (kN) | Grip B (kN) | $M_A$ | $M_B$ | Gate outcome |
|---|---|---|---|---|---|---|
| 60 m | 12.00 | 14.87 | 16.11 | +23.9 % | +34.3 % | both eligible; ranking by score |
| 46 m | 15.65 | 14.87 | 16.11 | −4.98 % | +2.94 % | only B eligible; the gate decides |
| 40 m | 18.00 | 14.87 | 16.11 | −17.4 % | −10.5 % | none eligible; no ranking, deficits reported |

![Forces at every operating point of the original manuscript and the three gate cases. (a, b) Drag and downforce of Setups A and B against speed; dashed lines mark 30 m/s (the case study of the original Table 2), 57.3 m/s (the speed implied by the original Figs. 3 and 6) and 70 m/s (the original Fig. 4 inlet). (c) Margin at 30 m/s against corner radius, with the cases of Table {tbl:gate}.](figures/fig_r_operating_points.png){#fig:op width=100%}

![Regenerated single-corner curves (Table {tbl:setups} inputs). (a) Maximum lateral acceleration against speed. (b) Grip-limited cornering speed against radius, with the critical radii $r^*$. (c) Margin against speed at $r = 150$ m, which decreases with speed. (d) Lateral force reserve against radius at 30 m/s.](figures/fig_model_curves.png){#fig:curves width=90%}

## 6.2 CFD verification, validation and the aerodynamic map

*Iterative convergence.* All {{n_cfd_cases}} cases ran to their iteration limit without a solver error; none reached the residual targets of Table {tbl:cfd}. Table {tbl:mesh} gives, for each mesh family, the largest variation of $C_l$ and $C_d$ over the last 500 iterations relative to their mean. On the medium and fine meshes this variation is below 0.5 % for every case except one: the front wing at 12° and $h/c = 0.10$, whose lift and drag vary by 4.7 % and 6.4 %. That case has a large separated region on the suction side and does not reach a steady state; its forces are the average of the last 500 iterations. The coarse mesh of the 9°, $h/c = 0.15$ grid-convergence family is also unsteady (2.8 % in $C_l$ and 12.9 % in $C_d$), which adds to the uncertainty of that family. Figure {fig:convergence} shows residual and force histories for four representative cases. The complete campaign, including the wake-resolution check, used {{cfd_cpu_h}} core-hours.

*Discretisation uncertainty.* Table {tbl:gci} and Figure {fig:gci} give the grid-convergence results. All ten solution triplets converge monotonically, but only three have an observed order of accuracy between 1 and the formal order of 2. For the other seven, the observed order ranges from 0.05 to 6.2. These solutions are not in the asymptotic range, and a GCI computed with such an order is not reliable: it gives 44 % for the rear-wing lift at 3°, although the three solutions differ by only 1.0 %, and 0.05 % for the DSMA661 lift. For these seven triplets the conservative estimate of Roache [@roache1994] is adopted instead: the formal order and a safety factor of 3 (Section 5.2.2). The adopted uncertainty of the production (medium) mesh is at most 1.9 % for the rear wing, and 6.8 % in lift and 1.4 % in drag for the front wing at low load. It reaches {{u_cl_max}} % in lift and {{u_cd_max}} % in drag for the high-load front wing at 9° and $h/c = 0.15$, the family with the unsteady coarse mesh. These largest values are used as the input ranges of the section coefficients in the uncertainty analysis of Section 6.7. Near-wall resolution is adequate on every mesh: the cell-averaged $y^+$ is at most 0.58 and the maximum $y^+$ at most {{yplus_max_all}} (Table {tbl:mesh}). `checkMesh` reports three warnings on every mesh: cells with a small determinant, which is expected for one-cell-thick 2D meshes with high-aspect-ratio boundary-layer cells; a few faces with a small interpolation weight or volume ratio, at the junction of the boundary layer and the triangles; and, for DSMA661 only, 18 highly skewed faces at the cusped trailing edge.

Table {tbl:mesh}. Meshes, near-wall resolution and iterative convergence. Oscillation: largest (max − min) of $C_l$ / $C_d$ over the last 500 iterations, relative to the mean, over the cases of the group.

| Section | Mesh | Cases | Cells | Max. non-orthogonality (°) | Max. skewness | Mean $y^+$ | Max. $y^+$ | Oscillation $C_l$ / $C_d$ (%) |
|---|---|---|---|---|---|---|---|---|
{{tbl_mesh_rows}}

Table {tbl:gci}. Grid convergence of lift and drag. $\phi_3$, $\phi_2$, $\phi_1$: coarse, medium and fine solutions; $p$: observed order; GCI: Celik et al. [@celik2008] with the observed order; $U$: adopted uncertainty of the fine and the medium (production) solution.

| Family | Quantity | $\phi_3$ | $\phi_2$ | $\phi_1$ | $p$ | GCI$_{fine}$ (%) | $U_{fine}$ (%) | $U_{medium}$ (%) | Rule |
|---|---|---|---|---|---|---|---|---|---|
{{tbl_gci_rows}}

![Initial residuals (top) and lift coefficient (bottom) for the DSMA661 fine mesh and three production cases. The insets show the last 500 iterations, over which the forces are averaged.](figures/fig_cfd_convergence.png){#fig:convergence width=100%}

![Grid convergence of the five mesh families. Error bars: adopted uncertainty $U$ of the fine and medium solutions (Table {tbl:gci}); stars: Richardson extrapolation, shown only where the observed order lies between 1 and 2.](figures/fig_cfd_gci.png){#fig:gci width=100%}

*Validation.* Table {tbl:validation} and Figure {fig:validation} compare the DSMA661 results with the CFL3D and FUN3D k–ω SST solutions of the NASA Turbulence Modeling Resource. The drag agrees closely: on the fine mesh, $C_d$ = {{val_cd_fine}}, against {{val_cd_cfl3d}} (CFL3D) and {{val_cd_fun3d}} (FUN3D) on their finest grid, a difference of {{val_dcd_cfl3d}} % and {{val_dcd_fun3d}} %. The split into pressure and viscous drag agrees as well. The lift is higher: $C_l$ = {{val_cl_fine}} against {{val_cl_cfl3d}} and {{val_cl_fun3d}}, or {{val_dcl_cfl3d}} % and {{val_dcl_fun3d}} % above the references. This difference is not a discretisation error. Our three meshes change $C_l$ by less than 2 %, and the reference codes converge towards their own values from both sides. Three differences in set-up may contribute, and this study cannot separate them: the far field at 50 chords (the TMR grids extend to about 500 chords), the incompressible formulation (the reference solutions are compressible at $M = 0.088$), and the turbulence model itself: OpenFOAM implements the 2003 form of SST [@menter2003], whereas the reference solutions use the original 1994 form [@menter1994]. The surface pressure agrees with both reference solutions over the whole chord (Figure {fig:validation}c).

The near wake is where the production meshes are weakest (Figure {fig:validation}d). At $x/c$ = 1.01 and 1.05 the computed velocity deficit is much shallower than in the experiment and in CFL3D: the minimum $u/U_\infty$ is {{wake_openfoam_fine_101}} and {{wake_openfoam_fine_105}}, against {{wake_experiment_101}} and {{wake_experiment_105}} in the experiment and {{wake_cfl3d_101}} and {{wake_cfl3d_105}} in CFL3D. The drag, which equals the momentum deficit of the wake, nevertheless agrees with the references. The difference shrinks downstream as the wake spreads: at $x/c$ = 1.4 the computed minimum is {{wake_openfoam_fine_140}} against {{wake_experiment_140}}, and at $x/c$ = 3.0 it is {{wake_openfoam_fine_300}} against {{wake_experiment_300}} (CFL3D {{wake_cfl3d_300}}). The wake-resolution check rules out the wake mesh as the cause. With cells of $0.002c$ along the wake centre line, the minimum velocity changes by at most 0.02 at every station (dashed lines in Figure {fig:validation}d), and lift and drag change by less than 0.4 %. The cause of the shallow near-wake deficit was not identified; the resolution of the trailing-edge region and the set-up differences listed above are possible contributors. The forces that the aerodynamic map uses are integrated over the wing surface and are not affected by the resolution of the wake downstream of it.

Table {tbl:validation}. DSMA661 at $Re = 1.2 \times 10^6$ and $\alpha = 0°$: this study against the CFL3D and FUN3D k–ω SST solutions on the TMR grid family [@tmr2dANW].

| Code | Grid | Cells | $C_l$ | $C_d$ | $C_{d,p}$ | $C_{d,v}$ |
|---|---|---|---|---|---|---|
{{tbl_validation_rows}}

![Validation on the DSMA661 near-wake case. (a, b) Lift and drag against grid size for CFL3D, FUN3D and this study. (c) Surface pressure coefficient. (d) Streamwise velocity in the wake at three stations, offset by 0.2 per station; dashed: fine mesh with the refined wake band.](figures/fig_cfd_validation.png){#fig:validation width=100%}

*The aerodynamic map.* Figure {fig:aeromap}a, b shows the section coefficients on the production mesh. In free stream, the rear-wing downforce rises almost linearly from $C_l$ = 0.42 at 0° to 1.52 at 12°. In ground effect, the front wing produces more downforce than in free stream at every height, and the effect of height changes with angle of attack. At 0° the downforce increases steadily as the wing approaches the ground. At 3° and 6° it peaks at an intermediate height ($h/c$ = 0.15 and 0.22) and falls closer to the ground. At 9° and 12° it is largest at the greatest height tested, $h/c$ = 0.35, and smallest at $h/c$ = 0.10, where the separated region on the suction surface grows (Figure {fig:fields}b). This is the downforce reduction at small ground clearance reported by Zerihan and Zhang [@zerihan2000; @zhang2006]. The drag rises steeply as the ground is approached: at 12°, $C_d$ is 0.155 at $h/c$ = 0.10 against 0.067 at 0.35.

The {{n_cand}} composed car-level candidates span $C_D$ = {{cd_min}}–{{cd_max}} and $C_{DF}$ = {{cdf_min}}–{{cdf_max}} on $A$ = 1.5 m², with a front aerodynamic balance of {{bal_min}}–{{bal_max}} % (Figure {fig:aeromap}c). They lie between Setups A and B in downforce. Because every candidate is the published baseline car with different wings, the range is narrow: the wings change the drag area by 10 % and the downforce area by 20 %. Downforce and drag rise together, and the downforce-to-drag ratio varies only between 2.85 and 3.18.

![(a, b) Section downforce and drag coefficients of the front wing in ground effect and the rear wing in free stream (production mesh). (c) The {{n_cand}} composed candidates, coloured by front aerodynamic balance, with the illustrative Setups A and B.](figures/fig_r_aeromap.png){#fig:aeromap width=100%}

![Pressure coefficient and streamlines from the converged fields on the production mesh. (a) Front wing at 6° and $h/c$ = 0.22. (b) Front wing at 12° and $h/c$ = 0.10, with a large separated region behind the suction peak. (c) Rear wing at 6° in free stream.](figures/fig_cfd_fields.png){#fig:fields width=100%}

*Coverage of the candidate set.* Table {tbl:coverage} reports, for representative candidates, the coefficients, the forces and margin at common operating points and the outcome on the test circuits. The same quantities for all {{n_cand}} candidates at twelve combinations of speed (30, 50, 70 m/s) and radius (46, 60, 100, 200 m) are archived in `results/revision/candidates_common_conditions.csv`, and the VDPM score, gate verdict and reference lap time of every candidate on every circuit in `results/revision/candidate_scores.csv`.

Table {tbl:coverage}. Representative candidates. Forces at 50 m/s; margin $M$ at 30 m/s and 46 m (the gate case of Table {tbl:gate}); $v_{max}$ at $r$ = 100 m from Eq. (3) with $\mu = 1.5$ as in Table {tbl:setups}; mean VDPM rank among the {{n_cand}} candidates and mean reference lap-time loss against the fastest candidate on the nine test circuits.

| Candidate | Front angle, $h/c$, rear angle | $C_D$ | $C_{DF}$ | Front balance | Drag (N) | Downforce (N) | $M$ (30 m/s, 46 m) | $v_{max}$, 100 m (m/s) | Mean VDPM rank | Mean lap-time loss (s) |
|---|---|---|---|---|---|---|---|---|---|---|
{{tbl_coverage_rows}}

## 6.3 Plausibility of the reference model and friction calibration

Run with the open Formula 1 parameter set at the 2018 minimum mass (733 kg) and an air density of 1.18 kg/m³, the reference model reproduces the fastest 2018 qualifying lap on the 18 circuits (2017 for Sepang) with a mean absolute error of {{plaus_mae}} %, a largest error of {{plaus_max}} % and a Pearson correlation of {{plaus_r}} (Figure {fig:plausibility}). Nothing was tuned per circuit. The simulated laps are on average {{plaus_bias}} % faster than the measured ones, as expected for an idealised quasi-steady lap with no traffic, tyre warm-up or driver limits. The reference is therefore a credible stand-in for lap time across the range of circuits used here. It is not a replacement for measured data, and it shares the quasi-steady-state assumption with VDPM.

The friction coefficient that makes the VDPM grip law of Eq. (2) reproduce the reference cornering limit of the baseline car falls steadily with apex speed (Figure {fig:mu}), from {{mu_max}} at the slowest grip-limited apexes to {{mu_min}} at the fastest. This is the tyre load sensitivity of the reference model: at high speed, downforce loads the tyres more, and each newton of load produces less lateral force. The calibrated constant is the median over the {{mu_n}} grip-limited apexes of the training circuits, $\mu_{eff}$ = {{mu_eff}} (interquartile range {{mu_q25}}–{{mu_q75}}). A single constant is therefore too optimistic at fast corners and too pessimistic at slow ones.

![Reference model against the fastest 2018 qualifying lap on the 18 circuits. The band marks ±3 %.](figures/fig_r_plausibility.png){#fig:plausibility width=60%}

![Implied friction coefficient at every grip-limited apex of the baseline car, against the reference cornering speed, with the calibrated constant $\mu_{eff}$.](figures/fig_r_mu_calibration.png){#fig:mu width=70%}

The weight calibration on the training circuits selected $\theta_0$ = {{theta0}}, $\theta_1$ = {{theta1}} and $w_M$ = {{wm_cal}} (training Kendall τ {{train_tau}}, regret {{train_regret}} s). Over the straight fractions of the circuits, $s$ = {{s_min}}–{{s_max}}, the drag weight is therefore {{wd_lo}}–{{wd_hi}} and the grip weight {{wg_lo}}–{{wg_hi}}. Compared with the original weights ($w_D = 0.8 s$), the calibration shifts weight from drag to grip.

## 6.4 Feasibility: VDPM gate against the reference (H1)

Table {tbl:h1} and Figure {fig:h1} compare the gate verdicts with the reference model on the nine test circuits, 900 candidate–circuit decisions per speed factor. H1 is not supported. Agreement is {{h1_agree_lo}}–{{h1_agree_hi}} % for $\lambda \le 1$ (and trivially 100 % at $\lambda$ = 1.02, where both models reject every candidate), but Cohen's κ, which corrects for chance agreement, is zero at every speed factor except $\lambda$ = 0.98, where it is {{h1_kappa_max}}, and undefined at $\lambda$ = 1.02. The disagreements are systematic, not random. For $\lambda \le 0.98$, VDPM declares feasible every candidate the reference declares feasible, and in addition 160 to 271 candidates that the reference finds unable to hold the targets. At $\lambda = 1$ the error reverses: VDPM declares every candidate infeasible, while the reference finds 38 % feasible.

Both errors follow from the constant friction coefficient (Figure {fig:mu}). The targets are the baseline car's apex speeds, and with $\lambda$ = 1 at least one apex of every circuit is faster than the speed at which the median friction gives enough grip, so every candidate fails there. Below $\lambda = 1$, the optimistic friction at fast apexes accepts candidates whose real limit, with load sensitivity, is lower. At $\lambda = 1$ the grip margins of all test candidates lie between −4.2 % and −0.7 %: every decision sits within a few per cent of the gate threshold. Corner-level agreement is higher, 97 % at $\lambda = 0.94$ falling to 66 % at $\lambda = 1$, because most corners are far from the limit.

Table {tbl:h1}. Gate verdicts of VDPM and the reference model on the nine test circuits (100 candidates each, 900 decisions per speed factor). The four outcome columns are counts of candidate–circuit decisions. κ is undefined at $\lambda$ = 1.02, where both models declare every candidate infeasible.

| $\lambda$ | Reference feasible (%) | Both feasible | Both infeasible | Only VDPM feasible | Only reference feasible | Agreement (%) | Cohen's κ | Corner agreement (%) |
|---|---|---|---|---|---|---|---|---|
{{tbl_h1_rows}}

![Gate verdicts against the reference on the test circuits. (a) Shares of the four outcomes for each speed factor $\lambda$. (b) Agreement at setup level (all corners) and at corner level.](figures/fig_r_h1.png){#fig:h1 width=95%}

## 6.5 Ranking: VDPM and baselines against reference lap times (H2)

Table {tbl:h2} and Figure {fig:h2} give the ranking results on the nine test circuits. H2 is supported for rank agreement. The calibrated VDPM score has a mean Kendall τ of {{h2_vdpm_tau}} (standard deviation {{h2_vdpm_tau_sd}}) and a mean Spearman ρ of {{h2_vdpm_rho}} with the reference lap times. Its top-1 choice costs on average {{h2_vdpm_regret}} s per lap against the fastest candidate (largest {{h2_vdpm_regret_max}} s, at Monza), and it is among the five fastest candidates on {{h2_vdpm_top5}} of the 9 circuits. For scale, the reference lap times of the {{n_cand}} candidates span {{spread_min}}–{{spread_max}} s on a circuit (mean {{spread_mean}} s). Leave-one-circuit-out cross-validation over all 18 circuits gives the same picture: τ = {{loo_tau}} ± {{loo_tau_sd}}, regret {{loo_regret}} s, and a top-5 hit on {{loo_top5}} of 18 circuits. The recalibrated $\mu_{eff}$ varies only between {{loo_mu_lo}} and {{loo_mu_hi}} across the 18 folds.

The baselines put this result in context. With the original weights, VDPM ranks no better than chance (τ = {{h2_def_tau}}) and loses {{h2_def_regret}} s per lap, because it gives most weight to drag on circuits where downforce matters more. Drag-only ranking is inversely related to lap time (τ = {{h2_drag_tau}}, regret {{h2_drag_regret}} s). Downforce-only and efficiency rankings are strong (τ = {{h2_df_tau}} and {{h2_eff_tau}}), and downforce-only has a slightly lower regret than VDPM ({{h2_df_regret}} s against {{h2_vdpm_regret}} s). On seven of the nine test circuits the fastest candidate is one of the two with the most downforce, so a downforce-only rule picks well. Its rank agreement is lower because it cannot trade drag against downforce among the many candidates with similar downforce. The point-mass QSS lap simulation is the best method overall (τ = {{h2_pm_tau}}, regret {{h2_pm_regret}} s). Its largest regret is 0.043 s. At Monza, where the fastest candidate has a smaller rear-wing angle (6°), VDPM and downforce-only both pick the maximum-downforce car and lose 0.133 s; the point-mass model picks a candidate with a 9° rear wing and loses 0.028 s.

Table {tbl:h2}. Ranking against the reference lap times on the nine test circuits. τ: mean ± standard deviation over circuits; regret: lap time of the selected candidate minus that of the fastest; infeasible picks: circuits on which the method's top choice cannot hold the $\lambda = 1$ targets in the reference model.

| Method | Kendall τ | Spearman ρ | Mean regret (s) | Max. regret (s) | Top-5 hit | Infeasible picks ($\lambda = 1$) |
|---|---|---|---|---|---|---|
{{tbl_h2_rows}}

![Ranking against the reference lap times on the nine test circuits: (a) Kendall τ and (b) top-1 regret. Bars: mean; dots: individual circuits.](figures/fig_r_h2.png){#fig:h2 width=95%}

*The gated decision.* When the gate is applied before the score, the selected candidate must hold every target in VDPM. For $\lambda \le 0.98$ the calibrated, gated VDPM never selects a candidate that the reference finds infeasible, and its mean regret is at most {{gate_094_regret}} s (Figure {fig:gated}). This is not evidence that the gate works: at these speed factors the selected high-downforce candidates are feasible in the reference anyway, and the ungated score picks the same candidates. At $\lambda \ge 1$ the gate rejects every candidate (Section 6.4), so VDPM makes no recommendation. In the same situation the ungated calibrated score picks a reference-infeasible candidate on {{gate_l1_inf_vdpm}} of 9 circuits, and the ungated original weights on {{gate_l1_inf_def}} of 9. The gate thus prevents infeasible selections only by refusing to select, because its friction model cannot separate the feasible from the infeasible candidates near the limit.

![The gated decision on the test circuits against the speed factor $\lambda$. (a) Share of circuits on which the selected candidate is infeasible in the reference. (b) Regret against the fastest reference-feasible candidate. Gated VDPM makes no selection at $\lambda \ge 1$.](figures/fig_r_gated.png){#fig:gated width=95%}

## 6.6 Ablation

Table {tbl:ablation} and Figure {fig:ablation} compare the full model with variants that each lack one component, every variant being recalibrated on the training circuits. The grip term carries the ranking: without it, τ falls to −0.445 and the regret rises to 1.6 s, the drag-only result. The drag term adds rank agreement (τ 0.78 against 0.72 without it) but not top-1 accuracy: without it, VDPM becomes a downforce ranking with a slightly lower regret. Circuit-dependent weights improve the regret from 0.033 s to 0.020 s at almost the same τ. The margin term has no measurable effect (τ 0.779 against 0.780). Removing the gate does not change the ranking, because the H2 ranking is ungated by design. Its only effect is on the decision at $\lambda$ = 1, where the gated model makes no selection and the ungated one picks an infeasible candidate on 1 of 9 circuits (Section 6.5).

Table {tbl:ablation}. Ablation on the nine test circuits; weights recalibrated for each variant.

| Variant | $\theta_0$ | $\theta_1$ | $w_M$ | Kendall τ | Mean regret (s) |
|---|---|---|---|---|---|
{{tbl_ablation_rows}}

![Ablation on the test circuits: Kendall τ, regret of the unconstrained choice, and share of infeasible picks at $\lambda$ = 1 for the variant without the gate.](figures/fig_r_ablation.png){#fig:ablation width=95%}

## 6.7 Sensitivity and uncertainty

Table {tbl:oat} gives the one-at-a-time results and Figure {fig:uncertainty} the Monte Carlo study ({{mc_n}} samples, seed {{mc_seed}}). The ranking is robust: across the Monte Carlo samples, the held-out τ is {{mc_test_kendall_tau}} on average (5th–95th percentile {{mc_test_kendall_tau_p05}}–{{mc_test_kendall_tau_p95}}), the rank correlation with the nominal ranking {{mc_rank_tau_vs_nominal}} ({{mc_rank_tau_vs_nominal_p05}}–{{mc_rank_tau_vs_nominal_p95}}), and the regret {{mc_test_regret_s}} s ({{mc_test_regret_s_p05}}–{{mc_test_regret_s_p95}}). The selected candidate itself is less stable: on average only {{mc_same_pick_rate}} % of the test circuits keep their nominal selection, because several high-downforce candidates are within a few hundredths of a second of each other and any input change reorders them. The weight offset $\theta_0$ is the most influential input. Increasing it by 0.1 lowers τ to 0.70, doubles the regret and changes the selection on seven of nine circuits. The section lift coefficient, within its uncertainty of ±{{gci_bound_cl}} %, changes the selection on two circuits but hardly changes τ. Mass, air density, friction, span efficiency and corner radii have almost no effect on the ranking. Friction, mass, speeds and radii scale every candidate's grip ratio by nearly the same factor, so they move the gate verdicts but not the ranking.

The gate is fragile. Its verdicts flip for {{mc_gate_flip_rate}} % of the decisions on average, and in some samples for all of them (95th percentile {{mc_gate_flip_rate_p95}} %). A 3 % lower target speed or a 5 % larger radius alone flips every verdict at $\lambda$ = 1. Every test candidate lies within 5 % of zero margin at $\lambda$ = 1, so all of them are in the region where the gate is least certain. Near the grip limit, the gate's verdict is decided by input errors of a few per cent.

Table {tbl:oat}. One-at-a-time sensitivity on the nine test circuits. Nominal: τ = {{h2_vdpm_tau}}, regret {{h2_vdpm_regret}} s. Same pick: share of circuits that keep the nominal selection; rank τ: correlation with the nominal ranking; gate flips: share of $\lambda = 1$ verdicts that change.

| Input | Value | Kendall τ | Regret (s) | Same pick | Rank τ | Gate flips |
|---|---|---|---|---|---|---|
{{tbl_oat_rows}}

![Uncertainty of the VDPM inputs with the reference fixed. (a) One-at-a-time effect on the held-out regret. (b) Held-out Kendall τ and (c) share of circuits keeping the nominal selection over the Monte Carlo samples.](figures/fig_r_uncertainty.png){#fig:uncertainty width=100%}

## 6.8 Run time

Evaluating 100 candidates on one circuit takes {{rt_vdpm_ms}} ms with the VDPM package and {{rt_vdpm_vec_us}} µs with the vectorised implementation used in the experiments, against {{rt_pm_s}} s for the point-mass QSS model and {{rt_ref_s}} s for the reference model (mean over {{rt_tracks}} circuits, one core). VDPM is about {{rt_ratio_pkg}} times faster than the reference and {{rt_ratio_pm}} times faster than the point-mass model. The vectorised and package implementations give identical scores (largest difference 0). In absolute terms, however, all three methods are fast enough for screening 100 candidates: even the reference model needs less than half a minute per circuit.

# 7. RaceTwin: implementation and verification

## 7.1 Two independent implementations

VDPM is implemented twice. The Python package `vdpm` is the reference implementation. Its model, gate and score (Section 5.1) have no dependencies beyond the Python standard library, and NumPy, SciPy and matplotlib are used only by the experiments and figures. RaceTwin is a static browser application written in TypeScript with React. It contains its own implementation of Algorithm 1 (`web/src/engine`), written to the same specification with the same order of floating-point operations and correctly rounded summation. Every calculation runs in the reader's browser, and nothing is sent to a server. The dashboard has seven views: the recommendation for the selected circuit, the circuit layout, the forces at a single corner, the setup inputs, what-if analysis, the verification evidence and the method. A three-dimensional track view drives the selected setup around the lap and shows, at every corner, the available grip against the grip the corner demands.

RaceTwin works on the constructed Circuits A, B and C of Section 5.4 and on user-supplied segment files. It sets the corner target speeds from a single lateral demand $a_{ref}$, so that $v_i = \sqrt{a_{ref}\, r_i}$ at every corner. The default $a_{ref} = 15$ m/s² is the demand of the 30 m/s, 60 m case-study corner, which is also the tightest corner of Circuit C. The straight speed is the circuit length divided by the stated lap time. The weights are the original ones ($\theta_0 = 0$, $\theta_1 = 1$, $w_M = 0.2$) unless the user changes $w_M$. RaceTwin is a demonstration and inspection tool for the equations of Section 5.1. The held-out evaluation of Section 6 uses the Python implementation on the real circuits.

## 7.2 Identical inputs on Circuits A, B and C

The dashboard screenshots of the original manuscript (its Figures 9–11) were captured with different inputs on each circuit. The screenshot of Circuit A, for example, used $C_D = 0.94$ and $C_{DF} = 1.55$ for Setup A instead of the Table {tbl:setups} values. Its selection of Setup B on that circuit (scores 0.1406 for A and 0.0838 for B) therefore could not be attributed to circuit geometry. All three screenshots were recomputed from their own inputs, and each reproduced its printed scores to four decimals. Each was then rerun with the Table {tbl:setups} inputs and with each changed input applied alone (`results/tables/screenshot_audit.csv`). On Circuit A, the change to Setup A's two coefficients together reverses the selection; neither change alone does.

The experiment was repeated with one input set for all three circuits: the Table {tbl:setups} vehicle, environment and setup coefficients, $a_{ref} = 15$ m/s², the original weights, ratio-to-best normalisation and the strict gate. The input file `results/inputs.json` and its SHA-256 hash are recorded on every row of the output, so it can be checked that only the circuit changes. Table {tbl:racetwin} gives the result. The low-drag Setup A ranks first on the high-speed Circuit A ($s = 0.72$) and on the balanced Circuit B ($s = 0.48$). The high-downforce Setup B ranks first on the technical Circuit C ($s = 0.28$). Both setups are feasible at every corner of every circuit, so the gate does not act and the ungated ranks are the same. Figure {fig:racetwin} shows the dashboard for each circuit. Each screenshot was taken in a fresh browser with no stored state, the circuit selection being the only action, and the input fields read back from each page are identical (`results/screenshots/dashboard-inputs.json`).

Table {tbl:racetwin}. Setups A and B on Circuits A–C with identical inputs (Table {tbl:setups}, $a_{ref} = 15$ m/s², original weights, strict gate).

| Circuit | $s$ | $(w_D, w_G, w_M)$ | Setup | Minimum margin | Corners failed | $S$ | Rank |
|---|---|---|---|---|---|---|---|
| A (high-speed) | 0.72 | (0.576, 0.224, 0.2) | A | +67.0 % | 0/11 | 0.0721 | 1 |
| | | | B | +94.6 % | 0/11 | 0.1571 | 2 |
| B (balanced) | 0.48 | (0.384, 0.416, 0.2) | A | +43.3 % | 0/14 | 0.0920 | 1 |
| | | | B | +61.4 % | 0/14 | 0.1047 | 2 |
| C (technical) | 0.28 | (0.224, 0.576, 0.2) | A | +23.9 % | 0/18 | 0.0889 | 2 |
| | | | B | +34.3 % | 0/18 | 0.0611 | 1 |

![RaceTwin with identical inputs on (a) Circuit A, (b) Circuit B and (c) Circuit C. Only the circuit selection differs between the three captures. The scores are those of Table {tbl:racetwin}.](figures/fig_racetwin_identical.png){#fig:racetwin width=100%}

## 7.3 Software verification

The two implementations are compared on a golden test set generated by the Python package (`golden/cases.json`). It holds 400 corner evaluations, covering four setups, a grid of speeds and radii, two vehicles and two environments, and 72 circuit rankings, covering three circuits, two corner demands, three weightings, two normalisations and two gate settings. Of the 29,080 values compared, 21,586 are numbers and 7,494 are labels, flags or ranks. The largest absolute and relative differences are both zero, against a tolerance of $10^{-12}$. Both test suites also cover the same edge cases: a single setup, exact ties, every setup failing, zero downforce, a margin of exactly zero, the critical-radius boundary, invalid inputs and circuits without corners. The values of the original Table 2 are reproduced within their printed resolution and agree with an independent hand calculation to $1.3 \times 10^{-16}$ in relative terms.

Table {tbl:runtime_rt} gives the measured run times on the machine of Section 4. Ranking 50 setups on the 18-corner Circuit C takes 3.6 ms in Python and 0.34 ms in the browser engine under Node.js. The code, inputs, test outputs and run-time records are archived with the version that produced them (Section 10).

Table {tbl:runtime_rt}. Run time per call, median of 15 repeats (interquartile range).

| Task | Python 3.13 (µs) | TypeScript, Node.js 22 (µs) |
|---|---|---|
| One setup, one corner | 3.1 (3.1–3.1) | 0.1 (0.1–0.5) |
| Rank 2 setups on Circuit C | 162.0 (160.8–164.5) | 23.5 (22.2–29.4) |
| Rank 10 setups on Circuit C | 754.6 (751.5–772.6) | 70.5 (67.9–74.0) |
| Rank 50 setups on Circuit C | 3573.6 (3530.1–3647.5) | 341.9 (330.0–360.8) |

Agreement between the two implementations shows that both compute the equations of Section 5.1 identically. It says nothing about whether those equations predict vehicle performance. That question is the subject of Section 6.

# 8. Discussion

## 8.1 What the evidence supports

The ranking part of VDPM works once its weights are calibrated. On circuits that the calibration did not see, the calibrated score orders the candidates nearly as the reference lap times do (τ = {{h2_vdpm_tau}}, ρ = {{h2_vdpm_rho}}), its first choice costs {{h2_vdpm_regret}} s per lap on average, and leave-one-circuit-out cross-validation and the Monte Carlo study give the same result. Two qualifications limit this finding. First, the result depends on the calibration. With the weights of the original manuscript, which give most weight to drag, VDPM ranks no better than chance (τ = {{h2_def_tau}}) and loses {{h2_def_regret}} s per lap. The calibration moved the weight from drag to grip, and the weight offset $\theta_0$ is the most influential input of the uncertainty study. VDPM weights should therefore be calibrated against lap time for the car and the candidate set in use, not taken from the original manuscript. Second, VDPM does not outperform simple alternatives. Ranking by downforce alone selects slightly better (regret {{h2_df_regret}} s), and the point-mass lap simulation is better on every metric (τ = {{h2_pm_tau}}, regret {{h2_pm_regret}} s, top-5 hit on 9 of 9 circuits). The candidate set favours these baselines: every candidate is the same car with different wings, downforce and drag rise together, and on most test circuits the fastest candidate is close to the maximum-downforce one. The drag–downforce trade-off that VDPM is designed for is therefore narrow in this candidate set, and a set with a wider range of efficiency could discriminate better between the methods.

The feasibility gate does not work as intended. H1 is not supported: κ is at most {{h1_kappa_max}}, VDPM is too optimistic below $\lambda = 1$ and rejects every candidate at $\lambda = 1$. The cause is identified (Figure {fig:mu}). The grip law of Eq. (2) uses a constant friction coefficient, while the effective friction of a load-sensitive tyre falls as downforce increases the load. A single calibrated constant is too optimistic at fast corners and too pessimistic at slow ones, and because the targets are the baseline car's own apex speeds, nearly every decision lies within a few per cent of the threshold. In that region, a 3 % error in a target speed or a 5 % error in a corner radius changes every verdict (Section 6.7). A binary gate cannot be reliable when the quantity it tests is not known more precisely than the distance to its threshold. Two changes could address this, but neither was tested here: a speed- or load-dependent friction coefficient in Eq. (2), and a three-way verdict (feasible, uncertain, infeasible) in which the uncertain band is set by the input uncertainty.

The speed advantage is real but small in practice. VDPM evaluates 100 candidates on a circuit about {{rt_ratio_pkg}} times faster than the reference model and {{rt_ratio_pm}} times faster than the point-mass model. However, the reference model itself needs only {{rt_ref_s}} s for the same task, and the point-mass model {{rt_pm_s}} s. At these sizes, computing cost is not a reason to prefer a closed-form metric over a lap simulation. The remaining argument for VDPM is its input requirement: it needs no power-unit, brake or resistance data, and its terms can be read directly as drag exposure, grip capacity and grip margin. Whether that advantage outweighs the lower accuracy depends on the application and is not settled by this study.

## 8.2 Limitations

*The reference is a model.* VDPM is tested against a quasi-steady-state lap-time model, not against measured lap times of the candidate setups, which do not exist for this candidate set. The reference reproduces measured qualifying laps with a mean absolute error of {{plaus_mae}} %, which is larger than the lap-time differences between the best candidates. It shares the quasi-steady assumption with VDPM and the point-mass model, and it uses one published parameter set for one car. The ranking results show agreement with this model, not with a real car.

*The candidates come from a reduced-order composition.* The aerodynamic coefficients are two-dimensional section results, converted to finite wings by lifting-line corrections with assumed end-plate and span-efficiency factors and added to a published baseline car. Wing–wing, wing–body and wing–wheel interactions are not modelled, so the candidate coefficients are not those of a real Formula 1 car. The candidate set spans only 10 % in drag and 20 % in downforce. The uncertainty analysis varies the composition constants, but it cannot represent the missing physics.

*The CFD is steady, two-dimensional RANS.* None of the cases reached the residual targets within the iteration limit, although the forces of all but two cases vary by less than 0.5 % over the averaging window. The front wing at 12° and $h/c = 0.10$ separates and does not reach a steady state. On the DSMA661 benchmark, the lift is 7–8 % above the reference solutions and the near-wake velocity deficit is too shallow, for reasons this study could not identify; refining the wake mesh does not change either result. The discretisation uncertainty of the production mesh reaches {{u_cl_max}} % in lift and {{u_cd_max}} % in drag for the high-load front wing. These uncertainties are propagated into the selection (Section 6.7), where they change the selection on some circuits but not the ranking quality.

*The test is small.* Nine test circuits give a mean τ with a standard deviation of {{h2_vdpm_tau_sd}} between circuits, and Monaco is not in the database. The target speeds come from the reference model's speed trace for the baseline car. In practice they would come from telemetry, with its own errors. Circuits A, B and C are constructed scenarios and are used only for the RaceTwin demonstration.

# 9. Conclusion

This paper defined VDPM completely, corrected the single-corner analysis of the original manuscript, and tested the method against an independent lap-time model on held-out circuits, with aerodynamic inputs from a logged, verified and validated CFD study. The main findings are:

1. With weights calibrated on training circuits, the VDPM score ranks {{n_cand}} wing configurations in close agreement with the reference lap times on nine held-out circuits (Kendall τ = {{h2_vdpm_tau}}, mean regret {{h2_vdpm_regret}} s). With the original weights it does not (τ = {{h2_def_tau}}).
2. VDPM does not outperform simple alternatives on this candidate set. Downforce-only ranking selects slightly better, and a point-mass lap simulation is better on every metric while still needing only {{rt_pm_s}} s per circuit.
3. The feasibility gate agrees with the reference little better than chance (Cohen's κ = 0 at three of the four speed factors where it is defined, and {{h1_kappa_max}} at the fourth). A constant friction coefficient cannot represent tyre load sensitivity, and near the grip limit the verdicts are decided by input errors of a few per cent.
4. The ranking is robust to the uncertainty of every input, but the selected candidate is not: only {{mc_same_pick_rate}} % of circuits keep their selection on average under input uncertainty.
5. The Python and browser implementations compute identical results.

VDPM is therefore best regarded as a transparent, calibrated ranking heuristic, not as a validated feasibility test. Its gate should not be used to exclude setups until its grip law represents load sensitivity and its verdicts carry an uncertainty band. Testing such extensions, and testing the method on candidate sets with a wider drag–downforce trade-off and against measured data, are the next steps.

# 10. Data and code availability

All code, input data, CFD case files and results are openly available. The repository https://github.com/Ey4d55/VDPM holds the Python package, the RaceTwin dashboard, the CFD case generator and campaign driver (`cfd/`), the experiment pipeline (`src/vdpm/revision/`) and the tests. The version that produced every number in this paper (0.2.0) will be archived on Zenodo, and its DOI will be added here before publication. The archive also contains, for each of the {{n_cfd_cases}} CFD cases and the wake-resolution check, the solver dictionaries and boundary conditions, the gmsh, `checkMesh`, `potentialFoam`, `simpleFoam` and $y^+$ logs, and the force-coefficient, residual and wake histories (`results/cfd/logs/`, with files over 200 kB gzip-compressed). It further contains the CFD summary tables (`results/cfd/`), every input and output table of the experiments (`results/revision/`), the RaceTwin verification bundle (`results/verification/`, generated with version 0.1.0 of the unchanged VDPM engine) and the scripts that regenerate the figures and this manuscript (`paper/`). Meshes are not archived, because each is regenerated deterministically from its `case.json`. The live dashboard is available at https://ey4d55.github.io/VDPM/.

Third-party data are redistributed under their own licences: the racing lines of the TUM racetrack database [@heilmeier2020] (LGPL-3.0), the qualifying lap times of the TUM f1-timing database (CC BY-NC-SA 3.0) and the DSMA661 reference solutions and experimental data of the NASA Turbulence Modeling Resource [@tmr2dANW] as distributed in the SU2 verification and validation repository [@economon2016].

The complete study is regenerated with the commands given, with run times and versions, in `docs/reproducibility.md`: `python cfd/campaign.py` (the CFD), `python cfd/analyze.py` and `python cfd/figures.py` (the CFD summary, grid convergence, validation and figures), `python -m vdpm.revision.experiments` (the experiments) and `python paper/build.py` (this manuscript). The random seeds are fixed, and every number except the measured run times is reproduced exactly.
