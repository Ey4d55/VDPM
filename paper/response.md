---
title: "Response to the reviewer"
subtitle: "Evaluation and Selection of Formula 1 Aerodynamic Setups with a Feasibility-Gated, Circuit-Aware Vehicle Dynamics Performance Metric (VDPM)"
---

We thank the reviewer for a detailed and constructive report. It identified errors in the original manuscript, results that could not be traced to solver data, and a lack of independent evidence for the hypotheses. We have revised the paper substantially in response. The new evidence does not support every claim of the original manuscript, and the revised paper reports these negative results as clearly as the positive ones.

The main changes are as follows.

- The three-dimensional CFD results, the 24.8-million-cell mesh and the CAD figures of the original manuscript could not be traced to solver files, meshes or logs. They have been withdrawn with every number derived from them. They are replaced by a new, fully logged two-dimensional OpenFOAM v2412 k–ω SST study of front- and rear-wing sections: {{n_cfd_cases}} cases, a three-mesh grid-convergence study for lift and drag, and validation against the NASA DSMA661 benchmark, with an additional case that checks the wake resolution.
- Every number in the paper now comes from a logged computation that is archived with the code that produced it. Values that could not be backed by a computation have been removed.
- VDPM is now tested against an independent quasi-steady-state lap-time model with tyre load sensitivity, front/rear aerodynamic balance, load transfer and combined slip. That model is itself checked against measured qualifying lap times on 18 real circuits.
- The study uses {{n_cand}} car-level candidates on the 18 Formula 1 circuits of the TUM racetrack database. The calibration is frozen on nine training circuits before evaluation on nine held-out circuits. The study includes five baselines, an ablation, a sensitivity and uncertainty analysis and run-time measurements.
- The results are mixed. With calibrated weights, the VDPM ranking agrees well with the reference lap times on held-out circuits (H2), but it does not outperform ranking by downforce alone or a point-mass lap simulation. The feasibility gate does not agree with the reference beyond chance (H1 is not supported). The Abstract, Discussion and Conclusion state this.

Below, each comment is quoted in italics and followed by our response and the changes made. Section, table and figure numbers refer to the revised manuscript. The required declarations (part of point 30) will be completed by the authors before resubmission.

# Research positioning and CFD methodology

**Point 1.** *Title: Replace "Optimizing" with "Evaluation and Selection" unless an optimization algorithm is implemented.*

We agree. VDPM ranks predefined setups and optimises nothing. The title is now "Evaluation and Selection of Formula 1 Aerodynamic Setups with a Feasibility-Gated, Circuit-Aware Vehicle Dynamics Performance Metric (VDPM)". The Introduction states explicitly that VDPM evaluates and ranks the setups it is given (Section 1, fourth paragraph).

**Point 2.** *Abstract: Replace the emphasis on the single 30 m/s, 60 m-radius example with results from multiple configurations and circuits. Include the final VDPM ranking performance against independent lap-time references and mention the RaceTwin implementation.*

