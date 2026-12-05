"""Audit a stopped campaign offline without treating partial seeds as results."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from functools import partial
import json
from pathlib import Path
import sys
from unittest.mock import patch

from analyze import csv_write, error_values, jsonlines, markdown_table, origin, phase_costs, trajectory
from common import ARMS, POOL, RATES, SEEDS, SOURCE, read, sha, utc, write
from metrics import representative


def audit(root, output):
    sys.path[:0] = [str(SOURCE / "src"), str(SOURCE / "scripts")]
    from et_factorial_budget import FactorialBudget
    import analyze_et_factorial_validation as factorial
    import analyze_et_three_arm_validation as core
    from llmbo_para.config import parameter_space_from_config
    from llmbo_para.electrothermal_audit import audit_electrothermal_run

    status, protocol = read(root / "status.json"), read(root / "protocol.json")
    if status["status"] != "failed_preserved" or not (root / "STOP.json").exists():
        raise ValueError("This tool requires preserved terminal failure evidence")
    for name, expected in protocol["tool_hashes"].items():
        if sha(root / "execution-code" / name) != expected:
            raise ValueError("Frozen execution source differs")
    output.mkdir(parents=True, exist_ok=True)
    seeds, phases, requests, completed = [], [], [], []
    total = Counter(DFN=0, API=0)
    for seed in SEEDS:
        directory = root / f"s{seed}"
        if not (directory / "result.json").exists():
            continue
        state, ledger_events = read(directory / "result.json"), jsonlines(directory / "budget.jsonl")
        ledger = FactorialBudget(directory / "budget.jsonl", phases=ledger_events[0]["phases"]).state()
        if ledger["counts"] != state["counts"] or ledger["phase"] is not None:
            raise ValueError("A terminal seed disagrees with its verified cost ledger")
        if ledger["origin"]["protocol_sha"] != sha(root / "protocol.json"):
            raise ValueError("Seed ledger is bound to a different protocol")
        total.update(ledger["counts"])
        charges, current = {}, None
        for event in ledger_events:
            if event["type"] == "begin":
                current = event["phase"]
                charges[current] = Counter(DFN=0, API=0)
            elif event["type"] == "charge":
                charges[current][event["kind"]] += 1
        pools = {}
        for name, item in state["pools"].items():
            mapped = deepcopy(item)
            mapped["run_directory"] = str(origin(item["run_directory"], root))
            mapped["plan_path"] = str(origin(item["plan_path"], root))
            with patch.object(core, "verify_objectives", partial(core.verify_objectives, rates=RATES)):
                pools[name] = factorial.verify_pool(mapped)
        phase_rows = []
        for name, charged in charges.items():
            manifests = list((directory / name).glob("*/manifest.json"))
            if len(manifests) != 1:
                raise ValueError("A started phase is missing its unique run archive")
            run = manifests[0].parent
            rounds = sorted((run / "mo-rounds").glob("*.json"))
            payloads = sorted((run / "llm").glob("*.payload.json"))
            telemetry = jsonlines(run / "telemetry/llm.jsonl")
            if charged["API"] != len(payloads) or len(telemetry) != len(payloads):
                raise ValueError("API charges and archived request observations differ")
            row = {"seed": seed, "phase": name, "completed": name in state["pools"] or name in state["arms"],
                   "completed_BO_rounds": len(rounds), "DFN_charged": charged["DFN"],
                   "API_charged": charged["API"], "invalid_replies": 0}
            for index, payload_path in enumerate(payloads):
                payload = read(payload_path)
                outcome = read(run / f"llm/{index:06d}.outcome.json")
                observed = telemetry[index]
                if observed["ordinal"] != index or observed["outcome"] != outcome:
                    raise ValueError("Request telemetry differs from its native outcome")
                row["invalid_replies"] += int(observed["invalid"])
                requests.append({
                    "seed": seed, "phase": name, "request_one_based": index + 1,
                    "invalid": observed["invalid"], "status": outcome["status"],
                    "reason": outcome.get("reason"), "http_status": outcome.get("http_status"),
                    "protocol_issue": outcome.get("protocol_issue"), "elapsed_s": observed["elapsed_s"],
                    "raw_response_present": (run / "http" / (payload["artifact_task"] + ".response.json")).exists(),
                })
            if row["completed"]:
                costs, _ = phase_costs(run)
                if (costs["DFN"], costs["API_requests"]) != (charged["DFN"], charged["API"]):
                    raise ValueError("Completed phase costs differ from the seed ledger")
                row.update(costs)
                if name in ARMS:
                    proof = audit_electrothermal_run(run, deep=True)
                    if not proof["passed"]:
                        raise ValueError("Completed arm independent replay failed: " + str(proof["issues"]))
                    records = {r["evaluation_id"]: r for r in
                               (read(p) for p in (run / "electrothermal-evaluations").glob("*.json"))}
                    ordered = [records[read(p)["evaluation_id"]] for p in rounds]
                    cfg = read(run / "manifest.json")["config"]
                    space = parameter_space_from_config(cfg)
                    bundle = {"seed": seed, "arm": name, "initial": pools[POOL[name]],
                              "ordered": ordered, "normalize": space.normalize}
                    trace = trajectory(bundle)
                    chosen = representative([*bundle["initial"], *ordered], space.normalize)
                    completed.append({
                        "seed": seed, "arm": name, "BO_rounds": len(rounds), "calls_including_initialization": trace["xs"][-1],
                        "HV_at_completed_budget": trace["HV"][-1], **error_values(chosen),
                        "independent_deep_audit_passed": True,
                    })
            phase_rows.append(row)
        phases.extend(phase_rows)
        seeds.append({"seed": seed, "status": state["status"], "failure_phase": state["phase"],
                      "reason": state["reason"], "DFN": ledger["counts"]["DFN"], "API": ledger["counts"]["API"],
                      "completed_arms": list(state["arms"]), "ledger_hash_verified": True})
    errors = [r for r in requests if r["invalid"]]
    result = {
        "created_utc": utc(), "status": "stopped_failure_evidence_only",
        "protocol_sha256": sha(root / "protocol.json"), "stop": read(root / "STOP.json"),
        "started_seeds": seeds, "completed_arms": len(completed), "complete_four_arm_seeds": 0,
        "actual_charged_calls": dict(total), "invalid_requests": len(errors),
        "invalid_http_codes": dict(Counter(str(r["http_status"]) for r in errors)),
        "completed_arm_descriptive_metrics": completed,
        "inference": "No complete four-arm seed; no planned paired inference or method ranking",
        "notes": [
            "Six HTTP 503 failures occurred before JSON decoding; no raw completion was received.",
            "No retry, rerun, provider change, parser installation, or seed replacement was performed.",
            "Charged DFN attempts can exceed saved complete evaluations when termination interrupts a candidate.",
            "No API request or DFN solve is made by this offline audit.",
        ],
    }
    write(output / "failure-audit.json", result)
    csv_write(output / "phase_costs_at_stop.csv", phases)
    csv_write(output / "request_outcomes_at_stop.csv", requests)
    csv_write(output / "completed_arm_descriptive_metrics.csv", completed)
    text = "# 正式实验中止核查\n\n"
    text += "2026-11-20 14:25:29（北京时间），种子 564973 的 A01 触发累计第六次无效回复，整批实验按冻结规则停止。\n\n"
    text += "**本批未完成：完整配对种子 0/30，已完成方法组 6/120。不能用于计划中的30种子统计结论。**\n\n"
    text += f"最终哈希链账本核验：DFN {total['DFN']} 次，API {total['API']} 次；无效请求 {len(errors)} 次。\n\n"
    text += "六次失败均为 HTTP 503，未获得可解析的模型回复；与此前发现的数字格式错误属于不同故障。\n\n"
    text += markdown_table(["种子", "已完成组", "被中断组", "DFN", "API"], [
        [r["seed"], ", ".join(r["completed_arms"]), r["failure_phase"], r["DFN"], r["API"]] for r in seeds])
    text += "\n\n失败请求（轮次序号为请求编号，最后一次失败触发停止，没有继续完成该轮仿真）：\n\n"
    text += markdown_table(["种子", "组", "请求序号", "HTTP状态", "耗时/s"], [
        [r["seed"], r["phase"], r["request_one_based"], r["http_status"], f'{r["elapsed_s"]:.2f}'] for r in errors])
    text += "\n\n已完成组均通过独立深度重放，误差描述存于 `completed_arm_descriptive_metrics.csv`。"
    text += "该表保留已有结果，不据此筛选种子、补齐失败组或进行方法优劣推断。\n\n"
    text += "所有原始请求、失败元数据、仿真记录和账本已保留。中断时正在进行的求解可能已有计费、尚未保存完整候选，不能将其成本抹去。\n\n"
    text += "本批未自动重试、重跑、替换供应商或修改解析规则。恢复正式实验需要明确后续运行方案，保留本批失败证据和费用。\n"
    (output / "中止核查报告.md").write_text(text, encoding="utf8")
    print(json.dumps({k: result[k] for k in
                      ("status", "completed_arms", "actual_charged_calls", "invalid_requests", "invalid_http_codes")}))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    audit(args.root.resolve(), args.output.resolve())
