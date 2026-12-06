# Experiment inventory for the forthcoming Section 4

Current-manuscript update, December 5, 2026: the latest user request supersedes the earlier three-/four-case optimizer views below. The six-method table, final-HV distribution, and convergence curves now all use the complete 12-run cohort. The Word-derived 12-pair ablation and previously fixed three-run LLM cohort are unchanged. The radar omits only Warm-start HV. See `section4_result_lock.json` for exact current cohorts and `sections/04_author_checks.md` for the unresolved Word/raw mapping issue. Entries below preserve historical decisions; they do not override this update.

Prepared on 2026-12-04. This document records existing decisions and results. It does not authorize a new run, additional seed selection, or replacement of the user-selected panels.

## 1. Sources and decision order

The following conversations were paginated and read through their experimental plans and final result decisions:

| Study | Conversation ID | Paper-facing authority |
|---|---|---|
| Experiment 1: component ablation and preliminary substudies | `01a143d7-692f-75f1-bdad-1cb18801441f` | The user's final instruction makes the supplied Word tables the highest-priority result source. |
| Experiment 2: optimizer comparison | `01a1f8d0-9d89-7032-b62e-ee0da907ab72` | Three-seed table and the later four-seed, six-method convergence figures are separate selected views. |
| Experiment 3: LLM comparison | `01a1fdcf-23b9-7312-8d34-0438bfcdde07` | A11, combination 2, with Claude and GLM omitted from display but the original normalization retained. |

The source-to-copy SHA-256 manifest is `file_manifest.json`. The copied files are unchanged. Conversations may contain credentials; none are reproduced in this project.

## 2. Common physical and numerical task

The formal comparison is optimization on one fixed, noise-free, same-model synthetic DFN dataset. It is not an experimental-cell validation, a multi-cell study, or a parameter-recovery identifiability test.

| Item | Recorded setting |
|---|---|
| Forward model | DFN with lumped thermal model, PyBaMM 25.10.2, Chen2020 base parameterization |
| Fitting conditions | 0.5C, 1C, 2C; currents 2.5 A, 5 A, 10 A |
| Observation window | 60 s; observation grid 0, 10, ..., 60 s |
| Voltage and temperature outputs | Terminal voltage and volume-averaged cell temperature |
| Thermal configuration | Shared cooling boundary; initial temperature 300.15 K |
| Synthetic reference vector | [0.5, 0.5, 1e-13, 2e-13, 40, 0.1], in the manuscript parameter order |
| Reference temperature | 298.15 K |
| Diffusion activation energies | Negative 22000 J/mol; positive 29000 J/mol; fixed synthetic settings |
| Fixed cell volume / cooling area | 2e-5 m3 / 0.005 m2 |
| Negative / positive electrolyte volume fraction | 0.25 / 0.335 |
| Mesh | x_n, x_s, x_p, r_n, r_p: 8 points each |
| Solver tolerances | rtol = 1e-6; atol = 1e-6; dt_max = 60 s; one thread |

The configuration's provenance labels for the six-parameter bounds, modified thermal quantities, and diffusion activation energies are `synthetic_fixture_only`. They must not be described as measured material constants. The temperature fitting target is not the PyBaMM `surface temperature` option, which is configured as ambient. Three-C observations are excluded from the formal protocol.

| Parameter | Bounds | Search transform |
|---|---|---|
| Negative active-material fraction | [0.30, 0.70] | linear |
| Positive active-material fraction | [0.30, 0.65] | linear |
| Negative reference diffusivity | [1e-15, 1e-12] m2/s | log10 |
| Positive reference diffusivity | [1e-15, 1e-12] m2/s | log10 |
| Effective cell heat capacity | [20, 80] J/K | log10 |
| Cooling conductance | [0.02, 0.30] W/K | log10 |

### BO and cost controls