The abstract has been rewritten. It no longer mentions the single-corner example. It summarises the CFD study and its validation, and reports the held-out ranking performance against the independent reference lap times ({{n_cand}} candidates, nine held-out circuits: mean Kendall τ {{h2_vdpm_tau}}, mean top-1 regret {{h2_vdpm_regret}} s). It also states that VDPM does not outperform the downforce-only ranking or the point-mass lap simulation, that the feasibility hypothesis is not supported (agreement {{h1_agree_lo}}–{{h1_agree_hi}} %, Cohen's κ at most {{h1_kappa_max}}), the run time, and the RaceTwin implementation.

**Point 3.** *Introduction: Explain why VDPM is needed when lap-time simulators already account for drag, downforce and tire-force constraints. Establish a testable advantage.*

The Introduction (Section 1, second and third paragraphs) now acknowledges that QSS and optimal-control lap-time methods are more complete than any closed-form metric. It frames the question VDPM addresses: whether a metric that uses only the inputs available at the start of setup work can rank predefined setups nearly as well as a lap-time model, at a fraction of the cost and input effort. This testable advantage is measured: selection accuracy against the reference model in Sections 6.5–6.6 and run time in Section 6.8. The measurement gives a mixed answer, which the paper reports. VDPM evaluates 100 candidates about {{rt_ratio_pkg}} times faster than the reference model, and its calibrated ranking agrees well with the reference (τ = {{h2_vdpm_tau}}). However, a point-mass lap simulation ranks better (τ = {{h2_pm_tau}}) and still needs only {{rt_pm_s}} s per circuit, so the cost advantage matters little at this scale. The remaining advantage of VDPM is its smaller input requirement and the interpretability of its terms (Section 8.1).

**Point 4.** *Add a dedicated Related Work section covering CFD-based race-car aerodynamics, tire-force models, quasi-steady-state lap simulation and optimal-control methods. Include a comparison table of actual published methods and their limitations.*

A new Section 2 covers CFD of race-car aerodynamics including wings in ground effect and grid-convergence practice (2.1), tyre-force models (2.2), steady-state and quasi-steady-state lap simulation (2.3) and minimum-lap-time optimal control (2.4). Table {{tab_methods}} compares the published methods, their inputs, cost and main limitations with VDPM. The two project documents have been removed from the reference list.

**Point 5.** *Revise H1 and H2. Rejecting infeasible setups under the same equation used to define feasibility is automatic. Test both hypotheses against an independent vehicle model or measured reference.*

We agree that the original H1 was tautological. Both hypotheses are now tested against the independent reference model (Section 3). H1 asks whether the VDPM gate agrees with the reference model on whether each candidate can hold the target apex speeds, measured by agreement and Cohen's κ on held-out circuits. H2 asks whether the VDPM score ranks candidates in the order of the reference lap times, measured by Kendall τ, Spearman ρ, regret and top-5 hit rate on held-out circuits. Results are in Sections 6.4 and 6.5. H2 is supported for rank agreement once the weights are calibrated. H1 is not supported: the gate agrees with the reference no better than chance (Cohen's κ at most {{h1_kappa_max}}), and the paper says so.

**Point 6.** *Replace the planning table with the actual solver name and version, CAD source, vehicle regulation era, hardware, circuit-data sources and numerical input files. "OpenFOAM or ANSYS Fluent" must be resolved.*

Table {{tab_software}} (Section 4) now lists what was actually used: OpenFOAM v2412 (`simpleFoam`, k–ω SST) as the only CFD solver, gmsh {{gmsh_version}}, the analytically generated NACA 4412 and DSMA661 section geometry, the 2017–2021 regulation era, the hardware, the TUM racetrack and timing databases with commit identifiers, the vehicle parameter set, the software versions and the location of every numerical input file in the archive. ANSYS Fluent was not used.

**Point 7.** *Provide genuine CAD exports and a parameter table identifying the front/rear wing angles, ride height and geometry changes for both setups. Link each geometry to its corresponding mesh and aerodynamic force outputs.*

The full-vehicle CAD model of the original Figure 2 cannot be traced to a source file and has been withdrawn (Section 4, last paragraph). The new study is defined by geometry that is fully specified and exported. Each case directory holds the section geometry as a Selig `.dat` file and an STL file, its `case.json` parameter record (section, chord, angle of attack, ground clearance, mesh scale, speed and turbulence settings), the mesh logs and the force histories. The case parameters are listed in Section 5.2.1, and every case is listed with its cells, $y^+$ and forces in `results/cfd/cases.csv`. Setups A and B are now labelled throughout as prescribed coefficient pairs used to illustrate the equations, not as CFD results (Table {{tab_setups}}).

**Point 8.** *Document the completed RANS k–ω SST simulations for each setup: moving ground, wheel rotation, far-field boundaries, inlet speed, turbulence intensity, discretization schemes and convergence criteria. Include actual solver logs and force histories.*

Table {{tab_cfd}} (Section 5.2.1) documents the equations, solver, discretisation schemes, linear solvers, initialisation, inlet speed and turbulence quantities, outlet and far-field boundaries, wall treatment, the moving ground and the convergence criteria. Wheels are not represented in the two-dimensional section study, and the paper says so. The solver logs and force histories of every case are archived, and Figure {{fig_convergence}} shows the residual and lift histories of the DSMA661 fine mesh and three production cases. No case reached the residual targets within the iteration limit. The paper reports this and gives, for every mesh group, the oscillation of lift and drag over the averaging window (Table {{tab_mesh}}). It is below 0.5 % on the medium and fine meshes except for one separated case, the front wing at 12° and $h/c$ = 0.10.

**Point 9.** *Repeat the mesh-refinement study for both setups and for both drag and downforce. Verify the reported 24.8 million cells using mesh logs, report near-wall y+ and quantify discretization uncertainty using the Grid Convergence Index.*

