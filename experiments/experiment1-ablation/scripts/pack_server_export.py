"""Create a credential-free archival export without changing experiment files."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
from datetime import datetime, timezone

ROOT = Path('/home/wang/kitty/LLMBO_Para/experiments/01_ablation')
OUT = Path('/home/wang/kitty/LLMBO_Para/exports/experiment1-ablation-20261205')
TEXT = {'.json', '.jsonl', '.csv', '.log', '.txt', '.md', '.py', '.toml',
        '.lock', '.sh', '.yaml', '.yml', '.ini', '.cfg', '.ps1', '.tsv'}
TOKENS = [
    re.compile(rb'\bsk-[A-Za-z0-9_-]{20,}\b'),
    re.compile(rb'\bgh[pousr]_[A-Za-z0-9]{20,}\b'),
    re.compile(rb'\bgithub_pat_[A-Za-z0-9_]{30,}\b'),
    re.compile(rb'(?i)(bearer[ \t]+)[A-Za-z0-9._-]{20,}'),
]
SKIP_DIRS = {'.git', '__pycache__', '.pytest_cache', '.venv', 'private',
             'node_modules', 'Reference'}
SKIP_NAMES = {'api.json', 'credentials.json', 'id_rsa', 'id_ed25519',
              'coordinator.lock'}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def entries(path, logical):
    if path.is_dir():
        for child in sorted(path.iterdir()):
            if child.is_dir() and child.name in SKIP_DIRS:
                continue
            yield from entries(child, logical / child.name)
    elif path.is_file():
        yield path, logical


def pack(name, sources):
    target = OUT / name
    if target.exists():
        raise FileExistsError(target)
    included, excluded, redactions = [], [], []
    partial = target.with_name(target.name + '.partial')
    with tarfile.open(partial, 'w:gz', compresslevel=5, dereference=True) as archive:
        for source, logical_root in sources:
            for path, logical in entries(source, Path(logical_root)):
                parts = logical.parts
                if (path.name in SKIP_NAMES or path.name.startswith('.env')
                        or path.suffix in {'.pyc', '.pyo', '.zip', '.gz'}
                        or any(part in SKIP_DIRS for part in parts)):
                    excluded.append(str(logical))
                    continue
                content = None
                count = 0
                if path.suffix.lower() in TEXT or not path.suffix:
                    content = path.read_bytes()
                    if b'PRIVATE KEY-----' in content:
                        excluded.append(str(logical))
                        continue
                    for pattern in TOKENS:
                        content, n = pattern.subn(b'REDACTED_CREDENTIAL', content)
                        count += n
                info = archive.gettarinfo(str(path), arcname=logical.as_posix())
                info.uid = info.gid = 0
                info.uname = info.gname = ''
                info.mode = 0o755 if path.suffix == '.sh' else 0o644
                if content is not None:
                    info.size = len(content)
                    archive.addfile(info, io.BytesIO(content))
                    file_sha = hashlib.sha256(content).hexdigest()
                else:
                    with path.open('rb') as stream:
                        archive.addfile(info, stream)
                    file_sha = digest(path)
                included.append({'path': logical.as_posix(), 'bytes': info.size,
                                 'sha256': file_sha})
                if count:
                    redactions.append({'path': logical.as_posix(), 'count': count})
    partial.rename(target)
    manifest = {'archive': name, 'sha256': digest(target),
                'bytes': target.stat().st_size, 'files': len(included),
                'source_root': str(ROOT), 'source_files_modified': False,
                'created_utc': datetime.now(timezone.utc).isoformat(),
                'excluded_paths': excluded, 'credential_redactions': redactions,
                'members': included}
    target.with_name(name + '.manifest.json').write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf8')
    print(json.dumps({k: manifest[k] for k in ('archive', 'sha256', 'bytes', 'files')})
          , flush=True)


def main():
    state = json.loads((ROOT / 'raw/formal-30seed-60s-3rate-20261120/status.json')
                       .read_text(encoding='utf-8-sig'))
    if state.get('status') != 'completed':
        raise RuntimeError('A completed experiment is required')
    OUT.mkdir(parents=True, exist_ok=True)
    metadata = [(ROOT / p, 'server-metadata/' + p) for p in
                ('experiment.json', 'README.md', 'inputs', 'config', 'provenance',
                 'figures', 'analysis', 'scripts')]
    pack('experiment1-ablation-metadata-20261205.tar.gz', metadata)
    pack('experiment1-ablation-raw-20261205.tar.gz', [
        (ROOT / 'raw/formal-30seed-60s-3rate-20261120',
         'experiment1-ablation-raw/formal-30seed-60s-3rate-20261120')])


if __name__ == '__main__':
    main()
