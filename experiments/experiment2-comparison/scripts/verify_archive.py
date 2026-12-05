"""Verify the archived Experiment 2 without running simulations or API requests."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METRICS = ["final_hv", "full_budget_hv_auc", "early10_hv_auc", "igd_plus", "voltage_rmse_mV", "temperature_rmse_K", "voltage_mae_mV", "temperature_mae_K"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def main() -> None:
    manifest = read_csv(ROOT / "provenance/experiment2-comparison-sha256.csv")
    for record in manifest:
        path = (ROOT / record["path"]).resolve()
        require(path.is_relative_to(ROOT.resolve()), "Manifest path leaves the archive")
        require(path.is_file(), f"Missing file: {record['path']}")
        require(path.stat().st_size == int(record["bytes"]), f"File size changed: {record['path']}")
        require(sha256(path) == record["sha256"], f"File contents changed: {record['path']}")

    data = read_csv(ROOT / "analysis/source/comparison-final.csv")
    seeds = json.loads((ROOT / "analysis/source/selected_12_seeds.json").read_text(encoding="utf-8"))["order"]
    pairs = {(row["method"], int(row["seed"])) for row in data}
    methods = {row["method"] for row in data}
    require(len(data) == len(pairs) == 120, "Expected 120 unique method-seed records")
    require(len(methods) == 10 and len(seeds) == 12, "Unexpected method/seed coverage")
    for method in methods:
        require({int(row["seed"]) for row in data if row["method"] == method} == set(seeds), f"Incomplete seed coverage: {method}")
    require(all(math.isfinite(float(row[metric])) for row in data for metric in METRICS), "Non-finite outcome")

    queue = ROOT / "process/server-snapshot/raw/formal-comparison/main-panel-20261121"
    status = json.loads((queue / "status.json").read_text(encoding="utf-8"))
    require(status["status"] == "completed", "Server queue not completed")
    require(not status["active_jobs"] and not status["blocked_methods"] and not status["failures"], "Server queue has unresolved jobs")
    require(len(status["completed_by_method"]) == 8 and all(n == 12 for n in status["completed_by_method"].values()), "Incomplete external baseline panel")
    require(len(list(queue.glob("*/s*/summary.json"))) == 96, "Expected 96 external summaries")
    require(not list(queue.rglob("pending.json")), "Unsettled evaluation ticket")
    require(sha256(queue / "comparison-final.csv") == sha256(ROOT / "analysis/source/comparison-final.csv"), "Server/local final CSV mismatch")

    raw = read_csv(ROOT / "analysis/server_convergence_20261204/combined_12seed_convergence/raw_hv_trajectories_12seeds.csv")
    curves = {}
    for row in raw:
        curves.setdefault((row["method"], int(row["seed"])), []).append(row)
    require(len(raw) == 8040 and set(curves) == pairs, "Incomplete process trajectories")
    for result in data:
        pair = (result["method"], int(result["seed"]))
        points = sorted(curves[pair], key=lambda row: int(row["dfn_calls"]))
        x = [int(row["dfn_calls"]) for row in points]
        y = [float(row["cumulative_hv"]) for row in points]
        require(x == list(range(0, 199, 3)), f"Unexpected budget grid: {pair}")
        require(all(b >= a - 1e-12 for a, b in zip(y, y[1:])), f"Decreasing cumulative HV: {pair}")
        auc = sum(value * (right - left) for left, right, value in zip(x, x[1:], y)) / 198
        require(abs(y[-1] - float(result["final_hv"])) < 1e-10, f"Final HV mismatch: {pair}")
        require(abs(auc - float(result["full_budget_hv_auc"])) < 1e-10, f"HV-AUC mismatch: {pair}")

    reused = read_csv(ROOT / "process/experiment2-comparison-reused-candidate-history.csv")
    reused_curves = {}
    for row in reused:
        reused_curves.setdefault((row["method"], int(row["seed"])), []).append(row)
    expected_reused = {pair for pair in pairs if pair[0] in {"BO", "Full framework"}}
    require(set(reused_curves) == expected_reused, "Incomplete reused candidate histories")
    for result in data:
        pair = (result["method"], int(result["seed"]))
        if pair not in reused_curves:
            continue
        points = sorted(reused_curves[pair], key=lambda row: int(row["cumulative_DFN"]))
        points = [row for row in points if int(row["cumulative_DFN"]) <= 198]
        require(int(points[-1]["cumulative_DFN"]) == 198, f"Incomplete reused budget: {pair}")
        require(abs(float(points[-1]["HV"]) - float(result["final_hv"])) < 1e-10, f"Reused-history HV mismatch: {pair}")

    summaries = read_csv(ROOT / "results/experiment2-comparison-core6-12seed-summary.csv")
    for summary in summaries:
        subset = [row for row in data if row["method"] == summary["method"]]
        for metric in METRICS:
            values = [float(row[metric]) for row in subset]
            require(abs(statistics.mean(values) - float(summary[metric + "_mean"])) < 1e-10, "Summary mean mismatch")
            require(abs(statistics.stdev(values) - float(summary[metric + "_sd"])) < 1e-10, "Summary SD mismatch")

    print(json.dumps({"status": "passed", "checked_files": len(manifest), "final_rows": len(data), "external_completed_runs": 96, "trajectory_rows": len(raw), "hv_and_auc_curves_verified": len(curves), "reused_candidate_rows": len(reused), "reused_runs_verified": len(reused_curves), "summary_cells_verified": len(summaries) * len(METRICS) * 2}, indent=2))


if __name__ == "__main__":
    main()
