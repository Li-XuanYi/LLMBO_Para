"""Run only missing arms for the six preserved recovery-v2 seeds."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import os
from pathlib import Path
import signal
import sys
from threading import Lock
import time
from unittest.mock import patch

from common import (
    ARMS, PHASE_TIMEOUT, POOL, PROJECT, ROUNDS, SEEDS, SOURCE,
    base_configuration, phase_limits, read, sha, utc, verify, write,
)
from recover_v2 import retained_counts
from status import live
import worker
import worker_v3

VERSION = "recovery-v3"
TARGET = {446704, 264346, 673607, 789238, 221858, 850061}
BASELINE = {"DFN": 19570, "API": 2809}
CAPS = {"DFN": BASELINE["DFN"] + 15 * 3 * ROUNDS,
        "API": BASELINE["API"] + 10 * ROUNDS * worker_v3.MAX_ATTEMPTS}
LOCK = Lock()


def code_hashes():
    return {path.name: sha(path) for path in (Path(__file__), Path(worker_v3.__file__))}


def prepare(root, protocol):
    before = read(root / "status.json")
    previous = root / "recovery-v2"
    actual = read(previous / "actual-calls.json")
    if (before["status"] != "completed_with_failures" or live(before.get("PID"))
            or set(map(int, read(previous / "failed-seeds.json"))) != TARGET
            or {k: actual["baseline"][k] + actual["new_calls"][k] for k in BASELINE} != BASELINE):
        raise ValueError("Previous campaign does not match the preserved terminal state")
    states = {s: read(root / f"s{s}/result.json") for s in SEEDS}
    if {s for s, state in states.items() if state["status"] != "completed"} != TARGET:
        raise ValueError("Only the six isolated seeds may be rerun")
    missing = {}
    for seed in TARGET:
        state = states[seed]
        if state["status"] != "failed_preserved" or set(state["pools"]) != set(POOL.values()):
            raise ValueError("Seed is not isolated or is missing a shared initialization pool")
        for pool in state["pools"].values():
            if not pool["audit_passed"] or sha(pool["plan_path"]) != pool["plan_file_sha256"]:
                raise ValueError("Preserved initialization pool failed verification")
        if any(not a["audit_passed"] for a in state["arms"].values()):
            raise ValueError("Preserved arm failed audit")
        missing[str(seed)] = [a for a in protocol["arm_order"][str(seed)] if a not in state["arms"]]
    arms = [arm for subset in missing.values() for arm in subset]
    if len(arms) != 15 or sum(a in ("A01", "A11") for a in arms) != 10:
        raise ValueError("Missing-arm study budget changed")
    folder = root / VERSION
    folder.mkdir()
    for path in (Path(__file__), Path(worker_v3.__file__)):
        (folder / path.name).write_bytes(path.read_bytes())
    for seed in TARGET:
        write(folder / f"original-s{seed}.json", states[seed])
    write(folder / "historical-status.json", before)
    write(folder / "amendment.json", {
        "version": VERSION, "utc": utc(), "protocol_sha256": sha(root / "protocol.json"),
        "code_sha256": code_hashes(), "hard_caps": CAPS, "missing_arms": missing,
        "original_state_sha256": {str(s): sha(root / f"s{s}/result.json") for s in TARGET},
        "gateway_statuses": worker_v3.GATEWAY, "max_attempts": worker_v3.MAX_ATTEMPTS,
        "retry_backoff_s": worker_v3.BACKOFF, "unchanged_initialization": True,
        "cost_policy": "One logical call per round; every HTTP attempt charged to execution budget.",
    })
    write(folder / "actual-calls.json", {
        "baseline": BASELINE, "new_calls": {"DFN": 0, "API": 0},
        "hard_caps": CAPS, "utc": utc(),
    })
    return missing


class GuardedBudget:
    def __init__(self, budget, folder):
        self.budget, self.folder = budget, folder

    def __getattr__(self, name):
        return getattr(self.budget, name)

    def charge(self, kind, ident):
        with LOCK:
            path = self.folder / "actual-calls.json"
            actual = read(path)
            if actual["baseline"][kind] + actual["new_calls"][kind] >= CAPS[kind]:
                raise RuntimeError(f"Campaign {kind} hard cap reached")
            self.budget.charge(kind, ident)
            actual["new_calls"][kind] += 1
            actual["utc"] = utc()
            write(path, actual)


def run_seed(root, seed, missing, protocol, config):
    from et_factorial_budget import FactorialBudget

    folder = root / VERSION
    directory = root / f"s{seed}"
    result_path = directory / "result.json"
    if sha(result_path) != read(folder / "amendment.json")["original_state_sha256"][str(seed)]:
        raise ValueError("Preserved seed result changed after preflight")
    prior = read(folder / f"original-s{seed}.json")
    state = deepcopy(prior)
    for name in ("phase", "reason", "type"):
        state.pop(name, None)
    state.update(status="running", recovery_version=VERSION, utc=utc())
    output = directory / VERSION
    output.mkdir()
    limits = phase_limits(seed)
    phases = {a: {"DFN": limits[a]["DFN"], "API": limits[a]["API"] * worker_v3.MAX_ATTEMPTS}
              for a in missing}
    budget = FactorialBudget.start(output / "budget.jsonl", phases=phases,
                                   protocol_sha=sha(root / "protocol.json"),
                                   phase_timeout_s=PHASE_TIMEOUT)
    current = None

    def persist():
        added = budget.counts()
        retained = retained_counts(state)
        retained["API"] += sum(phase.get("gateway_retry_calls", 0)
                               for phase in state["phases"].values()
                               if phase.get("recovery_version") == VERSION)
        counts = {k: prior["counts"][k] + added[k] for k in added}
        state.update(counts=counts, recovery_v3_counts=added, analysis_counts=retained,
                     recovery_overhead_counts={k: counts[k] - retained[k] for k in counts}, utc=utc())
        write(result_path, state)

    try:
        persist()
        for arm in missing:
            if (folder / "STOP.json").exists():
                raise RuntimeError("Campaign stop flag set")
            current = arm
            phase = output / arm
            phase.mkdir()
            pool = state["pools"][POOL[arm]]
            if sha(pool["plan_path"]) != pool["plan_file_sha256"]:
                raise ValueError("Paired initialization plan changed")
            budget.begin(arm)
            tick = time.monotonic()
            proof = worker.supervise({
                "kind": "arm", "arm": arm, "seed": seed, "rounds": ROUNDS,
                "initial": {"path": pool["plan_path"], "sha256": pool["plan_file_sha256"]},
                "base_config": config, "software_fixture": False, "source_root": str(SOURCE),
                "source": protocol["source_fingerprint"], "output": str(phase),
                "label": arm, "deadline": budget.deadline,
            }, GuardedBudget(budget, folder), output / "progress.json", folder)
            if (proof["status"] != "completed" or not proof["audit_passed"]
                    or proof["BO_rounds"] != ROUNDS or proof["initial_file_sha"] != pool["plan_file_sha256"]
                    or proof["selected_ids"] != pool["selected_ids"]):
                raise ValueError("Completed arm did not preserve the fixed study design")
            run = Path(proof["run_directory"])
            payloads = sorted((run / "llm").glob("*.payload.json"))
            attempts = [worker_v3.gateway_attempts(run, read(path)) for path in payloads]
            expected = ROUNDS if arm in ("A01", "A11") else 0
            actual_api = sum(map(len, attempts))
            if (len(attempts) != expected or not all(attempts)
                    or budget.state()["phase_counts"]["API"] != actual_api
                    or proof["costs"]["llm_requests"] != expected):
                raise ValueError("Logical and physical API counts differ from archive")
            budget.finish(True)
            state["arms"][arm] = proof
            state["phases"][arm] = {
                "elapsed_s": time.monotonic() - tick, "costs": proof["costs"],
                "recovery_version": VERSION, "gateway_retry_calls": actual_api - expected,
            }
            persist()
        if set(state["arms"]) != set(ARMS):
            raise ValueError("Seed is missing a planned method")
        state.update(status="completed", finished_utc=utc())
        persist()
        return {}
    except Exception as exc:
        if budget.state()["phase"] is not None:
            budget.finish(False)
        state.update(status="failed_preserved", phase=current, reason=str(exc), type=type(exc).__name__)
        persist()
        return {"phase": current, "reason": str(exc), "utc": utc()}


def campaign(root):
    protocol = verify(root)
    config = read(root / "base-config.json")
    credential = read(PROJECT / "private/api.json")
    if config["llm"] != base_configuration(credential)["llm"] or not credential.get("key"):
        raise ValueError("Frozen provider/model changed or credential is missing")
    missing = prepare(root, protocol)
    folder = root / VERSION
    env = config["llm"]["api_key_env"]
    os.environ[env] = credential["key"]
    sys.path.insert(0, str(SOURCE / "scripts"))
    started = time.monotonic()
    failed, pending, active = {}, [s for s in SEEDS if s in TARGET], {}
    completed = [s for s in SEEDS if s not in TARGET]

    def stop(reason):
        path = folder / "STOP.json"
        if not path.exists():
            write(path, {"reason": reason, "utc": utc()})

    def snapshot(status):
        write(root / "status.json", {
            "status": status, "recovery": VERSION, "PID": os.getpid(), "utc": utc(),
            "elapsed_s": time.monotonic() - started, "completed_seeds": sorted(completed),
            "active": list(active), "pending_seeds": pending, "failed_seeds": failed,
        })

    signal.signal(signal.SIGTERM, lambda *_: stop("Operator stopped the campaign"))
    signal.signal(signal.SIGINT, lambda *_: stop("Operator stopped the campaign"))
    try:
        with patch.object(worker, "worker_entry", worker_v3.worker_entry), ThreadPoolExecutor(
            max_workers=protocol["costs"]["concurrency"]
        ) as pool:
            while pending or active:
                stopped = (folder / "STOP.json").exists()
                while pending and len(active) < protocol["costs"]["concurrency"] and not stopped:
                    seed = pending.pop(0)
                    active[seed] = pool.submit(run_seed, root, seed, missing[str(seed)], protocol, config)
                for seed, future in list(active.items()):
                    if not future.done():
                        continue
                    del active[seed]
                    try:
                        failure = future.result()
                    except Exception as exc:
                        failure = {"reason": str(exc), "utc": utc()}
                    if failure:
                        failed[str(seed)] = failure
                        if "Ten cumulative invalid LLM replies" not in failure["reason"]:
                            stop(f"Seed {seed}: {failure['reason']}")
                    else:
                        completed.append(seed)
                snapshot("running")
                if not active and (folder / "STOP.json").exists():
                    break
                if pending or active:
                    time.sleep(5)
        status = ("failed_preserved" if (folder / "STOP.json").exists() else
                  "completed_with_failures" if failed else "completed")
        snapshot(status)
        return 0 if status == "completed" else 2
    finally:
        os.environ.pop(env, None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    if root != PROJECT / "runs/formal-30seed-60s-3rate-20261120":
        raise ValueError("This recovery is locked to the approved campaign")
    raise SystemExit(campaign(root))
