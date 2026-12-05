# Experiment 1: Ablation Study

This archive contains the four-arm ablation study of LLM-assisted initialization
and Region guidance for electrothermal battery parameter identification. It is
**Experiment 1**, separate from the algorithm comparison experiment.

## Start Here

- [Experiment summary and interpretation](docs/EXPERIMENT_SUMMARY.md)
- [Protocol, metric definitions and costs](docs/PROTOCOL_AND_METRICS.md)
- [Figure gallery and file index](docs/FIGURES.md)
- [Data provenance and known discrepancies](docs/PROVENANCE.md)
- [Full raw-data release and checksums](archives/README.md)

## Two Explicit Data Scopes

| Scope | Source | Contents | Interpretation |
| --- | --- | --- | --- |
| Original 30 paired seeds | Saved solver and optimizer records | 120 arm runs, trajectories, final metrics, targets, paired inference and costs | Complete campaign evidence |
| Selected 12 seeds | User-supplied Word tables | 384 supplied numbers, descriptive summaries and five figure families | A retrospective, Word-authoritative presentation; separate from raw-data inference |

The Word document remains authoritative for its selected-seed figures, as
requested. A prior audit found 102 of its 384 cells assigned to different
method columns than the retained raw records. Both sources and the audit are
preserved, without overwriting either. See [provenance](docs/PROVENANCE.md)
before using the selected tables as evidence of a particular algorithm's result.

## Main Setup

| Item | Setting |
| --- | --- |
| Arms | BO; WarmStart + BO; BO + Region; WarmStart + BO + Region |
| Observations | One fixed, noise-free synthetic DFN dataset |
| Fitted rates | 0.5C, 1C, 2C |
| Observation window | 60 s, sampled every 10 s |
| Unknowns | Four electrochemical and two thermal parameters |
| Replicates | 30 paired optimization seeds |
| Search budget | 16 evaluated initialization candidates, followed by 50 sequential rounds |
| Common comparison budget | 198 rate-level DFN calls per arm, including initialization screening |
| Region | Original GitHub f1101 `lgbo_v2`; requested every sequential round |
| Main HV reference | Voltage RMSE 100 mV and temperature RMSE 1 K |

## Files

```text
experiment1-ablation/
  config/                    Frozen campaign settings and selected-seed order
  inputs/                    Word source for the selected 12-seed figures
  data/original-30-seeds/     Complete analysis tables and saved analysis JSON
  data/selected-12-seeds/     Word-extracted values, summaries and paired differences
  figures/original-30-seeds/  Twelve figure families, color/PDF/grayscale, contact sheet
  figures/selected-12-seeds/  Five figure families, PNG/TIFF/PDF/SVG, combined PDF and QA
  scripts/                   Original execution/analysis scripts and offline plotting entry point
  process/                   Plan, recovery history, interim outputs, label revision and organization
  audits/                    HV, AUC, repeated-point and Word/raw consistency checks
  provenance/                File inventories, source hashes and export manifests
  archives/                  Release asset descriptions and checksum lists
  docs/                      Summary, metric definitions, provenance and figure index
```

The full raw tree is distributed as a GitHub Release asset to keep the Git
repository manageable. It includes candidate responses, run histories,
simulation outputs, source snapshots, attempts, and recovery records.
Private credentials and runtime caches are excluded from the public export.

## Reproduce Figures Offline

Use an existing Python environment with NumPy, Matplotlib and Pillow:

```bash
python scripts/reproduce_figures.py --output-dir reproduced-figures
```

This reads saved analysis JSON and the archived Word document. It does not
launch DFN simulations or contact an LLM service. Archived execution scripts
retain their original server path assumptions; see the protocol document
before attempting a new campaign.

The main conclusion supported by the complete campaign is faster early
progress from initialization. The additional benefit of Region beyond
WarmStart is not statistically established by these 30 seeds. Fitting a
short synthetic response window does not establish unique parameter recovery
or transfer to measured cells.
