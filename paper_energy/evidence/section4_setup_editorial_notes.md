# Section 4 revision and evidence record

Updated December 5, 2026. This record supersedes earlier mixed-cohort layout notes.

## Current manuscript

- Sections 4.1--4.4 were rewritten with shared physical settings and metric definitions, baseline-selection rationale, stage-specific convergence analysis, component-level ablation interpretation, and LLM fitting/request-overhead comparisons.
- The six-method final-HV distribution panel uses all 12 paired records. Per the latest author instruction, the table reports the previously specified three-run subset (993676, 446704, 245821), while the cumulative-HV panel uses the previously selected four-run trajectory subset (245821, 446704, 673607, 993676). Captions and prose distinguish these cohorts; no subset mean is presented as a 12-run result. The plotted trajectories are checked against their raw per-run endpoints and frozen four-run summary.
- The ablation retains the author-specified Word-derived source_values.csv for all 12 pairs. No incompatible raw ablation trajectories were added.
- The six-backend comparison retains the previously specified three-run cohort. Both normalized figures preserve the original eight-backend scale. Only the initial/warm-start HV radar axis was removed; the remaining five dimensions are unchanged.
- LLM request-overhead statistics use these same model/run records, not a larger or different cohort. selected_cost_summary.csv records means, token-coverage counts, selection changes, and elapsed request time. A single-column table reports seconds per logical call and HTTP attempts per run.
- Neither the laboratory photograph nor an environment-version table appears in the paper.

## Sources

Physical and numerical settings: frozen f1101 worker, method snapshot, and formal protocol.
External baselines: baseline_smoke_20261121/validated_acquisitions.py, extended-validation.md, stage/README.md, and osd/README.md.
Comparison endpoints: evidence/exp2/comparison-final.csv, filtered only to the six named methods, with all 12 runs per method.
Comparison trajectories: outputs/experiment2_comparison_20261122/server_convergence_20261204/combined_12seed_convergence/raw_hv_trajectories_12seeds.csv.
Ablation: evidence/exp1/source_values.csv, as requested.
LLM results/costs: evidence/exp3/metric_summary.csv and source_rows_A11.csv for the previously fixed cohort.

## Open scientific issues

The existing Word/raw audit identifies 102 discrepant ablation entries and method-column reassignment across eight seeds. The supplied Word has been preserved, not repaired or silently replaced. The Section 4.3 interpretations remain provisional until the method mapping is confirmed; the corresponding raw full-framework statistics differ from the Word-based statistics. See sections/04_author_checks.md.

The seed-generation protocol produced a pseudorandom 30-seed master list using master seed 20261120. The twelve displayed comparison/ablation seeds belong to it. There is no evidence that precisely twelve seeds were generated or that this twelve-run subset was independently prespecified; neither is claimed.

The initial GP design size differs between the BO arms (eight selected observations) and the external MOBO baselines (all sixteen numerical observations), despite the equal simulation allowance. Shared initialization pools are fully charged to each applicable method.

LLM timings include service and retry overhead. Token coverage is incomplete; no monetary-cost or model-intelligence ranking is inferred. No new optimizations, samples, solver runs, or model requests were made during manuscript editing.