- Six-dimensional ARD Matern-5/2 GP; one GP fitted to standardized current scalar targets per round.
- Fixed objective scales 0.1 V and 1 K; ideal point (0, 0); augmentation 0.05.
- Weight blocks use (0.8, 0.2), (0.2, 0.8), (0.5, 0.5), permuted with the run seed.
- Screening pool: 16 complete candidate pairs; initial GP design: 8 selected points. The frozen worker explicitly selects `pareto_quality_gated_spacefill_v3`.
- Sequential search: 50 candidate evaluations; global Sobol pool 512, up to 8 local points with radius 0.2 in normalized coordinates.
- Nominal formal budget: 16 x 3 + 50 x 3 = 198 rate-level DFN calls. Selected initialization records are imported without simulating them again. All 16 screening records remain in the external evaluation archive.
- A screening failure or extra completion attempt must remain in actual cost records; the nominal formula must not silently erase failed attempts.
- Regional guidance: `lgbo_v2`, queried every round in Region-enabled arms; 32 Sobol anchors; signed exponential mean tilt; unchanged covariance; EI over the full feasible pool.
- LLM initialization permits bounded proposal requests and recorded Sobol completion when needed. Transport retries and logical LLM requests are different counts; report actual HTTP attempts, latency, and tokens only when present in the source logs.

## 3. Experiment 1: component ablation

### Formal paired design

| Arm | Initial proposals | Sequential regional advice | Display name |
|---|---|---|---|
| A00 | Numerical Sobol | Off | BO |
| A10 | LLM | Off | WarmStart + BO |
| A01 | Numerical Sobol | On | BO + Region |
| A11 | LLM | On | Full framework |

The numeric pool is shared by A00/A01 within a seed; the LLM pool is shared by A10/A11. Both pools use the same 16-to-8 selection rule. The factorial comparison is therefore paired by seed and initial plan, rather than four unrelated optimizer runs.

**Final chosen seeds, in Word order:**
`192583, 446704, 993676, 713332, 211290, 644353, 853734, 845958, 245821, 328096, 711237, 673607`.

**Result authority:** `exp1/authoritative_results.docx`, SHA-256 `789301c50677b493fa8c11486b54b0dbce34ae4bb7ad94926ad091e74bc466b6`. The Word contains 12 seed tables and 384 numerical entries. `authoritative_word_extraction.json` preserves its text and tables; `source_values.csv` is the figure source. The user explicitly chose this Word over raw remapping.

| Metric: selected-seed mean | BO | WarmStart + BO | BO + Region | Full framework |
|---|---:|---:|---:|---:|
| Final HV | 0.961344 | 0.976345 | 0.970250 | 0.981413 |
| End-to-End HV-AUC | 0.880943 | 0.924419 | 0.891451 | 0.923056 |
| Post-Init Early10 HV-AUC | 0.884994 | 0.929307 | 0.888589 | 0.929824 |
| IGD+ | 0.037953 | 0.018587 | 0.024737 | 0.011253 |
| Voltage RMSE, mV | 4.3813 | 2.7965 | 2.3480 | 2.4729 |
| Temperature RMSE, K | 0.0405025 | 0.0220158 | 0.0364508 | 0.0134975 |

The full method has the largest final HV and smallest IGD+ and temperature RMSE in this chosen set. WarmStart + BO has a slightly higher End-to-End HV-AUC; BO + Region has a lower voltage RMSE. Do not state that A11 wins every metric.

### Preliminary substudies: retain their distinct settings

| Substudy | Existing arrangement | Interpretation and use |
|---|---|---|
| Original GitHub reproduction | Seeds 872104, 195447, 221402, 513225, 162634 | Historical reproduction; separate from the final Word seed set. |
| Window-length study | 60, 300, 600 s; seed 872104; four arms | Uses a modified gated Region policy; preliminary sensitivity evidence, not an unchanged LGBO-v2 replication. |
| Rate-combination study | 0.5C + 1C versus 0.5C + 1C + 2C; seed 872104; 60 s; four arms | Uses the original GitHub Region policy; do not conflate with the modified-window pilot. |
| Region mechanism / context / transport pilots | Existing request-format, provider, prompt, and gating checks in the ablation conversation | Engineering and exploratory diagnostics; not extra independent formal seeds. |
| Cancelled 2C-only / incomplete reports | Cancelled in the conversation | Excluded from paper results. |

The 30-seed raw campaign exists as provenance; it does not replace the user-selected Word. No new seeds or result subsets have been selected for this draft.

### Copied preliminary evidence and its use

All paths in this subsection are relative to `evidence/`. These records explain how the final protocol was developed; they are not additional replications of the formal study.

