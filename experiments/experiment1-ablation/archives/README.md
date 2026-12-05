# Full Raw Data and Historical Process

Download the data assets from the
[Experiment 1 ablation release](https://github.com/Li-XuanYi/LLMBO_Para/releases/tag/experiment1-ablation-20261205).
The numerical tables and all figure variants are also directly browsable
in this repository under `experiments/experiment1-ablation/`.

| Release asset | Contents | Files | Compressed bytes |
| --- | --- | ---: | ---: |
| `experiment1-ablation-raw-20261205.tar.gz` | Complete 30-seed server raw tree: histories, solver outputs, source snapshots, saved attempts and recovery records | 125226 | 816675608 |
| `experiment1-ablation-metadata-v2-20261205.tar.gz` | Canonical server config, inputs, analysis, figures, provenance and execution scripts; symbolic links dereferenced | 128 | 21067305 |
| `experiment1-ablation-historical-process-20261205.tar.gz` | Sanitized snapshots of first stop, recovery-v1 stop and two-seed interim state | 38663 | 246886516 |

Each archive has a companion `.manifest.json` with a SHA256 for every
exported member, archive hashes, original source names, excluded paths and
credential-redaction records. The historical process archive consolidates
three saved compressed bundles; it is not a second set of final results.
Never treat interim seed counts or figures as the completed campaign.

The unversioned first metadata export was superseded by `metadata-v2`, which
stores ordinary files for the canonical configuration links. Only v2 is
published. Original experiment files on the server were not modified.

## Verify

Archive SHA256 values are recorded in `SHA256SUMS.txt`. For example:

```bash
sha256sum -c SHA256SUMS.txt
```

On PowerShell:

```powershell
Get-FileHash -Algorithm SHA256 .\experiment1-ablation-raw-20261205.tar.gz
```

`server-export-verification.json` records full tar-member hash checks for
the two server exports before upload. GitHub asset digests are checked
after upload as a separate verification of the transfer.

## Extract

```bash
tar -xzf experiment1-ablation-raw-20261205.tar.gz
tar -xzf experiment1-ablation-metadata-v2-20261205.tar.gz
tar -xzf experiment1-ablation-historical-process-20261205.tar.gz
```

The archives use separate prefixes (`experiment1-ablation-raw/`,
`server-metadata/`, `historical-process/`) and can be extracted together.
They contain no packaged Python environment or usable service credentials.

## Release and Scope

This is an archival data release for Experiment 1, not the algorithm
comparison study. The analysis remains limited to one fixed noise-free
synthetic dataset. Selected Word tables and their known raw-column
discrepancy are documented in `../docs/PROVENANCE.md`.
