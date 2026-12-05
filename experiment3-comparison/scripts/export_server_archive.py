"""Create a sanitized, content-deduplicated publication copy of Experiment 3."""

from collections import Counter
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile


PROJECT = Path('/home/wang/kitty/LLMBO_Para')
ROOT = PROJECT / 'experiments/03_llm_comparison'
OUTPUT = PROJECT / 'publication_exports/experiment3-comparison-20261205'
OUTPUT.mkdir(parents=True, exist_ok=True)
SECRET = re.compile(r'sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{20,}|Bearer\s+[A-Za-z0-9_.-]{15,}')
SENSITIVE = {'api_key', 'apikey', 'authorization', 'x-api-key', 'x_api_key',
             'access_token', 'refresh_token', 'secret', 'password', 'key'}
counts = Counter()
files = []
seen = {}
top = Counter()


def sanitize(value):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key.lower() in SENSITIVE and isinstance(item, str) and item:
                result[key] = '[REDACTED]'
                counts['redacted_fields'] += 1
            else:
                result[key] = sanitize(item)
        return result
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    if isinstance(value, str):
        replacement, number = SECRET.subn('[REDACTED]', value)
        counts['redacted_tokens'] += number
        return replacement
    return value


def candidates():
    for folder in ('runs', 'preflight', 'analysis', 'scripts'):
        for path in sorted((ROOT / folder).rglob('*')):
            if path.is_file():
                yield path, str(path.relative_to(ROOT))
    for name in ('design.json', 'PROTOCOL.md', 'seed-scope.json', 'formal-launch.log'):
        path = ROOT / name
        if path.is_file():
            yield path, name
    for path in sorted(ROOT.glob('*.py')):
        yield path, path.name
    for folder in ('.gemini-fence-20261122', '.seed-scope-20261122'):
        for path in sorted((ROOT / folder).rglob('*')):
            if path.is_file():
                yield path, str(path.relative_to(ROOT))
    for folder in ('scripts/execution', 'scripts/analysis', 'config'):
        base = PROJECT / 'experiments/01_ablation' / folder
        if base.is_dir():
            for path in sorted(base.rglob('*')):
                if path.is_file():
                    yield path, 'support/01_ablation/' + folder + '/' + str(path.relative_to(base))
    evidence = PROJECT / 'evidence'
    if evidence.is_dir():
        for path in sorted(evidence.rglob('*')):
            if path.is_file() and ('freeze' in path.name or 'environment' in path.name):
                yield path, 'support/environment/' + str(path.relative_to(evidence))


archive_path = OUTPUT / 'experiment3-raw-process.tar.gz'
with tarfile.open(archive_path, 'w:gz', compresslevel=6) as archive:
    for path, name in candidates():
        relative = Path(name)
        if '__pycache__' in relative.parts or path.suffix in ('.pyc', '.pyo'):
            counts['excluded_cache_files'] += 1
            continue
        if any(part.startswith('.private') or part == '.env' for part in relative.parts) or 'credential' in path.name.lower():
            counts['excluded_private_files'] += 1
            continue
        original = path.read_bytes()
        original_sha = hashlib.sha256(original).hexdigest()
        data = original
        try:
            text = data.decode('utf-8-sig')
        except UnicodeDecodeError:
            if SECRET.search(data.decode('latin1')):
                raise RuntimeError('Secret-like token found in binary file: ' + name)
        else:
            if path.suffix == '.json':
                parsed = json.loads(text)
                sanitized = sanitize(parsed)
                if sanitized != parsed:
                    data = (json.dumps(sanitized, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
            elif path.suffix == '.jsonl':
                result = []
                changed = False
                for line in text.splitlines():
                    if not line.strip():
                        continue
                    parsed = json.loads(line)
                    sanitized = sanitize(parsed)
                    result.append(sanitized)
                    changed = changed or sanitized != parsed
                if changed:
                    data = ('\n'.join(json.dumps(item, ensure_ascii=False) for item in result) + '\n').encode('utf-8')
            if SECRET.search(data.decode('utf-8-sig')):
                changed, number = SECRET.subn('[REDACTED]', data.decode('utf-8-sig'))
                data = changed.encode('utf-8')
                counts['redacted_tokens'] += number
        digest = hashlib.sha256(data).hexdigest()
        record = {'path': name, 'bytes': len(data), 'sha256': digest}
        if original_sha != digest:
            record['original_sha256'] = original_sha
            record['sanitized'] = True
            counts['sanitized_files'] += 1
        member = tarfile.TarInfo(name)
        member.mode = 0o644
        if digest in seen:
            member.type = tarfile.LNKTYPE
            member.linkname = seen[digest]
            archive.addfile(member)
            counts['content_duplicate_files'] += 1
        else:
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
            seen[digest] = name
            counts['unique_content_bytes'] += len(data)
        files.append(record)
        top[relative.parts[0]] += 1
        counts['files'] += 1
        counts['uncompressed_bytes'] += len(data)
        if counts['files'] % 10000 == 0:
            print(json.dumps({'processed': counts['files'], 'archive_bytes': archive_path.stat().st_size}), flush=True)

manifest = {'created_utc': datetime.now(timezone.utc).isoformat(),
            'experiment': 'experiment3-comparison', 'source': str(ROOT),
            'policy': 'Original files untouched; secrets redacted only in publication copy; identical payloads stored as tar hardlinks.',
            'counts': dict(counts), 'top_level_files': dict(top),
            'archive': {'path': archive_path.name, 'bytes': archive_path.stat().st_size,
                        'sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest()},
            'files': files}
(OUTPUT / 'raw-process-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps({key: value for key, value in manifest.items() if key != 'files'}, indent=2), flush=True)
