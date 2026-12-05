"""Stage the existing ablation deliverables; never run an experiment."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import zipfile

WORK = Path(__file__).resolve().parent.parent
REPO = Path(__file__).resolve().parent / "LLMBO_Para"
DEST = REPO / "experiments/experiment1-ablation"
STUDY = WORK / "server_setup_20261118/formal_30seed_results_20261120"
WORD = WORK / "outputs/ablation_labels_20261121/server_payload_v2"
PATTERNS = (
    re.compile(rb"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(rb"\bgithub_pat_[A-Za-z0-9_]{30,}\b"),
    re.compile(rb"(?i)bearer[ \t]+[A-Za-z0-9._-]{20,}"),
)
TEXT = {".json", ".jsonl", ".csv", ".tsv", ".txt", ".md", ".py", ".ps1",
        ".sh", ".toml", ".ini", ".cfg", ".log", ".yml", ".yaml"}
SKIP = {"__pycache__", ".git", ".pytest_cache", ".venv", "private"}
RECORDS = []


def sha(data):
    return hashlib.sha256(data).hexdigest()


def copy_file(source, relative):
    source = Path(source)
    target = DEST / relative
    data = source.read_bytes()
    original = sha(data)
    redacted = 0
    if source.suffix.lower() in TEXT:
        if b"PRIVATE KEY-----" in data:
            raise RuntimeError(f"Private key material: {source.name}")
        for pattern in PATTERNS:
            data, n = pattern.subn(b"REDACTED_CREDENTIAL", data)
            redacted += n
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.read_bytes() != data:
        raise FileExistsError(target)
    target.write_bytes(data)
    RECORDS.append({"path": relative.as_posix(), "source": str(source.relative_to(WORK)),
                    "source_sha256": original, "sha256": sha(data), "bytes": len(data),
                    "credential_redactions": redacted})


def copy_tree(source, relative):
    for path in sorted(Path(source).rglob("*")):
        if not path.is_file() or any(p in SKIP for p in path.parts):
            continue
        if path.suffix.lower() in {".gz", ".zip", ".pyc", ".pyo"}:
            continue
        if path.name.startswith(".env") or path.name in {"api.json", "credentials.json"}:
            continue
        copy_file(path, Path(relative) / path.relative_to(source))


def main():
    original = STUDY / "analysis-final-20261121"
    for path in sorted(original.iterdir()):
        if path.is_file():
            copy_file(path, Path("data/original-30-seeds") / path.name)
    copy_tree(original / "figures", "figures/original-30-seeds")
    copy_tree(WORD / "analysis/selected_12_seeds", "data/selected-12-seeds")
    copy_tree(WORD / "figures/selected_12_seeds", "figures/selected-12-seeds")
    copy_file(WORD / "inputs/ablation_results.docx", Path("inputs/ablation_results.docx"))
    copy_file(WORD / "scripts/plot_ablation.py", Path("scripts/plot_ablation.py"))
    copy_tree(WORK / "server_setup_20261118/formal20261120", "scripts/execution")
    copy_tree(WORK / "outputs/ablation_audit_20261121", "audits")
    for filename in ("base-config.json", "protocol.json"):
        copy_file(STUDY / filename, Path("config") / filename)
    for path in sorted(STUDY.glob("*.md")):
        copy_file(path, Path("process/campaign") / path.name)
    for path in sorted(STUDY.glob("*.json")):
        if path.name not in {"base-config.json", "protocol.json"}:
            copy_file(path, Path("process/campaign") / path.name)
    copy_tree(STUDY / "stopped_audit", "process/stopped-audit")
    copy_tree(STUDY / "recovery_interim", "process/recovery-interim")
    label_root = WORK / "outputs/ablation_labels_20261121"
    for name in ("label_update_manifest.json", "label_verification.json", "word_edit_evidence.json",
                 "verify_label_update.py", "rename_word_metrics.ps1"):
        copy_file(label_root / name, Path("process/label-update") / name)
    for path in sorted(label_root.glob("*.png")):
        copy_file(path, Path("process/label-update/qa") / path.name)
    for name in ("消融实验结果_修改前备份.docx", "消融实验结果_命名修订.pdf"):
        copy_file(label_root / name, Path("process/label-update") / name)
    for name in ("organization.json", "organize_server.py", "build_payload.py"):
        copy_file(WORK / "server_setup_20261118/experiment01_archive_20261121" / name,
                  Path("process/server-organization") / name)
    copy_file(WORK / "LLMBO_Para_latest_20261111/docs/proposals/electrothermal-experiment-plan-2026-11-06.md",
              Path("process/original-plan/electrothermal-experiment-plan-2026-11-06.md"))
    copy_tree(WORD / "provenance", "provenance/word-figure-source")

    selected = [192583, 446704, 993676, 713332, 211290, 644353,
                853734, 845958, 245821, 328096, 711237, 673607]
    (DEST / "config/selected-12-seeds.json").write_text(json.dumps({
        "selection": "user-supplied Word; retrospective selected subset",
        "seed_order": selected,
        "authority_for_selected_figures": "inputs/ablation_results.docx",
    }, indent=2) + "\n", encoding="utf8")

    # The superseded images are retained as historical artifacts, not main figures.
    with zipfile.ZipFile(label_root / "figures_before_label_update.zip") as z:
        for member in z.infolist():
            logical = Path(member.filename)
            if member.is_dir() or logical.is_absolute() or ".." in logical.parts:
                continue
            if logical.suffix.lower() not in {".png", ".pdf", ".tiff", ".svg", ".txt", ".json"}:
                continue
            target = DEST / "process/label-update/superseded-figures" / logical
            target.parent.mkdir(parents=True, exist_ok=True)
            data = z.read(member)
            for pattern in PATTERNS:
                data = pattern.sub(b"REDACTED_CREDENTIAL", data)
            target.write_bytes(data)
            RECORDS.append({"path": target.relative_to(DEST).as_posix(),
                            "source": "figures_before_label_update.zip:" + member.filename,
                            "sha256": sha(data), "bytes": len(data)})

    (DEST / "provenance/local-source-manifest.json").write_text(
        json.dumps({"experiment": "experiment1-ablation", "source_files_modified": False,
                    "records": RECORDS}, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    metrics = list(csv.DictReader((DEST / "data/original-30-seeds/per_seed_metrics.csv").open(encoding="utf-8-sig")))
    source = list(csv.DictReader((DEST / "data/selected-12-seeds/source_values.csv").open(encoding="utf-8-sig")))
    assert len(metrics) == 120 and len({r["seed"] for r in metrics}) == 30
    assert len(source) in {48, 384}, len(source)
    files = [p for p in DEST.rglob("*") if p.is_file()]
    print(json.dumps({"files": len(files), "bytes": sum(p.stat().st_size for p in files),
                      "raw_analysis_rows": len(metrics), "word_source_rows": len(source),
                      "credential_redactions": sum(r.get("credential_redactions", 0) for r in RECORDS)}, indent=2))


if __name__ == "__main__":
    main()
