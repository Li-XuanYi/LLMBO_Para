"""Versioned service-outage recovery around the frozen scientific worker."""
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
    ARMS, PHASE_TIMEOUT, POOL, PROJECT, ROUNDS, SEEDS, SOURCE, TOOLS,
    base_configuration, phase_limits, read, sha, utc, verify, write,
)
from status import live
from worker import supervise as native_supervise

VERSION = "recovery-v1"


def ledger(path):
    sys.path.insert(0, str(SOURCE / "scripts"))
    from et_factorial_budget import FactorialBudget
    first = json.loads(path.read_text(encoding="utf8").splitlines()[0])
    return FactorialBudget(path, phases=first["phases"])


def failed_costs(path, completed):
    state = ledger(path).state()
    result, phase = {"DFN": 0, "API": 0}, None
    for text in path.read_text(encoding="utf8").splitlines():
        event = json.loads(text)
        if event["type"] == "begin":
            phase = event["phase"]
        elif event["type"] == "charge" and phase not in completed:
            result[event["kind"]] += 1
    if state["phase"] is not None:
        raise ValueError("Original seed ledger is still active")
    return result


def prepare(root):
    protocol = verify(root)
    recovery = root / VERSION
    probe = read(recovery / "probe/probe.json")
    if not probe["passed"] or probe["protocol_sha256"] != sha(root / "protocol.json"):
        raise ValueError("A passing bound recovery probe is required")
    if (recovery / "amendment.json").exists():
        raise FileExistsError("This recovery has already been prepared")
    status = read(root / "status.json")
    if status["status"] != "failed_preserved" or live(status.get("PID")):
        raise RuntimeError("Original campaign is not safely stopped")
    originals, totals = {}, {"DFN": 0, "API": 0}
    for seed in SEEDS:
        directory = root / f"s{seed}"
        if not (directory / "result.json").exists():
            continue
        value = read(directory / "result.json")
        if value["status"] not in ("completed", "failed_preserved"):
            raise ValueError("An original seed is not terminal")
        budget = ledger(directory / "budget.jsonl").state()
        if budget["counts"] != value["counts"]:
            raise ValueError("Original actual call ledger differs")
        completed = set(value["pools"]) | set(value["arms"])
        overhead = failed_costs(directory / "budget.jsonl", completed)
        write(recovery / f"original-s{seed}.json", value)
        originals[str(seed)] = {
            "state_sha256": sha(recovery / f"original-s{seed}.json"),
            "original_ledger_sha256": sha(directory / "budget.jsonl"),
            "counts": value["counts"], "overhead_counts": overhead,
            "completed_arms": list(value["arms"]),
            "missing_arms": [arm for arm in protocol["arm_order"][str(seed)] if arm not in value["arms"]],
        }
        for key in totals:
            totals[key] += value["counts"][key]
        for pool in value["pools"].values():
            if not pool["audit_passed"] or sha(pool["plan_path"]) != pool["plan_file_sha256"]:
                raise ValueError("A preserved initial pool is not valid")
        if set(value["pools"]) != {"numeric", "llm_v3"}:
            raise ValueError("This recovery only reuses complete initial pools")
    for name in ("status.json", "STOP.json"):
        write(recovery / ("original-" + name), read(root / name))
    amendment = {
        "version": VERSION, "created_utc": utc(), "protocol_sha256": sha(root / "protocol.json"),
        "authorization": "User: API has recovered; continue running (2026-11-20)",
        "reason": "Six HTTP 503 responses stopped the original coordinator",
        "policy": "Keep every completed arm and paired pool; rerun only interrupted arms "
                  "from the identical signed pool; all remaining seeds use frozen workers",
        "checkpoint_finding": "No native exact sequential MOOptimizer checkpoint restoration",
        "selection_rule": "No outcome-based seed, arm, or attempt selection; first recovery "
                          "attempt only; another failed phase stops the entire campaign",
        "scientific_changes": [], "originals": originals,
        "original_actual_counts": totals,
        "probe_counts": {"DFN": 0, "API": probe["API"]},
        "call_caps_unchanged": {key: protocol["costs"][key] for key in ("DFN_hard_cap", "API_hard_cap")},
        "cost_policy": "Retained arms keep their fixed method budgets; discarded attempts and "
                       "the recovery probe are disclosed as additional actual campaign costs",
        "code_sha256": sha(Path(__file__)),
    }
    write(recovery / "amendment.json", amendment)
    write(recovery / "actual-calls.json", {
        "baseline": {k: totals[k] + amendment["probe_counts"][k] for k in totals},
        "new_calls": {"DFN": 0, "API": 0},
    })
    # The historical stop is preserved verbatim before releasing a new coordinator.
    (root / "STOP.json").rename(recovery / "original-STOP-file.json")
    if (root / "coordinator.lock").exists():
        (root / "coordinator.lock").rename(recovery / "original-coordinator.lock")
    write(root / "status.json", {"status": "recovery_prepared", "utc": utc(),
                                "recovery": VERSION, "completed_seeds": []})
    print(json.dumps({"prepared": True, "original_actual": totals, "originals": originals}), flush=True)


