"""Explicit preparation, dry-run verification, and a bounded 30-seed campaign."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time

from common import (
    ARMS, EXCLUDED_PILOT_SEEDS, MAIN_BUDGET, PARENT, PHASE_TIMEOUT, POOL, PROJECT,
    RATES, ROUNDS, SCIENTIFIC_PLAN, SEED_GENERATOR, SEEDS, SOURCE, TEMPLATE, TIMEOUT,
    TOOLS, arm_order, base_configuration, code_hashes, phase_limits, read, sha, utc,
    verify, verify_source, write,
)


def prepare(root):
    sys.path[:0] = [str(SOURCE / "scripts"), str(SOURCE / "src")]
    from et_factorial_worker import config_for
    from llmbo_para.electrothermal_provenance import source_fingerprint
    from llmbo_para.electrothermal_workflow import prepare_electrothermal_experiment

    credential = read(PROJECT / "private/api.json")
    cfg = base_configuration(credential)
    if set(SEEDS) & set(EXCLUDED_PILOT_SEEDS) or len(set(SEEDS)) != 30:
        raise ValueError("Confirmatory seed list differs")
    for kind in ("numeric", "llm_v3"):
        trial = config_for(cfg, kind=kind, arm=None, seed=SEEDS[0], rounds=ROUNDS)
        trial["budgets"]["max_solver_calls"] = 64 * len(RATES)
        report, prepared = prepare_electrothermal_experiment(trial, base_dir=SOURCE)
        if prepared is None:
            raise ValueError("Preflight configuration failed: " + ";".join(report["errors"]))
    if root.exists():
        raise FileExistsError("An existing experiment must never be overwritten")
    root.mkdir()
    write(root / "base-config.json", cfg)
    protocol = {
        "version": "formal-four-arm-20261120-v1", "created_utc": utc(),
        "seeds": list(SEEDS), "seed_generator": SEED_GENERATOR,
        "seed_selection": "Python Random.sample; fixed before new outcomes; no substitutions",
        "excluded_pilot_seeds": list(EXCLUDED_PILOT_SEEDS), "arms": list(ARMS),
        "arm_order": {str(s): arm_order(s) for s in SEEDS},
        "pool_order": {str(s): (["numeric", "llm_v3"] if i % 2 == 0 else ["llm_v3", "numeric"])
                       for i, s in enumerate(SEEDS)},
        "fit_rates": list(RATES), "window_s": 60, "observation_period_s": 10,
        "data_kind": "one fixed noise-free synthetic DFN dataset; not measured-cell evidence",
        "parameter_order": [s.name for s in prepared.space.specs],
        "rounds": ROUNDS, "screened_pool_size": 16, "GP_initial_count": 8,
        "paired_initialization": POOL, "region_policy": "GitHub f1101 lgbo_v2 at every round",
        "response_parser": "strict original f1101; no offline decimal repair installed",
        "timeout_s": TIMEOUT, "phase_timeout_s": PHASE_TIMEOUT,
        "stop_at_cumulative_invalid_per_arm": 6,
        "stop_policy": "Stop entire campaign at sixth invalid reply in a phase or any failed phase; "
                       "preserve all costs; no automatic paid retry or seed replacement",
        "abstention_policy": "Valid none and unchanged EI selections are not failures",
        "endpoint": cfg["llm"]["endpoint"], "model": cfg["llm"]["model"],
        "native_HV_reference": cfg["optimization"]["hv_reference"],
        "objective_scales_V_K": [.1, 1.],
        "main_HV_reference_V_K": [.1, 1.],
        "sensitivity_HV_references_V_K": [[.01, .1], [1., 10.]],
        "metrics": {
            "primary": ["HV_at_198_DFN_calls", "HV_AUC_0_198_DFN_calls"],
            "secondary": [
                "HV_after_50_rounds", "HV_AUC_rounds_0_10",
                "log10_HV_gap_to_pooled_reference_floor_1e-12", "IGD", "IGD_plus",
                "balanced_scalar_best_so_far_AUC_0_198_calls",
                "representative_voltage_RMSE_mV", "representative_temperature_RMSE_K",
                "representative_voltage_MAE_mV", "representative_temperature_MAE_K",
                "min_voltage_RMSE_mV", "min_temperature_RMSE_K", "parameter_recovery",
                "budget_conversion", "calls_to_target", "hit_rate", "Region_diagnostics",
            ],
            "main_budget_DFN": MAIN_BUDGET,
            "history": "All screened initialization evaluations plus sequential attempts; "
                       "the numerical GP uses only the selected eight initial observations",
            "fixed_budget_rule": "Use only evaluations completed by call 198; carry last quality "
                                 "forward if no further calls occur; disclose screening failures",
            "AUC_rule": "Right-continuous step function, normalized by integration interval",
            "reference_set": "Pooled all-method all-seed nondominated union; fixed scaling "
                             "by [0.1 V,1 K]; empirical descriptive reference, not true front",
            "HV_gap": "log10(max(HV_pooled_reference-HV_run,1e-12)); smaller is better",
            "balanced_scalar": "max(0.5*U/0.1,0.5*T)+0.05*(0.5*U/0.1+0.5*T)",
            "targets": {
                "HV": [.75, .95, .97, .98],
                "voltage_RMSE_mV": [15., 3., 2.],
                "joint_RMSE_mV_K": [[3., .03], [2., .02]],
            },
            "target_reporting": "Hits/30 plus conditional mean calls among hits, and capped "
                                "calls with misses at budget; no success-only performance claim",
            "representative": "Pareto member minimizing fixed balanced augmented Tchebycheff; "
                              "ties by normalized six-parameter vector then evaluation ID",
        },
        "statistics": {
            "independent_unit": "seed; 30 paired optimization seeds on one fixed dataset",
            "main_contrasts": [["A11", "A00"], ["A11", "A10"], ["A11", "A01"]],
            "interval": "paired seed percentile bootstrap; 20000 resamples; RNG 20261120",
            "test": "two-sided paired permutation mean-difference; 100000 sign flips; "
                    "Holm over six primary endpoint/contrast tests",
            "win_tie_loss": "paired at common budget; tolerance 1e-12",
            "secondary": "all outcomes retained; exploratory interpretation",
        },
        "figures": [
            "HV-versus-DFN-budget with 95% seed-bootstrap bands",
            "final-HV paired seed distributions and primary paired contrasts",
            "IGD and IGD+ distributions", "representative RMSE and MAE distributions",
            "target hit-rate curves", "budget conversion by candidate validity and competitiveness",
            "wall-clock and API/token costs", "Region validity and selection-change rates",
            "balanced representative U/T fits at each rate for prespecified first seed",
            "per-seed Pareto fronts and empirical reference front",
        ],
        "costs": {
            "nominal_DFN_actual_campaign": 30 * (32 + 4 * ROUNDS) * 3,
            "DFN_hard_cap": 30 * (128 + 4 * ROUNDS) * 3,
            "typical_API": 30 * (1 + 2 * ROUNDS), "API_hard_cap": 30 * (3 + 2 * ROUNDS),
            "concurrency": 2, "numerical_threads_per_worker": 1,
            "initialization": "Executed once per seed/pool; full pool cost attributed to each "
                              "method using it; report actual campaign totals separately",
            "usage": "Archive raw supplier usage fields; missing fields remain missing",
            "monetary_cost": "No validated supplier tariff available; report requests and token "
                             "usage, and label currency cost unavailable",
        },
        "online_evidence": [
            "ordered evaluated six-parameter vectors, U/T residuals and coupled traces",
            "per-rate attempted solves, statuses, elapsed times and DFN call ledger",
            "per-round GP fit time, raw scalar context, candidate pool and chosen candidate",
            "raw API payload/response, latency, finish reason, reported model and token usage",
            "initialization source, failures, Region outcomes, and phase/end-to-end wall time",
        ],
        "source_root": str(SOURCE), "source_fingerprint": source_fingerprint(SOURCE),
        "source_hashes": verify_source(), "tool_hashes": code_hashes(),
        "parent_sha256": sha(PARENT), "template_sha256": sha(TEMPLATE),
        "base_config_sha256": sha(root / "base-config.json"), "plan_sha256": sha(SCIENTIFIC_PLAN),
        "runtime": {"python": sys.version, "platform": platform.platform(),
                    "packages": {n: metadata.version(n) for n in
                                 ("numpy", "scipy", "pybamm", "casadi", "pybammsolvers")}},
    }
    write(root / "protocol.json", protocol)
    write(root / "status.json", {"status": "prepared", "utc": utc(), "completed_seeds": []})
    print(json.dumps({"prepared": True, "seeds": len(SEEDS), "costs": protocol["costs"]}), flush=True)


def execute_seed(root, seed, *, software=False, rounds=ROUNDS):
    from worker import supervise
    sys.path.insert(0, str(SOURCE / "scripts"))
    from et_factorial_budget import FactorialBudget

    p = verify(root)
    if seed not in SEEDS:
        raise ValueError("Seed is not in the frozen experiment")
    credential = read(PROJECT / "private/api.json")
    cfg = read(root / "base-config.json")
    expected = base_configuration(credential)
    if expected["llm"] != cfg["llm"]:
        raise RuntimeError("Provider or model changed after freezing")
    output = root / (f"software-s{seed}" if software else f"s{seed}")
    output.mkdir(exist_ok=False)
    budget = FactorialBudget.start(
        output / "budget.jsonl", phases=phase_limits(seed, software, rounds),
        protocol_sha=sha(root / "protocol.json"), phase_timeout_s=PHASE_TIMEOUT)
    state = {"status": "running", "seed": seed, "pools": {}, "arms": {}, "phases": {},
             "started_utc": utc(), "software_fixture": software}
    write(output / "result.json", state)
    env = cfg["llm"]["api_key_env"]
    os.environ[env] = credential["key"]
    started, current = time.monotonic(), None

    def interrupted(signum, frame):
        raise RuntimeError("Seed process interrupted by signal " + str(signum))

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        phases = [(kind, None) for kind in p["pool_order"][str(seed)]]
        phases += [("arm", arm) for arm in p["arm_order"][str(seed)]]
        for kind, arm in phases:
            verify(root)
            current = arm or kind
            phase = output / current
            phase.mkdir(exist_ok=False)
            pool = state["pools"].get(POOL[arm]) if arm else None
            if pool and sha(pool["plan_path"]) != pool["plan_file_sha256"]:
                raise RuntimeError("Paired initial plan changed")
            initial = {"path": pool["plan_path"], "sha256": pool["plan_file_sha256"]} if pool else None
            budget.begin(current)
            write(output / "progress.json", {"phase": current, "counts": budget.counts(), "utc": utc()})
            tick = time.monotonic()
            spec = {"kind": kind, "arm": arm, "seed": seed, "rounds": rounds,
                    "initial": initial, "base_config": cfg, "software_fixture": software,
                    "source_root": str(SOURCE), "source": p["source_fingerprint"],
                    "output": str(phase), "label": current, "deadline": budget.deadline}
            value = supervise(spec, budget, output / "progress.json", root)
            if value["status"] != "completed" or not value["audit_passed"]:
                raise RuntimeError("Worker deep audit did not pass")
            if arm and value["BO_rounds"] != rounds:
                raise RuntimeError("Arm ended before the fixed search budget")
            budget.finish(True)
            state["arms" if arm else "pools"][current] = value
            state["phases"][current] = {"elapsed_s": time.monotonic() - tick, "costs": value["costs"]}
            state.update(counts=budget.counts(), elapsed_s=time.monotonic() - started)
            write(output / "result.json", state)
        for a, b in (("A00", "A01"), ("A10", "A11")):
            if (state["arms"][a]["initial_file_sha"] != state["arms"][b]["initial_file_sha"]
                    or state["arms"][a]["selected_ids"] != state["arms"][b]["selected_ids"]):
                raise RuntimeError("Paired initialization differs")
        state.update(status="completed", finished_utc=utc())
        write(output / "result.json", state)
        write(output / "progress.json", {"status": "completed", "counts": budget.counts(), "utc": utc()})
        return 0
    except Exception as exc:
        if budget.state()["phase"] is not None:
            budget.finish(False)
        failure = {"status": "failed_preserved", "seed": seed, "phase": current,
                   "reason": str(exc), "type": type(exc).__name__, "utc": utc(),
                   "counts": budget.counts()}
        state.update(failure, elapsed_s=time.monotonic() - started)
        write(output / "result.json", state)
        if not software and not (root / "STOP.json").exists():
            write(root / "STOP.json", failure)
        print(json.dumps(failure), flush=True)
        return 1
    finally:
        os.environ.pop(env, None)


def campaign(root, execute):
    p = verify(root)
    if not execute:
        print(json.dumps({"verified": True, "execute": False, "seeds": len(SEEDS),
                          "source": p["source_fingerprint"], "costs": p["costs"]}), flush=True)
        return 0
    if read(root / "status.json")["status"] != "prepared":
        raise RuntimeError("Campaign already started; implicit restart is forbidden")
    if not read(root / "preflight/software-verification.json").get("passed"):
        raise RuntimeError("No passing complete four-arm software dry run")
    lock = root / "coordinator.lock"
    with lock.open("x", encoding="utf8") as stream:
        stream.write(str(os.getpid()))
    write(root / "status.json", {"status": "running", "PID": os.getpid(), "utc": utc(),
                                "completed_seeds": [], "active": {}})
    started = time.monotonic()
    queue, active, completed = list(SEEDS), {}, []
    handles = {}
    interrupted = False

    def stop_handler(signum, frame):
        nonlocal interrupted
        interrupted = True
        if not (root / "STOP.json").exists():
            write(root / "STOP.json", {"reason": "Coordinator received signal", "signal": signum, "utc": utc()})

    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)
    try:
        while queue or active:
            stopping = interrupted or (root / "STOP.json").exists()
            while queue and len(active) < p["costs"]["concurrency"] and not stopping:
                seed = queue.pop(0)
                log = (root / f"s{seed}.log").open("x", encoding="utf8")
                process = subprocess.Popen(
                    [sys.executable, "-B", str(TOOLS / "run.py"), "seed", str(root), "--seed", str(seed)],
                    stdout=log, stderr=subprocess.STDOUT, cwd=PROJECT, start_new_session=True)
                active[seed], handles[seed] = process, log
            for seed, process in list(active.items()):
                if process.poll() is None:
                    continue
                handles.pop(seed).close()
                active.pop(seed)
                result = read(root / f"s{seed}/result.json") if (root / f"s{seed}/result.json").exists() else {}
                if process.returncode != 0 or result.get("status") != "completed":
                    if not (root / "STOP.json").exists():
                        write(root / "STOP.json", {"reason": "Seed process failed", "seed": seed,
                                                   "returncode": process.returncode, "utc": utc()})
                    stopping = True
                else:
                    completed.append(seed)
            status = {"status": "stopping" if stopping else "running", "PID": os.getpid(), "utc": utc(),
                      "completed_seeds": completed, "pending_seeds": queue,
                      "active": {str(s): {"PID": process.pid,
                                         "progress": read(root / f"s{s}/progress.json")
                                         if (root / f"s{s}/progress.json").exists() else None}
                                 for s, process in active.items()},
                      "elapsed_s": time.monotonic() - started}
            write(root / "status.json", status)
            if stopping and not active:
                status.update(status="failed_preserved")
                write(root / "status.json", status)
                return 1
            if active:
                time.sleep(5)
        status.update(status="completed", elapsed_s=time.monotonic() - started, finished_utc=utc())
        write(root / "status.json", status)
        return 0
    finally:
        for seed, process in active.items():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            handles[seed].close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "campaign", "seed", "software"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    root = args.output.resolve()
    if root.parent != PROJECT / "runs":
        raise ValueError("Experiment output must be under the project runs directory")
    if args.mode == "prepare":
        prepare(root)
        return 0
    if args.mode == "campaign":
        return campaign(root, args.execute)
    if args.mode == "software":
        result = execute_seed(root, SEEDS[0], software=True, rounds=3)
        if result == 0:
            state = read(root / f"software-s{SEEDS[0]}/result.json")
            pairs = []
            for a, b in (("A00", "A01"), ("A10", "A11")):
                contexts = []
                for arm in (a, b):
                    directory = Path(state["arms"][arm]["run_directory"])
                    first = read(directory / "mo-rounds/000001.json")["context"]
                    contexts.append({k: first[k] for k in ("scalarization", "gp_state", "pool")})
                    fits = [json.loads(line) for line in
                            (directory / "telemetry/gp-fit.jsonl").read_text().splitlines()]
                    if len(fits) != 3 or any(fit["elapsed_s"] < 0 for fit in fits):
                        raise RuntimeError("GP observation hook did not record the expected fits")
                if contexts[0] != contexts[1]:
                    raise RuntimeError("Software first paired GP context differs")
                pairs.append([a, b])
            if state["counts"] != {"DFN": 0, "API": 0} or set(state["arms"]) != set(ARMS):
                raise RuntimeError("Software test performed external calls or missed an arm")
            write(root / "preflight/software-verification.json", {
                "passed": True, "paired_contexts": pairs, "rounds_each_arm": 3,
                "counts": state["counts"], "telemetry_checked": True,
                "protocol_sha256": sha(root / "protocol.json"), "utc": utc(),
            })
        return result
    if not args.seed:
        raise ValueError("A frozen seed must be provided")
    return execute_seed(root, args.seed)


if __name__ == "__main__":
    raise SystemExit(main())
