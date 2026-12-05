"""Dispatch the existing frozen Experiment 02 seed runner across methods."""
import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time

import run_comparison as run


WORKER = Path(run.__file__).resolve()


def frozen_inputs(root):
    data, expected = run.input_manifest()
    manifest = run.read(root / "manifest.json")
    expected.update(python=str(Path(sys.executable).resolve()),
                    osd_python=str(Path(manifest["osd_python"]).resolve(strict=True)))
    if expected != manifest:
        raise ValueError("Frozen manifest differs; refusing to mix runs")
    seeds = data["seed_order"]
    return seeds, run.historical(seeds), manifest


def existing_results(root, seeds):
    done = {}
    for method in run.PLAN:
        for seed in seeds:
            path = root / method / f"s{seed}" / "summary.json"
            if path.exists():
                done[method, seed] = run.completed_result(path, root, method, seed)
    return done


def pending_jobs(root, seeds, done):
    incomplete = [(method, seed) for seed in seeds for method in run.PLAN if (method, seed) not in done]
    saved = set()
    for method, seed in incomplete:
        folder = root / method / f"s{seed}"
        if (folder / "pending.json").exists():
            raise ValueError(f"Unresolved evaluation: {folder}/pending.json")
        if (folder / "eval-001.json").exists():
            saved.add((method, seed))
    return sorted(incomplete, key=lambda job: job not in saved)


def next_job(pending, active):
    busy_methods = {job[0] for job in active}
    for index, job in enumerate(pending):
        if job[0] not in busy_methods:
            return pending.pop(index)
    return None


def lock_for_takeover(lock, root):
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    except BlockingIOError:
        state = run.read(root / "status.json")
        pid = state["pid"]
        argv = (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")
        if (state["status"] != "running" or os.fsencode(WORKER) not in argv
                or os.fsencode(root) not in argv or b"--seed" in argv or b"--worker" in argv):
            raise RuntimeError("The lock holder is not the original serial coordinator")
        if (root / "STOP").exists():
            raise RuntimeError("An existing STOP request must be reviewed before takeover")
        run.write_new(root / "STOP", {"reason": "parallel_handoff", "requested_by_pid": os.getpid(),
                                     "from_pid": pid, "utc": run.now()})
        print(f"{run.now()} requested candidate-boundary handoff from PID {pid}", flush=True)
    deadline = time.monotonic() + 210
    while time.monotonic() < deadline:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            time.sleep(2)
    raise TimeoutError("The old coordinator did not release its lock; STOP was preserved")


def launch(root, job, manifest):
    method, seed = job
    interpreter = manifest["osd_python"] if method == "MOBO-OSD" else manifest["python"]
    folder = root / method / f"s{seed}"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "optimizer.log").open("ab") as log:
        log.write(f"\n[{run.now()}] parallel dispatch {method} seed {seed}\n".encode())
        log.flush()
        return subprocess.Popen(
            [interpreter, "-B", str(WORKER), "--seed", str(seed), "--method", method,
             "--output", str(root)], stdout=log, stderr=log)


def campaign(root, workers, seeds, historical, manifest):
    done = existing_results(root, seeds)
    pending = pending_jobs(root, seeds, done)
    active, failures = {}, []

    def progress():
        return {method: sum((method, s) in done for s in seeds) for method in run.PLAN}

    def status(state):
        counts = progress()
        current = sorted(active, key=lambda job: run.PLAN.index(job[0]))
        method, seed = current[0] if current else (failures[0]["job"] if failures else (None, None))
        run.snapshot(root / "status.json", {
            "status": state, "utc": run.now(), "pid": os.getpid(),
            "schedule": "parallel_methods_seed_interleaved", "parallel_slots": workers,
            "method": method, "seed": seed, "total_seeds_this_method": len(seeds),
            "completed_seeds_this_method": counts.get(method, 0),
            "completed_methods": [m for m, count in counts.items() if count == len(seeds)],
            "completed_by_method": counts, "pending_jobs": len(pending),
            "active_jobs": [{"method": m, "seed": s, "pid": active[m, s].pid} for m, s in current],
            "failures": failures,
        })

    def publish():
        rows = historical + [done[m, s] for m in run.PLAN for s in seeds if (m, s) in done]
        counts = progress()
        run.publish(root, rows, [m for m, n in counts.items() if n == len(seeds)], seeds)

    try:
        status("running")
        publish()
        while pending or active:
            for job, process in list(active.items()):
                code = process.poll()
                if code is None:
                    continue
                del active[job]
                method, seed = job
                if code == 75 and (root / "STOP").exists():
                    pending.insert(0, job)
                    continue
                folder = root / method / f"s{seed}"
                try:
                    if code:
                        raise RuntimeError(f"Seed exit {code}; see {folder}/optimizer.log")
                    done[job] = run.completed_result(folder / "summary.json", root, method, seed)
                    publish()
                    print(f"{run.now()} complete {method} {seed}: {progress()[method]}/{len(seeds)}", flush=True)
                except Exception as exc:
                    failures.append({"job": job, "reason": str(exc)})
            stopping = (root / "STOP").exists()
            if not (failures or stopping):
                while len(active) < workers:
                    job = next_job(pending, active)
                    if job is None:
                        break
                    try:
                        active[job] = launch(root, job, manifest)
                    except Exception as exc:
                        failures.append({"job": job, "reason": str(exc)})
                        break
            status("error_draining" if failures and active else
                   "pausing" if stopping and active else "running")
            if not active and (failures or stopping or not pending):
                break
            time.sleep(3)
        status("error" if failures else "paused" if (root / "STOP").exists() else "completed")
    except Exception as exc:
        failures.append({"job": (None, None), "reason": str(exc)})
        status("error_draining" if active else "error")
        for process in active.values():
            process.wait()
        active.clear()
        status("error")
        raise
    return 1 if failures else 75 if (root / "STOP").exists() else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--takeover", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if root.parent != run.RUNS.resolve() or not 1 <= args.workers <= len(os.sched_getaffinity(0)):
        parser.error("Expected Experiment 02 run folder and workers within the CPU affinity limit")
    sys.addaudithook(run.smoke.offline_only)
    seeds, historical, manifest = frozen_inputs(root)
    if args.check:
        done = existing_results(root, seeds)
        print(f"Frozen files verified; {len(done)} completed seeds; {len(run.PLAN)*len(seeds)-len(done)} unfinished")
        return 0
    with (run.RUNS / "coordinator.lock").open("a") as lock:
        if args.takeover:
            lock_for_takeover(lock, root)
        else:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = run.read(root / "status.json")
        stop = root / "STOP"
        if stop.exists():
            request = run.read(stop)
            if (not args.takeover or state["status"] != "paused"
                    or request.get("reason") != "parallel_handoff" or request.get("from_pid") != state["pid"]):
                raise RuntimeError("STOP request does not match a clean serial handoff")
            pending_jobs(root, seeds, existing_results(root, seeds))
            stop.rename(root / f"STOP-serial-handoff-{state['pid']}-{os.getpid()}.json")
        elif state["status"] in {"error", "error_draining", "running", "pausing"}:
            raise RuntimeError(f"Existing state {state['status']} requires audit before dispatch")
        archive = root / f"status-before-parallel-{os.getpid()}.json"
        run.write_new(archive, state)
        return campaign(root, args.workers, seeds, historical, manifest)


if __name__ == "__main__":
    sys.exit(main())
