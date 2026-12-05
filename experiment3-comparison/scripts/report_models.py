"""Read-only Experiment 3 analysis using the Experiment 1 metric definitions."""
import argparse
from functools import partial
import hashlib
import json
from pathlib import Path
import statistics
import sys
from unittest.mock import patch
from urllib.parse import urlsplit

from run_models import EXPERIMENT, LEGACY, SOURCE, FactorialBudget, read, scoped_plan, utc, write
from resume_models import KIMI_NEW, KIMI_OLD, PROVIDER_GENERATION, attempts as seed_attempts

sys.path.insert(0, str(SOURCE / "src"))
import analyze as ablation
import analyze_et_factorial_validation as factorial
import analyze_et_three_arm_validation as core
import worker_v3
from llmbo_para.config import parameter_space_from_config
from llmbo_para.electrothermal_data import dataset_from_dict
from llmbo_para.electrothermal_evaluation import result_from_dict
from llmbo_para.electrothermal_provenance import verify_evaluation
from metrics import front, holm, paired_statistics
import numpy as np


def attempt_archive(directory, payload):
    artifact = payload["artifact_task"]
    files = list((directory / "gateway-attempts" / artifact).glob("*/http"))
    numbered = sorted(files, key=lambda path: int(path.parent.name))
    if [int(path.parent.name) for path in numbered] != list(range(1, len(files) + 1)) or not 1 <= len(files) <= 6:
        raise ValueError("Physical attempt sequence differs")
    from transport import retryable

    evidence = [read(path / f"{artifact}.supervision.json") for path in numbered]
    if not all(retryable(event) for event in evidence[:-1]):
        raise ValueError("A terminal response was retried")
    hashes = set()
    for path in numbered:
        request = path / f"{artifact}.request.json"
        if request.exists():
            wire = json.dumps(read(request)["body"], sort_keys=True).encode()
            hashes.add(hashlib.sha256(wire).digest())
    if len(hashes) > 1:
        raise ValueError("A retry changed the wire payload")
    return evidence


def physical_attempts(output, model, seed, label, phase_status):
    attempts = ablation.jsonlines(output / "telemetry/http-attempts.jsonl")
    provider = gateway_host(output)
    for row in attempts:
        raw_file = (output / "gateway-attempts" / row["artifact"] / str(row["attempt"])
                    / "http" / (row["artifact"] + ".response.json"))
        raw = read(raw_file) if raw_file.exists() else {}
        row.update(model=model, seed=seed, phase=label, phase_status=phase_status,
                   supplier_usage=raw.get("usage"), reported_model=raw.get("model"), provider=provider)
    return attempts


def gateway_host(output):
    endpoint = read(output / "manifest.json")["config"]["llm"]["endpoint"]
    return urlsplit(endpoint).hostname


def backend_fields(warmstart, region):
    return {"warmstart_provider": warmstart, "region_provider": region,
            "mixed_provider": bool(region and warmstart != region)}


def provider_key(row):
    return row["warmstart_provider"], row["region_provider"]


def phase_data(phase, model, seed, label):
    output = Path(phase["worker"]["run_directory"])
    with patch.object(worker_v3, "gateway_attempts", attempt_archive):
        costs, requests = ablation.phase_costs(output)
    if phase["charges"] != {"DFN": costs["DFN"], "API": costs["actual_HTTP_attempts"]}:
        raise ValueError("Per-phase charge ledger differs from recorded requests or solves")
    attempts = physical_attempts(output, model, seed, label, phase["status"])
    if len(attempts) != phase["charges"]["API"]:
        raise ValueError("Physical HTTP telemetry count differs from ledger")
    return output, costs, requests, attempts