| Substudy | Copied records | Design and reporting boundary |
|---|---|---|
| Historical overview | `pilots/historical_overview_20261116.md` | Index of the original reproduction, subsequent diagnostics, and their limitations. Use the later individual reports for updated results. |
| Original five-seed reproduction | `pilots/original_five_seed/` | Seeds 872104, 195447, 221402, 513225, 162634; two batches using the same seeds, not ten independent seeds. The original task used 0.5C/1C and 60 s, with voltage observations at 0/30/60 s and temperature observations at 0/20/60 s. Summary, per-seed, trajectory, and Region-diagnostic CSVs are retained. |
| Gated-Region pilot | `pilots/gated_region/` | Seeds 872104, 195447, 221402; 0.5C/1C/2C, 600 s; A10 versus a modified A11. Regional advice was enabled only through round 12 and when the largest objective weight was below 0.85. This policy is not the final every-round LGBO-v2 rule. |
| Sensitivity diagnostics | `pilots/sensitivity/morris_summary.csv` and `jacobian_summary.csv` | Existing four-trajectory Morris/local-Jacobian analysis, 159 DFN calls, no LLM requests. It compares 60/300/600 s prefixes. Local evidence and different sample counts do not establish global identifiability. |
| Window-length pilot | `pilots/window_length/` | Seed 872104; four arms, 0.5C/1C, windows of 60/300/600 s; modified gated Region. Retained records include training metrics, common-600-s metrics, recovery estimates, trajectories, representative solutions, and verification. Evaluation over 600 s is extrapolation for the two shorter fits but remains fitting for the 600-s run, so it is not a common independent validation set. |
| Rate-combination pilot | `pilots/rate_combination/` | Seed 872104; 60 s and 50 rounds; 0.5C+1C versus 0.5C+1C+2C; four arms using the original every-round LGBO-v2 rule. The final November 19 report combines five completed old runs and three continuation runs with mixed providers. It must not be merged with the modified gated-Region window pilot. |
| Context and implementation probes | `pilots/diagnostics/` | Fixed-state prompt/context tests, stopped development runs, parameter-recovery audit, and post-hoc HV-reference checks. These are exploratory records rather than additional formal seeds. |

The original reproduction figures are in `figures/pilots/original_five_seed/`, outside the selected final figure directory. The copied reports and CSVs allow later supplementary analysis without running new simulations.

The following observations should be retained when deciding which pilot results belong in Section 4 or supplementary material:

- The conditioned thermal Jacobian's smallest singular values were 129.626012, 856.923652, and 2473.944755 for the 60/300/600-s diagnostics. Their increase is a local result that also depends on the added samples and chosen scaling; it is not proof of unique recovery.
- Longer fitting windows did not uniformly improve every metric or arm. The window pilot uses a different regional policy and cannot alone establish the performance of the formal method at longer horizons.
- In the rate pilot, all 66 candidate pairs per arm were valid. The two-rate full method had voltage RMSE 1.173866 mV, temperature RMSE 0.008530 K, and HV 0.985952703; the three-rate full method had 2.761870 mV, 0.028689 K, and 0.976975305 on its own fitting task. These task-specific aggregates must not be compared as though their objective functions were identical. The separately copied common-0.5C/1C metrics do not show uniform improvement from adding 2C. No held-out 2C evaluation of the two-rate fitted parameters was supplied.
- `prompt_wording.md` records eight fixed states with no changed next candidate after the wording change. `contrast_context.md` records three states where both context versions selected the ordinary-BO candidate. `region_diagnosis.md` contains three additional state probes without stable regional benefit. These small diagnostics do not negate or establish a general performance claim.
- `stopped_development.md` records completed 20-round four-arm runs for seed 314159 and an interrupted seed 271828 at rounds 13/14. This is not a completed two-seed comparison.
- `parameter_recovery_audit.md` records at least one parameter error above 20% in each of 20 short-window representative solutions. Accurate response fitting must therefore be distinguished from accurate recovery of all six parameters.
- `reference_sensitivity.md` evaluates 49 post-hoc HV reference settings. These are sensitivity calculations on existing results, not 49 optimization experiments or extra independent observations.

### Provenance issue to preserve, not conceal

