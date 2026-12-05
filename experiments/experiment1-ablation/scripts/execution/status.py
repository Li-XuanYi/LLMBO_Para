"""Compact authoritative process and progress snapshot without any API call."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time

from common import ARMS, PROJECT, SEEDS, read, utc


def live(pid):
    if not isinstance(pid, int):
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def snapshot(root):
    status = read(root / "status.json")
    result = {"status": status["status"], "coordinator_PID": status.get("PID"),
              "coordinator_alive": live(status.get("PID")),
              "status_age_s": time.time() - (root / "status.json").stat().st_mtime,
              "utc": utc(), "elapsed_s": status.get("elapsed_s"),
              "complete_four_arm_seeds": 0, "completed_arms": 0,
              "recorded_DFN": 0, "recorded_API": 0, "active": []}
    for seed in SEEDS:
        path = root / f"s{seed}/result.json"
        if not path.exists():
            continue
        state = read(path)
        result["complete_four_arm_seeds"] += int(state["status"] == "completed")
        result["completed_arms"] += len(state["arms"])
        progress_root = path.parent / state["recovery_version"] if state.get("recovery_version") else path.parent
        progress = read(progress_root / "progress.json") if (progress_root / "progress.json").exists() else {}
        count = ((progress.get("counts") if state["status"] == "running" else None)
                 or state.get("counts", {"DFN": 0, "API": 0}))
        if state["status"] == "running" and state.get("recovery_version") and progress.get("counts"):
            snapshot_path = root / state["recovery_version"] / f"original-s{seed}.json"
            prior = read(snapshot_path)["counts"] if snapshot_path.exists() else {"DFN": 0, "API": 0}
            count = {k: prior[k] + count[k] for k in count}
        result["recorded_DFN"] += count["DFN"]
        result["recorded_API"] += count["API"]
        if state["status"] == "running":
            phase = progress.get("phase")
            dirs = list((progress_root / str(phase)).glob("*/provider-validity.json")) if phase else []
            validity = read(dirs[0]) if dirs else None
            result["active"].append({"seed": seed, "phase": phase, "rounds": progress.get("rounds"),
                                     "worker_PID": progress.get("PID"), "worker_alive": live(progress.get("PID")),
                                     "counts": count, "provider_validity": validity})
    if (root / "STOP.json").exists():
        result["failure"] = read(root / "STOP.json")
    version = status.get("recovery") or "recovery-v2"
    if (root / version / "STOP.json").exists():
        result["failure"] = read(root / version / "STOP.json")
    actual_file = root / version / "actual-calls.json"
    if not actual_file.exists():
        actual_file = root / "recovery-v1/actual-calls.json"
    if actual_file.exists():
        costs = read(actual_file)
        result["actual_campaign_calls_including_recovery_probe"] = {
            k: costs["baseline"][k] + costs["new_calls"][k] for k in ("DFN", "API")}
        result["recovery"] = actual_file.parent.name
    failed_file = root / version / "failed-seeds.json"
    failed = status.get("failed_seeds", {}) if version == "recovery-v3" else (
        read(failed_file) if failed_file.exists() else {})
    if failed:
        result["isolated_failed_seeds"] = failed
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(snapshot(args.root.resolve()), indent=2), flush=True)