def load_bundles(root, plan, rounds):
    bundles, slots, phase_rows, requests, attempts = [], [], [], [], []
    for route in plan["routes"]:
        route_path = root / "parallel" / "routes" / f"{route}.json"
        route_state = read(route_path) if route_path.exists() else {}
        for seed in plan["seeds"]:
            folder = root / route / f"s{seed}"
            archive = seed_attempts(folder)
            state = archive[-1][1] if archive else {"phases": {}}
            phases = state["phases"]
            for index, (attempt_dir, attempt_state) in enumerate(archive):
                for label, phase in attempt_state["phases"].items():
                    if phase["status"] != "completed":
                        recovered = phases.get(label, {})
                        if recovered.get("recovered_from") == str(attempt_dir):
                            if recovered["status"] != "completed" or recovered["charges"] != phase["charges"]:
                                raise ValueError("Recovered phase costs differ from the original charge ledger")
                            continue
                        outcome = "failed_before_retry" if index + 1 < len(archive) else phase["status"]
                        history, charge = archived_phase(attempt_dir / label, route, seed, label, phase, outcome)
                        attempts.extend(history)
                        phase_rows.append(charge)
            loaded = {}
            for label, phase in phases.items():
                if phase["status"] != "completed":
                    continue
                output, costs, calls, physical = phase_data(phase, route, seed, label)
                provider = gateway_host(output) if label != "A10" else None
                phase_rows.append({"model": route, "seed": seed, "phase": label,
                                   "status": "completed", "charges": phase["charges"],
                                   "phase_wall_s": phase["wall_s"], "provider": provider, **costs})
                requests.extend({"model": route, "seed": seed, "phase": label, "provider": provider, **r} for r in calls)
                attempts.extend(physical)
                loaded[label] = (output, costs)
            pool_state = phases.get("llm_v3", {})
            if "llm_v3" in loaded:
                with patch.object(core, "verify_objectives", partial(core.verify_objectives, rates=ablation.RATES)):
                    initial = factorial.verify_pool(pool_state["worker"])
            for arm in plan["arms"]:
                record = phases.get(arm)
                backends = backend_fields(gateway_host(loaded["llm_v3"][0]) if "llm_v3" in loaded else None,
                                          gateway_host(loaded["A11"][0]) if arm == "A11" and "A11" in loaded else None)
                slots.append({"model": route, "seed": seed, "arm": arm,
                              "status": record["status"] if record else "unavailable",
                              "pair_status": state.get("status", "pending"),
                              "reason": (record or pool_state).get("reason") or
                              (route_state.get("reason") if not record else None), **backends})
                if arm not in loaded:
                    continue
                directory, costs = loaded[arm]
                config = read(directory / "manifest.json")["config"]
                space = parameter_space_from_config(config)
                dataset = dataset_from_dict(read(directory / "electrothermal-input.json"))
                records = [read(p) for p in sorted((directory / "electrothermal-evaluations").glob("*.json"))]
                rounds_data = [read(p) for p in sorted((directory / "mo-rounds").glob("*.json"))]
                case = record["worker"]
                if (not read(directory / "audit.json")["passed"] or costs["GP_fits"] != rounds
                        or len(records) != rounds + 8 or len(rounds_data) != rounds
                        or case["selected_ids"] != pool_state["worker"]["selected_ids"]
                        or case["initial_file_sha"] != pool_state["worker"]["plan_file_sha256"]):
                    raise ValueError("Arm does not match its signed initialization or fixed round budget")
                for item in records:
                    verify_evaluation(result_from_dict(item), dataset)
                    core.verify_objectives(item, rates=ablation.RATES)
                by_id = {r["evaluation_id"]: r for r in records}
                pool_costs = loaded["llm_v3"][1]
                bundles.append({"seed": seed, "arm": arm, "model": route, "initial": initial,
                                "ordered": [by_id[r["evaluation_id"]] for r in rounds_data],
                                "rounds": rounds_data, "normalize": space.normalize, "config": config,
                                "costs": costs, "pool_costs": pool_costs, "GP_initial_ids": case["selected_ids"],
                                "shared_init_quality": read(loaded["llm_v3"][0] / "factorial-initialization.json"),
                                **backends})
    return bundles, slots, phase_rows, requests, attempts


def archived_phase(directory, route, seed, label, phase, status):
    attempts = []
    for archived in directory.glob("*/manifest.json"):
        attempts.extend(physical_attempts(archived.parent, route, seed, label, status))
    return attempts, {"model": route, "seed": seed, "phase": label, "status": status,
                      "charges": phase["charges"], "reason": phase["reason"]}


