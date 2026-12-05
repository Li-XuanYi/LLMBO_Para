"""Prepare comparison seeds from the read-only ablation archive; no solver or API."""
import argparse
import csv
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import sys

from smoke import ARCHIVE, EXPERIMENT, METHODS, ROOT, offline_only
from llmbo_para.electrothermal_parameters import ELECTROTHERMAL_NAMES
from llmbo_para.parameters import ParameterSpace
from metrics import hv, step_auc

CAMPAIGN = "formal-30seed-60s-3rate-20261120"
RATES = ["0.5C", "1C", "2C"]
NAMES = {"BO": "A00", "BO + Region": "A01", "WarmStart + BO": "A10", "Full framework": "A11"}
COLUMNS = {
    "final_hv": "HV_at_198_DFN_calls", "full_budget_hv_auc": "HV_AUC_0_198_DFN_calls",
    "early10_hv_auc": "HV_AUC_rounds_0_10", "igd_plus": "IGD_plus",
    **{f"{c}_{m}_{u}": f"representative_{c}_{m.upper()}_{u}"
       for c, u in (("voltage", "mV"), ("temperature", "K")) for m in ("mae", "rmse")},
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def pool_rows(seed, history, space, expected_source, expected_data):
    result = read(history / f"s{seed}/result.json")
    pool = result["pools"]["numeric"]
    old_root = ROOT / "runs" / CAMPAIGN
    run = (history / Path(pool["run_directory"]).relative_to(old_root)).resolve(strict=True)
    plan_file = run / "initial-plan.json"
    files = sorted((run / "electrothermal-evaluations").glob("*.json"))
    if not (run.is_relative_to(history / f"s{seed}") and pool["audit_passed"]
            and result["seed"] == seed and pool["status"] == "completed"
            and digest(plan_file) == pool["plan_file_sha256"]
            and len(files) == pool["pool_count"] == pool["attempted_pool_points"] == 16
            and pool["costs"]["solver_calls"] == 48 and pool["costs"]["llm_requests"] == 0):
        raise ValueError(f"Unverified numeric initialization for {seed}")
    plan = read(plan_file)
    if plan["plan_sha256"] != pool["plan_sha256"]:
        raise ValueError(f"Plan mismatch for {seed}")
    records = []
    for path in files:
        row = read(path)
        if not (row["complete_pair_valid"] and row["signatures"]["source"] == expected_source
                and row["data_signature"] == expected_data and row["fit_rates"] == RATES
                and row["costs"]["solver_calls"] == 3 and row["source_kind"] == "fresh_simulation"):
            raise ValueError(f"Invalid starting evaluation: {path}")
        values = {}
        for key, channel, factor, objective in (
                ("voltage", "voltage", 1000, 0), ("temperature", "cell_temperature", 1, 1)):
            rate_errors = []
            for rate, rate_name in zip(row["rates"], RATES, strict=True):
                series = rate[channel]
                if rate["rate"] != rate_name or not series["valid"] or series["time_s"] != list(range(0, 61, 10)):
                    raise ValueError(f"Invalid archive time series: {path}")
                error = [abs(a - b) for a, b in zip(series["predicted"], series["observed"], strict=True)]
                rate_errors.append((math.sqrt(math.fsum(x*x for x in error) / len(error)),
                                    math.fsum(error) / len(error)))
            rmse, mae = (math.fsum(x[i] for x in rate_errors) / len(RATES) for i in range(2))
            if not math.isclose(rmse, row["objectives"][objective], rel_tol=1e-10, abs_tol=1e-12):
                raise ValueError(f"Objective mismatch: {path}")
            values[f"{key}_mae"] = factor * mae
        records.append({**{k: row[k] for k in ("parameters", "evaluation_id", "objectives", "costs")},
                        **values, "x": list(space.normalize(row["parameters"])), "rates": RATES,
                        "source_sha256": digest(path)})
    ids = {r["evaluation_id"] for r in records}
    if len(ids) != 16 or len({tuple(r["x"]) for r in records}) != 16 or not (
            len(pool["selected_ids"]) == 8 and set(pool["selected_ids"]) <= ids):
        raise ValueError(f"Invalid candidate or historical GP subset: {seed}")
    return {"seed": seed, "initial_cost": 48, "records": records,
            "historical_gp_ids": pool["selected_ids"], "archive_directory": str(run),
            "plan_file_sha256": pool["plan_file_sha256"]}


def main():
    sys.addaudithook(offline_only)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(EXPERIMENT / "analysis"):
        parser.error("Output must be under the Experiment 2 analysis directory")
    history = EXPERIMENT.parent / "01_ablation/raw" / CAMPAIGN
    data = read(ARCHIVE / "base-config.json")["parameters"]
    space = ParameterSpace.from_bounds(
        {n: [data[n]["lower"], data[n]["upper"]] for n in ELECTROTHERMAL_NAMES},
        {n: data[n]["transform"] for n in ELECTROTHERMAL_NAMES},
        {n: data[n]["unit"] for n in ELECTROTHERMAL_NAMES}, profile="electrothermal_4e2t")
    seeds = read(ARCHIVE / "selected_12_seeds.json")["order"]
    fixture = read(EXPERIMENT / "raw/smoke/physical-init.json")
    source = read(ARCHIVE / "protocol.json")["source_fingerprint"]
    pools = [pool_rows(seed, history, space, source, fixture["dataset"]) for seed in seeds]
    csvdir = history / "analysis-final-20261121"
    stored = {(int(r["seed"]), r["arm"]): r for r in csv_rows(csvdir / "per_seed_metrics.csv")}
    word = csv_rows(EXPERIMENT / "inputs/source_values.csv")
    actual_keys = {(int(r["seed"]), r["method"], r["metric"]) for r in word}
    expected_keys = {(seed, m, metric) for seed in seeds for m in NAMES for metric in COLUMNS}
    if len(seeds) != 12 or len(word) != len(expected_keys) or actual_keys != expected_keys:
        raise ValueError("Missing, duplicate, or unexpected Word results")
    different = {}
    for r in word:
        original = Decimal(r["value"])
        archived = Decimal(stored[int(r["seed"]), NAMES[r["method"]]][COLUMNS[r["metric"]]])
        if abs(original - archived) > Decimal(5).scaleb(original.as_tuple().exponent - 1):
            different[r["method"]] = different.get(r["method"], 0) + 1

    early_different = {}
    for r in csv_rows(csvdir / "candidate_trajectories.csv"):
        seed, arm, calls = int(r["seed"]), r["arm"], int(r["cumulative_DFN"])
        if seed in seeds and arm in {"A00", "A11"}:
            early_different.setdefault((seed, arm), []).append((calls, float(r["HV"])))
    fixed_interval_differences = {}
    for (seed, arm), trace in early_different.items():
        xs, ys = zip((0, 0.), *trace)
        fixed = step_auc(xs, ys, 48, 78)
        archived = float(stored[seed, arm]["HV_AUC_rounds_0_10"])
        if not math.isclose(fixed, archived, rel_tol=0, abs_tol=1e-12):
            fixed_interval_differences[arm] = fixed_interval_differences.get(arm, 0) + 1
    for pool in pools:
        trace = early_different[pool["seed"], "A00"]
        if not math.isclose(hv([r["objectives"] for r in pool["records"]]), trace[15][1],
                            rel_tol=0, abs_tol=1e-12) or trace[15][0] != 48:
            raise ValueError("Archived initialization HV does not reproduce")
    passed = read(EXPERIMENT / "analysis/smoke-summary.json")["methods"]
    live = {m: read(EXPERIMENT / "raw/live-api-smoke" / f"{name}.json")
            for m, name in (("LMABO", "lmabo-retest"), ("LGBO", "lgbo"))}
    if not (all(passed[m]["status"] == "pass" for m in METHODS)
            and all(r["status"] == "pass" and r["api_requests"] == 1 and r["api"]["parsed"]
                    and r["new_DFN_calls"] == 3 for r in live.values())):
        raise ValueError("An optimizer failed its prerequisite smoke test")
    report = {"status": "inputs_verified_not_formal_ready", "formal_started": False,
              "seed_order": seeds, "source": source, "data": fixture["dataset"],
              "saved_initial_DFN_calls": 48 * len(pools),
              "formal_DFN_budget_including_initialization": 198,
              "additional_DFN_budget_per_run": 150,
              "word_cells_outside_display_precision_by_method": different,
              "fixed_48_78_early_auc_differences_from_original_by_arm": fixed_interval_differences,
              "validated_smoke_methods": list(METHODS),
              "new_API_requests": 0, "new_DFN_calls": 0, "initialization": pools}
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    print(json.dumps({k: v for k, v in report.items() if k != "initialization"}, indent=2))


if __name__ == "__main__":
    main()
