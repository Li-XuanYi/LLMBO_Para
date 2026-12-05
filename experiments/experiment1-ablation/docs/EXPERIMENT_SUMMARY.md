# Experiment Summary

## Question and Scope

The study separates the effects of LLM-assisted initialization (WarmStart)
and LLM Region suggestions in a four-arm, paired-seed design. It identifies
six parameters from voltage and temperature responses at 0.5C, 1C and 2C.
Every optimization replicate uses the same synthetic observations, the same
60-second window and the same numerical budget.

This publication package records existing results. No new optimization,
simulation, or LLM request was performed while preparing the archive.

## Execution and Recovery

1. The original proposal dated 2026-11-06 defined a broader research plan.
   Only the completed four-arm ablation is reported here; planned comparison,
   identifiability and validation studies are not implied to be complete.
2. The formal campaign began on 2026-11-20 with 30 paired optimization seeds,
   excluding the five pilot seeds. Seeds were fixed by the campaign generator
   before outcomes were analyzed.
3. Supplier outages caused stopped attempts. The original stop rule was
   subsequently relaxed to seed-isolated handling, a threshold of ten invalid
   responses, and up to three total HTTP attempts for transient gateway errors.
   Preserved attempts and recovery costs remain in the archive.
4. All 30 four-arm groups completed on 2026-11-21. Retained optimization
   budgets were unchanged by restarts; discarded work is accounted separately.
5. The user selected 12 seeds and supplied a Word result table. The Word was
   retained as the numerical authority for that separate figure set. AUC
   display names were revised on 2026-11-21 without changing its 384 values.
6. The archive was organized and published as `experiment1-ablation` on
   2026-12-05. All current and historical figure variants are indexed.

The files in `process/` and the release raw archive provide the detailed
execution and recovery record, rather than only a final table.

## Complete 30-Seed Results

Mean +/- sample standard deviation. HV and AUC are dimensionless; voltage
RMSE is in mV and temperature RMSE in K. These values come from the retained
raw records, not from the selected Word table.

| Method | Final HV | End-to-End HV-AUC | Voltage RMSE | Temperature RMSE |
| --- | ---: | ---: | ---: | ---: |
| BO | 0.967456 +/- 0.010854 | 0.889323 +/- 0.017166 | 3.535814 +/- 1.274006 | 0.033578 +/- 0.015876 |
| WarmStart + BO | 0.971586 +/- 0.011273 | 0.918570 +/- 0.021756 | 2.828316 +/- 1.415851 | 0.025106 +/- 0.012219 |
| BO + Region | 0.969443 +/- 0.010500 | 0.891490 +/- 0.017684 | 2.749478 +/- 1.239007 | 0.034688 +/- 0.014739 |
| Full framework | 0.972235 +/- 0.011572 | 0.919246 +/- 0.021825 | 2.998551 +/- 1.358318 | 0.026767 +/- 0.013289 |

All secondary outcomes, MAE, IGD/IGD+, target attainment, parameter recovery
and per-rate errors are retained in `data/original-30-seeds/`. Per-seed
metrics are in `per_seed_metrics.csv`; they are not replaced by the mean table.

## Paired Evidence

| Contrast | Mean Final-HV difference | 95% paired CI | Mean End-to-End AUC difference | 95% paired CI |
| --- | ---: | --- | ---: | --- |
| Full - BO | 0.004779 | [-0.000887, 0.010658] | 0.029923 | [0.021011, 0.039249] |
| Full - WarmStart + BO | 0.000649 | [-0.003430, 0.004877] | 0.000675 | [-0.002289, 0.003637] |
| Full - BO + Region | 0.002792 | [-0.002899, 0.008385] | 0.027756 | [0.018450, 0.037309] |

The AUC contrasts against BO and BO + Region remain significant after the
saved six-test Holm correction (adjusted p approximately 0.000060 and
0.000150). The AUC contrast against WarmStart + BO does not, and all three
Final-HV intervals contain zero. The complete dataset therefore supports
an initialization-driven efficiency improvement; it does not establish a
consistent incremental Region benefit over WarmStart alone.

## Selected 12-Seed Word Presentation

The selected Word table reports a Full-framework Final HV of
0.981413 +/- 0.006533 and IGD+ of 0.011253 +/- 0.004016. These are descriptive
summaries of the supplied Word numbers. They must not be substituted into the
complete 30-seed inference or presented as verified raw method assignments.

The selection was retrospective. Furthermore, a preserved audit found
102/384 Word cells matching a different arm within the same seed and metric
in the raw records. The user's instruction to preserve the Word is honored:
its values and method labels remain unchanged, its own plots are separate,
and the discrepancy is documented. See `docs/PROVENANCE.md` and
`audits/word_vs_raw_differences.csv`.

## Interpretation of Earlier Questions

- Repeated representative RMSEs can arise because every run uses the same
  deterministic global Sobol candidate sequence. Verified candidate records
  show actual sequential evaluations; repeated evaluation IDs alone do not
  demonstrate cross-run cache leakage.
- Final HV evaluates the entire cumulative attained Pareto set. RMSE/MAE
  evaluate one prespecified balanced representative. A better representative
  need not imply a better covered frontier.
- Post-Init Early10 HV-AUC excludes initialization, whereas End-to-End HV-AUC
  includes it. Their averaging intervals have different origins. A larger
  early value does not imply a decreasing cumulative HV trajectory.
- All 120 trajectories were recomputed and found nondecreasing, with stored
  and recomputed HV agreeing within 1e-12.

## Resource Accounting and Limits

Retained, deduplicated execution uses 20,880 rate-level DFN solves and 3,031
algorithm-level LLM requests. Recovery adds 940 DFN calls and 278 HTTP sends,
giving 21,820 DFN calls and 3,309 HTTP sends in the recorded campaign.
Usage is present in 3,171 responses, totaling 52,354,829 known tokens; missing
usage is not treated as zero. Monetary cost is not asserted without a
validated tariff. Active coordinator time is about 9.41 hours across saved
attempts; the last recovery segment alone is not the campaign duration.

The results concern one noise-free synthetic dataset and a short observation
window. Diffusivity recovery remains weak in some runs despite accurate
response fits. Claims about measured batteries, generalization, longer
windows, or globally identifiable parameters require separate evidence.