The 24.8 million cells could not be verified from any mesh log and have been withdrawn. The new study has a three-mesh family (refinement ratio √2) for a low-load and a high-load configuration of each wing, four families in total, and for the DSMA661 validation case. Figure {{fig_mesh}} shows a production mesh. The GCI of Celik et al. is computed for both lift (downforce) and drag (Section 6.2, Table {{tab_gci}}, Figure {{fig_gci}}). All ten solution triplets converge monotonically, but seven have an observed order outside the range from 1 to the formal order of 2, for which the GCI with the observed order is not reliable. For these, the conservative estimate of Roache (formal order, safety factor 3) is adopted, and the paper states the rule (Section 5.2.2). The adopted uncertainty of the production mesh is at most {{u_cl_max}} % in lift and {{u_cd_max}} % in drag, for the high-load front wing, and these values set the ranges of the section coefficients in the uncertainty analysis. Cell counts, mesh quality and $y^+$ statistics come from the `checkMesh` and `yPlus` logs of every case (Table {{tab_mesh}}). The cell-averaged $y^+$ is at most 0.58 and the maximum $y^+$ {{yplus_max_all}}.

**Point 10.** *Validate the aerodynamic predictions against wind-tunnel data, a published benchmark or an independently verified CFD dataset.*

The CFD set-up is validated against the DSMA661 near-wake benchmark (2DANW) of the NASA Turbulence Modeling Resource. Forces are compared with the independently verified CFL3D and FUN3D k–ω SST solutions, surface pressure with the same solutions, and wake velocity profiles with the experiment of Nakayama and with CFL3D (Section 6.2, Figure {{fig_validation}}). On the fine mesh, the drag agrees with CFL3D and FUN3D within 1 % ($C_d$ = {{val_cd_fine}} against {{val_cd_cfl3d}} and {{val_cd_fun3d}}), and the surface pressure agrees closely. The lift is {{val_dcl_cfl3d}}–{{val_dcl_fun3d}} % higher than the references, and the near-wake velocity deficit is too shallow on the production meshes. The paper reports both and discusses their possible causes (Table {{tab_validation}}). The paper no longer claims CFD-based optimisation.

# Mathematical formulation and numerical consistency

**Point 11.** *Define the exact equations for the normalized drag, grip and mass penalties, including their units before normalization, scaling bounds and preferred directions. Provide a worked example.*

Section 5.1.2 defines the three raw quantities with their units and preferred directions: drag exposure $D$ (N, lower is better, Eq. 4), grip capacity $G$ (N, higher is better, Eq. 5) and grip ratio $R$ (dimensionless, higher is better, Eq. 6). Section 5.1.3 defines the ratio-to-best penalties (Eq. 7), which lie in $[0, 1)$ and are zero for the best eligible setup. Section 5.1.5 is a worked example that reproduces, step by step, the scores 0.0889 and 0.0611 displayed by RaceTwin for Circuit C (Table {{tab_racetwin}}).

**Point 12.** *Derive or calibrate the weights from measurable circuit characteristics. Freeze the weight-calibration procedure before testing on unseen circuits.*

The weights are now a function of a measurable circuit property, the straight fraction $s$ (Eq. 9). Their parameters are calibrated on nine training circuits by a grid search that cannot see the test circuits, then frozen (Section 5.6). The held-out results and the leave-one-circuit-out cross-validation are in Section 6.5. The calibration selected $\theta_0$ = {{theta0}}, $\theta_1$ = {{theta1}} and $w_M$ = {{wm_cal}}, which shifts weight from drag to grip. On the held-out circuits this gives τ = {{h2_vdpm_tau}}, against {{h2_def_tau}} for the original weights. Cross-validation gives τ = {{loo_tau}} ± {{loo_tau_sd}}.

**Point 13.** *Remove the mass penalty or justify its inclusion with configurations having different masses.*

We agree and have removed the mass penalty (Section 5.1.3). Every candidate in the study has the same mass, so the term could not affect any ranking. The third term is now the grip-margin penalty.

**Point 14.** *Extend or benchmark the constant-friction model (μ = 1.50) against a load-sensitive tire model with front/rear aerodynamic balance and combined braking/cornering. Otherwise, restrict claims.*

