"""Validate staged ablation files and build a linked figure inventory."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import re
import zipfile

BASE = Path(__file__).resolve().parent
ROOT = BASE / "LLMBO_Para/experiments/experiment1-ablation"
FIGURE_EXTENSIONS = {".png", ".pdf", ".svg", ".tif", ".tiff"}
SECRET_PATTERNS = [
    re.compile(rb"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(rb"\bgithub_pat_[A-Za-z0-9_]{30,}\b"),
    re.compile(rb"(?i)bearer[ \t]+[A-Za-z0-9._-]{20,}"),
    re.compile(rb"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
]


def rows(relative):
    with (ROOT / relative).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    records = rows("data/original-30-seeds/per_seed_metrics.csv")
    assert len(records) == 120
    assert len({row["seed"] for row in records}) == 30
    assert all(sum(r["seed"] == seed for r in records) == 4 for seed in {r["seed"] for r in records})
    word = rows("data/selected-12-seeds/source_values.csv")
    assert len(word) == 384
    expected_word_sha = "789301c50677b493fa8c11486b54b0dbce34ae4bb7ad94926ad091e74bc466b6"
    assert digest(ROOT / "inputs/ablation_results.docx") == expected_word_sha
    verification = BASE / "offline-figure-verification-v2"
    assert len(list((verification / "original-30-seeds").glob("*.pdf"))) == 12
    assert len(list((verification / "selected-12-seeds").glob("*.pdf"))) == 6
    original_word = rows("data/selected-12-seeds/source_values.csv")
    replot_source = next((verification / "selected-12-seeds").rglob("source_values.csv"))
    with replot_source.open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.DictReader(stream)) == original_word

    lines = ["# Figure Gallery and Inventory", "",
             "All on-figure text is English. Color plots are the main viewing copies;",
             "grayscale files are print/contrast checks. Superseded and interim figures",
             "are preserved under `process/` and must not be mistaken for final results.", ""]
    for folder, title in (("original-30-seeds", "Complete 30-Seed Campaign"),
                          ("selected-12-seeds", "Selected 12-Seed Word Presentation")):
        lines += ["## " + title, ""]
        paths = sorted((ROOT / "figures" / folder).glob("*.png"))
        paths = [p for p in paths if "grayscale" not in p.stem and "contact" not in p.stem]
        lines += ["| Figure | Color | Vector PDF | Additional formats |", "| --- | --- | --- | --- |"]
        for path in paths:
            formats = []
            for suffix in (".svg", ".tiff"):
                if path.with_suffix(suffix).exists():
                    formats.append(f"[{suffix[1:].upper()}](../figures/{folder}/{path.stem}{suffix})")
            gray = path.with_name(path.stem + "-grayscale.png")
            if gray.exists():
                formats.append(f"[Grayscale](../figures/{folder}/{gray.name})")
            lines.append(f"| {path.stem.replace('_', ' ')} | [PNG](../figures/{folder}/{path.name}) | "
                         f"[PDF](../figures/{folder}/{path.stem}.pdf) | {' / '.join(formats)} |")
        lines += ["", f"[All files](../figures/{folder}/)", ""]
        contact = ROOT / "figures" / folder / "contact_sheet.png"
        if contact.exists():
            lines += [f"![Contact sheet](../figures/{folder}/contact_sheet.png)", ""]
    images = sorted(p for p in ROOT.rglob("*") if p.is_file() and p.suffix.lower() in FIGURE_EXTENSIONS)
    lines += ["## Historical and QA Files", "", "| Path | Bytes |", "| --- | ---: |"]
    for path in images:
        if path.relative_to(ROOT).parts[0] == "process" or "qa" in path.relative_to(ROOT).parts:
            relative = path.relative_to(ROOT).as_posix()
            lines.append(f"| [{relative}](../{relative}) | {path.stat().st_size} |")
    lines += ["", f"Total figure/document-preview assets: {len(images)}. The machine-readable inventory",
              "is `provenance/figure-inventory.csv` and includes every file hash.", ""]
    (ROOT / "docs/FIGURES.md").write_text("\n".join(lines), encoding="utf8")
    with (ROOT / "provenance/figure-inventory.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["path", "bytes", "sha256", "scope"])
        writer.writeheader()
        for path in images:
            relative = path.relative_to(ROOT).as_posix()
            scope = "historical-or-QA" if relative.startswith("process/") or "/qa/" in relative else "current"
            writer.writerow({"path": relative, "bytes": path.stat().st_size,
                             "sha256": digest(path), "scope": scope})

    files = sorted(p for p in ROOT.rglob("*") if p.is_file()
                   and p.name != "publication-manifest.json"
                   and "__pycache__" not in p.parts and p.suffix not in {".pyc", ".pyo"})
    for path in files:
        data = path.read_bytes()
        if path.suffix == ".docx":
            with zipfile.ZipFile(path) as archive:
                data = b"\n".join(archive.read(name) for name in archive.namelist() if name.endswith(".xml"))
        if any(pattern.search(data) for pattern in SECRET_PATTERNS):
            raise RuntimeError("Credential scan failed: " + path.relative_to(ROOT).as_posix())
        if path.stat().st_size > 50_000_000:
            raise RuntimeError("Large object belongs in release: " + str(path))
    manifest = {
        "experiment": "experiment1-ablation", "published_date": "2026-12-05",
        "original_seed_count": 30, "original_arm_rows": 120,
        "selected_word_seed_count": 12, "selected_word_values": 384,
        "current_figure_families": {"original-30-seeds": 12, "selected-12-seeds": 5},
        "all_figure_and_preview_assets": len(images),
        "offline_replot_verified": True, "word_values_preserved": True,
        "literal_credential_scan_passed": True, "new_simulation_calls": 0, "new_llm_requests": 0,
        "files": [{"path": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size,
                   "sha256": digest(p)} for p in files],
    }
    (ROOT / "provenance/publication-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps({"checked_files": len(files), "figure_assets": len(images),
                      "offline_replot": "passed", "credential_scan": "passed",
                      "total_bytes": sum(p.stat().st_size for p in files)}, indent=2))


if __name__ == "__main__":
    main()
