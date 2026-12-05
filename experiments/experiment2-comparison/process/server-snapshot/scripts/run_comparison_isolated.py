"""Resume Experiment 02 with one independent queue per baseline method."""
import argparse
from collections import deque
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time

import run_comparison as run
from run_comparison_parallel import existing_results, frozen_inputs, launch as launch_original


JES = "JES-LB"
JES_RUNNER = Path(__file__).with_name("jes_recovery.py").resolve()
READY = "jes-recovery-validated.json"


def jes_ready(root):
    receipt = root / READY
    if not receipt.exists():
        return False
    spec = run.read(receipt)
    if (spec.get("manifest_sha256") != run.digest(root / "manifest.json")
            or spec.get("runner_sha256") != run.digest(JES_RUNNER)
            or spec.get("validation") != "saved_prefix_and_next_candidate"):
        raise ValueError("JES recovery receipt does not match the runner and frozen campaign")
    return True


def launch(root, job, manifest):
    method, seed = job
    folder = root / method / f"s{seed}"
    if (folder / "pending.json").exists():
        raise ValueError(f"Unresolved evaluation; audit {folder}/pending.json")
    if method != JES:
        return launch_original(root, job, manifest)
    if not jes_ready(root):
        raise ValueError("JES dispatch requires verified recovery")
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "optimizer.log").open("ab") as log:
        log.write(f"\n[{run.now()}] verified JES recovery dispatch seed {seed}\n".encode())
        log.flush()
        return subprocess.Popen([manifest["python"], "-B", str(JES_RUNNER), str(root), str(seed)],
                                stdout=log, stderr=log)


def campaign(root, seeds, historical, manifest):
    done = existing_results(root, seeds)
    queues = {}
    for method in run.PLAN:
        todo = [s for s in seeds if (method, s) not in done]
        queues[method] = deque(sorted(todo, key=lambda s: not (
            root / method / f"s{s}" / "eval-001.json").exists()))
    active, blocked = {}, {}
    jes_enabled = not queues[JES]

    def progress():
        return {method: sum((method, s) in done for s in seeds) for method in run.PLAN}

    def status(state):
        counts = progress()
        available = [m for m, q in queues.items() if q and m not in blocked and (m != JES or jes_enabled)]
        held = dict(blocked)
        if not jes_enabled and JES not in held:
            held[JES] = {"job": [JES, queues[JES][0]], "reason": "Awaiting validated JES recovery"}
        jobs = [{"method": m, "seed": s, "pid": proc.pid} for m, (s, proc) in active.items()]
        run.snapshot(root / "status.json", {
            "status": state, "utc": run.now(), "pid": os.getpid(),
            "schedule": "one_worker_per_method_failure_isolated", "parallel_slots": len(run.PLAN),
            "completed_methods": [m for m, n in counts.items() if n == len(seeds)],
            "completed_by_method": counts, "pending_jobs": sum(len(queues[m]) for m in available),
            "active_jobs": jobs, "blocked_methods": held, "failures": list(blocked.values()),
        })

    def publish():
        rows = historical + [done[m, s] for m in run.PLAN for s in seeds if (m, s) in done]
        counts = progress()
        run.publish(root, rows, [m for m, n in counts.items() if n == len(seeds)], seeds)

    def fail(method, seed, exc):
        blocked[method] = {"job": [method, seed], "reason": str(exc)}
        print(f"{run.now()} isolated failure {method} seed {seed}: {exc}", flush=True)

    publish()
    try:
        while True:
            stopping = (root / "STOP").exists()
            changed = False
            for method, (seed, process) in list(active.items()):
                code = process.poll()
                if code is None:
                    continue
                del active[method]
                folder = root / method / f"s{seed}"
                if code == 75 and stopping:
                    queues[method].appendleft(seed)
                    continue
                try:
                    if code:
                        raise RuntimeError(f"Seed exit {code}; see {folder}/optimizer.log")
                    done[method, seed] = run.completed_result(folder / "summary.json", root, method, seed)
                    changed = True
                    print(f"{run.now()} complete {method} {seed}: {progress()[method]}/{len(seeds)}", flush=True)
                except Exception as exc:
                    fail(method, seed, exc)
            if changed:
                publish()

            if stopping:
                status("pausing" if active else "paused")
                if not active:
                    return 75
            else:
                if not jes_enabled and JES not in blocked:
                    try:
                        jes_enabled = jes_ready(root)
                    except Exception as exc:
                        fail(JES, queues[JES][0], exc)
                for method, jobs in queues.items():
                    if not jobs or method in active or method in blocked or (method == JES and not jes_enabled):
                        continue
                    seed = jobs.popleft()
                    try:
                        active[method] = (seed, launch(root, (method, seed), manifest))
                    except Exception as exc:
                        jobs.appendleft(seed)
                        fail(method, seed, exc)
                if active:
                    status("running_with_blocked_methods" if blocked or not jes_enabled else "running")
                elif not jes_enabled and JES not in blocked:
                    status("awaiting_jes_repair")
                elif blocked:
                    status("error")
                    return 1
                else:
                    status("completed")
                    return 0
            time.sleep(5)
    except Exception as exc:
        for process in (proc for _, proc in active.values()):
            process.wait()
        active.clear()
        fail("coordinator", None, exc)
        status("error")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if root.parent != run.RUNS.resolve():
        parser.error("Expected an Experiment 02 formal run directory")
    sys.addaudithook(run.smoke.offline_only)
    with (run.RUNS / "coordinator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = run.read(root / "status.json")
        if (state["status"] != "error" or state.get("active_jobs") or (root / "STOP").exists()
                or [row["job"][0] for row in state.get("failures", [])] != [JES]):
            raise RuntimeError("Expected the stopped JES-only incident with no active workers")
        if (Path("/proc") / str(state["pid"])).exists():
            raise RuntimeError("Prior coordinator PID still exists; verify ownership before resuming")
        seeds, historical, manifest = frozen_inputs(root)
        run.write_new(root / f"status-before-isolated-{os.getpid()}.json", state)
        return campaign(root, seeds, historical, manifest)


if __name__ == "__main__":
    sys.exit(main())