VDPM keeps its constant friction coefficient by design, and it is now benchmarked against a reference model with load-sensitive tyres, front/rear aerodynamic balance, load transfer and a friction ellipse for combined braking and cornering (Section 5.5). The effective friction coefficient is calibrated on the training circuits (Section 5.6, Figure {{fig_mu}}). The comparison shows the limit of the constant-friction model clearly. The friction coefficient implied by the reference model falls with apex speed, from {{mu_max}} to {{mu_min}}, because of tyre load sensitivity, so a constant value is too optimistic at fast corners and too pessimistic at slow ones. This is the main reason the feasibility gate disagrees with the reference (Section 6.4). The claims are restricted accordingly in Sections 8 and 9.

**Point 15.** *Specify segment-level force demand, circuit-level score aggregation, the minimum grip margin, tie handling and what happens when every setup fails. Include pseudocode.*

Section 5.1 now specifies the corner force demand and grip (Eqs. 1–2), the circuit-level aggregation (Eqs. 4–6), the binding corner and minimum margin (Eq. 6), the gate, the penalties and the score (Eqs. 7–9), tie handling ("1224" competition ranking within $10^{-12}$), the cases of a single eligible setup and of identical quantities, and the behaviour when every setup fails: no ranking is returned, and every setup is reported with its binding corner and deficit. Algorithm 1 is the pseudocode of the ranking procedure. The Python and TypeScript implementations follow it and agree on all 29,080 values of the cross-implementation test set (Section 7.3).

**Point 16.** *Identify whether Circuits A–C are constructed scenarios or measured tracks. Provide sources; include segment-level curvature and speed data. Where available, test documented Monza, Silverstone and Monaco track profiles.*

Circuits A–C are constructed scenarios, and Section 5.4 now says so. Their illustrative elevation profiles have been withdrawn. They are used only for the RaceTwin demonstration (Section 7). The held-out study uses the 18 measured Formula 1 racing lines of the TUM racetrack database, including Monza and Silverstone, with segment-level curvature, radii, lengths and speeds archived for every circuit (Section 5.4, Figure {{fig_tracks}}). Monaco is not part of the database and could not be tested. Measured lap times come from the TUM f1-timing database.

**Point 17.** *Reconcile Setup A's stated downforce coefficient of 2.50 with its wing-angle curves, which peak around 1.5–1.7. Merge the overlapping figures and regenerate pressure contours and streamlines from actual solver data.*

The wing-angle curves of the original Figures 3 and 6 could not be traced to solver data. They are withdrawn with the pressure contours and streamlines of those figures (Section 6.1). They are replaced by the section coefficients of the logged CFD study (Figure {{fig_aeromap}}) and by pressure-coefficient and streamline plots generated from the solved OpenFOAM fields (Figure {{fig_fields}}). The overlapping figures have been merged. The composed car-level candidates span $C_{DF}$ = {{cdf_min}}–{{cdf_max}} on $A$ = 1.5 m², a range that lies between Setup A ($C_{DF}$ = 2.50) and Setup B (3.50). Setups A and B remain prescribed coefficient pairs that illustrate the equations, and the paper labels them as such.

**Point 18.** *State the speed for every force result. Reconcile all values using the same reference area and coefficient convention.*

Every force is now given with its speed (Table {{tab_forces}}). The 2.41 and 3.31 kN drag values of the original Figures 3 and 6 are the Table {{tab_setups}} coefficients at 57.26 m/s, the original Table 2's 0.6615 and 0.9096 kN are at 30 m/s, and the original Figure 4 used 70 m/s. With the reference area of 1.5 m² and the coefficient convention of Eq. (1), all values are consistent (Section 6.1, Figure {{fig_op}}).

**Point 19.** *Recalculate the reported forces of 6.91 and 10.29 kN. Also verify the cornering speeds and turning radii at explicitly stated operating points.*

The reviewer is correct: for 800 kg, 1.65 g and 2.46 g require 12.95 kN and 19.31 kN. Section 6.1 corrects these values and states the operating point of every result. It gives the maximum lateral accelerations at 30 m/s (1.895 g and 2.053 g), shows that the cornering speeds printed in the original Figure 7 are the grip limit on radii of 118.6 m and 113.5 m rather than 150 m, and gives the grip-limited speeds at 60 m and 46 m and the critical radii.

**Point 20.** *Reconcile Figure 8's margins of 63% and 92% with Table 2's 23.9% and 34.3%. The plotted acceleration reserves of 0.65 g and 1.45 g also do not correspond to 2.36 and 4.78 kN.*