def paired_rows(rows, plan):
    by_key = {(r["model"], r["arm"], r["seed"]): r for r in rows if not r["mixed_provider"]}
    baseline = plan["reference_route"]
    contrasts = [((model, arm), (baseline, arm), "backend")
                 for model in plan["routes"] if model != baseline for arm in plan["arms"]]
    contrasts += [((model, "A11"), (model, "A10"), "region") for model in plan["routes"]]
    metrics = ("HV_at_198_DFN_calls", "HV_AUC_0_198_DFN_calls")
    output = []
    for left, right, kind in contrasts:
        groups = {}
        for seed in plan["seeds"]:
            a, b = by_key.get((*left, seed)), by_key.get((*right, seed))
            if a is not None and b is not None:
                groups.setdefault((provider_key(a), provider_key(b)), []).append((a, b))
        for (left_providers, right_providers), pairs in (groups or {(None, None): []}).items():
            for metric in metrics:
                n = len(pairs)
                row = {"left": list(left), "right": list(right), "kind": kind, "metric": metric,
                       "left_providers": left_providers, "right_providers": right_providers,
                       "n": n, "missing_pairs": len(plan["seeds"]) - n}
                if n >= 2:
                    lhs = [a[metric] for a, _ in pairs]
                    rhs = [b[metric] for _, b in pairs]
                    row.update(paired_statistics(lhs, rhs))
                    rng = np.random.default_rng(plan["metrics"]["paired_bootstrap_seed"])
                    indices = rng.integers(n, size=(plan["metrics"]["paired_bootstrap_resamples"], n))
                    diff = np.asarray(lhs) - np.asarray(rhs)
                    row["paired_CI95"] = np.quantile(diff[indices].mean(axis=1), [.025, .975]).tolist()
                output.append(row)
    # Unavailable planned tests occupy a slot in their original family.
    for kind in ("backend", "region"):
        family = [r for r in output if r["kind"] == kind]
        adjusted = holm([r.get("permutation_p_two_sided", 1) for r in family])
        for row, p in zip(family, adjusted):
            if "permutation_p_two_sided" in row:
                row["Holm_p"] = p
    return output


def summarize_targets(targets, plan):
    groups = {}
    fields = ("model", "arm", "target_kind", "threshold_U_or_HV", "threshold_T",
              "warmstart_provider", "region_provider", "mixed_provider")
    for row in targets:
        key = tuple(row[field] for field in fields)
        groups.setdefault(key, []).append(row)

    total = len(plan["seeds"])
    rows = []
    for key, events in groups.items():
        hits = [r["calls_among_hits"] for r in events if r["hit"]]
        rows.append(dict(zip(fields, key)) | {
            "planned_seeds": total,
            "completed_seeds": len(events),
            "missing_or_interrupted_seeds": total - len(events),
            "confirmed_hits_from_completed_seeds": len(hits),
            "confirmed_hit_rate_of_planned_seeds": len(hits) / total,
            "mean_DFN_calls_among_hits": statistics.fmean(hits) if hits else None,
            "mean_capped_DFN_calls_completed_seeds": statistics.fmean(r["capped_calls"] for r in events),
        })
    return rows


def excluded_charges(root, frozen, active):
    rows = []
    for model in dict.fromkeys((*frozen["routes"], *active["routes"])):
        superseded = model not in active["routes"]
        seeds = frozen["seeds"] if superseded else frozen["seeds"][len(active["seeds"]):]
        for seed in seeds:
            folder = root / model / f"s{seed}"
            paths = [folder / "budget.jsonl", *sorted(folder.glob("*/budget.jsonl"))]
            for path in paths:
                if not path.is_file():
                    continue
                with path.open(encoding="utf8") as stream:
                    phases = json.loads(stream.readline())["phases"]
                state = FactorialBudget(path, phases=phases).state()
                result = path.parent / "result.json"
                rows.append({"model": model, "seed": seed, "attempt": str(path.parent.relative_to(folder)),
                             "exclusion": "superseded_model" if superseded else "outside_seed_panel",
                             "recorded_status": read(result).get("status") if result.exists() else None,
                             **state["counts"], "budget_ledger": str(path)})
    return rows


