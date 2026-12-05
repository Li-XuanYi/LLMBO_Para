"""Resume the frozen campaign with per-seed failure isolation and bounded retries."""
from __future__ import annotations

import argparse
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from common import (
    ARMS, PHASE_TIMEOUT, POOL, PROJECT, ROUNDS, SEEDS, SOURCE,
    base_configuration, phase_limits, read, sha, utc, verify, write,
)
from status import live
import worker_v2

VERSION = "recovery-v2"
INVALID_LIMIT = worker_v2.INVALID_LIMIT


def retained_counts(state):
    retained = {"DFN": 0, "API": 0}
    for entry in (*state["pools"].values(), *state["arms"].values()):
        retained["DFN"] += entry["costs"]["solver_calls"]
        retained["API"] += entry["costs"]["llm_requests"]
    return retained


def prepare(root):
    protocol = verify(root)
    old = root / "recovery-v1"
    old_amendment = read(old / "amendment.json")
    old_actual = read(old / "actual-calls.json")
    status = read(root / "status.json")
    if status["status"] != "failed_preserved" or live(status.get("PID")):
        raise RuntimeError("Prior campaign must be terminal before recovery-v2")
    if old_amendment["protocol_sha256"] != sha(root / "protocol.json"):
        raise ValueError("Prior recovery does not belong to the frozen protocol")
    if old_actual["baseline"] != {
        k: old_amendment["original_actual_counts"][k] + old_amendment["probe_counts"][k]
        for k in ("DFN", "API")
    }:
        raise ValueError("Prior recovery baseline differs from its signed amendment")
    current_actual = {
        k: old_actual["baseline"][k] + old_actual["new_calls"][k] for k in ("DFN", "API")
    }
    recovery = root / VERSION
    if recovery.exists():
        raise FileExistsError(recovery)
    originals = {}
    snapshots = {}
    consumed = dict(old_amendment["probe_counts"])
    retained_api = 0
    from recover import ledger
    for seed in SEEDS:
        directory = root / f"s{seed}"
        result_path = directory / "result.json"
        if not result_path.exists():
            continue
        value = read(result_path)
        if value["status"] not in ("completed", "failed_preserved"):
            raise ValueError(f"Seed {seed} is not terminal")
        for pool in value.get("pools", {}).values():
            if not pool.get("audit_passed") or sha(pool["plan_path"]) != pool["plan_file_sha256"]:
                raise ValueError(f"Seed {seed} has an invalid preserved pool")
        for arm, record in value.get("arms", {}).items():
            if arm not in ARMS or not record.get("audit_passed"):
                raise ValueError(f"Seed {seed} has an invalid completed arm")
        if value["status"] == "completed" and set(value["arms"]) != set(ARMS):
            raise ValueError(f"Completed seed {seed} is missing an arm")
        counts = {"DFN": 0, "API": 0}
        for budget_path in (directory / "budget.jsonl", directory / "recovery-v1/budget.jsonl"):
            if budget_path.exists():
                recorded = ledger(budget_path).state()
                if recorded["phase"] is not None:
                    raise ValueError(f"Prior ledger for seed {seed} is still active")
                for key in counts:
                    counts[key] += recorded["counts"][key]
        if counts != value["counts"]:
            raise ValueError(f"Prior actual charges differ for seed {seed}")
        for key in consumed:
            consumed[key] += counts[key]
        retained_api += retained_counts(value)["API"]
        snapshots[seed] = value
        originals[str(seed)] = {
            "result_sha256": sha(result_path),
            "root_budget_sha256": sha(directory / "budget.jsonl")
            if (directory / "budget.jsonl").exists() else None,
            "v1_budget_sha256": sha(directory / "recovery-v1/budget.jsonl")
            if (directory / "recovery-v1/budget.jsonl").exists() else None,
            "completed_arms": list(value.get("arms", {})),
            "missing_arms": [a for a in protocol["arm_order"][str(seed)]
                             if a not in value.get("arms", {})],
            "counts": value.get("counts", {"DFN": 0, "API": 0}),
        }
    if consumed != current_actual:
        raise ValueError("Prior actual campaign charges differ from the seed ledgers")
    spent_api_overhead = consumed["API"] - retained_api
    caps = {
        "DFN": protocol["costs"]["DFN_hard_cap"],
        "API": protocol["costs"]["API_hard_cap"] + spent_api_overhead,
    }
    for kind in ("DFN", "API"):
        if current_actual[kind] > caps[kind]:
            raise ValueError(f"Prior actual {kind} calls exceed the amended hard cap")
    recovery.mkdir(exist_ok=False)
    for seed, value in snapshots.items():
        snapshot = recovery / f"original-s{seed}.json"
        write(snapshot, value)
        originals[str(seed)]["snapshot_sha256"] = sha(snapshot)
    for name in ("status.json", "STOP.json"):
        write(recovery / f"historical-{name}", read(root / name))
    write(recovery / "prior-actual-calls.json", old_actual)
    write(recovery / "execution-code/recover_v2.json", {
        "recover_v2.py": sha(Path(__file__)), "worker_v2.py": sha(Path(worker_v2.__file__)),
    })
    for file in (Path(__file__), Path(worker_v2.__file__)):
        (recovery / "execution-code" / file.name).write_bytes(file.read_bytes())
    amendment = {
        "version": VERSION, "created_utc": utc(),
        "protocol_sha256": sha(root / "protocol.json"),
        "authorization": "User requested continuation with failure isolation and suggested a ten-invalid-reply threshold or a retry (2026-11-20)",
        "reason": "Recovery-v1 stopped all seeds after one seed reached six HTTP 504 failures",
        "failure_isolation": "A nonfatal failed seed is preserved and excluded from further execution; "
                             "the coordinator continues with every other frozen seed",
        "request_policy": {
            "retry_per_failed_request": 0,
            "invalid_attempt_limit_per_phase": INVALID_LIMIT,
            "valid_abstentions_count_as_invalid": False,
        },
        "scientific_changes": [],
        "retained_completed_arms_and_initial_pools": True,
        "interrupted_arm_policy": "Rerun only missing or interrupted arms from the identical signed seed pool; preserve prior attempts and expenses",
        "hard_caps": caps,
        "actual_baseline": current_actual,
        "prior_discarded_API_and_probe_allowance": spent_api_overhead,
        "prior_status_sha256": sha(recovery / "historical-status.json"),
        "prior_stop_sha256": sha(recovery / "historical-STOP.json"),
        "originals": originals,
        "code_sha256": {"recover_v2.py": sha(Path(__file__)),
                        "worker_v2.py": sha(Path(worker_v2.__file__))},
    }
    write(recovery / "amendment.json", amendment)
    write(recovery / "actual-calls.json", {
        "baseline": current_actual, "new_calls": {"DFN": 0, "API": 0},
        "hard_caps": caps, "utc": utc(),
    })
    if (root / "coordinator.lock").exists():
        if live(status.get("PID")):
            raise RuntimeError("Coordinator lock exists while its PID is live")
        (root / "coordinator.lock").rename(recovery / "historical-coordinator.lock")
    (root / "STOP.json").rename(recovery / "historical-STOP-file.json")
    write(root / "status.json", {
        "status": "recovery-v2-prepared", "recovery": VERSION, "utc": utc(),
        "completed_seeds": [int(s) for s, x in originals.items()
                            if not x["missing_arms"]],
    })
    print(json.dumps({
        "prepared": True, "retained_seeds": len(originals),
        "current_actual_calls": current_actual, "hard_caps": caps,
        "prior_discarded_API_and_probe_allowance": spent_api_overhead,
    }), flush=True)