The margins at 30 m/s and 60 m are 23.9 % and 34.3 %, as in the original Table 2. The 63 % and 92 % of the original Figure 8 do not follow from the inputs at any stated operating point and are withdrawn. The force reserves are 2.873 kN and 4.113 kN, or 0.366 g and 0.524 g. The printed pairs were inconsistent, as the reviewer notes (Section 6.1).

# Experimental evidence and publication readiness

**Point 21.** *Regenerate the feasibility curves. At fixed radius, constant friction and constant downforce coefficient, the normalized grip margin decreases with increasing speed. Compute maximum cornering speed from the coupled speed-dependent force balance and state any model limits.*

We agree. The grip ratio $R = \mu r (g/v^2 + k/m)$ decreases monotonically with speed. Figure {{fig_curves}} regenerates the curves from Eqs. (1)–(3), and its panel (c) shows the decrease at $r$ = 150 m. The maximum cornering speed follows in closed form from the coupled force balance (Eq. 3), and the model limit is stated: beyond the critical radius $r^* = m/(\mu k)$ the simplified model sets no grip-limited speed (Sections 5.1.1 and 6.1).

**Point 22.** *Add a case in which the feasibility gate actually changes the decision. Also test both-feasible and neither-feasible cases.*

Table {{tab_gate}} adds the three cases at 30 m/s. At 60 m both setups are feasible. At 46 m the demand is 15.65 kN, Setup A fails by −4.98 % and Setup B passes with +2.94 %, so the gate removes the low-drag setup. At 40 m neither setup is feasible, and VDPM returns no ranking but reports both deficits. On the real circuits, the gate's effect on the decision is quantified in Section 6.5. There the gate does not change the selection for speed factors up to 0.98 and rejects every candidate at higher targets, a result the paper reports as a failure of the gate (Sections 6.4 and 8.1).

**Point 23.** *Expand beyond two configurations by varying wing angles and ride heights systematically. Evaluate the resulting aerodynamic maps over multiple speeds and corner radii; report drag, downforce, VDPM score and feasibility for every candidate under common conditions.*

The study now covers {{n_cand}} configurations: five front-wing angles × four front-wing heights × five rear-wing angles, composed from the CFD section map (Section 5.3, Figure {{fig_aeromap}}). They are evaluated on 18 real circuits, which together span a wide range of corner speeds and radii, at five corner-speed targets. For every candidate, `results/revision/candidates_common_conditions.csv` reports drag, downforce, margin and feasibility over a common grid of speeds and radii, and `results/revision/candidate_scores.csv` reports the VDPM score, feasibility and reference lap time on every circuit. Table {{tab_coverage}} summarises these results.

**Point 24.** *Compare VDPM with drag-only, downforce-only, downforce-to-drag ratio, ungated weighted scoring and a quasi-steady-state lap-time method using identical candidates and track data. Report selection accuracy, rank agreement, infeasible selections and execution time.*

Section 6.5 compares VDPM with all five on identical candidates and circuits: drag-only, downforce-only, efficiency ($C_{DF}/C_D$), ungated VDPM and a point-mass QSS lap simulation. VDPM with the original, uncalibrated weights is added as a sixth comparison. Rank agreement, regret, top-5 hit rate and infeasible selections are reported in Table {{tab_h2}} and Figures {{fig_h2}} and {{fig_gated}}, and execution time in Section 6.8. The point-mass lap simulation is the best method (τ = {{h2_pm_tau}}, regret {{h2_pm_regret}} s), and downforce-only ranking has a slightly lower regret than VDPM ({{h2_df_regret}} s against {{h2_vdpm_regret}} s). Drag-only ranking is inversely related to lap time (τ = {{h2_drag_tau}}). The paper reports that VDPM does not outperform these simple alternatives and discusses why (Sections 6.5 and 8.1). VDPM evaluates 100 candidates in {{rt_vdpm_ms}} ms, the point-mass model in {{rt_pm_s}} s and the reference in {{rt_ref_s}} s.

**Point 25.** *Use held-out circuit/configuration combinations and independent measured or validated simulated lap times. Report Spearman or Kendall rank agreement and lap-time regret.*