def report(root, output):
    manifest = read(root / "manifest.json")
    if manifest["mode"] != "formal" or manifest["rounds"] != 50:
        raise ValueError("Only the formal fixed-budget experiment can enter this report")
    frozen = manifest["design"]
    plan = scoped_plan(root, frozen)
    replacement = root / "parallel" / PROVIDER_GENERATION / KIMI_NEW / "launch.json"
    if replacement.is_file() and (root / "parallel" / "routes" / f"{KIMI_NEW}.json").is_file():
        note = read(replacement)
        if note["supersedes_model"] != KIMI_OLD or note["model"] != KIMI_NEW:
            raise ValueError("Invalid Kimi model replacement provenance")
        plan = plan | {"routes": [KIMI_NEW if route == KIMI_OLD else route for route in plan["routes"]]}
    bundles, slots, costs, calls, attempts = load_bundles(root, plan, manifest["rounds"])
    extra_costs = excluded_charges(root, frozen, plan)
    reference = front([r["objectives"] for bundle in bundles for r in ablation.prefix_records(bundle)])
    rows, targets = [], []
    specs = {"HV": plan["metrics"]["target_hv"], "voltage_RMSE_mV": [],
             "joint_RMSE_mV_K": plan["metrics"]["target_joint_rmse_mV_K"]}
    for bundle in bundles:
        row, trace, _, _ = ablation.summarize_bundle(bundle, reference)
        row.pop("HV_ref_10mV_0p1K")
        row.pop("HV_ref_1000mV_10K")
        row["model"] = bundle["model"]
        backends = backend_fields(*provider_key(bundle))
        row.update(backends)
        row["initial_HV"] = trace["stages"][0]["HV"]
        row["warmstart_DFN_valid_LLM_proposals"] = sum(
            o["kind"] == "llm" for o in bundle["shared_init_quality"]["origins"])
        rows.append(row)
        targets.extend({"model": bundle["model"], **backends, **entry}
                       for entry in ablation.target_rows(bundle, trace, specs))
    summary = []
    for model in plan["routes"]:
        for arm in plan["arms"]:
            groups = {}
            for row in rows:
                if row["model"] == model and row["arm"] == arm:
                    groups.setdefault(provider_key(row), []).append(row)
            for endpoints, group in (groups or {(None, None): []}).items():
                for metric in sorted((ablation.HIGHER | ablation.LOWER) | {"initial_HV"}):
                    values = [r[metric] for r in group]
                    summary.append({"model": model, "arm": arm, "metric": metric, "n": len(values),
                                    **backend_fields(*endpoints), "mean": statistics.fmean(values) if values else None,
                                    "SD": statistics.stdev(values) if len(values) > 1 else None})
    output.mkdir(parents=True, exist_ok=False)
    phase_charges = {"completed_phase_charges": {"DFN": 0, "API": 0},
                     "archived_phase_charges": {"DFN": 0, "API": 0}}
    for row in costs:
        if row.get("charges"):
            field = "completed_phase_charges" if row["status"] == "completed" else "archived_phase_charges"
            for key in ("DFN", "API"):
                phase_charges[field][key] += row["charges"][key]
    parallel_status = root / "parallel" / "status.json"
    write(output / "report_manifest.json", {"created_utc": utc(), "source": str(root),
          "queue_snapshot": read(parallel_status if parallel_status.exists() else root / "status.json"),
          "active_routes": plan["routes"],
          "active_seeds": plan["seeds"], "planned_model_seed_pairs": len(plan["routes"]) * len(plan["seeds"]),
          "planned_arms": len(slots), "completed_arms": len(bundles),
          "scope": "completed arms; other slots listed separately",
          "supplier_policy": "stratified by actual providers; mixed-provider arms excluded from paired tests",
          "IGD_plus_reference": reference, "tariff": None,
          "excluded_seed_charges": {k: sum(row[k] for row in extra_costs if row["exclusion"] == "outside_seed_panel")
                                    for k in ("DFN", "API")},
          "superseded_model_charges": {k: sum(row[k] for row in extra_costs if row["exclusion"] == "superseded_model")
                                       for k in ("DFN", "API")},
          **phase_charges})
    tables = {"per_seed_metrics": rows, "phase_costs": costs, "api_logical_calls": calls,
              "api_physical_attempts": attempts, "targets": targets, "target_summary": summarize_targets(targets, plan),
              "summary": summary, "excluded_seed_costs": extra_costs,
              "paired": paired_rows(rows, plan), "coverage": slots}
    for name, data in tables.items():
        if data:
            ablation.csv_write(output / (name + ".csv"), data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report(EXPERIMENT / "runs" / "formal-v1", args.output)
