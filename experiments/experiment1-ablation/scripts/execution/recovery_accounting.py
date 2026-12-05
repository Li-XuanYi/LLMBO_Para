"""Read-only accounting for failed phase attempts and recovery probes."""
from __future__ import annotations

import json
import math
from pathlib import Path

from common import digest, read, sha


def ledger_charges(path):
    return {phase: {k: value[k] for k in ("DFN", "API")}
            for phase, value in ledger_phase_records(path).items()}


def ledger_phase_records(path):
    from analyze import jsonlines
    previous, current, phases = None, None, {}
    for event in jsonlines(path):
        if (event["previous"] != previous
                or digest({k: v for k, v in event.items() if k != "hash"}) != event["hash"]):
            raise ValueError("Recovery budget ledger hash chain differs")
        previous = event["hash"]
        if event["type"] == "begin":
            current = event["phase"]
            if current in phases:
                raise ValueError("A phase appears twice in one budget ledger")
            phases[current] = {"DFN": 0, "API": 0, "success": None}
        elif event["type"] == "charge":
            if current is None:
                raise ValueError("A budget charge has no active phase")
            phases[current][event["kind"]] += 1
        elif event["type"] == "finish":
            if current is None:
                raise ValueError("A budget finish has no active phase")
            phases[current]["success"] = event["success"]
            current = None
    if current is not None:
        phases[current]["success"] = False
    return phases


def _failed_phase_row(seed, ledger_path, phase, charged):
    from analyze import jsonlines, request_costs
    manifests = sorted(ledger_path.parent.joinpath(phase).glob("*/manifest.json"))
    if len(manifests) > 1:
        raise ValueError("A failed phase has ambiguous run evidence")
    directory = manifests[0].parent if manifests else None
    if directory is None:
        if charged["DFN"] or charged["API"]:
            raise ValueError("Charged failed phase has no run manifest")
        api = {"API_requests": 0, "LLM_request_s": 0., "invalid_API": 0,
               "responses_with_usage": 0, "prompt_tokens": None,
               "completion_tokens": None, "total_tokens": None}
        native_requests, saved_dfn, fit_seconds, simulation_seconds = [], 0, 0., 0.
    else:
        api, native_requests = request_costs(directory)
        if api["actual_HTTP_attempts"] != charged["API"]:
            raise ValueError("Failed phase API ledger differs from request archive")
        records = [read(p) for p in sorted(
            (directory / "electrothermal-evaluations").glob("*.json"))]
        events = [r for r in jsonlines(directory / "events.jsonl")
                  if r.get("type") == "electrothermal_evaluation_saved"]
        if len(records) != len(events):
            raise ValueError("Failed phase evaluation archive differs from order ledger")
        saved = [r for r, event in zip(records, events) if not event["cached"]]
        saved_dfn = sum(r["costs"]["solver_calls"] for r in saved)
        if saved_dfn > charged["DFN"]:
            raise ValueError("Failed phase saved DFN calls exceed charged calls")
        fits = jsonlines(directory / "telemetry/gp-fit.jsonl")
        fit_seconds = math.fsum(r["elapsed_s"] for r in fits)
        simulation_seconds = math.fsum(
            attempt["elapsed_s"] for record in saved for rate in record["rates"]
            for attempt in rate["attempts"])
    row = {
        "seed": seed, "phase": phase, "kind": "discarded_interrupted_phase_attempt",
        "ledger": ledger_path.parent.name, **charged, **api,
        "saved_DFN": saved_dfn, "unsaved_charged_DFN": charged["DFN"] - saved_dfn,
        "saved_DFN_simulation_s": simulation_seconds,
        "timing_coverage": "Saved evaluations only; interrupted unsaved solves have unknown duration",
        "recorded_GP_fit_s": fit_seconds, "included_in_method_metrics": False,
        "run_directory": str(directory) if directory else None,
    }
    requests = [
        {"seed": seed, "phase": phase, "discarded_attempt": True, **request}
        for request in native_requests
    ]
    return row, requests