The existing audit found **102 of 384 Word entries differ from the corresponding raw-arm mappings**. The user was informed and chose the Word as authoritative. The paper project preserves that decision. Do not manufacture missing trajectories from the Word, combine Word values with incompatible raw confidence intervals, or silently substitute the 30-seed results. Original audit location: `outputs/ablation_audit_20261121/`, especially `核查结论.md` and `word_vs_raw_differences.csv`. Copies are retained under `exp1/provenance_audit/`.

## 4. Experiment 2: optimizer comparison

The existing final archive contains 10 methods x 12 paired seeds. The numerical methods are BO, NSGA-II, SMPSO, GDE3, MOEA/D, qLogEHVI (q = 1), JES-LB, STAGE-BO, and MOBO-OSD; A11 is the full proposed framework. LMABO and LGBO were discussed in the conversation but were not final numerical baseline rows.

### Chosen table

- Seeds: **993676, 446704, 245821**. Seed 328096 was explicitly removed from this table.
- Exact table: `exp2/three_seed_table/三种子方法对比均值表.md`.
- Report mean +/- sample standard deviation, n = 3.
- A11: final HV 0.9877 +/- 0.0044; End-to-End HV-AUC 0.9572 +/- 0.0115; IGD+ 0.0101 +/- 0.0028; voltage RMSE 2.640 +/- 0.351 mV; temperature RMSE 0.00631 +/- 0.00106 K.
- In this subset A11 has the highest HV and HV-AUC and lowest temperature RMSE. MOBO-OSD has the lowest voltage RMSE and IGD+. Do not claim universal superiority.

### Chosen convergence figures

- Seeds: **245821, 446704, 673607, 993676**. These are four seeds, not the three-seed table.
- Displayed methods: LLMBO, BO, STAGE-BO, qLogEHVI, MOBO-OSD, JES-LB.
- Exact final folder: `outputs/experiment2_comparison_20261122/server_convergence_20261204/screened_4seed_convergence_20261204/`.
- Chosen views: `cumulative_hv_screened4_core6` and `one_minus_hv_screened4_core6`; copied PDF/PNG files are in `figures/selected_results/exp2/`.
- Horizontal axis: 48--198 cumulative DFN calls. Shading: mean +/- SEM. The second view uses a logarithmic axis for 1 - HV.
- The four seeds were screened using initialization gain and final performance; the panel is an illustrative set of selected cases. Selection is outcome-dependent even though its code is reproducible. It must not be presented as an unbiased average or a new significance test.
- `1 - HV` is a complement of the fixed normalized hypervolume, not a proven distance to a known true Pareto front.
- The source README contains historical selection wording; the qualifications in this inventory govern its interpretation in the paper.

The full 12-seed file is copied for traceability as `exp2/all12_per_seed_results.csv`. It is not substituted for the chosen panels. The full archive uses reused BO/A11 entries from their declared sources; its A11 aggregation differs from the Word-authoritative experiment 1. Preserve this provenance distinction and do not force the numbers to match.

## 5. Experiment 3: comparison of LLM routes

The campaign included eight routes, five seeds, and arms A10/A11 (80 runs). The final selected paper view is narrower:

- **Arm:** A11 only.
- **Combination 2 seeds:** **446704, 211290, 713332**.
- **Display order:** `kimi-k3.1-pro`, `gemini-4-hydrogen`, `grok-4.7`, `deepseek-v4-pro`, `gpt-6.1-sol`, `deepseek-v4.1-flash`.
- These strings are the logged provider route identifiers; they are not independently verified official model-release names.
- Omit Claude and GLM from display. Keep the original eight-route min-max normalization and the original eight-route mean radar profile. The remaining 36 normalized metric values are unchanged.
- Do not add an overall score or an overall model ranking.
- Exact tables: `exp3/source_rows_A11.csv` and `exp3/metric_summary.csv`.
- Exact figures: `figures/selected_results/exp3/A11_heatmap.pdf` and `A11_radar.pdf`; editable SVGs and previews are retained.
- The GPT route for seed 446704 used different gateway providers during warm start and Region. Retain this disclosure when interpreting its profile.

Metrics are initial HV, Post-Init Early10 HV-AUC, final HV at 198 DFN calls, IGD+, and representative-solution voltage and temperature RMSE. Original reference sets and representative-point choices are retained, not recomputed after hiding models.

