"""Keep the Experiment 1 scientific worker and isolate the Experiment 3 queue."""
import argparse
from copy import deepcopy
from importlib import metadata
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from unittest.mock import patch
from urllib.parse import urlsplit


EXPERIMENT = Path(__file__).resolve().parents[1]
PROJECT = EXPERIMENT.parents[1]
ABLATION = PROJECT / "experiments" / "01_ablation"
LEGACY = ABLATION / "scripts" / "execution"
sys.path.insert(0, str(LEGACY))
from common import SOURCE, read, sha, utc, verify_source, write
import worker as legacy

sys.path.insert(0, str(SOURCE / "scripts"))
from et_factorial_budget import FactorialBudget


ENV_KEY = "LLMBO_EXPERIMENT3_GATEWAY_KEY"
PHASE_TIMEOUT = 21600


def scoped_plan(root, plan):
    path = root / "seed-scope.json"
    if not path.is_file():
        return plan
    seeds = read(path)["seeds"]
    if not seeds or seeds != plan["seeds"][:len(seeds)]:
        raise ValueError("The active seed panel must be a nonempty prefix of the frozen list")
    return plan | {"seeds": seeds}


def pinned_inputs():
    plan = read(EXPERIMENT / "design.json")
    baseline = ABLATION / "config" / "base-config.json"
    if sha(baseline) != plan["baseline_design_reference_sha256"]:
        raise RuntimeError("Experiment 1 base configuration differs from the expected pin")
    if read(ABLATION / "config" / "selected_12_seeds.json")["order"] != plan["seeds"]:
        raise RuntimeError("Experiment 1 seed order differs")
    if plan["arms"] != ["A10", "A11"] or plan["bo_rounds"] != 50 or not plan["allow_formal_run"]:
        raise RuntimeError("Experiment 3 formal design is not enabled or differs")
    pins = verify_source()
    original = read(ABLATION / "config" / "protocol.json")
    if pins != original["source_hashes"] or plan["source_fingerprint"] != original["source_fingerprint"]:
        raise RuntimeError("Pinned source does not match Experiment 1")
    aliases = {}
    old = read(EXPERIMENT / "preflight" / "minimal_chat.json")["models"]
    for obj in old.values():
        aliases[obj["route"]] = {obj["route"], obj["chat_probe"]["reported_model"]} - {None}
    for route, obj in read(EXPERIMENT / "preflight" / "alternative_routes.json")["routes"].items():
        aliases[route] = {route, *(sample["reported_model"] for sample in obj["samples"])} - {None}
    return plan, read(baseline), {r: sorted(aliases[r]) for r in plan["routes"]}, pins


def run_config(baseline, endpoint, route, timeout_s=300.):
    cfg = deepcopy(baseline)
    cfg["llm"].update(endpoint=endpoint, api_key_env=ENV_KEY, model=route, timeout_s=timeout_s)
    cfg["llm"]["task_options"]["region_preference_electrothermal"]["timeout_s"] = timeout_s
    return cfg


def worker_entry(spec, connection):
    # Spawned phase workers enforce scope even when their parent predates the amendment.
    root = EXPERIMENT / "runs" / "formal-v1"
    if not spec["software_fixture"] and (root / "seed-scope.json").is_file():
        plan = scoped_plan(root, read(root / "manifest.json")["design"])
        if spec["seed"] not in plan["seeds"]:
            write(Path(spec["output"]) / "worker-failure.json", {
                "error_type": "RuntimeError", "reason": "EXP3_PAUSE seed outside the active panel",
            })
            connection.send(("error", None))
            connection.close()
            return
    from transport import guard
    with patch.object(legacy, "protect_controller", lambda controller: guard(
        controller, expected_models=spec["expected_models"], invalid_limit=spec["invalid_limit"],
        timeout_s=spec["base_config"]["llm"]["timeout_s"])):
        legacy.worker_entry(spec, connection)


def supervise(spec, budget, progress, campaign):
    with patch.object(legacy, "worker_entry", worker_entry):
        return legacy.supervise(spec, budget, progress, campaign)


