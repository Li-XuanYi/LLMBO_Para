# Method version and editorial decisions

Prepared December 4, 2026. This record is separate from the manuscript.

## Authoritative method and implementation

- Repository: `Li-XuanYi/LLMBO_Para`; the remote master queried during preparation was `5f34851723b3d789df9ee20dd0b1ac8fcbd393ca`.
- Local reading snapshot: `LLMBO_Para_latest_20261111/`.
- Current methodological text: `docs/Method.md`, specifically **F.2, LGBO Regional Mean Tilt**, including the LGBO-v2 context extension. The old F.1 correlation heuristic is historical.
- Scientific code used by the completed formal experiments: `restored_experiments/runs/f1101/s872104-A00/20261101T055556Z_8d2778e12d1d_bfe03b33/source/`.
- Formal external controller: `server_setup_20261118/formal20261120/common.py`; the existing protocol freezes 107 scientific source files from the f1101 implementation.
- The frozen worker explicitly sets `pareto_quality_gated_spacefill_v3` and `lgbo_v2`. This later experiment setting takes precedence over the earlier generic initialization description in Method.md.
- Relevant unchanged code copies and their SHA-256 checks are in `method_snapshot/`; `source_comparison.json` records whether the frozen files match the local reading snapshot. It does not assert that unexamined files or all controller logic are identical.
- Excluded methodological source: root-level `LLMBO_Battery_Parameter_Identification_Method_v0_2(1).md`. Its voltage-only/per-rate surrogate and parameter-subset ideas are not the current method.

### Interpreting the source-comparison hashes

The six-file comparison retains exact byte hashes, so a difference in that JSON is not automatically a scientific-method change. A textual comparison with end-of-line differences ignored found:

- The factorial worker and LGBO-v2 regional prompt are byte-identical.
- `electrothermal_lgbo.py`, `mo_optimizer.py`, and `scalarization.py` differ only in line-ending encoding.
- In `electrothermal_llm.py`, the reading snapshot imports centralized warm-start default/allowed-rule constants and renames a local `v2_steps` variable to `coverage_steps`. The frozen function's default rule was `pareto_maximin_v1`; the current function uses the imported default. Crucially, the frozen formal worker explicitly passes `pareto_quality_gated_spacefill_v3`, so neither implicit default defines the selected formal runs.

The manuscript follows the explicit worker setting and its implemented v3 selection procedure. This comparison covers the six named files; it is not a claim that every file in the two source trees is identical.

## What the paper describes

1. Six shared unknowns in a coupled DFN/lumped-thermal model, with separate mean per-rate voltage and temperature RMSE objectives.
2. Complete physical LLM proposals, domain screening, 16 complete pool evaluations, and an eight-point quality-gated/diverse initial GP design. Bounded recorded numerical completion is allowed when LLM proposals do not fill the pool. All evaluation attempts remain in the cost record.
3. A changing voltage/temperature weighting, augmented Tchebycheff scalarization, re-scalarization of the numerical history, and one standardized six-dimensional GP per round.
4. An LLM request using parameter meanings, actual history, signed residuals, Pareto information, and the current weighted bottleneck. The output is one normalized rectangle and confidence, or abstention.
5. Thirty-two Sobol anchors in the suggested rectangle, physical filtering, uniform retained-anchor weights, and a signed Gaussian exponential tilt of the acquisition mean. The covariance, base GP labels, and observed incumbent remain unchanged. EI is maximized over the full global/local candidate pool.
6. Complete coupled simulations update true objective pairs and the next round's context. Failed simulations retain their costs and do not receive fabricated fitting labels.

The method has **no** trust multiplier, annealing, twelve-round cutoff, extreme-weight skip, positive-correlation clipping, or ordinary-EI competition gate. A valid rectangle does not restrict optimization to its interior. Feedback updates the context rather than a separate guidance-strength variable. Confidence is an LLM control value, not an empirically calibrated probability.

## Limited corrections to accepted prose

| Previous wording or setting | Current wording / reason |
|---|---|
| Four rates including 3C | Three formal fitting rates, 0.5C/1C/2C; 3C was excluded by the user's later instruction. |
| Simulation feedback regulates trust/guidance strength | Simulation feedback updates the next contextual request; LGBO-v2 uses confidence and regional posterior variance. |
| Correlation-based downward adjustment | Signed posterior-covariance tilt; negative covariance increases the acquisition mean. |
| Pareto rank plus diversity only | The frozen worker uses the later quality-gated maximin rule. |
| Experimental observations without qualification | Same-model, noise-free synthetic observations in the completed formal comparisons. |
| Generic temperature measurement | Volume-averaged lumped cell temperature; no unsupported claim of measured surface-temperature validation. |
| Validation claims planned before runs were completed | Claims limited to the existing selected results; competitive performance rather than universal superiority. |
| Generative optimization as a completed numerical baseline | GPIM remains literature context; the actual selected comparison lists ten recorded optimizers. |

The accepted Introduction and Section 2 are copied unchanged to `accepted_drafts/` so these necessary corrections can be compared with the prior versions. The abstract follows the user's required sequence, and Section 2 remains a model/problem description rather than a separate Related Work section.

## Scientific claim boundaries

The central contribution is a task-specific integration of physical context and multiobjective numerical identification. DFN, lumped thermal modeling, GP regression, EI, ParEGO, and the LGBO tilt are acknowledged antecedents. The paper does not claim their invention, first-ever LLM-assisted battery identification, new convergence guarantees, unique parameter recovery, or experimental-cell validation.

In the selected ablation results the full method is not best on every metric. The selected optimizer table likewise has competitors with lower voltage error and IGD+. LLM comparisons show metric-dependent profiles rather than a single overall winner. The abstract reports these metric-specific distinctions and identifies the selected comparison cohorts without implying statistical significance.

## Experimental record policy

The three named conversations were paginated and read, including the earliest repository/method discussion, the final user choices, and the final result reports. This project exports only the scientific summaries and selected artifacts, not raw conversations or request logs. No credentials are copied deliberately, and no new experimental records are generated.

Word-authoritative experiment 1, the selected three-seed experiment-2 table, the selected four-seed experiment-2 curves, and the three-seed A11 combination-2 LLM figures remain distinct. Historical five-seed replications, gated-Region development, window studies, and rate studies have separate provenance and are not merged into the formal averages.

## Formatting and unfinished author metadata

The authors are Tao Kuang, Xuanyi Li, and Bingchuan Wang in that order. No affiliations, correspondence details, or funding statements have been invented. References remain in Markdown with invisible source placement markers, as requested. The current PDF contains only the agreed writing scope: abstract and Sections 1--3.

The installed Elsevier `elsarticle` class now uses the `final,5p,twocolumn` layout, following the user's request to match the supplied papers' compact double-column appearance. The centered title and author block leads into an unruled single-column abstract and keyword list; the introduction then continues in the two-column body. Equations are aligned for the column width. Table 1 is column-width. Proposed Method is organized into four subsections: a concise overall framework, decomposition-based multiobjective BO, LLM-informed warm start, and weight-conditioned regional guidance. The three method components are described separately, following the organization of the supplied LLMBO-MO paper. Algorithm 1 has 12 numbered steps in one column, and Figure 1 shows the warm start and three-component optimization loop without internal experiment-version labels. The current draft has seven pages; the former 17-page single-column PDF is retained under `tmp/previous_single_column/`.

The live Energy author guide could not be fully retrieved during preparation, so exact current journal-specific supplementary submission requirements remain to be rechecked. The double-column revision is an author-requested reading layout and does not imply publisher production or complete submission compliance.