Descriptive differences in the chosen cases: Grok has the highest initial HV (0.93207); Gemini has the highest early AUC (0.94594); Kimi has the highest final HV (0.977166) and the lowest IGD+ (0.011609), voltage RMSE (2.42485 mV), and temperature RMSE (0.0160816 K). These profiles do not support a universal ranking across tasks or model families.

## 6. Metric definitions and reporting boundaries

1. HV uses the source fixed reference corresponding to 100 mV and 1 K. Larger values are preferred. It concerns the non-dominated evaluation archive, not necessarily one parameter vector.
2. End-to-End HV-AUC integrates cumulative DFN calls **0--198**, including initialization screening, and divides by the interval length.
3. Post-Init Early10 HV-AUC integrates **BO rounds 0--10**, equivalently **calls 48--78** for the formal three-rate protocol. It has a different origin from the end-to-end metric; a larger Early10 value than full AUC is not a contradiction.
4. IGD+ is relative to the source empirical non-dominated reference set. It is not error to an analytically known true Pareto front. Preserve each study's original reference set.
5. RMSE/MAE refer to the source recorded representative solution, not independently selected single-objective minima from different parameter vectors. Voltage reporting units are mV; temperature errors are in K.
6. Selected-seed means, SD/SEM, bootstrap intervals, and visual rankings are descriptive. No new p-values or significance claims are introduced here.
7. Simulation-count efficiency and total wall time are distinct. LLM overhead cannot be inferred from a DFN-budget curve.

## 7. Section 4 reporting record

### 4.1. Experimental setup

The manuscript reports the noise-free same-model synthetic data, 0.5C/1C/2C rates, 60 s window, six bounds, numerical solver settings, nominal 198 rate-level DFN calls, LLM route/request limits, metrics, and representative-point rule. It does not include a separate software-version/environment table. Preliminary window checks showed that the ranking depended on the evaluation horizon: the 600 s setting had lower errors under the common-horizon comparison, while shorter windows were competitive for some within-window fits. The 60 s setting is therefore described as a short-observation benchmark, not the best-performing horizon. The rate-combination pilot did not show a uniform improvement on both common 0.5C/1C response errors when 2C was added; three rates are retained to test one shared vector across a wider load range. BO uses eight of the 16 screened points for GP training; the other methods use 16 initial observations. Cohort sizes are reported with their corresponding comparisons rather than in the common setup.

### 4.2. Comparison with multiobjective optimizers

The manuscript presents six methods only. Table 3 summarizes the 12 completed runs per method, and Figure 3 combines the full 12-run End-to-End HV-AUC distribution with the mean cumulative-HV trajectory and SEM from the same 12 runs. The earlier four-case outcome-selected curve and the three-seed, ten-method table are not used. The result discussion distinguishes cumulative performance from final HV and representative-response errors.

### 4.3. Ablation study

The four arms are BO, WarmStart + BO, BO + Region, and the full framework. Table 4 and Figure 4 use the 12 runs in the author-selected Word summary and report four core metrics. The 102/384 raw-to-Word entry mismatch remains documented in the author checks; no ablation trajectory or interval is reconstructed from the incompatible raw-arm mapping. The discussion reports metric-specific component roles without claiming that the full method leads every measure.

### 4.4. Comparison of different LLMs

The results use the selected A11, three-run-per-route panel, six displayed logged routes, the fixed original eight-route normalization, and the mixed-provider GPT disclosure. The heatmap retains raw metric means and is discussed by optimization stage and response metric; no aggregate backend score is introduced.

## 8. Author checks before submission

- Resolve the 102/384 Word-to-raw ablation column discrepancy before making raw-history, paired-trajectory, or stronger mechanism claims.
- Recover and report exact hyperparameters and software versions for all external comparison methods; the paper draft currently has only the archived principal settings for the model-based methods.
- Confirm the original LLM generation controls (e.g., temperature/top-p) and execution host hardware if these are required for reproducibility; these values were not present in the reviewed run records.
- Retain the scope statement: one noise-free, same-model synthetic dataset, a 60 s window, and no physical-cell or unique-parameter-recovery validation.