def accounting(root, completed_seeds):
    """Separate retained scientific phases from every failed attempt and probe."""
    amendment_file = root / "recovery-v1/amendment.json"
    if not amendment_file.exists():
        return {"DFN": 0, "API": 0, "rows": [], "requests": []}
    amendment = read(amendment_file)
    if amendment["protocol_sha256"] != sha(root / "protocol.json"):
        raise ValueError("Recovery amendment belongs to a different protocol")

    v1_overhead = {}
    for seed_text, entry in amendment["originals"].items():
        snapshot = root / f"recovery-v1/original-s{seed_text}.json"
        original_ledger = root / f"s{seed_text}/budget.jsonl"
        if sha(snapshot) != entry["state_sha256"] or sha(original_ledger) != entry["original_ledger_sha256"]:
            raise ValueError("Preserved pre-recovery evidence changed")
        original = read(snapshot)
        completed = set(original["arms"]) | set(original["pools"])
        charges = ledger_charges(original_ledger)
        calculated = {"DFN": 0, "API": 0}
        for phase, values in charges.items():
            if phase not in completed:
                for key in calculated:
                    calculated[key] += values[key]
        if calculated != entry["overhead_counts"]:
            raise ValueError("Recovery-v1 discarded-attempt costs differ from the original ledger")
        v1_overhead[seed_text] = calculated

    probe = read(root / "recovery-v1/probe/probe.json")
    if not probe["passed"] or probe["protocol_sha256"] != sha(root / "protocol.json"):
        raise ValueError("Passing recovery probe evidence is missing")
    usage = probe.get("usage") or {}
    rows = [{
        "seed": None, "phase": "recovery_probe", "kind": "provider_recovery_probe",
        "ledger": "recovery-v1", "DFN": 0, "API": probe["API"],
        "API_requests": probe["API"], "invalid_API": 0,
        "LLM_request_s": probe["elapsed_s"], "included_in_method_metrics": False,
        "responses_with_usage": int(bool(usage)),
        **{name: usage.get(name) for name in
           ("prompt_tokens", "completion_tokens", "total_tokens")},
    }]
    requests = []
    overhead_by_seed = {}
    for seed in completed_seeds:
        seed_root = root / f"s{seed}"
        state = read(seed_root / "result.json")
        for ledger_path in (
            seed_root / "budget.jsonl",
            seed_root / "recovery-v1/budget.jsonl",
            seed_root / "recovery-v2/budget.jsonl",
            seed_root / "recovery-v3/budget.jsonl",
        ):
            if not ledger_path.exists():
                continue
            for phase, record in ledger_phase_records(ledger_path).items():
                if record["success"] is True:
                    continue
                charged = {key: record[key] for key in ("DFN", "API")}
                row, request_rows = _failed_phase_row(seed, ledger_path, phase, charged)
                rows.append(row)
                requests.extend(request_rows)
                totals = overhead_by_seed.setdefault(str(seed), {"DFN": 0, "API": 0})
                for key in totals:
                    totals[key] += charged[key]

        v1 = v1_overhead.get(str(seed), {"DFN": 0, "API": 0})
        recorded = overhead_by_seed.get(str(seed), {"DFN": 0, "API": 0})
        if any(recorded[key] < v1[key] for key in ("DFN", "API")):
            raise ValueError("All failed-attempt ledgers do not reproduce recovery-v1 overhead")
        counts = state["counts"]
        retained = state.get("analysis_counts", counts)
        expected_overhead = {
            key: counts[key] - retained[key] for key in ("DFN", "API")
        }
        if expected_overhead != recorded:
            raise ValueError("Seed retained-cost split differs from failed-attempt ledgers")
        if state.get("recovery_overhead_counts", expected_overhead) != expected_overhead:
            raise ValueError("Seed recorded recovery overhead differs from its ledgers")

    return {
        "DFN": sum(row["DFN"] for row in rows),
        "API": sum(row["API"] for row in rows),
        "rows": rows, "requests": requests,
    }