The calibration is frozen on nine training circuits, and all reported performance is on the nine held-out circuits. Leave-one-circuit-out cross-validation over all 18 circuits is added (Section 6.5). The reference lap times come from the independent QSS model, whose accuracy against measured 2018 qualifying laps is a mean absolute error of {{plaus_mae}} % with Pearson r = {{plaus_r}} (Section 6.3). Kendall τ, Spearman ρ and top-1 regret, defined as the reviewer suggests, are reported. On the held-out circuits, the calibrated VDPM gives τ = {{h2_vdpm_tau}}, ρ = {{h2_vdpm_rho}} and a mean regret of {{h2_vdpm_regret}} s; the reference lap times of the candidates span {{spread_min}}–{{spread_max}} s on a circuit.

**Point 26.** *Test VDPM without the feasibility gate, without circuit-dependent weights and without the grip penalty.*

Section 6.6 reports the ablation on the held-out circuits: without the gate, without circuit-dependent weights, without the grip term, and additionally without the margin term and without the drag term. Each variant is recalibrated on the training circuits. The grip term is essential: without it τ falls to −0.445 and the result equals drag-only ranking. Circuit-dependent weights reduce the regret from 0.033 s to 0.020 s. The drag term adds rank agreement but not selection accuracy, and the margin term has no measurable effect. The gate does not change the ungated ranking by construction, and its effect on the decision is reported with the gated results.

**Point 27.** *Quantify how variations in friction, mass, aerodynamic coefficients, speed, radius and weights affect the selected setup. Use justified input ranges, report rank reversals and feasibility uncertainty, especially near zero grip margin.*

Section 6.7 perturbs friction, mass, air density, the section coefficients (by their adopted grid uncertainty), the finite-span constants, segment speeds, corner radii and the weight offset, over ranges justified in Section 5.6. It reports one-at-a-time results and a Monte Carlo study of {{mc_n}} samples. Outputs are the held-out τ and regret, the share of circuits that keep the nominal selection, the rank correlation with the nominal ranking (rank reversals) and the share of gate verdicts that flip, both overall and for candidates within 5 % of zero margin. The ranking is robust: over the Monte Carlo samples, the held-out τ stays at {{mc_test_kendall_tau}} ({{mc_test_kendall_tau_p05}}–{{mc_test_kendall_tau_p95}}) and the rank correlation with the nominal ranking at {{mc_rank_tau_vs_nominal}}. The selected setup is less stable: only {{mc_same_pick_rate}} % of circuits keep their selection on average, because several candidates are within hundredths of a second of each other. Near zero margin the gate is fragile. At $\lambda$ = 1 every test candidate lies within 5 % of zero margin, and a 3 % error in target speed or a 5 % error in radius flips every verdict.

**Point 28.** *Repeat all three circuit scenarios with identical vehicle and aerodynamic inputs.*

Section 7.2 repeats all three scenarios with one input set, whose hash is recorded on every output row. With identical inputs, Setup A ranks first on Circuits A and B and Setup B on Circuit C (Table {{tab_racetwin}}, Figure {{fig_racetwin}}). The earlier screenshots were audited. The selection of Setup B on Circuit A in the original screenshot was caused by changing Setup A's coefficients to 0.94 and 1.55, not by circuit geometry.

**Point 29.** *Publish the versioned Python/TypeScript code, input files and test outputs supporting the reported 400 corner evaluations, 72 rankings and 29,080 compared values. Report runtime and edge-case tests; implementation agreement is not physical validation.*

The code, the golden test set, the outputs of both test suites, the run-time records and a manifest with commit, versions and seed are archived (Section 10). Section 7.3 reports the 400 corner evaluations, 72 rankings and 29,080 compared values (maximum difference zero), the edge-case tests and the run times (Table {{tab_runtime_rt}}). It states explicitly that implementation agreement is not physical validation. The physical evidence is in Section 6.

**Point 30.** *Move CFD setup and geometry figures into Methodology and quantitative figures into Results. Replace instructions for future experiments with completed procedures, shorten repetitive panel descriptions, discuss failures and limitations, and revise the conclusion around validated findings. Add data/code availability and required declarations.*

The paper has been restructured. Methods (Section 5) hold the CFD set-up, mesh and geometry, and Results (Section 6) hold every quantitative figure. All planned experiments have been carried out and are reported as completed procedures. Figure captions have been shortened. The Discussion (Section 8) covers the failures, including the unsupported feasibility hypothesis, and the limitations. The Conclusion (Section 9) is limited to findings supported by the results. A data and code availability statement has been added (Section 10). The required declarations will be completed by the authors before resubmission.
