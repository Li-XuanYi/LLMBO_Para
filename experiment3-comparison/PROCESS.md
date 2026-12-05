# Execution Process And Archive Notes

## Recorded Changes

1. **November 21, 2026:** formal execution was authorized for eight model
   routes, A10 and A11. Catalog/minimal-chat checks and an offline software
   fixture preceded live execution. The original plan contained 12 seeds,
   sequential model scheduling, and a 300-second attempt deadline.
2. **During execution:** scheduling expanded to concurrent model routes,
   while each route continued one seed at a time. Completed phases were
   retained during provider changes and continuations. The request deadline
   was reduced to 240 seconds; transient failures could receive up to five
   retries after the initial attempt. Logical calls and physical attempts
   were accounted separately.
3. **November 22, 2026:** the user reduced the active panel to the first
   five seeds in the frozen order: 192583, 446704, 993676, 713332, 211290.
   All 80 active model/seed/arm slots have completed records. Jobs started
   outside that panel, old Kimi-route attempts, and interrupted phases are
   retained in the cost ledgers rather than treated as additional active
   performance results.
4. **November 22 onward:** the complete analysis and 20 figure families
   were produced, covering optimization, fitting, targets, Region behavior,
   paired comparisons, resources, and each seed.
5. **December 3, 2026:** two A11-only three-seed panels were drawn. Set A
   uses 993676/211290/713332; set B uses 446704/211290/713332. Each has a
   heatmap and radar figure. The user selected set B and requested hiding
   GLM and Claude. The final revision keeps the original eight-model
   normalization and eight-model mean reference, preserving the remaining
   radar profiles. All rendered versions that remain locally available
   are included.
6. **December 5, 2026:** this publication copy was assembled as
   `experiment3-comparison`, with data/figure hashes, summary tables,
   publication checks, and process documentation.

## Scientific Configuration

The benchmark fits voltage and temperature responses jointly across 0.5C,
1C and 2C, using the same 60-second observation window. Its six fitted
parameters are two solid volume fractions, two solid diffusion coefficients,
thermal capacitance and thermal conductance. The two minimized objectives
are voltage RMSE and temperature RMSE. Initialization is shared only within
the same model-route/seed A10-A11 pair; each independently compared arm is
attributed the full screening cost. The Region policy is the original
GitHub lgbo_v2 policy, not the later exploratory early-only/extreme-weight
gating proposal.

The final CSV contains 80 arms with 198 attributed DFN solves each. This
attributed total double-counts the intentionally shared initialization when
compared with the physical campaign ledger. The original final manifest
records completed-phase physical charges of 13,920 DFN solves and 2,257 HTTP
attempts. It separately records archived-phase, excluded-seed, and
superseded-route charges. These categories should not be summed without
checking overlap in `phase_costs.csv` and `excluded_seed_costs.csv`.

## What The Figures Support

The selected set-B means show Kimi with the largest Final HV and the lowest
IGD+, voltage RMSE and temperature RMSE among the six displayed routes.
Grok provides the largest initialization HV; Gemini gives the largest
Post-Init Early10 HV-AUC. DeepSeek Flash starts less favorably on this
subset but reaches the second-largest Final HV and second-smallest IGD+.
Thus initialization quality, early search progress, final front quality,
and representative-model precision do not necessarily rank models alike.
These observations apply to this selected panel and benchmark.

The all-five-seed tables remain the appropriate source for reporting the
full experiment. An A11-only figure compares backend sensitivity of the
complete framework; it does not itself isolate the benefit of Region.
The archived A10/A11 paired tables address that separate question.

## Provider And Statistical Qualifications

The requested model identifier, returned identifier, supplier, and retry
history should remain separate. Provider compatibility work included
request-format/DNS adaptations, approved alias labels, route replacements,
and a Kimi-route change to `kimi-k3.1-pro`. A gateway label alone does not
verify an upstream model's identity or reasoning settings.

GPT seed 446704 A11 combines WarmStart from `vsllm.cc` with Region from
`ai.xiaowumin.top`; GLM also has a mixed-provider seed. The report's paired
tests exclude mixed-provider arms and stratify by actual provider. A pooled
descriptive mean can still be displayed with this qualification, but must
not be presented as a controlled single-provider model effect.

The five seeds were drawn from an earlier selected panel; the final three
were selected after inspecting results. Bootstrap intervals in historical
tables do not remove this selection limitation. Ordinary IGD/IGD+ use an
empirical union front rather than a known true Pareto front. Token coverage
and observed latency vary with supplier reporting and parallel scheduling.

## Archive Structure And Reproducibility

- `analysis/`: frozen performance, coverage, targets, paired tests, and
  cost/attempt tables.
- `figures/`: original complete report, two eight-model subset versions,
  and final six-model set B, including vector/raster formats and QA previews.
- `scripts/`: preserved execution, transport, analysis and plotting code;
  `validate_publication.py` adds offline publication checks and tables.
- `preflight/`: original catalog and minimal-chat compatibility evidence.
- `provenance/`: publication export records and available raw-process archive.

Historical source paths and queue snapshots are evidence of the original
server layout; changing their spelling would not make the launchers
portable. Restoring an execution environment requires the pinned scientific
source, experiment-1 worker support, configuration hashes, and raw directory
layout. The current repository may have evolved since that numerical
snapshot. Plotting the frozen tables needs neither a credential nor a
simulation run.

The publication export excludes bytecode/cache and credential files.
Sensitive fields, if present in raw records, are redacted only in the export;
the manifest identifies changed files and retains original content hashes.
The export does not alter completed experiments or replace their results.
