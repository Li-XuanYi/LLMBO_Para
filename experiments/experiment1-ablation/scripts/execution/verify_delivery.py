"""Fail closed unless the complete formal study and expected exports exist."""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
import statistics

from PIL import Image

from common import ARMS, SEEDS, read, sha, write
from metrics import hv


def verify_delivery(root, analysis):
    protocol, status, summary = (read(root / "protocol.json"), read(root / "status.json"),
                                 read(analysis / "summary.json"))
    if (status["status"] != "completed" or summary["status"] != "complete"
            or summary["n_complete_four_arm_seeds"] != 30
            or summary["protocol_sha256"] != sha(root / "protocol.json")):
        raise ValueError("Experiment or formal analysis is incomplete")
    expected = {(s, a) for s in SEEDS for a in ARMS}
    found = {(r["seed"], r["arm"]) for r in summary["per_seed"]}
    if found != expected or len(summary["per_seed"]) != 120:
        raise ValueError("Missing, repeated, replaced, or unexpected seed/arm")
    for seed in SEEDS:
        result = read(root / f"s{seed}/result.json")
        if result["status"] != "completed" or set(result["arms"]) != set(ARMS):
            raise ValueError("A seed is incomplete")
        for arm, case in result["arms"].items():
            if case["BO_rounds"] != 50 or not case["audit_passed"]:
                raise ValueError("A full fixed-budget arm or its audit is missing")
    if len(summary["checks"]) != 30 or any(not r["paired_contexts"] for r in summary["checks"]):
        raise ValueError("Paired initialization audit failed")
    for name, expected_sha in protocol["tool_hashes"].items():
        if sha(root / "execution-code" / name) != expected_sha:
            raise ValueError("Frozen execution code snapshot differs")
    preflight = read(root / "preflight/software-verification.json")
    if not preflight["passed"] or preflight["protocol_sha256"] != sha(root / "protocol.json"):
        raise ValueError("Software preflight does not bind to this protocol")
    if len([r for r in summary["paired"] if r["primary"]]) != 6:
        raise ValueError("Six primary planned contrasts are missing")
    primary_expected = {(metric, "A11", baseline) for metric in protocol["metrics"]["primary"]
                        for baseline in ("A00", "A10", "A01")}
    primary_found = {(r["metric"], r["left"], r["right"])
                     for r in summary["paired"] if r["primary"]}
    if primary_found != primary_expected:
        raise ValueError("The planned primary endpoints or contrasts changed")
    by = {(r["seed"], r["arm"]): r for r in summary["per_seed"]}
    for row in summary["paired"]:
        if (row["n"] != 30 or row["wins"] + row["ties"] + row["losses"] != 30
                or row["paired_CI95"][0] > row["paired_CI95"][1]):
            raise ValueError("Paired statistics have an inconsistent sample size or interval")
        if row["primary"] and not 0 <= row["Holm_p_six_primary_tests"] <= 1:
            raise ValueError("Primary multiplicity correction missing")
        differences = [by[seed, row["left"]][row["metric"]]
                       - by[seed, row["right"]][row["metric"]] for seed in SEEDS]
        if not math.isclose(statistics.fmean(differences),
                            row["mean_difference_left_minus_right"], abs_tol=1e-12):
            raise ValueError("Reported paired effect differs from paired seed outcomes")
    required_metrics = (
        "HV_at_198_DFN_calls", "HV_AUC_0_198_DFN_calls", "log10_HV_gap", "IGD", "IGD_plus",
        "balanced_gain_AUC_0_198_calls", "balanced_scalar_AUC_after_initialization",
        "DFN_attributed", "API_attributed", "DFN_simulation_s", "GP_fit_s", "LLM_request_s",
        "wall_clock_compute_attributed_s", "representative_voltage_RMSE_mV",
        "representative_temperature_RMSE_K", "representative_voltage_MAE_mV",
        "representative_temperature_MAE_K",
    )
    for row in summary["per_seed"]:
        if any(not isinstance(row.get(name), (int, float)) or not math.isfinite(row[name])
               for name in required_metrics):
            raise ValueError("A required per-seed metric is missing or nonfinite")
        for signal, unit in (("voltage", "mV"), ("temperature", "K")):
            if row[f"representative_{signal}_MAE_{unit}"] > row[f"representative_{signal}_RMSE_{unit}"] + 1e-10:
                raise ValueError("MAE exceeds RMSE for the same representative")
        for name in ("HV_at_198_DFN_calls", "HV_AUC_0_198_DFN_calls"):
            if not 0 <= row[name] <= 1:
                raise ValueError("Main normalized HV metric is invalid")
        state = read(root / f"s{row['seed']}/result.json")
        invalid_limit = (10 if state["phases"][row["arm"]].get("recovery_version") in ("recovery-v2", "recovery-v3")
                         else protocol["stop_at_cumulative_invalid_per_arm"])
        if row["region_invalid"] >= invalid_limit:
            raise ValueError("An invalidated arm entered formal analysis")
        for name in protocol["parameter_order"]:
            if not math.isfinite(row["identified_" + name]) or not math.isfinite(
                    row["absolute_relative_error_percent_" + name]):
                raise ValueError("A six-parameter recovery estimate is missing")
    reference = summary["empirical_reference"]
    if not math.isclose(hv(reference["points_V_K"]), reference["HV"], abs_tol=1e-12):
        raise ValueError("Reference set/HV does not reproduce")
    api_cap = protocol["costs"]["API_hard_cap"]
    recovery = next((r for r in ("recovery-v3", "recovery-v2")
                     if (root / r / "amendment.json").exists()), None)
    if recovery:
        api_cap = read(root / recovery / "amendment.json")["hard_caps"]["API"]
    if summary["actual_campaign_cost"]["API"] > api_cap:
        raise ValueError("API cap exceeded")
    if summary["actual_campaign_cost"]["DFN"] > protocol["costs"]["DFN_hard_cap"]:
        raise ValueError("DFN cap exceeded")
    for key in ("DFN", "API"):
        actual = sum(read(root / f"s{seed}/result.json")["counts"][key] for seed in SEEDS)
        if (root / "recovery-v1/amendment.json").exists():
            actual += read(root / "recovery-v1/amendment.json")["probe_counts"][key]
        if actual != summary["actual_campaign_cost"][key]:
            raise ValueError("Actual campaign costs disagree with the thirty seed ledgers")
    if (root / "recovery-v1/amendment.json").exists():
        from recovery_accounting import accounting
        extra = accounting(root, SEEDS)
        if any(extra[k] != summary["recovery_extra_cost"][k] for k in ("DFN", "API")):
            raise ValueError("Recovery overhead is missing from final costs")
        if recovery:
            central = read(root / recovery / "actual-calls.json")
            for key in ("DFN", "API"):
                if summary["actual_campaign_cost"][key] != (
                    central["baseline"][key] + central["new_calls"][key]
                ):
                    raise ValueError("Guarded total differs from analyzed costs")
        if not (analysis / "recovery_extra_costs.csv").exists():
            raise ValueError("Recovery extra expense table is missing")
    targets = protocol["metrics"]["targets"]
    definitions = {("HV", value, None) for value in targets["HV"]}
    definitions |= {("voltage_RMSE_mV", value, None) for value in targets["voltage_RMSE_mV"]}
    definitions |= {("joint_RMSE_mV_K", u, t) for u, t in targets["joint_RMSE_mV_K"]}
    expected_targets = {(s, a, *definition) for s in SEEDS for a in ARMS for definition in definitions}
    found_targets = {(r["seed"], r["arm"], r["target_kind"],
                      r["threshold_U_or_HV"], r["threshold_T"]) for r in summary["target_runs"]}
    if found_targets != expected_targets or len(summary["target_runs"]) != len(expected_targets):
        raise ValueError("A planned target or a missed seed was dropped")
    for row in summary["targets"]:
        group = [r for r in summary["target_runs"]
                 if (r["arm"], r["target_kind"], r["threshold_U_or_HV"], r["threshold_T"])
                 == (row["arm"], row["target"], row["threshold_U_or_HV"], row["threshold_T"])]
        hits = [r["calls_among_hits"] for r in group if r["hit"]]
        if (len(group) != 30 or row["n"] != 30 or row["hits"] != len(hits)
                or not math.isclose(row["hit_rate"], len(hits) / 30)):
            raise ValueError("Target hit rates omit or miscount seeds")
        if row["mean_calls_among_hits"] != (statistics.fmean(hits) if hits else None):
            raise ValueError("Conditional calls-to-target do not reproduce")
        if row["mean_capped_calls"] != statistics.fmean(r["capped_calls"] for r in group):
            raise ValueError("Capped calls-to-target do not retain missed targets")
    if len(summary["targets"]) != len(ARMS) * len(definitions):
        raise ValueError("A target summary is missing")
    for filename in ("per_seed_metrics.csv", "candidate_trajectories.csv", "targets_per_seed.csv",
                     "physical_phase_costs.csv", "LLM_requests.csv", "descriptive_statistics.csv",
                     "paired_comparisons.csv", "target_summary.csv"):
        with (analysis / filename).open(encoding="utf-8-sig", newline="") as stream:
            if not list(csv.DictReader(stream)):
                raise ValueError("A required data table is empty")
    inventory = read(analysis / "figures/figure_inventory.json")
    expected_figures = {
        "01_convergence", "02_primary_metrics", "03_paired_effects", "04_reference_distances",
        "05_representative_errors", "06_target_hit_rates", "07_budget_conversion",
        "08_compute_costs", "09_region_diagnostics", "10_prespecified_seed_fits",
        "11_per_seed_fronts", "12_parameter_recovery",
    }
    if len(inventory) != 12 or {r["name"] for r in inventory} != expected_figures:
        raise ValueError("Expected twelve figure families")
    figure_hashes = {}
    for figure in inventory:
        if figure["n_paired_seeds"] != 30:
            raise ValueError("An interim figure entered the final report")
        if set(figure["files"]) != {figure["name"] + suffix
                                    for suffix in (".pdf", ".png", "-grayscale.png")}:
            raise ValueError("A required PDF, PNG, or grayscale export is missing")
        for name in figure["files"]:
            path = analysis / "figures" / name
            if path.stat().st_size < 1000:
                raise ValueError("A figure export is too small")
            if path.suffix == ".pdf" and path.read_bytes()[:5] != b"%PDF-":
                raise ValueError("Invalid PDF export")
            if path.suffix == ".png":
                with Image.open(path) as image:
                    if min(image.size) < 500:
                        raise ValueError("Insufficient PNG dimensions")
            figure_hashes[name] = sha(path)
    write(analysis / "delivery-verification.json", {
        "passed": True, "seed_arm_pairs": 120, "rounds_each": 50,
        "primary_contrasts": 6, "figure_families": 12,
        "protocol_sha256": sha(root / "protocol.json"),
        "summary_sha256": sha(analysis / "summary.json"),
        "figure_hashes": figure_hashes,
        "visual_inspection_required": "Inspect rendered figures separately; this verifier does not prove layout quality",
    })
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("analysis", type=Path)
    args = parser.parse_args()
    verify_delivery(args.root.resolve(), args.analysis.resolve())
    print("Full formal delivery checks passed")
