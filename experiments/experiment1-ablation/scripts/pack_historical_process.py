"""Sanitize existing historical bundles into one public process archive."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import tarfile

BASE = Path(__file__).resolve().parent
WORK = BASE.parent
SOURCE = WORK / "server_setup_20261118/formal_30seed_results_20261120"
TARGET = BASE / "experiment1-ablation-historical-process-20261205.tar.gz"
PATTERNS = [re.compile(rb"\bsk-[A-Za-z0-9_-]{20,}\b"),
            re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
            re.compile(rb"\bgithub_pat_[A-Za-z0-9_]{30,}\b"),
            re.compile(rb"(?i)bearer[ \t]+[A-Za-z0-9._-]{20,}")]
TEXT = {".json", ".jsonl", ".md", ".csv", ".py", ".txt", ".log", ".sh", ".toml", ".yaml", ".yml", ".ps1"}
SKIP = {".git", "__pycache__", ".venv", "private", ".pytest_cache", "Reference"}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def main():
    if TARGET.exists():
        raise FileExistsError(TARGET)
    sources = [SOURCE / "formal-30seed-stopped-20261120T0625Z.tar.gz",
               SOURCE / "formal-30seed-recovery-v1-stopped-20261120T0829Z.tar.gz",
               SOURCE / "recovery_interim/formal-30seed-2seed-interim-20261120T0723Z.tar.gz"]
    records, excluded, redactions = [], [], []
    partial = TARGET.with_suffix(TARGET.suffix + ".partial")
    with tarfile.open(partial, "w:gz", compresslevel=5) as output:
        for source in sources:
            with tarfile.open(source, "r:gz") as archive:
                for member in archive:
                    path = Path(member.name)
                    logical = "historical-process/" + source.name.removesuffix(".tar.gz") + "/" + path.as_posix()
                    if (not member.isfile() or path.is_absolute() or ".." in path.parts
                            or any(p in SKIP for p in path.parts) or path.name.startswith(".env")
                            or path.name in {"api.json", "credentials.json", "id_rsa", "id_ed25519"}
                            or path.suffix in {".pyc", ".pyo", ".zip", ".gz"}):
                        excluded.append(logical)
                        continue
                    data = archive.extractfile(member).read()
                    count = 0
                    if path.suffix.lower() in TEXT or not path.suffix:
                        if b"PRIVATE KEY-----" in data:
                            excluded.append(logical)
                            continue
                        for pattern in PATTERNS:
                            data, n = pattern.subn(b"REDACTED_CREDENTIAL", data)
                            count += n
                    info = tarfile.TarInfo(logical)
                    info.size = len(data)
                    info.mode = 0o755 if path.suffix == ".sh" else 0o644
                    info.mtime = member.mtime
                    output.addfile(info, io.BytesIO(data))
                    records.append({"path": logical, "bytes": len(data),
                                    "sha256": hashlib.sha256(data).hexdigest()})
                    if count:
                        redactions.append({"path": logical, "count": count})
    partial.rename(TARGET)
    manifest = {"archive": TARGET.name, "sha256": digest(TARGET), "bytes": TARGET.stat().st_size,
                "files": len(records), "source_archives": [{"name": p.name, "sha256": digest(p)} for p in sources],
                "source_files_modified": False, "excluded_paths": excluded,
                "credential_redactions": redactions, "members": records}
    TARGET.with_name(TARGET.name + ".manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    print(json.dumps({k: manifest[k] for k in ("archive", "sha256", "bytes", "files")}, indent=2), flush=True)


if __name__ == "__main__":
    main()
