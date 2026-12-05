"""Package the approved Word-based figures for server experiment 01."""

import hashlib
import json
from pathlib import Path
import zipfile


HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[1]
FIGURES = WORKSPACE / "outputs/ablation_figures_word_20261121"
SOURCE = WORKSPACE / "\u6d88\u878d\u5b9e\u9a8c\u7ed3\u679c.docx"


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def main():
    manifest = json.loads((FIGURES / "manifest.json").read_text(encoding="utf-8"))
    if sha(SOURCE.read_bytes()) != manifest["source_sha256"]:
        raise ValueError("The Word source has changed since plotting.")
    files = {
        "README.md": HERE / "README.md",
        "inputs/ablation_results.docx": SOURCE,
        "scripts/plot_ablation.py": FIGURES / "plot_ablation.py",
        "scripts/reproduce_figures.sh": HERE / "reproduce_figures.sh",
        "provenance/local_plot_manifest.json": FIGURES / "manifest.json",
        "provenance/organize_server.py": HERE / "organize_server.py",
        "archives/ablation_figures_12seeds_20261121.zip":
            WORKSPACE / "outputs/ablation_figures_12seeds_20261121.zip",
    }
    for filename in ("source_values.csv", "descriptive_summary.csv", "paired_differences.csv"):
        files["analysis/selected_12_seeds/" + filename] = FIGURES / filename
    for item in manifest["figures"]:
        for filename in item["files"]:
            files["figures/selected_12_seeds/" + filename] = FIGURES / filename
    for filename in ("ablation_all_figures.pdf", "figure_captions.txt"):
        files["figures/selected_12_seeds/" + filename] = FIGURES / filename
    experiment = {
        "experiment_id": "01_ablation",
        "title": "Experiment 1: Ablation study",
        "organized_on": "2026-11-21",
        "source_priority": "inputs/ablation_results.docx",
        "source_original_filename": SOURCE.name,
        "source_word_sha256": manifest["source_sha256"],
        "selected_seed_order": manifest["seed_order"],
        "n_selected_seeds": 12,
        "n_original_campaign_seeds": 30,
        "metrics": manifest["metrics"],
        "arms": {
            "A00": "BO", "A10": "WarmStart + BO", "A01": "BO + Region",
            "A11": "WarmStart + BO + Region",
        },
        "raw_campaign": "raw/formal-30seed-60s-3rate-20261120",
        "original_analysis": "analysis/original_30_seeds",
        "selected_analysis": "analysis/selected_12_seeds",
        "selected_figures": "figures/selected_12_seeds",
        "scope": "Word-based selected results and original complete campaign are preserved separately",
    }
    generated = {
        "experiment.json": experiment,
        "config/selected_12_seeds.json": {
            "source": "inputs/ablation_results.docx",
            "source_sha256": manifest["source_sha256"],
            "order": manifest["seed_order"],
            "selection": "User supplied and fixed before this archival operation",
        },
    }
    payload = HERE / "experiment01_payload.zip"
    entries = []
    with zipfile.ZipFile(payload, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, source in sorted(files.items()):
            blob = source.read_bytes()
            archive.writestr(name, blob)
            entries.append({"path": name, "bytes": len(blob), "sha256": sha(blob)})
        for name, value in sorted(generated.items()):
            blob = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            archive.writestr(name, blob)
            entries.append({"path": name, "bytes": len(blob), "sha256": sha(blob)})
        archive.writestr(
            "provenance/payload_manifest.json",
            json.dumps({"files": entries}, ensure_ascii=False, indent=2) + "\n",
        )
    print(json.dumps({
        "payload": str(payload), "bytes": payload.stat().st_size,
        "sha256": sha(payload.read_bytes()), "files": len(entries) + 1,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
