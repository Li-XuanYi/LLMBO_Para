# Protocol and Metric Definitions

## Frozen Task and Algorithms

The fitted parameters are `eps_s_n`, `eps_s_p`, `D_s_n_ref`, `D_s_p_ref`,
`C_th` and `G_th`. Each candidate supplies one parameter vector to all three
rate simulations. Voltage and temperature RMSE define two minimization
objectives. Observations are synthetic DFN responses at 0.5C/1C/2C on
`0,10,...,60` seconds. No 3C condition is included in this campaign.

| Arm | Initialization | Sequential Region guidance |
| --- | --- | --- |
| A00 | Numerical pool | Off |
| A10 | LLM-assisted pool | Off |
| A01 | Numerical pool | Original `lgbo_v2` |
| A11 | LLM-assisted pool | Original `lgbo_v2` |

There are 16 evaluated initialization candidates (48 rate-level DFN calls).
Eight are selected for GP fitting. The cumulative quality archive includes
all evaluated valid screening candidates, including those not selected for
the GP. Fifty subsequent candidate evaluations add 150 DFN calls, for a
common accounted budget of 198. The numeric pool is paired between A00/A01;
the LLM-assisted pool is paired between A10/A11 within a seed.

The Region is the original f1101 implementation, invoked every sequential
round, without the later proposed early-only or extreme-weight gates.
LLM suggestions guide the GP/EI choice through the saved mean-adjustment
mechanism; they do not directly replace measured objectives. See the frozen
source snapshots in the raw release for the implementation used by each run.

## Quality Metrics

| Display name | Saved column | Definition / direction |
| --- | --- | --- |
| Final HV | `HV_at_198_DFN_calls` | Cumulative attained nondominated set at 198 calls; higher is better |
| End-to-End HV-AUC | `HV_AUC_0_198_DFN_calls` | Step-curve integral over calls [0,198], divided by 198; higher is better |
| Post-Init Early10 HV-AUC | `HV_AUC_rounds_0_10` | Mean of post-init H_0,...,H_9, equivalent to calls [48,78] / 30; higher is better |
| Log HV difference | `log10_HV_gap` | Log10 of nonnegative pooled-reference HV gap with floor 1e-12; lower is better |
| IGD / IGD+ | `IGD`, `IGD_plus` | Distance to the common finite empirical nondominated union; lower is better |
| Voltage/temperature RMSE and MAE | `representative_*` | Errors of the same fixed balanced representative, equally averaged over rates; lower is better |
| Best-so-far AUC | `balanced_gain_AUC_0_198_calls` and saved scalar AUC | Saved balanced-gain/scalar definitions; consult analysis JSON before comparing directions |
| Calls to target / hit rate | `targets_per_seed.csv`, `target_summary.csv` | First attainment of frozen quality thresholds; nonattainment is a miss |
| Paired effects / win rate | `paired_comparisons.csv` | Same-seed differences, bootstrap CIs, saved paired permutation tests and Holm adjustment |

The main physical reference is `(0.1 V, 1 K)` = `(100 mV, 1 K)`.
Objectives are scaled by `(0.1 V, 1 K)` and normalized HV is divided by the
corresponding reference rectangle area. The same reference and scales are
used for every arm and iteration. Out-of-reference points contribute no
dominated area. Sensitivity columns are historical secondary analyses,
not additional primary endpoints selected to favor an algorithm.

The empirical IGD reference has nine nondominated points pooled from all
evaluated valid solutions of all 30 seeds and four arms. It includes each
method's own contributions and is not a known true Pareto front. The
original proposal's independently precomputed reference remains a future
option; it was not substituted into this saved campaign.

## AUC Origins

The historical names `Full-Budget HV-AUC` and `Early 10-Round HV-AUC` were
replaced on 2026-11-21 by `End-to-End HV-AUC` and `Post-Init Early10 HV-AUC`.
Values and legacy machine-readable column identifiers are preserved.

`End-to-End` starts before screening, at HV=0. `Post-Init Early10` starts
after all 16 initialization evaluations. These two interval averages must
not be interpreted as a ten-round prefix and fifty-round total with the
same origin. The audit separately recomputes same-origin alternatives;
those obey early-average <= full-average for nondecreasing curves.

Current main figure labels use the revised English names. Historical
interim figures and superseded copies retain their original labels and
are explicitly kept under `process/`.

## Costs and Recovery

Per-method attributed accounting charges a full initialization pool to every
arm using it; physical campaign accounting deduplicates shared pools.
Algorithm requests and actual HTTP sends are separate fields. Supplier
gateway retries do not constitute additional optimization decisions, but
their time and actual sends remain visible in recovery/physical ledgers.

The request timeout was 180 seconds. Recovery permitted up to three total
attempts for transient 502/503/504 gateway errors. Invalid-response stop
handling changed during recovery; source and recovery snapshots preserve
the exact versions. No discarded attempt extends a retained arm's
50 sequential rounds or its fixed quality-comparison budget.

DFN, GP and LLM timings are summed worker component times, not elapsed
coordinator time. Their sum can exceed wall-clock duration under concurrent
execution. Token fields are incomplete where the supplier omitted usage.

## Reproduction Boundaries

`scripts/reproduce_figures.py` regenerates existing figure families offline.
It needs NumPy, Matplotlib and Pillow. It does not require PyBaMM, an API key,
or server access. Output is written to a new directory supplied by the user.

The historical execution and analysis scripts in `scripts/execution/` keep
server locations and pinned-source checks from the original run. A new
campaign requires restoring the raw release to an appropriate workspace,
configuring private credentials outside Git, and reviewing those paths.
Blindly running `run.py` from an arbitrary checkout is not a portable replay.
The source snapshots in the release, rather than the current repository
HEAD, define the scientific implementation used for these archived results.