def guarded_supervise(spec, budget, progress, campaign):
    return native_supervise(spec, _guard_budget(budget, campaign), progress, campaign)


def execute_seed(root, seed):
    import run as frozen
    import worker
    worker.supervise = guarded_supervise
    amendment = read(root / VERSION / "amendment.json")
    if str(seed) not in amendment["originals"]:
        return frozen.execute_seed(root, seed)
    protocol = verify(root)
    original = read(root / VERSION / f"original-s{seed}.json")
    expected = amendment["originals"][str(seed)]
    if sha(root / VERSION / f"original-s{seed}.json") != expected["state_sha256"]:
        raise ValueError("Original recovery snapshot changed")
    directory = root / f"s{seed}"
    if sha(directory / "budget.jsonl") != expected["original_ledger_sha256"]:
        raise ValueError("Original call ledger changed")
    if original["status"] == "completed":
        return 0
    sys.path.insert(0, str(SOURCE / "scripts"))
    from et_factorial_budget import FactorialBudget
    credential = read(PROJECT / "private/api.json")
    config = read(root / "base-config.json")
    if config["llm"] != base_configuration(credential)["llm"]:
        raise ValueError("Frozen supplier/model changed")
    output = directory / VERSION
    output.mkdir(exist_ok=False)
    missing = expected["missing_arms"]
    limits = phase_limits(seed)
    budget = FactorialBudget.start(output / "budget.jsonl",
        phases={a: limits[a] for a in missing}, protocol_sha=sha(root / "protocol.json"),
        phase_timeout_s=PHASE_TIMEOUT)
    state = deepcopy(original)
    state.update(status="running", recovery_version=VERSION,
                 recovery_started_utc=utc(), recovery_overhead_counts=expected["overhead_counts"])
    for name in ("phase", "reason", "type"):
        state.pop(name, None)
    started = time.monotonic()
    current = None
    env = config["llm"]["api_key_env"]
    os.environ[env] = credential["key"]

    def counts():
        fresh = budget.counts()
        state["counts"] = {k: original["counts"][k] + fresh[k] for k in fresh}
        state["analysis_counts"] = {
            k: state["counts"][k] - expected["overhead_counts"][k] for k in fresh}
        state["recovery_counts"] = fresh
        state["elapsed_s"] = original["elapsed_s"] + time.monotonic() - started
        state["utc"] = utc()

    def interrupted(signum, frame):
        raise RuntimeError("Recovery seed interrupted by signal " + str(signum))

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    counts()
    write(directory / "result.json", state)
    try:
        for arm in missing:
            verify(root)
            current = arm
            phase = output / arm
            phase.mkdir()
            pool = state["pools"][POOL[arm]]
            if sha(pool["plan_path"]) != pool["plan_file_sha256"]:
                raise ValueError("Paired recovery initial plan changed")
            budget.begin(arm)
            spec = {
                "kind": "arm", "arm": arm, "seed": seed, "rounds": ROUNDS,
                "initial": {"path": pool["plan_path"], "sha256": pool["plan_file_sha256"]},
                "base_config": config, "software_fixture": False, "source_root": str(SOURCE),
                "source": protocol["source_fingerprint"], "output": str(phase),
                "label": arm, "deadline": budget.deadline,
            }
            tick = time.monotonic()
            result = native_supervise(spec, _guard_budget(budget, root),
                                      output / "progress.json", root)
            if result["status"] != "completed" or not result["audit_passed"] or result["BO_rounds"] != ROUNDS:
                raise RuntimeError("Recovery arm fixed budget or deep audit failed")
            budget.finish(True)
            state["arms"][arm] = result
            state["phases"][arm] = {"elapsed_s": time.monotonic() - tick, "costs": result["costs"],
                                     "recovery_version": VERSION}
            counts()
            write(directory / "result.json", state)
        for a, b in (("A00", "A01"), ("A10", "A11")):
            if (state["arms"][a]["initial_file_sha"] != state["arms"][b]["initial_file_sha"]
                    or state["arms"][a]["selected_ids"] != state["arms"][b]["selected_ids"]):
                raise ValueError("Recovery broke paired initialization")
        state.update(status="completed", finished_utc=utc())
        counts()
        write(directory / "result.json", state)
        write(output / "progress.json", {"status": "completed", "counts": budget.counts(), "utc": utc()})
        return 0
    except Exception as exc:
        if budget.state()["phase"] is not None:
            budget.finish(False)
        counts()
        state.update(status="failed_preserved", phase=current, reason=str(exc),
                     type=type(exc).__name__)
        write(directory / "result.json", state)
        if not (root / "STOP.json").exists():
            write(root / "STOP.json", {"seed": seed, "phase": current, "reason": str(exc), "utc": utc()})
        print(json.dumps({"seed": seed, "status": state["status"], "reason": str(exc)}), flush=True)
        return 1
    finally:
        os.environ.pop(env, None)


