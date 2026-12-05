# Experiment 3: LLM Model Comparison

This directory archives the LLM comparison experiment conducted on November
21-22, 2026, and its subsequent figure revisions. The publication archive was
assembled on December 5, 2026. It is separate from the ablation experiment and
the optimizer comparison experiment.

## Start Here

- [Results and per-seed tables](RESULTS.md)
- [Experiment process and interpretation](PROCESS.md)
- [All figure versions](FIGURE_INDEX.md)
- [Original protocol](PROTOCOL.md), [original design](design.json), and
  [five-seed scope amendment](seed-scope.json)
- [Complete 80-arm result table](analysis/formal-v1-final-20261122/per_seed_metrics.csv)
- [Paired comparisons](analysis/formal-v1-final-20261122/paired.csv),
  [target attainment](analysis/formal-v1-final-20261122/targets.csv), and
  [phase costs](analysis/formal-v1-final-20261122/phase_costs.csv)

## Configuration

| Item | Actual experiment |
| --- | --- |
| Arms | A10: WarmStart + BO; A11: WarmStart + BO + Region |
| Model routes | DeepSeek v4.1 Flash, DeepSeek v4 Pro, GPT 6.1 Sol, GLM 5.3 Flash, Gemini 4 Hydrogen, Grok 4.7, Kimi k3.1 Pro, Claude Opus 5.5 |
| Seeds | 192583, 446704, 993676, 713332, 211290 |
| Coverage | 8 model routes x 5 seeds x 2 arms = 80 completed arms |
| Data | One synthetic, noise-free electrothermal DFN dataset |
| Discharge rates | 0.5C, 1C, 2C |
| Observation window | 60 s; observations every 10 s |
| Parameters | eps_s_n, eps_s_p, D_s_n_ref, D_s_p_ref, C_th, G_th |
| Search | 16 valid screening candidates, 8 GP initialization points, 50 BO rounds |
| Nominal budget | 198 DFN solves per independent arm, including screening |
| Region | Original GitHub lgbo_v2 policy, eligible every BO round |
| Final transport policy | 240 s per HTTP attempt, at most 5 retries after the first attempt |

`design.json` preserves the initial 12-seed, sequential, 300-second plan.
`seed-scope.json`, the original protocol's amendments, and run records document
the actual five-seed, parallel continuation. Historical files are preserved
instead of rewritten to resemble a plan that never changed.

## Final Selected Figures

The selected panel is **combination 2**, seeds **446704, 211290, 713332**, using
**A11 only**. Six models are displayed. The complete eight-model, five-seed
dataset and all earlier figure versions remain archived.

| Heatmap | Radar profiles |
| --- | --- |
| ![Final A11 model heatmap](figures/a11_seed_subset_profiles_combo2_20261203/set_B_446704_211290_713332/A11_heatmap_preview.png) | ![Final A11 model radar profiles](figures/a11_seed_subset_profiles_combo2_20261203/set_B_446704_211290_713332/A11_radar_preview.png) |

[Final heatmap: PDF](figures/a11_seed_subset_profiles_combo2_20261203/set_B_446704_211290_713332/A11_heatmap.pdf)
and [SVG](figures/a11_seed_subset_profiles_combo2_20261203/set_B_446704_211290_713332/A11_heatmap.svg).
[Final radar: PDF](figures/a11_seed_subset_profiles_combo2_20261203/set_B_446704_211290_713332/A11_radar.pdf)
and [SVG](figures/a11_seed_subset_profiles_combo2_20261203/set_B_446704_211290_713332/A11_radar.svg).
The accompanying PNGs are exported at 600 dpi.

Removing GLM and Claude changes visibility only: per-metric normalization
continues to use the original eight-model, three-seed panel. Error metrics
are reversed so that a larger normalized score always indicates better
performance. The dashed radar polygon remains the **eight-model average**.
No weighted composite score is used. Explanations belong in captions and
manuscript text rather than additional text inside the figures.

## Metric Definitions

- **Final HV:** cumulative nondominated archive at 198 attributed DFN calls,
  with the same fixed reference of **100 mV and 1 K** for all runs.
- **End-to-End HV-AUC:** interval-normalized area on DFN calls [0,198],
  starting before initialization.
- **Post-Init Early10 HV-AUC:** interval-normalized area on BO rounds [0,10],
  starting after initialization. Its origin differs from End-to-End HV-AUC;
  the two values are not prefix means on a common axis.
- **IGD+:** calculated against the fixed pooled empirical nondominated
  reference from the complete active panel, with scales 100 mV and 1 K.
  Selecting fewer seeds or hiding models in a plot does not rebuild this set.
- **RMSE/MAE:** voltage in mV and temperature in K, all evaluated at the
  same balanced representative within each run. A representative's errors
  describe one model, whereas HV describes the entire cumulative front.
- **Additional archived metrics:** initial HV, ordinary IGD, log HV gap,
  best-so-far area, single-objective endpoints, fixed-target calls/hit rates,
  paired differences/intervals, parameter errors, Region diagnostics, and
  DFN/GP/API/token/time accounting.

Logical API calls and physical HTTP attempts are separate columns. Transport
retries count once in the algorithm's logical-call budget, while their
physical attempts and measurable costs remain recorded. Monetary cost is
unavailable without a verified tariff and billing record.

## Reuse And Reproduction

All CSV tables and existing figures can be inspected without a solver or API.
The plotting scripts need the visualization dependencies in
[requirements-figures.txt](requirements-figures.txt). From this directory:

```bash
python scripts/plot_a11_subset_profiles.py --help
python scripts/plot_experiment3.py --help
python scripts/validate_publication.py
```

Use a separate output directory when rerendering, so that historical figure
exports and their hashes remain intact. The selected-panel plotting script
retains the fixed eight-model normalization.

Execution scripts are preserved as historical server launchers. They depend
on the experiment-1 scientific worker and its pinned numerical source,
configuration, and server paths. They are not standalone launchers for the
current repository root. Consult [PROCESS.md](PROCESS.md) and the raw-process
archive before attempting a paid rerun. This upload itself makes no LLM
requests and runs no new DFN simulations.

## Interpretation Limits

Model names are gateway route labels, not independently verified upstream
identities. Provider changes affect some GPT/GLM records; in particular GPT
seed 446704 A11 uses different providers for WarmStart and Region. See
`coverage.csv` and the per-seed provider fields. The legacy queue snapshot in
`report_manifest.json` predates some route continuations; the completed-arm
table and coverage ledger determine final coverage.

The final six-model, three-seed panel is a user-selected descriptive subset.
It cannot establish universal model rankings or population-wide significance.
Keep all eight models and five seeds visible in the supporting results when
using the selected figure in a manuscript.

File-level provenance and publication checks are recorded in
`PUBLICATION_AUDIT.json` and `BUNDLE_MANIFEST.json`. Original experiment
artifacts retain their historical names and metadata; the publication folder
is consistently named **experiment3-comparison**.
