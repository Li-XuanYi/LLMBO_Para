"""Read-only formal-study analysis; never sends API requests or starts a solver."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import csv
from functools import partial
import json
import math
from pathlib import Path, PurePosixPath
import statistics
import sys
from unittest.mock import patch

import numpy as np

from common import ARMS, MAIN_BUDGET, POOL, PROJECT, RATES, ROUNDS, SEEDS, SOURCE, read, sha, utc, write
from metrics import (
    REFERENCE, distance, front, holm, hv, hv_independent, paired_statistics,
    representative, scalar, step_auc, step_value,
)

NAMES = {"A00": "BO", "A10": "WarmStart + BO", "A01": "BO + Region", "A11": "WarmStart + BO + Region"}
HIGHER = {"HV_at_198_DFN_calls", "HV_AUC_0_198_DFN_calls", "HV_after_50_rounds",
          "HV_AUC_rounds_0_10", "balanced_gain_AUC_0_198_calls"}
LOWER = {
    "log10_HV_gap", "IGD", "IGD_plus", "representative_voltage_RMSE_mV",
    "representative_temperature_RMSE_K", "representative_voltage_MAE_mV",
    "representative_temperature_MAE_K", "min_voltage_RMSE_mV", "min_temperature_RMSE_K",
    "balanced_scalar_AUC_after_initialization", "DFN_attributed", "API_attributed",
    "DFN_simulation_s", "GP_fit_s", "LLM_request_s", "wall_clock_compute_attributed_s",
}


def csv_write(path, rows):
    if not rows:
        raise ValueError("Refusing an empty data table")
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows({k: json.dumps(v, separators=(",", ":")) if isinstance(v, (dict, list)) else v
                          for k, v in row.items()} for row in rows)


def origin(path, root):
    value = Path(path)
    if value.exists():
        return value
    remote = PurePosixPath(PROJECT.as_posix()) / "runs" / root.name
    try:
        return root.joinpath(*PurePosixPath(path).relative_to(remote).parts)
    except ValueError:
        raise ValueError("Archived path is outside the formal experiment") from None


def jsonlines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()] if path.exists() else []


def request_costs(directory):
    from worker_v3 import gateway_attempts

    requests, tokens = [], []
    payloads = sorted((directory / "llm").glob("*.payload.json"))
    telemetry = jsonlines(directory / "telemetry/llm.jsonl")
    if len(telemetry) != len(payloads):
        raise ValueError("API observation count differs from archived payloads")
    for ordinal, file in enumerate(payloads):
        payload, row = read(file), telemetry[ordinal]
        outcome = read(directory / f"llm/{ordinal:06d}.outcome.json")
        if row["ordinal"] != ordinal or row["outcome"] != outcome:
            raise ValueError("API observation and native outcome differ")
        raw_file = directory / "http" / (payload["artifact_task"] + ".response.json")
        raw = read(raw_file) if raw_file.exists() else {}
        usage = raw.get("usage")
        if usage is not None and not isinstance(usage, dict):
            raise ValueError("Unexpected supplier usage object")
        numeric = {k: v for k, v in (usage or {}).items()
                   if k in ("prompt_tokens", "completion_tokens", "total_tokens")
                   and type(v) is int and v >= 0}
        tokens.append(numeric)
        attempts = gateway_attempts(directory, payload)
        requests.append({
            "run_directory": str(directory), "ordinal": ordinal, "task": payload["task"],
            "invalid": row["invalid"], "elapsed_s": row["elapsed_s"],
            "configured_model": read(directory / "manifest.json")["config"]["llm"]["model"],
            "reported_model": raw.get("model"), "status": outcome["status"],
            "reason": outcome.get("reason"), "protocol_issue": outcome.get("protocol_issue"),
            "finish_reason": raw.get("choices", [{}])[0].get("finish_reason"),
            "HTTP_attempts": len(attempts) or 1,
            "gateway_retry_statuses": [r["http_status"] for r in attempts[:-1]],
            "usage_available": usage is not None, "usage_raw": usage, **numeric,
        })
    physical = sum(r["HTTP_attempts"] for r in requests)
    result = {"API_requests": len(payloads), "actual_HTTP_attempts": physical,
              "gateway_retries": physical - len(payloads),
              "LLM_request_s": math.fsum(r["elapsed_s"] for r in requests),
              "invalid_API": sum(r["invalid"] for r in requests),
              "responses_with_usage": sum(r["usage_available"] for r in requests)}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        available = [r[key] for r in tokens if key in r]
        result[key] = sum(available) if available else None
        result[key + "_coverage"] = len(available)
    return result, requests


def phase_costs(directory):
    records = [read(p) for p in sorted((directory / "electrothermal-evaluations").glob("*.json"))]
    events = [e for e in jsonlines(directory / "events.jsonl")
              if e.get("type") == "electrothermal_evaluation_saved"]
    if len(records) != len(events):
        raise ValueError("Evaluation archive and order ledger differ")
    actual = [(r, e) for r, e in zip(records, events) if not e["cached"]]
    solver = sum(r["costs"]["solver_calls"] for r, _ in actual)
    native = read(directory / "electrothermal-summary.json")["costs"]
    if solver != native["solver_calls"]:
        raise ValueError("DFN cost ledger differs from actual attempts")
    api, requests = request_costs(directory)
    if api["API_requests"] != native["llm_requests"]:
        raise ValueError("API charge ledger differs from ordered requests")
    fits = jsonlines(directory / "telemetry/gp-fit.jsonl")
    if any(row["status"] != "completed" or row["elapsed_s"] < 0 for row in fits):
        raise ValueError("Failed or invalid GP timing observation")
    compute = read(directory / "telemetry/compute.json")
    result = {
        **api, "DFN": solver,
        "DFN_simulation_s": math.fsum(a["elapsed_s"] for r, _ in actual for rate in r["rates"]
                                     for a in rate["attempts"]),
        "GP_fit_s": math.fsum(row["elapsed_s"] for row in fits), "GP_fits": len(fits),
        "wall_clock_compute_s": compute["elapsed_s_before_deep_audit"],
        "candidate_attempts_actual": len(actual),
    }
    result["other_compute_s"] = (result["wall_clock_compute_s"] - result["DFN_simulation_s"]
                                 - result["GP_fit_s"] - result["LLM_request_s"])
    if result["other_compute_s"] < -.01:
        raise ValueError("Recorded component timings exceed compute wall time")
    return result, requests


def collect(root, allow_partial):
    sys.path[:0] = [str(SOURCE / "src"), str(SOURCE / "scripts")]
    from llmbo_para.config import parameter_space_from_config
    from llmbo_para.electrothermal_audit import audit_electrothermal_run
    from llmbo_para.electrothermal_data import dataset_from_dict
    from llmbo_para.electrothermal_evaluation import result_from_dict
    from llmbo_para.electrothermal_provenance import verify_evaluation
    import analyze_et_factorial_validation as factorial
    import analyze_et_three_arm_validation as core

    protocol = read(root / "protocol.json")
    if protocol["seeds"] != list(SEEDS) or protocol["fit_rates"] != list(RATES):
        raise ValueError("Unexpected formal task")
    states = []
    for seed in SEEDS:
        path = root / f"s{seed}/result.json"
        if not path.exists() or read(path)["status"] != "completed":
            if allow_partial:
                continue
            raise ValueError(f"Seed {seed} is incomplete")
        states.append(read(path))
    if not allow_partial and read(root / "status.json")["status"] != "completed":
        raise ValueError("Campaign is not complete")
    if not states:
        raise ValueError("No complete four-arm seeds to analyze")
    bundles, cost_rows, request_rows, verification = [], [], [], []
    for state in states:
        seed, pool_records, pool_costs, firsts, weights = state["seed"], {}, {}, {}, {}
        for kind, entry in state["pools"].items():
            pool = deepcopy(entry)
            pool["run_directory"] = str(origin(pool["run_directory"], root))
            pool["plan_path"] = str(origin(pool["plan_path"], root))
            with patch.object(core, "verify_objectives", partial(core.verify_objectives, rates=RATES)):
                pool_records[kind] = factorial.verify_pool(pool)
            costs, requests = phase_costs(Path(pool["run_directory"]))
            pool_costs[kind] = costs
            cost_rows.append({"seed": seed, "phase": kind,
                              "phase_wall_clock_including_audit_s": state["phases"][kind]["elapsed_s"], **costs})
            request_rows.extend({"seed": seed, "phase": kind, **r} for r in requests)
        for arm in ARMS:
            case = state["arms"][arm]
            directory = origin(case["run_directory"], root)
            if case["BO_rounds"] != ROUNDS or not case["audit_passed"]:
                raise ValueError("Arm budget or native deep audit failed")
            native_audit = read(directory / "audit.json")
            if not native_audit["passed"]:
                raise ValueError("Archived audit is not passing")
            proof = audit_electrothermal_run(directory, deep=False)
            if not proof["passed"]:
                raise ValueError("Independent archive replay failed: " + str(proof.get("errors")))
            cfg = read(directory / "manifest.json")["config"]
            dataset = dataset_from_dict(read(directory / "electrothermal-input.json"))
            space = parameter_space_from_config(cfg)
            records = [read(p) for p in sorted((directory / "electrothermal-evaluations").glob("*.json"))]
            for r in records:
                verify_evaluation(result_from_dict(r), dataset)
                core.verify_objectives(r, rates=RATES)
            rounds = [read(p) for p in sorted((directory / "mo-rounds").glob("*.json"))]
            by_id = {r["evaluation_id"]: r for r in records}
            if len(rounds) != ROUNDS or len(records) != ROUNDS + 8:
                raise ValueError("Missing ordered evaluations")
            initial = pool_records[POOL[arm]]
            ordered = [by_id[e["evaluation_id"]] for e in rounds]
            firsts[arm] = {k: rounds[0]["context"][k] for k in ("scalarization", "gp_state", "pool")}
            weights[arm] = [e["context"]["scalarization"]["weights"] for e in rounds]
            if case["selected_ids"] != state["pools"][POOL[arm]]["selected_ids"]:
                raise ValueError("Signed initialization pairing differs")
            costs, requests = phase_costs(directory)
            if costs["GP_fits"] != ROUNDS:
                raise ValueError("A sequential GP fit timing is missing")
            if costs["API_requests"] != (ROUNDS if arm in ("A01", "A11") else 0):
                raise ValueError("Original per-round Region request schedule changed")
            invalid_limit = read(directory / "provider-validity.json")[
                "stop_at_cumulative_invalid"] if requests else protocol[
                    "stop_at_cumulative_invalid_per_arm"]
            if invalid_limit not in (6, 10):
                raise ValueError("Unexpected phase invalid-reply threshold")
            if costs["invalid_API"] >= invalid_limit:
                raise ValueError("Invalidated arm cannot enter a completed comparison")
            cost_rows.append({"seed": seed, "phase": arm,
                              "phase_wall_clock_including_audit_s": state["phases"][arm]["elapsed_s"], **costs})
            request_rows.extend({"seed": seed, "phase": arm, **r} for r in requests)
            bundles.append({"seed": seed, "arm": arm, "initial": initial, "ordered": ordered,
                            "rounds": rounds, "directory": directory, "normalize": space.normalize,
                            "costs": costs, "pool_costs": pool_costs[POOL[arm]], "config": cfg,
                            "GP_initial_ids": case["selected_ids"]})
        if firsts["A00"] != firsts["A01"] or firsts["A10"] != firsts["A11"]:
            raise ValueError("Paired first numerical contexts differ")
        if len({json.dumps(w) for w in weights.values()}) != 1:
            raise ValueError("Paired weight schedules differ")
        actual = {k: sum(r[k] for r in cost_rows if r["seed"] == seed)
                  for k in ("DFN", "actual_HTTP_attempts")}
        retained = state.get("analysis_counts", state["counts"])
        if actual != {"DFN": retained["DFN"], "actual_HTTP_attempts": retained["API"]}:
            raise ValueError("Seed budget ledger disagrees with physical phase costs")
        verification.append({"seed": seed, "complete_four_arms": True, "paired_contexts": True,
                             "rounds_each_arm": ROUNDS, "actual_calls_verified": actual,
                             "raw_curve_RMSE_reproduced": True, "native_archive_audits": True})
    return protocol, bundles, cost_rows, request_rows, verification


def trajectory(bundle):
    history, xs, values, rows, stages = [], [0], [0.], [], []
    scalar_values = [.55]
    calls, iteration, competitive, valid = 0, 0, 0, 0
    for index, record in enumerate([*bundle["initial"], *bundle["ordered"]]):
        is_initial = index < len(bundle["initial"])
        calls += record["costs"]["solver_calls"]
        old_hv = values[-1]
        if record["objectives"] is not None:
            history.append(record)
            valid += 1
        points = [r["objectives"] for r in history]
        quality = hv(points)
        if abs(quality - hv_independent(points)) >= 1e-12 or quality + 1e-12 < old_hv:
            raise ValueError("Independent HV disagrees or cumulative quality decreased")
        improved = quality > old_hv + 1e-12
        competitive += int(improved)
        chosen = representative(history, bundle["normalize"])
        raw_scalar = scalar(chosen["objectives"]) if chosen else None
        xs.append(calls)
        values.append(quality)
        scalar_values.append(min(.55, raw_scalar) if raw_scalar is not None else .55)
        row = {"seed": bundle["seed"], "arm": bundle["arm"], "evaluation_ordinal": index + 1,
               "phase": "initialization" if is_initial else "BO", "BO_round": iteration if is_initial else iteration + 1,
               "cumulative_DFN": calls, "HV": quality,
               "candidate_U_RMSE_V": record["objectives"][0] if record["objectives"] else None,
               "candidate_T_RMSE_K": record["objectives"][1] if record["objectives"] else None,
               "valid": record["complete_pair_valid"], "competitive_HV_gain": improved,
               "balanced_scalar": raw_scalar, "representative_id": chosen["evaluation_id"] if chosen else None,
               "representative_U_RMSE_mV": chosen["objectives"][0] * 1000 if chosen else None,
               "representative_T_RMSE_K": chosen["objectives"][1] if chosen else None,
               "parameters": record["parameters"], "evaluation_id": record["evaluation_id"]}
        rows.append(row)
        if not is_initial:
            iteration += 1
        if index == len(bundle["initial"]) - 1 or not is_initial:
            stages.append({"round": iteration, "calls": calls, "HV": quality,
                           "balanced_scalar": raw_scalar})
    return {"xs": xs, "HV": values, "scalar_clipped_at_reference": scalar_values, "rows": rows, "stages": stages,
            "competitive": competitive, "valid": valid, "total": len(rows)}


def prefix_records(bundle, budget=MAIN_BUDGET):
    calls, result = 0, []
    for record in [*bundle["initial"], *bundle["ordered"]]:
        calls += record["costs"]["solver_calls"]
        if calls <= budget and record["objectives"] is not None:
            result.append(record)
    return result


def error_values(record):
    result = {}
    for name, channel, unit in (("voltage", "voltage", "mV"), ("temperature", "cell_temperature", "K")):
        factor = 1000 if unit == "mV" else 1
        result[f"representative_{name}_RMSE_{unit}"] = math.fsum(
            math.sqrt(math.fsum((a - b) ** 2 for a, b in zip(rate[channel]["predicted"], rate[channel]["observed"]))
                      / len(rate[channel]["observed"])) for rate in record["rates"]) / len(RATES) * factor
        result[f"representative_{name}_MAE_{unit}"] = math.fsum(
            math.fsum(abs(a - b) for a, b in zip(rate[channel]["predicted"], rate[channel]["observed"]))
            / len(rate[channel]["observed"]) for rate in record["rates"]) / len(RATES) * factor
    return result


def attributed_tokens(search, pool):
    result = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        coverage = search[key + "_coverage"] + pool[key + "_coverage"]
        requests = sum(phase.get("actual_HTTP_attempts", phase["API_requests"]) for phase in (search, pool))
        result[key + "_coverage"] = coverage
        result[key + "_attributed"] = (
            sum(phase[key] or 0 for phase in (search, pool))
            if coverage == requests else None)
    return result


def summarize_bundle(bundle, reference):
    trace = trajectory(bundle)
    prefix = prefix_records(bundle)
    attained = front([r["objectives"] for r in prefix])
    chosen = representative(prefix, bundle["normalize"])
    if chosen is None:
        raise ValueError("No valid representative exists at the common budget")
    quality = step_value(trace["xs"], trace["HV"], MAIN_BUDGET)
    pooled_hv = hv(reference)
    if quality > pooled_hv + 1e-12:
        raise ValueError("Pooled reference HV is smaller than an included run")
    init_calls = trace["stages"][0]["calls"]
    post_scalar = step_auc(
        [s["calls"] for s in trace["stages"]], [s["balanced_scalar"] for s in trace["stages"]],
        init_calls, max(init_calls + 1, MAIN_BUDGET))
    row = {
        "seed": bundle["seed"], "arm": bundle["arm"],
        "HV_at_198_DFN_calls": quality, "HV_AUC_0_198_DFN_calls": step_auc(
            trace["xs"], trace["HV"], 0, MAIN_BUDGET),
        "HV_after_50_rounds": trace["HV"][-1],
        "HV_AUC_rounds_0_10": math.fsum(s["HV"] for s in trace["stages"][:10]) / 10,
        "log10_HV_gap": math.log10(max(pooled_hv - quality, 1e-12)),
        "IGD": distance(attained, reference), "IGD_plus": distance(attained, reference, plus=True),
        "balanced_gain_AUC_0_198_calls": 1 - step_auc(
            trace["xs"], trace["scalar_clipped_at_reference"], 0, MAIN_BUDGET) / .55,
        "balanced_scalar_AUC_after_initialization": post_scalar,
        **error_values(chosen),
        "min_voltage_RMSE_mV": min(r["objectives"][0] for r in prefix) * 1000,
        "min_temperature_RMSE_K": min(r["objectives"][1] for r in prefix),
        "representative_id": chosen["evaluation_id"], "representative_parameters": chosen["parameters"],
        "DFN_attributed": bundle["costs"]["DFN"] + bundle["pool_costs"]["DFN"],
        "API_attributed": bundle["costs"]["API_requests"] + bundle["pool_costs"]["API_requests"],
        "actual_HTTP_attempts_attributed": sum(p["actual_HTTP_attempts"]
                                               for p in (bundle["costs"], bundle["pool_costs"])),
        "valid_candidates": trace["valid"], "competitive_candidates": trace["competitive"],
        "invalid_candidates": trace["total"] - trace["valid"],
        "region_requests": bundle["costs"]["API_requests"], "region_invalid": bundle["costs"]["invalid_API"],
        "region_valid_actions": sum(bool(e["region"] and e["region"]["action_valid"]) for e in bundle["rounds"]),
        "region_selection_changes": sum(bool(e["region"] and e["region"]["selection_changed"]) for e in bundle["rounds"]),
        "DFN_simulation_s": bundle["costs"]["DFN_simulation_s"] + bundle["pool_costs"]["DFN_simulation_s"],
        "GP_fit_s": bundle["costs"]["GP_fit_s"],
        "LLM_request_s": bundle["costs"]["LLM_request_s"] + bundle["pool_costs"]["LLM_request_s"],
        "wall_clock_compute_attributed_s": bundle["costs"]["wall_clock_compute_s"] + bundle["pool_costs"]["wall_clock_compute_s"],
        **attributed_tokens(bundle["costs"], bundle["pool_costs"]),
        "HV_ref_10mV_0p1K": hv([r["objectives"] for r in prefix], (.01, .1)),
        "HV_ref_1000mV_10K": hv([r["objectives"] for r in prefix], (1., 10.)),
    }
    selected = set(bundle.get("GP_initial_ids", [r["evaluation_id"] for r in bundle["initial"]]))
    formal_ids = {r["evaluation_id"] for r in bundle["ordered"]}
    row["HV_GP_history_at_198_calls"] = hv(
        [r["objectives"] for r in prefix if r["evaluation_id"] in selected | formal_ids])
    truths = [bundle["config"]["data"]["by_rate"][rate][channel]["provenance"]["known_parameters"]
              for rate in RATES for channel in ("voltage", "cell_temperature_k")]
    if any(truth != truths[0] for truth in truths):
        raise ValueError("Synthetic truth differs across observed channels or rates")
    parameter_names = [s.name for s in bundle["normalize"].__self__.specs]
    for name, estimated, truth in zip(parameter_names, chosen["parameters"], truths[0]):
        row[f"identified_{name}"] = estimated
        row[f"relative_error_percent_{name}"] = (estimated - truth) / truth * 100
        row[f"absolute_relative_error_percent_{name}"] = abs(estimated - truth) / truth * 100
    return row, trace, chosen, attained


def target_rows(bundle, trace, targets):
    result = []
    definitions = [("HV", value, None) for value in targets["HV"]]
    definitions += [("voltage_RMSE_mV", value, None) for value in targets["voltage_RMSE_mV"]]
    definitions += [("joint_RMSE_mV_K", u, t) for u, t in targets["joint_RMSE_mV_K"]]
    for kind, u, t in definitions:
        hit = None
        for row in trace["rows"]:
            if row["cumulative_DFN"] > MAIN_BUDGET:
                continue
            match = (row["HV"] >= u if kind == "HV" else
                     row["valid"] and row["candidate_U_RMSE_V"] * 1000 <= u and
                     (t is None or row["candidate_T_RMSE_K"] <= t))
            if match:
                hit = row["cumulative_DFN"]
                break
        result.append({"seed": bundle["seed"], "arm": bundle["arm"], "target_kind": kind,
                       "threshold_U_or_HV": u, "threshold_T": t, "hit": hit is not None,
                       "calls_among_hits": hit, "capped_calls": hit if hit is not None else MAIN_BUDGET})
    return result


def describe(rows):
    metrics = sorted(HIGHER | LOWER)
    result = []
    for arm in ARMS:
        items = [r for r in rows if r["arm"] == arm]
        for metric in metrics:
            values = [r[metric] for r in items]
            result.append({"arm": arm, "metric": metric, "n": len(values),
                           "mean": statistics.fmean(values), "SD": statistics.stdev(values) if len(values) > 1 else None,
                           "median": statistics.median(values), "min": min(values), "max": max(values)})
    return result


def comparisons(rows, complete):
    if not complete:
        return []
    by = {(r["seed"], r["arm"]): r for r in rows}
    primary = ["HV_at_198_DFN_calls", "HV_AUC_0_198_DFN_calls"]
    result = []
    for metric in [*primary, *sorted((HIGHER | LOWER) - set(primary))]:
        for baseline in ("A00", "A10", "A01"):
            value = paired_statistics(
                [by[s, "A11"][metric] for s in SEEDS], [by[s, baseline][metric] for s in SEEDS],
                higher=metric in HIGHER)
            result.append({"metric": metric, "left": "A11", "right": baseline,
                           "primary": metric in primary, **value})
    main = [r for r in result if r["primary"]]
    adjusted = holm([r["permutation_p_two_sided"] for r in main])
    for row, p in zip(main, adjusted):
        row["Holm_p_six_primary_tests"] = p
    return result


def markdown_table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |",
                      "| " + " | ".join("---" for _ in headers) + " |",
                      *["| " + " | ".join(map(str, row)) + " |" for row in rows]])


def analyze(root, output, allow_partial=False):
    protocol, bundles, costs, requests, checks = collect(root, allow_partial)
    output.mkdir(parents=True, exist_ok=True)
    reference = front([r["objectives"] for b in bundles for r in [*b["initial"], *b["ordered"]]
                       if r["objectives"] is not None])
    summary, curves, targets, representatives, fronts = [], [], [], [], []
    traces = []
    for bundle in bundles:
        row, trace, chosen, attained = summarize_bundle(bundle, reference)
        summary.append(row)
        curves.extend(trace["rows"])
        traces.append({"seed": bundle["seed"], "arm": bundle["arm"], **{k: trace[k] for k in ("xs", "HV", "stages")}})
        targets.extend(target_rows(bundle, trace, protocol["metrics"]["targets"]))
        representatives.append({"seed": bundle["seed"], "arm": bundle["arm"], "record": chosen})
        fronts.append({"seed": bundle["seed"], "arm": bundle["arm"], "points_V_K": attained})
    descriptive = describe(summary)
    complete = len(checks) == 30 and not allow_partial
    paired = comparisons(summary, complete)
    for name, rows in [
        ("per_seed_metrics.csv", summary), ("candidate_trajectories.csv", curves),
        ("targets_per_seed.csv", targets), ("physical_phase_costs.csv", costs),
        ("LLM_requests.csv", requests), ("descriptive_statistics.csv", descriptive),
    ]:
        if rows:
            csv_write(output / name, rows)
    if paired:
        csv_write(output / "paired_comparisons.csv", paired)
    target_summary = []
    for arm in ARMS:
        keys = {(r["target_kind"], r["threshold_U_or_HV"], r["threshold_T"]) for r in targets if r["arm"] == arm}
        for kind, u, t in sorted(keys, key=str):
            rows = [r for r in targets if (r["arm"], r["target_kind"], r["threshold_U_or_HV"], r["threshold_T"]) == (arm, kind, u, t)]
            hit_calls = [r["calls_among_hits"] for r in rows if r["hit"]]
            target_summary.append({"arm": arm, "target": kind, "threshold_U_or_HV": u, "threshold_T": t,
                                   "hits": len(hit_calls), "n": len(rows), "hit_rate": len(hit_calls) / len(rows),
                                   "mean_calls_among_hits": statistics.fmean(hit_calls) if hit_calls else None,
                                   "mean_capped_calls": statistics.fmean(r["capped_calls"] for r in rows)})
    csv_write(output / "target_summary.csv", target_summary)
    actual = {"DFN": sum(r["DFN"] for r in costs), "API": sum(r["actual_HTTP_attempts"] for r in costs),
              "algorithm_API_requests_retained": sum(r["API_requests"] for r in costs),
              "gateway_retries_retained": sum(r["gateway_retries"] for r in costs),
              "LLM_invalid": sum(r["invalid_API"] for r in costs),
              "prompt_tokens_available": sum(r["prompt_tokens"] or 0 for r in costs),
              "completion_tokens_available": sum(r["completion_tokens"] or 0 for r in costs),
              "total_tokens_available": sum(r["total_tokens"] or 0 for r in costs),
              "responses_with_usage": sum(r["responses_with_usage"] for r in costs),
              "coordinator_wall_clock_s": read(root / "status.json").get("elapsed_s"),
              "DFN_simulation_s_worker_sum": math.fsum(r["DFN_simulation_s"] for r in costs),
              "GP_fit_s_worker_sum": math.fsum(r["GP_fit_s"] for r in costs),
              "LLM_request_s_worker_sum": math.fsum(r["LLM_request_s"] for r in costs)}
    from recovery_accounting import accounting
    extra = accounting(root, [r["seed"] for r in checks])
    retained_cost = dict(actual)
    if extra["rows"]:
        csv_write(output / "recovery_extra_costs.csv", extra["rows"])
        if extra["requests"]:
            csv_write(output / "recovery_discarded_LLM_requests.csv", extra["requests"])
        for key in ("DFN", "API"):
            actual[key] += extra[key]
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            actual[key + "_available"] += sum(r.get(key) or 0 for r in extra["rows"])
        actual["LLM_invalid"] += sum(r.get("invalid_API", 0) for r in extra["rows"])
        actual["responses_with_usage"] += sum(r.get("responses_with_usage", 0) for r in extra["rows"])
        actual["LLM_request_s_worker_sum"] += sum(r.get("LLM_request_s", 0) for r in extra["rows"])
        actual["DFN_simulation_s_worker_sum"] += sum(r.get("saved_DFN_simulation_s", 0) for r in extra["rows"])
        actual["GP_fit_s_worker_sum"] += sum(r.get("recorded_GP_fit_s", 0) for r in extra["rows"])
        actual["interrupted_DFN_with_unknown_duration"] = sum(r.get("unsaved_charged_DFN", 0) for r in extra["rows"])
        actual["component_timing_coverage"] = "Includes saved discarded-attempt timings; unsaved interrupted solver durations unavailable"
        actual["coordinator_active_wall_clock_s"] = (
            actual["coordinator_wall_clock_s"]
            + read(root / "recovery-v1/original-status.json")["elapsed_s"])
        version = "recovery-v1"
        v2_snapshot = root / "recovery-v2/historical-status.json"
        if v2_snapshot.exists():
            actual["coordinator_active_wall_clock_s"] += read(v2_snapshot)["elapsed_s"]
            version = "recovery-v2"
        v3_snapshot = root / "recovery-v3/historical-status.json"
        if v3_snapshot.exists():
            actual["coordinator_active_wall_clock_s"] += read(v3_snapshot)["elapsed_s"]
            version = "recovery-v3"
        if complete:
            central = read(root / version / "actual-calls.json")
            if any(actual[k] != central["baseline"][k] + central["new_calls"][k] for k in ("DFN", "API")):
                raise ValueError("Actual campaign costs differ from shared recovery guard")
    payload = {
        "status": "complete" if complete else "interim_descriptive_only", "created_utc": utc(),
        "protocol_sha256": sha(root / "protocol.json"), "n_complete_four_arm_seeds": len(checks),
        "scope": protocol["data_kind"], "per_seed": summary, "descriptive": descriptive,
        "paired": paired, "checks": checks, "actual_campaign_cost": actual,
        "retained_complete_phase_cost": retained_cost,
        "recovery_extra_cost": {k: extra[k] for k in ("DFN", "API", "rows")},
        "empirical_reference": {"points_V_K": reference, "HV": hv(reference),
                                "normalization_V_K": list(REFERENCE),
                                "scope": "all completed four-arm seeds and all evaluated valid points"},
        "targets": target_summary, "target_runs": targets, "trajectories": traces, "fronts": fronts,
        "representatives": representatives,
        "analysis_definitions": {
            "AUC": "right-continuous quality from completed evaluations, not trapezoid interpolation",
            "balanced_gain_AUC": "1-mean(min(best balanced scalar,0.55)/0.55); empty history is "
                                 "anchored at engineering reference score 0.55; exploratory",
            "scalar_AUC_after_initialization": "unclipped best balanced scalar from completion of "
                                               "initial screening to common budget",
            "MAE": "mean of per-rate mean absolute residual; same seven-point observation grids",
            "fees": "Supplier tariff unavailable; token counts and requests reported",
            "timings": "DFN includes model preparation+solve+output extraction; compute excludes "
                       "deep audit; phase wall-clock includes verification; concurrent worker "
                       "times must not be summed as campaign end-to-end time",
            "reference_caution": "Pooled empirical front is not a proven true front; IGD measures "
                                 "agreement with this finite reference and includes self-contributions",
            "inference": "Only full frozen 30-seed dataset receives planned inferential tests",
            "recovery": "Only interrupted arms are rerun after service outage; identical initial "
                        "pools and frozen code. Discarded attempts never enter method quality "
                        "metrics or the empirical front; all incurred calls remain in actual costs.",
        },
    }
    write(output / "summary.json", payload)
    table = []
    for arm in ARMS:
        group = [r for r in summary if r["arm"] == arm]
        def fmt(key):
            values = [r[key] for r in group]
            return f"{statistics.fmean(values):.6f} +/- {statistics.stdev(values):.6f}" if len(values) > 1 else f"{values[0]:.6f}"
        table.append([NAMES[arm], len(group), fmt("HV_at_198_DFN_calls"), fmt("HV_AUC_0_198_DFN_calls"),
                      fmt("representative_voltage_RMSE_mV"), fmt("representative_temperature_RMSE_K")])
    text = "# Formal four-arm experiment\n\n"
    text += f"Status: {payload['status']}. Complete paired seeds: {len(checks)}/30.\n\n"
    text += "Synthetic DFN observations, 0.5C + 1C + 2C, 60 s, six parameters, 50 sequential rounds. "
    text += "Main HV reference is (100 mV, 1 K); the common accounted budget is 198 DFN calls including screening.\n\n"
    text += markdown_table(["Method", "n", "HV at 198 calls", "HV-AUC", "Representative U RMSE / mV",
                            "Representative T RMSE / K"], table)
    text += "\n\nEntries are mean +/- sample SD. RMSE describes a fixed balanced representative; "
    text += "HV describes all attained nondominated solutions, including screened initialization points.\n\n"
    text += f"Actual campaign cost for these complete seeds: {json.dumps(actual)}.\n\n"
    if extra["rows"]:
        text += f"Service-outage recovery adds {extra['DFN']} DFN and {extra['API']} API calls "
        text += "above retained method phases (including the provider check). Detailed preserved "
        text += "attempts and incomplete timing coverage are in recovery_extra_costs.csv. "
        text += "These extra costs do not extend any method's fixed optimization budget.\n\n"
    if paired:
        text += markdown_table(["Metric", "Contrast", "Mean difference", "95% paired CI", "W/T/L", "Holm p"], [
            [r["metric"], f'A11 - {r["right"]}', f'{r["mean_difference_left_minus_right"]:.6g}',
             f'[{r["paired_CI95"][0]:.6g}, {r["paired_CI95"][1]:.6g}]',
             f'{r["wins"]}/{r["ties"]}/{r["losses"]}', f'{r["Holm_p_six_primary_tests"]:.6g}']
            for r in paired if r["primary"]])
        text += "\n\n"
    text += "All prespecified secondary outcomes are retained in the CSV tables. No seed is replaced or "
    text += "selected based on its outcome. These optimization replicates do not establish generalization "
    text += "across cells, datasets, noise levels, or observation windows.\n"
    (output / "report.md").write_text(text, encoding="utf8")
    print(json.dumps({"status": payload["status"], "n": len(checks), "actual_calls": actual}), flush=True)
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    analyze(args.root.resolve(), args.output.resolve(), args.allow_partial)