def execute_pair(root, output, seed, cfg, plan, models, status, *, software=False, rounds=50,
                 canary=False, status_path=None, retained=None):
    output.mkdir(exist_ok=False)
    status_path = root / "status.json" if status_path is None else status_path
    retained = retained or {}
    limits = plan["transport"]["physical_attempt_cap_by_phase"]
    rate_count = len(plan["fit_rates"])
    limits = {label: {"DFN": 0 if software else rate_count * (rounds if label != "llm_v3" else 64),
                      "API": 0 if software else limits[label]}
              for label in ("llm_v3", *plan["arms"]) if label not in retained}
    budget = FactorialBudget.start(output / "budget.jsonl", phases=limits,
                     protocol_sha=sha(root / "manifest.json"), phase_timeout_s=PHASE_TIMEOUT)
    result = {"seed": seed, "model": cfg["llm"]["model"], "phases": dict(retained), "started_utc": utc()}
    started = time.monotonic()
    for label in limits:
        status.update(phase=label, seed=seed, seed_dir=str(output), utc=utc())
        write(status_path, status)
        if (root / "STOP.json").exists():
            raise RuntimeError("EXP3_PAUSE stop flag present")
        phase = output / label
        phase.mkdir()
        budget.begin(label)
        physical = None
        try:
            pool = result["phases"].get("llm_v3", {}).get("worker")
            initial = ({"path": pool["plan_path"], "sha256": pool["plan_file_sha256"]} if pool else None)
            if initial and sha(initial["path"]) != initial["sha256"]:
                raise RuntimeError("Paired initial plan changed")
            spec = {"kind": "llm_v3" if label == "llm_v3" else "arm",
                    "arm": None if label == "llm_v3" else label, "seed": seed,
                    "rounds": rounds, "initial": initial, "base_config": cfg,
                    "software_fixture": software, "source_root": str(SOURCE),
                    "source": plan["source_fingerprint"], "output": str(phase),
                    "label": label, "deadline": budget.deadline, "expected_models": models,
                    "invalid_limit": plan["transport"]["max_terminal_invalid_logical_responses_per_run"]}
            tick = time.monotonic()
            value = supervise(spec, budget, phase / "progress.json", root)
            if not value["audit_passed"] or value["status"] != "completed":
                raise RuntimeError("Phase audit failed")
            native = Path(value["run_directory"])
            if label == "llm_v3":
                evidence = read(native / "factorial-initialization.json")
                if canary and not software and not any(o["kind"] == "llm" for o in evidence["origins"]):
                    raise RuntimeError("EXP3_PAUSE first seed has no usable WarmStart proposal")
            elif (value["BO_rounds"] != rounds or value["selected_ids"] != pool["selected_ids"]
                  or value["initial_file_sha"] != initial["sha256"]):
                raise RuntimeError("BO round count or paired initialization differs")
            physical = budget.state()["phase_counts"]
            if value["costs"]["solver_calls"] != physical["DFN"]:
                raise RuntimeError("Phase DFN ledger mismatch")
            result["phases"][label] = {"status": "completed", "worker": value, "charges": physical,
                                        "wall_s": time.monotonic() - tick}
            budget.finish(True)
        except Exception as exc:
            if budget.state()["phase"] is not None:
                physical = budget.state()["phase_counts"]
                budget.finish(False)
            reason = str(exc)
            result["phases"][label] = {"status": "failed_preserved", "type": type(exc).__name__,
                                       "reason": reason, "charges": physical}
            if (root / "STOP.json").exists() or "EXP3_PAUSE" in reason or canary:
                result["status"] = "paused"
            else:
                result["status"] = "failed_preserved"
            result.update(counts=budget.counts(), elapsed_s=time.monotonic() - started, finished_utc=utc())
            write(output / "result.json", result)
            return result
        write(output / "result.json", result)
    result.update(status="completed", counts=budget.counts(), elapsed_s=time.monotonic() - started, finished_utc=utc())
    write(output / "result.json", result)
    return result