def _guard_budget(budget, root):
    """The normal and recovered seed paths use the same shared charge guard."""
    class Wrapper:
        def __getattr__(self, name):
            return getattr(budget, name)

        def charge(self, kind, ident):
            recovery = root / VERSION
            with (recovery / "actual-calls.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                state = read(recovery / "actual-calls.json")
                cap = read(root / "protocol.json")["costs"][kind + "_hard_cap"]
                if state["baseline"][kind] + state["new_calls"][kind] >= cap:
                    raise RuntimeError("Frozen actual campaign " + kind + " cap reached")
                budget.charge(kind, ident)
                state["new_calls"][kind] += 1
                state["utc"] = utc()
                write(recovery / "actual-calls.json", state)
    return Wrapper()


def campaign(root):
    protocol = verify(root)
    amendment = read(root / VERSION / "amendment.json")
    if amendment["code_sha256"] != sha(Path(__file__)):
        raise ValueError("Recovery execution code changed")
    if read(root / "status.json")["status"] != "recovery_prepared":
        raise RuntimeError("Recovery is already claimed; no implicit rerun")
    with (root / "coordinator.lock").open("x") as stream:
        stream.write(str(os.getpid()))
    started = time.monotonic()
    queue = [s for s in SEEDS if not (root / f"s{s}/result.json").exists()
             or read(root / f"s{s}/result.json")["status"] != "completed"]
    active, handles = {}, {}
    completed = [s for s in SEEDS if s not in queue]
    interrupted = False

    def signal_handler(signum, frame):
        nonlocal interrupted
        interrupted = True
        if not (root / "STOP.json").exists():
            write(root / "STOP.json", {"reason": "Recovery coordinator signalled",
                                       "signal": signum, "utc": utc()})

    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    try:
        while queue or active:
            stopping = interrupted or (root / "STOP.json").exists()
            while queue and len(active) < protocol["costs"]["concurrency"] and not stopping:
                seed = queue.pop(0)
                log = (root / VERSION / f"s{seed}.log").open("x")
                process = subprocess.Popen(
                    [sys.executable, "-B", str(Path(__file__)), "seed", str(root), "--seed", str(seed)],
                    stdout=log, stderr=subprocess.STDOUT, cwd=PROJECT, start_new_session=True)
                active[seed], handles[seed] = process, log
            for seed, process in list(active.items()):
                if process.poll() is None:
                    continue
                active.pop(seed)
                handles.pop(seed).close()
                state_path = root / f"s{seed}/result.json"
                state = read(state_path) if state_path.exists() else {}
                if process.returncode == 0 and state.get("status") == "completed":
                    completed.append(seed)
                else:
                    stopping = True
                    if not (root / "STOP.json").exists():
                        write(root / "STOP.json", {"seed": seed, "reason": "Recovery seed failed",
                                                   "returncode": process.returncode, "utc": utc()})
            status = {
                "status": "stopping" if stopping else "running", "recovery": VERSION,
                "PID": os.getpid(), "utc": utc(), "completed_seeds": completed, "pending_seeds": queue,
                "elapsed_s": time.monotonic() - started,
                "prior_active_elapsed_s": read(root / VERSION / "original-status.json")["elapsed_s"],
                "active": {str(s): {"PID": p.pid} for s, p in active.items()},
            }
            write(root / "status.json", status)
            if stopping and not active:
                status.update(status="failed_preserved")
                write(root / "status.json", status)
                return 1
            if active:
                time.sleep(5)
        status.update(status="completed", finished_utc=utc())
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "campaign", "seed"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    root = args.root.resolve()
    if root.parent != PROJECT / "runs":
        raise ValueError("Recovery root must be a project run")
    if args.mode == "prepare":
        prepare(root)
    elif args.mode == "campaign":
        raise SystemExit(campaign(root))
    else:
        if args.seed not in SEEDS:
            raise ValueError("Unexpected seed")
        raise SystemExit(execute_seed(root, args.seed))
