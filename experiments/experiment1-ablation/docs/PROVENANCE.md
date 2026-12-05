# Provenance and Known Discrepancies

## Original Campaign

The complete analysis comes from the completed 30-seed server campaign at
`/home/wang/kitty/LLMBO_Para/experiments/01_ablation/raw/formal-30seed-60s-3rate-20261120`.
The server's earlier `runs/` location was retained as a compatibility link.
The full server tree, including saved discarded attempts and scientific
source snapshots, is exported in the release. A local two-seed stopped
snapshot is not represented as a complete 30-seed raw dataset.

The analysis tables and plots in `data/original-30-seeds/` and
`figures/original-30-seeds/` retain the raw arm identities. The primary
analysis uses every prespecified completed seed, without outcome-based seed
replacement. Some historical filenames and column identifiers predate the
AUC display-name revision.

## Word-Authoritative Selected Scope

The user supplied and prioritized `消融实验结果.docx`. Its renamed copy is
archived as `inputs/ablation_results.docx` with SHA256:

```text
789301c50677b493fa8c11486b54b0dbce34ae4bb7ad94926ad091e74bc466b6
```

The original before the two AUC label changes had SHA256:

```text
d127c4d0443506bc3b1e1fdf131d85be9eb9903b83d8f4ddbe696f0ecd8015d4
```

The 12 seed order and all 384 metric values are unchanged. The plotting
script reads only the Word tables for these five figure families. Selected
Word summaries contain no per-round trajectories; convergence and target
plots are therefore derived from the original raw records and labeled as
the complete 30-seed scope.

## Method-Column Discrepancy

The independent audit found 102 of the Word's 384 printed cells differ from
the retained raw result beyond rounding. Each discrepancy matches another
method for the same seed and metric. Eight selected seeds are affected:
211290, 245821, 328096, 644353, 711237, 713332, 845958 and 853734.
The audit does not establish how the differences entered the document.

The Word, raw results, figures and discrepancy table are all preserved in
separate locations. No raw algorithm is relabeled to match the Word, and
no Word value is silently replaced. Selected Word results are a preserved
presentation source, not a validated substitute for raw arm assignments.

## Repeated Points and AUC Checks

The frozen optimizer uses global `Sobol6(1)` candidates across runs.
Initialization and local proposals vary with run seed; the global candidate
sequence does not. Identical evaluation IDs can therefore result from
independent evaluations of the same global candidate. The optimizer cache
is per instance. Shared initial pools within the paired design are explicit.

The audit verified candidate files, saved-event hashes and cache/call fields
for the 48 selected arm runs. All 120 cumulative HV trajectories were
recomputed with the same reference and scales. They are nondecreasing and
agree with the stored values within 1e-12. See `audits/` for the detailed
checks and same-origin AUC alternatives.

## Public Export Rules

Preparing this archive does not change source experiment files. The public
copy excludes credentials, private keys, environment/cache directories and
nested archival bundles. Literal credential patterns in text are redacted
and listed by file in the export manifest. Numerical metric data and
scientific source are preserved. Historical nested bundles are represented
by a separately sanitized process archive rather than publishing unchecked
original compressed files.

`provenance/local-source-manifest.json` maps the checked-in files to their
local source names and hashes. Server release manifests map every exported
member to its size and SHA256. `provenance/publication-manifest.json` records
the final checked-in inventory. Release downloads have independent SHA256
checksums in `archives/`.