def setup(mode):
    plan, baseline, aliases, pins = pinned_inputs()
    if mode == "software":
        endpoint = "https://localhost/v1/chat/completions"
    else:
        endpoint = os.environ["LLMBO_EXPERIMENT3_GATEWAY_ENDPOINT"]
        origin = urlsplit(endpoint)
        if (origin.scheme != "https" or not origin.hostname or origin.username or origin.password
                or origin.query or origin.fragment or not origin.path.endswith("/chat/completions")):
            raise ValueError("Invalid gateway endpoint")
    area = EXPERIMENT / ("preflight" if mode == "software" else "runs")
    area.mkdir(exist_ok=True)
    root = area / ("software-fixture" if mode == "software" else "formal-v1")
    root.mkdir(exist_ok=False)
    rounds = 2 if mode == "software" else plan["bo_rounds"]
    write(root / "manifest.json", {
        "mode": mode, "started_utc": utc(), "design": plan, "endpoint": endpoint,
        "expected_response_model_labels": aliases, "source_hashes": pins, "rounds": rounds,
        "scripts": {p.name: sha(p) for p in (*sorted((EXPERIMENT / "scripts").glob("*.py")),)},
        "legacy_worker_and_metrics": {name: sha(LEGACY / name) for name in
                                       ("analyze.py", "common.py", "metrics.py", "worker.py", "worker_v3.py")},
        "python": sys.version, "packages": {n: metadata.version(n) for n in
                     ("numpy", "scipy", "pybamm", "casadi", "pybammsolvers")},
    })
    return root, plan, baseline, aliases, endpoint, rounds


def queue(mode):
    root, plan, baseline, aliases, endpoint, rounds = setup(mode)
    plan = scoped_plan(root, plan)
    status = {"state": "running", "pid": os.getpid(), "model_index": 0, "completed_pairs": 0,
              "failed_pairs": 0, "total_pairs": 1 if mode == "software" else len(plan["seeds"]) * len(plan["routes"]),
              "route_summaries": {}, "utc": utc()}
    write(root / "status.json", status)

    def interrupted(sig, frame):
        raise RuntimeError(f"EXP3_PAUSE queue received signal {sig}")

    signal.signal(signal.SIGINT, interrupted)
    signal.signal(signal.SIGTERM, interrupted)
    try:
        routes = plan["routes"][:1] if mode == "software" else plan["routes"]
        seeds = plan["seeds"][:1] if mode == "software" else plan["seeds"]
        for index, route in enumerate(routes, 1):
            folder = root / route
            folder.mkdir()
            counts = {"completed": 0, "failed": 0}
            status.update(model=route, model_index=index)
            status["route_summaries"][route] = counts
            cfg = run_config(baseline, endpoint, route)
            for seed in seeds:
                record = execute_pair(root, folder / f"s{seed}", seed, cfg, plan, aliases[route], status,
                                      software=mode == "software", rounds=rounds, canary=seed == seeds[0])
                outcome = record["status"]
                counts["completed" if outcome == "completed" else "failed"] += 1
                status["completed_pairs" if outcome == "completed" else "failed_pairs"] += 1
                status.update(utc=utc(), latest_pair=outcome)
                write(root / "status.json", status)
                if outcome == "paused":
                    reason = next(r["reason"] for r in record["phases"].values() if r["status"] != "completed")
                    raise RuntimeError(reason)
        status.update(state="completed" if status["failed_pairs"] == 0 else "finished_with_failures", phase=None)
    except Exception as exc:
        status.update(state="paused", reason=str(exc))
    finally:
        status.update(utc=utc(), finished_utc=utc())
        write(root / "status.json", status)
    return status["state"] != "completed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("software", "detach", "formal"))
    args = parser.parse_args()
    os.umask(0o077)
    if args.mode == "detach":
        data = json.load(sys.stdin)
        key = data["key"]
        if not isinstance(key, str) or not key.startswith("sk-") or any(c.isspace() for c in key):
            raise ValueError("Invalid gateway credential")
        if (EXPERIMENT / "runs" / "formal-v1").exists():
            raise RuntimeError("Formal run directory already exists")
        log = EXPERIMENT / "formal-launch.log"
        with log.open("xb", buffering=0) as output:
            env = dict(os.environ, LLMBO_EXPERIMENT3_GATEWAY_ENDPOINT=data["endpoint"])
            env[ENV_KEY] = key
            process = subprocess.Popen([sys.executable, "-B", __file__, "formal"], env=env,
                        stdin=subprocess.DEVNULL, stdout=output, stderr=output, start_new_session=True)
        print(json.dumps({"pid": process.pid, "experiment": "03_llm_comparison", "state": "starting"}))
        return 0
    if args.mode == "formal" and not os.environ.get(ENV_KEY):
        raise RuntimeError("Runtime credential missing")
    return int(queue(args.mode))


if __name__ == "__main__":
    sys.exit(main())