def _guard_budget(budget, root):
    class Wrapper:
        def __getattr__(self, name):
            return getattr(budget, name)

        def charge(self, kind, ident):
            recovery = root / VERSION
            with (recovery / "actual-calls.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                state = read(recovery / "actual-calls.json")
                if state["baseline"][kind] + state["new_calls"][kind] >= state["hard_caps"][kind]:
                    raise RuntimeError("Recovery-v2 actual campaign " + kind + " hard cap reached")
                budget.charge(kind, ident)
                state["new_calls"][kind] += 1
                state["utc"] = utc()
                write(recovery / "actual-calls.json", state)
    return Wrapper()


def execute_seed(root, seed):
    sys.path.insert(0, str(SOURCE / "scripts"))
    from et_factorial_budget import FactorialBudget

    protocol = verify(root)
    if seed not in SEEDS:
        raise ValueError("Seed is not in the frozen experiment")
    credential = read(PROJECT / "private/api.json")
    config = read(root / "base-config.json")
    if config["llm"] != base_configuration(credential)["llm"]:
        raise ValueError("Frozen supplier/model changed")

    directory = root / f"s{seed}"
    prior_path = directory / "result.json"
    prior = read(prior_path) if prior_path.exists() else None
    if prior and prior["status"] == "completed":
        return 0
    original = read(root / VERSION / "amendment.json")["originals"].get(str(seed))
    if (prior is None) != (original is None):
        raise ValueError("Recovery seed state differs from the prepared snapshot")
    if original:
        snapshot = root / VERSION / f"original-s{seed}.json"
        if sha(prior_path) != original["result_sha256"] or sha(snapshot) != original["snapshot_sha256"]:
            raise ValueError("Prepared seed snapshot changed")
        for name, relative in (("root", "budget.jsonl"), ("v1", "recovery-v1/budget.jsonl")):
            expected = original[f"{name}_budget_sha256"]
            if expected is not None and sha(directory / relative) != expected:
                raise ValueError("Prepared seed ledger changed")
    output = directory / VERSION
    output.mkdir(parents=True, exist_ok=False)
    if prior is None:
        state = {"status": "running", "seed": seed, "pools": {}, "arms": {},
                 "phases": {}, "started_utc": utc(), "software_fixture": False,
                 "recovery_version": VERSION}
        phases = [(kind, None) for kind in protocol["pool_order"][str(seed)]]
        phases.extend(("arm", arm) for arm in protocol["arm_order"][str(seed)])
    else:
        if prior["status"] != "failed_preserved":
            raise ValueError("Only a preserved incomplete seed can be resumed")
        state = deepcopy(prior)
        state.update(status="running", recovery_version=VERSION,
                     recovery_v2_started_utc=utc())
        for key in ("phase", "reason", "type"):
            state.pop(key, None)
        phases = [("arm", arm) for arm in original["missing_arms"]]
        if set(state["pools"]) != {"numeric", "llm_v3"}:
            raise ValueError("Incomplete seeds require both signed initialization pools")

    limits = phase_limits(seed)
    budget = FactorialBudget.start(
        output / "budget.jsonl", phases={arm or kind: limits[arm or kind] for kind, arm in phases},
        protocol_sha=sha(root / "protocol.json"),
        phase_timeout_s=PHASE_TIMEOUT)
    initial_counts = (prior or {}).get("counts", {"DFN": 0, "API": 0})
    started, current = time.monotonic(), None
    env = config["llm"]["api_key_env"]
    os.environ[env] = credential["key"]

    def update_counts():
        added = budget.counts()
        state["counts"] = {k: initial_counts[k] + added[k] for k in added}
        state["recovery_v2_counts"] = added
        retained = retained_counts(state)
        state["analysis_counts"] = retained
        state["recovery_overhead_counts"] = {
            key: state["counts"][key] - retained[key] for key in retained
        }
        state["elapsed_s"] = (prior or {}).get("elapsed_s", 0.) + time.monotonic() - started
        state["utc"] = utc()

    def interrupted(signum, frame):
        raise RuntimeError("Recovery-v2 seed interrupted by signal " + str(signum))

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    update_counts()
    write(prior_path, state)
    try:
        for kind, arm in phases:
            current = arm or kind
            verify(root)
            phase = output / current
            phase.mkdir()
            pool = state["pools"].get(POOL[arm]) if arm else None
            if pool and sha(pool["plan_path"]) != pool["plan_file_sha256"]:
                raise ValueError("Paired recovery initial plan changed")
            initial = ({"path": pool["plan_path"], "sha256": pool["plan_file_sha256"]}
                       if pool else None)
            budget.begin(current)
            write(output / "progress.json", {
                "phase": current, "counts": budget.counts(), "utc": utc(),
            })
            spec = {
                "kind": kind, "arm": arm, "seed": seed, "rounds": ROUNDS,
                "initial": initial, "base_config": config, "software_fixture": False,
                "source_root": str(SOURCE), "source": protocol["source_fingerprint"],
                "output": str(phase), "label": current, "deadline": budget.deadline,
            }
            tick = time.monotonic()
            result = worker_v2.supervise(spec, _guard_budget(budget, root),
                                         output / "progress.json", root)
            if result["status"] != "completed" or not result["audit_passed"]:
                raise RuntimeError("Worker deep audit did not pass")
            if arm and result["BO_rounds"] != ROUNDS:
                raise RuntimeError("Arm ended before its fixed search budget")
            budget.finish(True)
            state["arms" if arm else "pools"][current] = result
            state["phases"][current] = {
                "elapsed_s": time.monotonic() - tick, "costs": result["costs"],
                "recovery_version": VERSION,
            }
            update_counts()
            write(prior_path, state)
        for a, b in (("A00", "A01"), ("A10", "A11")):
            if (state["arms"][a]["initial_file_sha"] != state["arms"][b]["initial_file_sha"]
                    or state["arms"][a]["selected_ids"] != state["arms"][b]["selected_ids"]):
                raise ValueError("Recovery changed paired initialization")
        state.update(status="completed", finished_utc=utc())
        update_counts()
        write(prior_path, state)
        write(output / "progress.json", {
            "status": "completed", "counts": budget.counts(), "utc": utc(),
        })
        return 0
    except Exception as exc:
        if budget.state()["phase"] is not None:
            budget.finish(False)
        update_counts()
        state.update(status="failed_preserved", phase=current, reason=str(exc),
                     type=type(exc).__name__)
        write(prior_path, state)
        print(json.dumps({
            "seed": seed, "status": state["status"], "phase": current,
            "reason": str(exc), "counts": state["counts"],
        }), flush=True)
        return 1
    finally:
        os.environ.pop(env, None)


def _fatal_seed_failure(state):
    reason = str(state.get("reason", ""))
    return (state.get("status") != "failed_preserved"
            or state.get("recovery_version") != VERSION
            or "authentication or billing refused" in reason.lower()
            or "hard cap reached" in reason.lower())


def campaign(root):
    protocol = verify(root)
    recovery = root / VERSION
    amendment = read(recovery / "amendment.json")
    if amendment["code_sha256"] != {
        "recover_v2.py": sha(Path(__file__)), "worker_v2.py": sha(Path(worker_v2.__file__))
    }:
        raise ValueError("Recovery-v2 execution code changed after preparation")
    if read(root / "status.json")["status"] != "recovery-v2-prepared":
        raise RuntimeError("Recovery-v2 already claimed; implicit restart is forbidden")
    with (root / "coordinator.lock").open("x") as stream:
        stream.write(str(os.getpid()))

    queue = [s for s in SEEDS
             if not (root / f"s{s}/result.json").exists()
             or read(root / f"s{s}/result.json")["status"] != "completed"]
    completed = [s for s in SEEDS if s not in queue]
    failures = {}
    active, handles = {}, {}
    fatal_stop = False
    started = time.monotonic()

    def stop_handler(signum, frame):
        nonlocal fatal_stop
        fatal_stop = True
        write(recovery / "STOP.json", {
            "reason": "Recovery-v2 coordinator received signal",
            "signal": signum, "utc": utc(),
        })

    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)
    try:
        while queue or active:
            if (recovery / "STOP.json").exists():
                fatal_stop = True
            for seed, process in list(active.items()):
                if process.poll() is None:
                    continue
                active.pop(seed)
                handles.pop(seed).close()
                result_path = root / f"s{seed}/result.json"
                state = read(result_path) if result_path.exists() else {}
                if process.returncode == 0 and state.get("status") == "completed":
                    completed.append(seed)
                else:
                    failures[str(seed)] = {
                        "phase": state.get("phase"), "reason": state.get("reason"),
                        "returncode": process.returncode, "counts": state.get("counts"),
                        "utc": utc(),
                    }
                    write(recovery / "failed-seeds.json", failures)
                    if _fatal_seed_failure(state):
                        fatal_stop = True
                        write(recovery / "STOP.json", {
                            "seed": seed, "reason": state.get("reason"),
                            "utc": utc(),
                        })
            if fatal_stop:
                for seed, process in active.items():
                    if process.poll() is None:
                        process.terminate()
                for seed, process in list(active.items()):
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                    handles.pop(seed).close()
                    active.pop(seed)
                    path = root / f"s{seed}/result.json"
                    state = read(path) if path.exists() else {}
                    failures[str(seed)] = {
                        "phase": state.get("phase"), "reason": state.get("reason"),
                        "returncode": process.returncode, "counts": state.get("counts"),
                        "utc": utc(), "interrupted_by_global_stop": True,
                    }
                write(recovery / "failed-seeds.json", failures)
            while queue and len(active) < protocol["costs"]["concurrency"] and not fatal_stop:
                seed = queue.pop(0)
                log = (recovery / f"s{seed}.log").open("x")
                process = subprocess.Popen(
                    [sys.executable, "-B", str(Path(__file__)), "seed",
                     str(root), "--seed", str(seed)],
                    stdout=log, stderr=subprocess.STDOUT, cwd=PROJECT, start_new_session=True)
                active[seed], handles[seed] = process, log
            status = {
                "status": "stopping" if fatal_stop else "running",
                "recovery": VERSION, "PID": os.getpid(), "utc": utc(),
                "completed_seeds": sorted(set(completed)),
                "failed_seeds": failures, "pending_seeds": queue,
                "elapsed_s": time.monotonic() - started,
                "active": {str(s): {"PID": p.pid} for s, p in active.items()},
            }
            write(root / "status.json", status)
            if fatal_stop and not active:
                status.update(status="failed_preserved")
                write(root / "status.json", status)
                return 1
            if active:
                time.sleep(5)
        final = {
            "status": "completed_with_failures" if failures else "completed",
            "recovery": VERSION, "PID": os.getpid(), "utc": utc(),
            "completed_seeds": sorted(set(completed)), "failed_seeds": failures,
            "pending_seeds": [], "active": {},
            "elapsed_s": time.monotonic() - started, "finished_utc": utc(),
        }
        write(root / "status.json", final)
        return 0 if not failures else 2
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "campaign", "seed"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    root = args.root.resolve()
    if root.parent != PROJECT / "runs":
        raise ValueError("Recovery root must be an experiment under project/runs")
    if args.mode == "prepare":
        prepare(root)
    elif args.mode == "campaign":
        raise SystemExit(campaign(root))
    else:
        if args.seed not in SEEDS:
            raise ValueError("A frozen seed must be provided")
        raise SystemExit(execute_seed(root, args.seed))
