"""Freeze the already selected paper evidence; never run or rank experiments."""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

from docx import Document
from pypdf import PdfReader
import pypdfium2 as pdfium

PAPER = Path(__file__).resolve().parents[1]
ROOT = PAPER.parent
ENTRIES = []


def copy(source: Path, target: str) -> None:
    destination = PAPER / target
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    assert sha == hashlib.sha256(destination.read_bytes()).hexdigest()
    ENTRIES.append({"source": str(source), "copy": target, "sha256": sha})


def copy_names(base: Path, names: list[str], destination: str) -> None:
    for name in names:
        copy(base / name, f"{destination}/{name}")


def main() -> None:
    for name in ("sections", "figures/source", "references", "evidence", "tmp/style_refs", "tmp/qa"):
        (PAPER / name).mkdir(parents=True, exist_ok=True)

    for name in ("Introduction_LLMBO_MO_v1.md", "Section_2_Model_and_Problem_Formulation_v1.md",
                 "Section_2_Editorial_Notes_v1.md"):
        copy(ROOT / name, f"evidence/accepted_drafts/{name}")

    repo = ROOT / "LLMBO_Para_latest_20261111"
    for name in ("docs/Method.md", "SNAPSHOT_MANIFEST.json",
                 "docs/proposals/electrothermal-experiment-plan-2026-11-06.md",
                 "src/llmbo_para/electrothermal_lgbo.py",
                 "src/llmbo_para/electrothermal_llm.py",
                 "src/llmbo_para/scalarization.py",
                 "src/llmbo_para/mo_optimizer.py",
                 "src/llmbo_para/prompts/region_preference_lgbo_v2_electrothermal.txt"):
        copy(repo / name, f"evidence/method_snapshot/{name}")

    word = ROOT / "消融实验结果.docx"
    doc = Document(word)
    word_tables = [[[cell.text for cell in row.cells] for row in table.rows]
                   for table in doc.tables]
    extracted = {"paragraphs": [p.text for p in doc.paragraphs if p.text.strip()], "tables": word_tables}
    (PAPER / "evidence/exp1").mkdir(parents=True, exist_ok=True)
    (PAPER / "evidence/exp1/authoritative_word_extraction.json").write_text(
        json.dumps(extracted, ensure_ascii=False, indent=2), encoding="utf-8")
    copy(word, "evidence/exp1/authoritative_results.docx")
    exp1 = ROOT / "outputs/ablation_figures_word_20261121"
    copy_names(exp1, ["manifest.json", "source_values.csv", "descriptive_summary.csv",
                     "paired_differences.csv", "figure_captions.txt"], "evidence/exp1")
    for name in ("01_optimization_metrics", "02_fitting_errors", "03_paired_improvements",
                 "04_optimization_by_seed", "05_fitting_errors_by_seed"):
        copy_names(exp1, [name + ".pdf", name + ".png", name + ".svg"], "figures/selected_results/exp1")

    audit = ROOT / "outputs/ablation_audit_20261121"
    copy_names(audit, ["核查结论.md", "word_vs_raw_differences.csv",
                       "word_12seed_mean_sd.csv", "auc_axes_and_recomputed_values.csv"],
               "evidence/exp1/provenance_audit")

    pilots = ROOT / "reproduction_20261114"
    copy(pilots / "实验进度与结果总览_20261116.md", "evidence/pilots/historical_overview_20261116.md")
    reproduction = pilots / "two_batch_comparison_20261115"
    copy_names(reproduction, ["两轮实验结果汇总.md", "summary.csv", "per_seed_results.csv",
                              "all_trajectories.csv", "region_diagnostics.csv"],
               "evidence/pilots/original_five_seed")
    copy_names(reproduction, ["two_batch_curves.pdf", "two_batch_curves.png", "two_batch_curves.svg"],
               "figures/pilots/original_five_seed")
    window = pilots / "window_comparison_20261117/report"
    copy_names(window, ["窗口对比报告.md", "training_report.md", "training_metrics.csv",
                        "combined_metrics.csv", "common_horizon_metrics.csv",
                        "common_horizon_by_rate.csv", "parameter_recovery.csv",
                        "all_trajectories.csv", "representatives.json", "verification.json"],
               "evidence/pilots/window_length")
    gated = pilots / "region_gated_pilot_20261116/report"
    copy_names(gated, ["小规模改进Region测试报告.md", "summary.csv", "per_seed_final.csv",
                       "HV_AUC_summary.csv", "representative_parameter_recovery.csv"],
               "evidence/pilots/gated_region")
    copy_names(pilots / "region_gated_pilot_20261116/e2",
               ["jacobian_summary.csv", "morris_summary.csv"], "evidence/pilots/sensitivity")
    for source, destination in (
        ("region_prompt_pilot_20261115/PILOT_REPORT.md", "prompt_wording.md"),
        ("region_contrast_context_20261115/RESULTS.md", "contrast_context.md"),
        ("region_microstudy_20261115/REGION_DIAGNOSIS_AND_MICROTEST.md", "region_diagnosis.md"),
        ("region_improvement_20261115/sequential_development/STOPPED.md", "stopped_development.md"),
        ("parameter_recovery_audit_20261115.md", "parameter_recovery_audit.md"),
        ("hv_reference_sensitivity_20261115/reference_sensitivity_report.md", "reference_sensitivity.md"),
    ):
        copy(pilots / source, "evidence/pilots/diagnostics/" + destination)
    rate = ROOT / "server_setup_20261118/rate_comparison_original_region_20261119"
    copy(rate / "实验结果汇总.md", "evidence/pilots/rate_combination/实验结果汇总.md")
    copy_names(rate / "report", ["summary.json", "fitting_metrics.csv", "shared_rate_metrics.json",
                                 "experiment_results.md", "shared_rate_comparison.md"],
               "evidence/pilots/rate_combination")

    frozen = repo / "restored_experiments/runs/f1101/s872104-A00/20261101T055556Z_8d2778e12d1d_bfe03b33/source"
    scientific_files = ["scripts/et_factorial_worker.py", "src/llmbo_para/electrothermal_lgbo.py",
                        "src/llmbo_para/electrothermal_llm.py", "src/llmbo_para/scalarization.py",
                        "src/llmbo_para/mo_optimizer.py",
                        "src/llmbo_para/prompts/region_preference_lgbo_v2_electrothermal.txt"]
    comparisons = []
    for relative in scientific_files:
        source = frozen / relative
        copy(source, "evidence/method_snapshot/frozen_f1101/" + relative)
        current = repo / relative
        old_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        new_hash = hashlib.sha256(current.read_bytes()).hexdigest() if current.exists() else None
        comparisons.append({"file": relative, "frozen_sha256": old_hash,
                            "snapshot_sha256": new_hash, "identical": old_hash == new_hash})
    (PAPER / "evidence/method_snapshot/source_comparison.json").write_text(
        json.dumps(comparisons, ensure_ascii=False, indent=2), encoding="utf-8")

    exp2 = ROOT / "outputs/experiment2_comparison_20261122"
    copy_names(exp2, ["analysis_report.md"], "evidence/exp2")
    copy(exp2 / "tables/per_seed_results.csv", "evidence/exp2/all12_per_seed_results.csv")
    table_dir = exp2 / "selected_three_seed_average_20261203"
    for path in table_dir.glob("*"):
        if path.is_file() and path.suffix.lower() in (".csv", ".md", ".json"):
            copy(path, "evidence/exp2/three_seed_table/" + path.name)
    curves = exp2 / "server_convergence_20261204/screened_4seed_convergence_20261204"
    copy_names(curves, ["screened_4seed_summary.csv", "seed_screening_audit.csv",
                       "README_screened_4seed_zh.md"], "evidence/exp2/four_seed_curves")
    for name in ("cumulative_hv_screened4_core6", "one_minus_hv_screened4_core6"):
        copy_names(curves, [name + ".pdf", name + ".png"], "figures/selected_results/exp2")
    copy_names(exp2 / "boxplots_20261205", [
        "core6_full_budget_hv_auc_boxplot.pdf", "core6_full_budget_hv_auc_boxplot.png"
    ], "figures/selected_results/exp2")
    copy(exp2 / "source/comparison-final.csv", "evidence/exp2/comparison-final.csv")

    exp3 = ROOT / "experiments/03_llm_comparison"
    profiles = exp3 / "figures/a11_seed_subset_profiles_combo2_20261203"
    subset = profiles / "set_B_446704_211290_713332"
    copy(profiles / "manifest.json", "evidence/exp3/manifest.json")
    copy_names(subset, ["metric_summary.csv", "source_rows_A11.csv", "figure_captions.txt"], "evidence/exp3")
    for name in ("A11_heatmap", "A11_radar"):
        copy_names(subset, [name + ".pdf", name + ".svg", name + "_preview.png"], "figures/selected_results/exp3")

    figures = {
        "5ecf5ec1-3c09-4f15-acbf-4e5ce9328b8d(1).pdf": [6, 7],
        "main(6).pdf": [2, 3, 4],
        "manuscript1.pdf": [3, 4],
    }
    for index, (name, pages) in enumerate(figures.items(), 1):
        pdf = pdfium.PdfDocument(ROOT / name)
        for page_number in pages:
            pdf[page_number].render(scale=1.6).to_pil().convert("RGB").save(
                PAPER / f"tmp/style_refs/ref{index}_p{page_number + 1}.png")
        text = "\n\n".join((p.extract_text() or "") for p in PdfReader(ROOT / name).pages)
        (PAPER / f"tmp/style_refs/ref{index}_reading.txt").write_text(text, encoding="utf-8")
    (PAPER / "evidence/file_manifest.json").write_text(
        json.dumps({"policy": "Copy only user-selected existing results; no new seed selection or experiment execution.",
                    "files": ENTRIES}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"copied_files": len(ENTRIES), "word_tables": len(word_tables),
                      "word_rows": [len(t) for t in word_tables]}, ensure_ascii=True))


if __name__ == "__main__":
    main()
