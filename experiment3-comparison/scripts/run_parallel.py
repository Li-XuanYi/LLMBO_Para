"""Continue Experiment 3 with independent model-route processes."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

from run_models import ENV_KEY, EXPERIMENT, execute_pair, pinned_inputs, read, run_config, scoped_plan, sha, utc, write


ROOT = EXPERIMENT / "runs" / "formal-v1"
CONTROL = ROOT / "parallel"
ENDPOINT_ENV = "LLMBO_EXPERIMENT3_GATEWAY_ENDPOINT"
COOLDOWN_S = 1800
RETRY_DIR = "retry-1"


def status_path(route):
    return CONTROL / "routes" / f"{route}.json"


def save_route(status, **changes):
    status.update(changes, utc=utc())
    write(status_path(status["model"]), status)


def classify_routes(root, plan, previous):
    statuses = {}
    for route in plan["routes"]:
        records = []
        for seed in plan["seeds"]:
            pair = root / route / f"s{seed}"
            if pair.exists():
                result = pair / "result.json"
                records.append(read(result).get("status") if result.exists() else None)
        complete = records.count("completed")
        status = {"model": route, "state": "queued", "total_pairs": len(plan["seeds"]),
                  "completed_pairs": complete, "failed_pairs": len(records) - complete}
        if complete == len(plan["seeds"]):
            status["state"] = "completed"
        elif (root / route).exists():
            status.update(state="held", reason="Existing results require an explicit continuation")
            if previous.get("model") == route:
                status.update({k: previous[k] for k in ("reason", "seed", "phase", "seed_dir") if k in previous})
        statuses[route] = status
    return statuses


def frozen_inputs(endpoint):
    plan, baseline, aliases, pins = pinned_inputs()
    campaign = read(ROOT / "manifest.json")
    if (campaign["mode"] != "formal" or campaign["rounds"] != plan["bo_rounds"]
            or plan != campaign["design"] or aliases != campaign["expected_response_model_labels"]
            or pins != campaign["source_hashes"] or endpoint != campaign["endpoint"]):
        raise RuntimeError("Launch inputs differ from the frozen manifest")
    return scoped_plan(ROOT, plan), baseline, aliases


def route_worker(route):
    endpoint = os.environ[ENDPOINT_ENV]
    plan, baseline, aliases = frozen_inputs(endpoint)
    if route not in plan["routes"]:
        raise ValueError("Unknown route")
    path = status_path(route)
    status = read(path)
    if status["state"] != "queued":
        raise RuntimeError("Route must be queued")
    folder = ROOT / route
    folder.mkdir(exist_ok=True)
    cfg = run_config(baseline, endpoint, route)

    def interrupted(sig, frame):
        raise RuntimeError(f"EXP3_PAUSE route received signal {sig}")

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    retry_seed = status.get("retry_seed")
    save_route(status, state="running", pid=os.getpid(), reason=None, retry_at=None)
    try:
        for seed in plan["seeds"]:
            if (ROOT / "STOP.json").exists():
                raise RuntimeError("EXP3_PAUSE experiment stop flag present")
            output = folder / f"s{seed}"
            retained = None
            if seed == retry_seed:
                previous = read(output / "result.json")
                retained = {label: phase for label, phase in previous["phases"].items()
                            if phase["status"] == "completed"}
                output /= RETRY_DIR
            elif output.exists():
                continue
            record = execute_pair(ROOT, output, seed, cfg, plan, aliases[route], status,
                                  rounds=plan["bo_rounds"], canary=seed == plan["seeds"][0],
                                  status_path=path, retained=retained)
            outcome = record["status"]
            if seed == retry_seed:
                status["failed_pairs"] -= 1
            counter = "completed_pairs" if outcome == "completed" else "failed_pairs"
            status[counter] += 1
            save_route(status, latest_pair=outcome, retry_seed=None)
            if outcome == "paused":
                reason = next(r["reason"] for r in record["phases"].values() if r["status"] != "completed")
                raise RuntimeError(reason)
    except Exception as exc:
        save_route(status, state="paused", reason=str(exc))
        return 1
    save_route(status, state="finished_with_failures" if status["failed_pairs"] else "completed",
               phase=None, seed=None, seed_dir=None)
    return 0


def process_info(pid):
    try:
        proc = Path("/proc") / str(pid)
        stat = (proc / "stat").read_text().rsplit(")", 1)[1].split()
        args = (proc / "cmdline").read_bytes().decode().strip("\0").split("\0")
        return stat[0], stat[19], args
    except (OSError, IndexError):
        return None


def route_process_running(pid, started):
    proc = process_info(pid)
    return proc is not None and proc[0] not in ("Z", "X") and proc[1] == started


def cooldown(status, now):
    reason = (status.get("reason") or "").casefold()
    if status["state"] not in ("paused", "held") or not any(marker in reason for marker in (
        "unexpected response model identity", "terminal invalid-response limit",
        "no usable warmstart proposal", "permanent gateway response",
    )):
        return
    if status.get("retry_at") or not status.get("seed_dir"):
        return
    pair = ROOT / status["model"] / f"s{status['seed']}"
    result = pair / "result.json"
    if not result.exists() or (pair / RETRY_DIR).exists():
        return
    failed = read(result)
    if not any(phase["status"] == "failed_preserved" for phase in failed["phases"].values()):
        return
    failed_at = datetime.fromisoformat(failed["finished_utc"]).timestamp()
    retry_at = datetime.fromtimestamp(max(now, failed_at + COOLDOWN_S), timezone.utc).isoformat()
    save_route(status, state="cooldown", retry_at=retry_at, retry_seed=status["seed"])


def coordinate(*, expanded=False):
    schedule = read(CONTROL / ("expand.json" if expanded else "launch.json"))
    if expanded:
        previous = schedule["previous_coordinator"]
        for _ in range(100):
            if not route_process_running(previous["pid"], previous["start_ticks"]):
                break
            time.sleep(.1)
        else:
            raise RuntimeError("Previous coordinator is still present")
    routes = schedule["routes"]
    active = {}
    adopted = {route: (item["pid"], item["start_ticks"]) for route, item in schedule.get("adopted", {}).items()}
    observed = set()

    def publish(state):
        summary = {route: read(status_path(route)) for route in routes}
        write(CONTROL / "status.json", {"state": state, "pid": os.getpid(), "updated_utc": utc(),
                                       "workers": schedule["workers"], "active_routes": [*adopted, *active],
                                       "cooldown_s": COOLDOWN_S if expanded else None,
                                       "completed_pairs": sum(s["completed_pairs"] for s in summary.values()),
                                       "total_pairs": sum(s["total_pairs"] for s in summary.values()),
                                       "routes": summary})
        return summary

    while True:
        for route, process in list(active.items()):
            code = process.poll()
            if code is None:
                continue
            del active[route]
            status = read(status_path(route))
            if status["state"] in ("queued", "running"):
                save_route(status, state="paused", reason=f"Route process exited with status {code}")
        for route, (pid, started) in list(adopted.items()):
            if route_process_running(pid, started):
                continue
            del adopted[route]
            status = read(status_path(route))
            if status["state"] == "running":
                save_route(status, state="paused", reason="Previous route process exited without final status")
        now = time.time()
        statuses = {route: read(status_path(route)) for route in routes}
        for route, status in statuses.items():
            if route in active or route in adopted or status["state"] not in ("paused", "held", "cooldown"):
                continue
            match = re.search(r"EXP3_PAUSE permanent gateway response (401|402)\b", status.get("reason") or "")
            if match:
                observed.add((route, match[1]))
        shared = Counter(code for _, code in observed)
        for code, count in shared.items():
            if count >= 2 and not (ROOT / "STOP.json").exists():
                write(ROOT / "STOP.json", {"reason": f"Two routes returned HTTP {code}", "utc": utc()})
        stop = (ROOT / "STOP.json").exists()
        for route, status in statuses.items():
            if route in active or route in adopted:
                continue
            if stop:
                if status["state"] in ("queued", "cooldown"):
                    save_route(status, state="held", reason="Experiment stop flag present")
                continue
            if expanded:
                cooldown(status, now)
                if status["state"] == "cooldown" and datetime.fromisoformat(status["retry_at"]).timestamp() <= now:
                    save_route(status, state="queued")
            if status["state"] != "queued" or len(active) + len(adopted) >= schedule["workers"]:
                continue
            retry_seed = status.get("retry_seed")
            suffix = f".s{retry_seed}.retry.log" if retry_seed else ".log"
            with (CONTROL / "routes" / f"{route}{suffix}").open("xb", buffering=0) as output:
                active[route] = subprocess.Popen([sys.executable, "-B", __file__, "route", route],
                                                 stdin=subprocess.DEVNULL, stdout=output, stderr=output)
        summary = publish("running")
        states = {status["state"] for status in summary.values()}
        if not active and not adopted and not states.intersection(("queued", "cooldown")):
            publish("completed" if states == {"completed"} else "finished_with_holds_or_failures")
            return
        time.sleep(10)


def detach(workers):
    data = json.load(sys.stdin)
    key = data["key"]
    if not isinstance(key, str) or not key.startswith("sk-") or any(c.isspace() for c in key):
        raise ValueError("Invalid gateway credential")
    plan, _, _ = frozen_inputs(data["endpoint"])
    previous = read(ROOT / "status.json")
    if previous["state"] == "running" or Path(f"/proc/{previous['pid']}").exists():
        raise RuntimeError("Previous queue may still be running")
    if (ROOT / "STOP.json").exists():
        raise RuntimeError("Experiment stop flag present")
    statuses = classify_routes(ROOT, plan, previous)
    CONTROL.mkdir(exist_ok=False)
    for status in statuses.values():
        save_route(status)
    write(CONTROL / "launch.json", {
        "started_utc": utc(), "workers": workers, "routes": plan["routes"],
        "parent_manifest_sha256": sha(ROOT / "manifest.json"),
        "previous_queue_status_sha256": sha(ROOT / "status.json"),
        "scripts": {name: sha(EXPERIMENT / "scripts" / name)
                    for name in ("run_parallel.py", "run_models.py", "transport.py")},
    })
    env = os.environ | {ENV_KEY: key, ENDPOINT_ENV: data["endpoint"]}
    with (CONTROL / "launch.log").open("xb", buffering=0) as output:
        process = subprocess.Popen([sys.executable, "-B", __file__, "coordinate"], env=env,
                                   stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                                   start_new_session=True)
    print(json.dumps({"pid": process.pid, "workers": workers, "state": "starting"}))


def expand():
    data = json.load(sys.stdin)
    key = data["key"]
    if not isinstance(key, str) or not key.startswith("sk-") or any(c.isspace() for c in key):
        raise ValueError("Invalid gateway credential")
    plan, _, _ = frozen_inputs(data["endpoint"])
    if (ROOT / "STOP.json").exists() or (CONTROL / "expand.json").exists():
        raise RuntimeError("Experiment stopped or expansion already registered")
    previous = read(CONTROL / "status.json")
    pid = previous["pid"]
    filename = str(Path(__file__).resolve())
    live = process_info(pid)
    if (previous["state"] != "running" or live is None
            or live[2][1:] != ["-B", filename, "coordinate"]):
        raise RuntimeError("Could not verify the previous coordinator")
    try:
        if not route_process_running(pid, live[1]):
            raise RuntimeError("Previous coordinator changed")
        os.kill(pid, signal.SIGSTOP)
        for _ in range(100):
            frozen = process_info(pid)
            if frozen is not None and frozen[0] == "T":
                break
            time.sleep(.05)
        else:
            raise RuntimeError("Previous coordinator did not stop")
        adopted = {}
        for child in (Path("/proc") / str(pid) / "task" / str(pid) / "children").read_text().split():
            info = process_info(int(child))
            if info is None or info[0] in ("Z", "X"):
                continue
            args = info[2]
            if args[1:-1] != ["-B", filename, "route"] or args[-1] not in plan["routes"]:
                raise RuntimeError("Unexpected child of the previous coordinator")
            route = args[-1]
            if route in adopted:
                raise RuntimeError("Duplicate live route")
            adopted[route] = {"pid": int(child), "start_ticks": info[1]}
        provenance = {"started_utc": utc(), "workers": len(plan["routes"]), "routes": plan["routes"],
                      "cooldown_s": COOLDOWN_S, "retries_per_seed": 1, "adopted": adopted,
                      "previous_coordinator": {"pid": pid, "start_ticks": live[1]},
                      "parent_manifest_sha256": sha(ROOT / "manifest.json"),
                      "previous_launch_sha256": sha(CONTROL / "launch.json"),
                      "scripts": {name: sha(EXPERIMENT / "scripts" / name) for name in
                                  ("run_parallel.py", "run_models.py", "transport.py", "report_models.py")}}
        write(CONTROL / "expand.json", provenance)
        env = os.environ | {ENV_KEY: key, ENDPOINT_ENV: data["endpoint"]}
        with (CONTROL / "expand.log").open("xb", buffering=0) as output:
            process = subprocess.Popen([sys.executable, "-B", __file__, "coordinate-expanded"], env=env,
                                       stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                                       start_new_session=True)
        os.kill(pid, signal.SIGKILL)
    except BaseException:
        try:
            os.kill(pid, signal.SIGCONT)
        except ProcessLookupError:
            pass
        raise
    print(json.dumps({"pid": process.pid, "workers": provenance["workers"], "adopted": list(adopted)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("detach").add_argument("--workers", type=int, choices=range(2, 9), default=2)
    modes.add_parser("coordinate")
    modes.add_parser("expand")
    modes.add_parser("coordinate-expanded")
    modes.add_parser("route").add_argument("model")
    args = parser.parse_args()
    os.umask(0o077)
    if args.mode == "detach":
        return detach(args.workers)
    if args.mode == "expand":
        return expand()
    if not os.environ.get(ENV_KEY):
        raise RuntimeError("Runtime credential missing")
    if args.mode == "route":
        return route_worker(args.model)
    return coordinate(expanded=args.mode == "coordinate-expanded")


if __name__ == "__main__":
    sys.exit(main())
