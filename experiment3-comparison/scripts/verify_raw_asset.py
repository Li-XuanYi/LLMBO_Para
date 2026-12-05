"""Verify the downloadable raw archive without extracting or running its code."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile


ROOT = Path(__file__).resolve().parents[1]
SECRET = re.compile(rb'sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{20,}|Bearer\s+[A-Za-z0-9_.-]{15,}')
SENSITIVE = {'api_key', 'apikey', 'authorization', 'x-api-key', 'x_api_key',
             'access_token', 'refresh_token', 'secret', 'password', 'key'}


def file_sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def check_fields(value, name):
    if isinstance(value, dict):
        for key, item in value.items():
            if key.lower() in SENSITIVE and isinstance(item, str) and item:
                assert item == '[REDACTED]', 'Unredacted sensitive field: ' + name
            check_fields(item, name)
    elif isinstance(value, list):
        for item in value:
            check_fields(item, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--publication-root', type=Path, default=ROOT)
    parser.add_argument('--write-publication-records', action='store_true')
    args = parser.parse_args()
    manifest_path = args.assets / 'raw-process-manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    archive_path = args.assets / manifest['archive']['path']
    digest = file_sha(archive_path)
    assert digest == manifest['archive']['sha256']
    assert archive_path.stat().st_size == manifest['archive']['bytes']
    records = {item['path']: item for item in manifest['files']}
    assert len(records) == manifest['counts']['files']
    seen = {}
    counts = Counter()
    with tarfile.open(archive_path, 'r|gz') as archive:
        for member in archive:
            name = member.name
            assert name in records and name not in seen
            safe = PurePosixPath(name)
            assert not safe.is_absolute() and '..' not in safe.parts
            if member.islnk():
                assert member.linkname in seen, 'Invalid hardlink: ' + name
                value = seen[member.linkname]
                counts['hardlinks'] += 1
            else:
                assert member.isfile(), 'Unexpected archive member: ' + name
                data = archive.extractfile(member).read()
                value = (len(data), hashlib.sha256(data).hexdigest())
                assert not SECRET.search(data), 'Secret-like content: ' + name
                if name.endswith('.json'):
                    check_fields(json.loads(data), name)
                elif name.endswith('.jsonl'):
                    for line in data.splitlines():
                        if line.strip():
                            check_fields(json.loads(line), name)
                counts['unique_payloads'] += 1
            expected = records[name]
            assert value == (expected['bytes'], expected['sha256']), 'Content mismatch: ' + name
            seen[name] = value
    assert set(records) == set(seen)
    result_csv = 'analysis/formal-v1-final-20261122/per_seed_metrics.csv'
    assert records[result_csv]['sha256'] == file_sha(args.publication_root / result_csv)
    summary = {key: value for key, value in manifest.items() if key != 'files'}
    summary['release_tag'] = 'experiment3-comparison-20261205'
    summary['manifest_sha256'] = file_sha(manifest_path)
    audit = {'verified_utc': datetime.now(timezone.utc).isoformat(),
             'archive_sha256': digest, 'entries': len(seen), 'counts': dict(counts),
             'checks': ['archive hash matches export manifest', 'all member paths safe and unique',
                        'all exported sizes and SHA-256 hashes match', 'all hardlinks resolve within archive',
                        'no secret-like tokens in payloads', 'sensitive JSON fields redacted',
                        'archived final result CSV identical to published table']}
    if args.write_publication_records:
        provenance = args.publication_root / 'provenance'
        (provenance / 'raw-archive-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
        (provenance / 'raw-asset-audit.json').write_text(json.dumps(audit, indent=2) + '\n')
        (args.assets / 'SHA256SUMS.txt').write_text(
            f'{digest}  {archive_path.name}\n{file_sha(manifest_path)}  {manifest_path.name}\n', encoding='ascii')
    print(json.dumps(audit, indent=2))


if __name__ == '__main__':
    main()
