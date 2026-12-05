# Raw Process Archive

The complete sanitized server-side export is published as assets of the
[Experiment 3 data release](https://github.com/Li-XuanYi/LLMBO_Para/releases/tag/experiment3-comparison-20261205).
Large raw process records are release assets rather than large Git blobs.

- `experiment3-raw-process.tar.gz`: retained formal-run records, attempts,
  queue histories, per-candidate outputs, configuration/source snapshots,
  preflight records, historical analysis stages, and available worker support.
- `raw-process-manifest.json`: every archived path, exported SHA-256 and size,
  plus original SHA-256 for any sanitized file.
- `SHA256SUMS.txt`: checksums of both downloadable assets.

The small `raw-archive-summary.json` in this directory records the archive
size, checksum, and export counts. The exporter is preserved at
`../scripts/export_server_archive.py`.

The export reads the original experiment directory without modifying it.
Credential files and bytecode/cache files are excluded. Secret-like values
and sensitive configuration fields are redacted only in the publication
copy. The manifest identifies sanitized files, if any. Duplicate payloads
are stored as relative tar hardlinks; this reduces storage without dropping
archived paths. Paths and hashes in original records retain their historical
meaning even when a publication copy contains redaction.

Download and verify the assets, then extract into a separate directory:

```bash
sha256sum -c SHA256SUMS.txt
mkdir experiment3-raw-process
tar -xzf experiment3-raw-process.tar.gz -C experiment3-raw-process
```

The archive preserves scientific execution evidence, not a ready-to-run
installation. Historical launchers refer to the original server layout and
pinned experiment-1 worker/source. Restore and inspect that layout before
attempting to execute them. No credential is supplied in this archive.
