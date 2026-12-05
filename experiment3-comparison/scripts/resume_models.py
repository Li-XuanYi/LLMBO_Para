"""Resume interrupted Experiment 3 phases without altering archived runs."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from claude_chat import GEMINI_MODEL, MODEL as CLAUDE_MODEL, recover_warmstart
from glm_dns import ENDPOINT as GLM_ENDPOINT, ENV_DNS_FALLBACK, RESOLVER
from run_models import ENV_KEY, EXPERIMENT, execute_pair, read, run_config, sha, utc, write
from run_parallel import CONTROL, COOLDOWN_S, ENDPOINT_ENV, ROOT, frozen_inputs, process_info, save_route, status_path


GENERATION = "resume-240s"
CLAUDE_ORIGINAL = "claude-json-fence-v1"
CLAUDE_RECOVERY = "claude-warmstart-recovered"
CLAUDE_GENERATION = "claude-json-fence-v2"
GLM_MODEL = "glm-5.3-flash"
GLM_GENERATION = "glm-backup-provider-v1"
GLM_DNS_GENERATION = "glm-dns-fallback-v1"
GEMINI_GENERATION = "gemini-json-fence-v1"
PROVIDER_GENERATION = "provider-continuation-v2"
PROVIDER_COOLDOWN = "provider_v2_cooldown"
KIMI_OLD = "kimi-k3"
KIMI_NEW = "kimi-k3.1-pro"
KIMI_RESTART = "kimi-restart-v1"
GPT_MODEL = "gpt-6.1-sol"
GPT_ENDPOINT = "https://ai.xiaowumin.top/v1/chat/completions"
PROVIDER_ROUTES = (GPT_MODEL, GLM_MODEL, KIMI_NEW)
ATTEMPT_DIRS = ("retry-1", GENERATION, GENERATION + "-retry",
                CLAUDE_ORIGINAL, CLAUDE_ORIGINAL + "-retry", CLAUDE_RECOVERY,
                CLAUDE_GENERATION, CLAUDE_GENERATION + "-retry",
                GLM_GENERATION, GLM_GENERATION + "-retry", GEMINI_GENERATION,
                PROVIDER_GENERATION, PROVIDER_GENERATION + "-retry",
                GLM_DNS_GENERATION, GLM_DNS_GENERATION + "-retry",
                KIMI_RESTART, KIMI_RESTART + "-retry")
# The original coordinator's retry slot is separate from the compatibility run.
RETRY_DIR = GENERATION + "-retry"
TIMEOUT_S = 240.
OBSERVED_LABELS = {
    "deepseek-v4.1-flash": "workbuddy/deepseek-v4.1-flash",
    "deepseek-v4-pro": "deepseek-v4-pro-0813",
    "glm-5.3-flash": "workbuddy/glm-5.3-flash",
}


def attempts(pair):
    return [(folder, read(folder / "result.json")) for folder in
            [pair, *(pair / name for name in ATTEMPT_DIRS)] if (folder / "result.json").is_file()]


def completed_phases(history):
    return {label: phase for _, record in history for label, phase in record["phases"].items()
            if phase["status"] == "completed"}


def classify(histories, labels):
    complete = sum(all(label in completed_phases(h) for label in labels) for h in histories)
    return complete, sum(bool(h) for h in histories) - complete


def original_route(route):
    return KIMI_OLD if route == KIMI_NEW else route


def run_route(route, *, retry, claude_fence=False, glm_backup=False, gemini_fence=False,
              provider_v2=False, kimi_restart=False):
    if claude_fence and route != CLAUDE_MODEL:
        raise ValueError("Fence continuation is Claude-only")
    if glm_backup and route != GLM_MODEL:
        raise ValueError("This provider continuation is GLM-only")
    if gemini_fence and route != GEMINI_MODEL:
        raise ValueError("This fence continuation is Gemini-only")
    if kimi_restart and (route != KIMI_NEW or not provider_v2):
        raise ValueError("This restart is Kimi-only")
    endpoint = os.environ[ENDPOINT_ENV]
    if glm_backup and endpoint != GLM_ENDPOINT:
        raise ValueError("Unexpected backup endpoint")
    frozen_endpoint = read(ROOT / "manifest.json")["endpoint"] if glm_backup or provider_v2 else endpoint
    plan, baseline, aliases = frozen_inputs(frozen_endpoint)
    original = original_route(route) if provider_v2 else route
    if original not in plan["routes"]:
        raise ValueError("Unknown route")
    config = run_config(baseline, endpoint, route, TIMEOUT_S)
    if provider_v2:
        if kimi_restart:
            generation = KIMI_RESTART
        elif route == GLM_MODEL and os.environ.get(ENV_DNS_FALLBACK) == "1":
            generation = GLM_DNS_GENERATION
        else:
            generation = PROVIDER_GENERATION
        launch_dir = CONTROL / generation / route
        note = read(launch_dir / "launch.json")
        if endpoint != note["endpoint"]:
            raise RuntimeError("The provider differs from the authenticated launch record")
        models = sorted({route, note["probe"]["reported_model"]})
        if route == GPT_MODEL and (launch_dir / "thinking-compatibility.json").is_file():
            config["llm"].pop("thinking", None)
            for options in config["llm"]["task_options"].values():
                options.pop("thinking", None)
    elif glm_backup:
        models = [GLM_MODEL]
    else:
        models = sorted(set(aliases[route]) | ({OBSERVED_LABELS[route]} if route in OBSERVED_LABELS else set()))
    status = read(status_path(route))
    if not provider_v2:
        generation = (GLM_GENERATION if glm_backup else CLAUDE_GENERATION if claude_fence
                      else GEMINI_GENERATION if gemini_fence else GENERATION)
    cooldown_state = (PROVIDER_COOLDOWN if provider_v2 else "glm_backup_cooldown" if glm_backup
                      else "claude_cooldown" if claude_fence else "cooldown")
    retry_dir = generation + "-retry"
    retry_seed = status.get("retry_seed") if retry else None
    labels = ("llm_v3", *plan["arms"])
    parent = ROOT / route
    parent.mkdir(exist_ok=True)
    pairs = {seed: parent / f"s{seed}" for seed in plan["seeds"]}
    provider_canary = provider_v2
    save_route(status, state="running", pid=os.getpid(), reason=None, retry_at=None, total_pairs=len(pairs),
               **({"gateway_endpoint": endpoint, "provider_generation": generation}
                  if glm_backup or provider_v2 else {}))
    try:
        for seed, pair in pairs.items():
            if (ROOT / "STOP.json").exists():
                raise RuntimeError("Manual stop flag present")
            history = attempts(pair)
            retained = completed_phases(history)
            if all(label in retained for label in labels):
                continue
            if seed == retry_seed:
                output = pair / retry_dir
            elif (pair / generation).exists() or (pair / retry_dir).exists():
                continue
            else:
                if claude_fence or glm_backup or gemini_fence or provider_v2:
                    pair.mkdir(exist_ok=True)
                output = pair if not pair.exists() else pair / generation
            canary = (seed == plan["seeds"][0] or (glm_backup and seed == plan["seeds"][1])
                      or (provider_canary and "llm_v3" not in retained))
            record = execute_pair(ROOT, output, seed, config, plan, models, status,
                                  rounds=plan["bo_rounds"], canary=canary,
                                  status_path=status_path(route), retained=retained)
            if "llm_v3" not in retained and record["phases"]["llm_v3"]["status"] == "completed":
                provider_canary = False
            complete, failed = classify([attempts(p) for p in pairs.values()], labels)
            save_route(status, completed_pairs=complete, failed_pairs=failed, latest_pair=record["status"],
                       retry_seed=None)
            if record["status"] == "paused":
                reason = next(p["reason"] for p in record["phases"].values() if p["status"] != "completed")
                retryable = not (ROOT / "STOP.json").exists() and any(fragment in reason.casefold() for fragment in (
                    "terminal invalid-response limit", "no usable warmstart proposal", "permanent gateway response",
                    "duplicate or excessive task call",
                ))
                if retryable and not gemini_fence and seed != retry_seed and not (pair / retry_dir).exists():
                    ready = datetime.fromtimestamp(time.time() + COOLDOWN_S, timezone.utc).isoformat()
                    save_route(status, state=cooldown_state,
                               reason=reason, retry_at=ready, retry_seed=seed)
                    return
                raise RuntimeError(reason)
    except Exception as exc:
        save_route(status, state="paused", reason=str(exc))
        return
    complete, failed = classify([attempts(p) for p in pairs.values()], labels)
    save_route(status, state="completed" if complete == len(pairs) else "finished_with_failures",
               completed_pairs=complete, failed_pairs=failed, seed=None, seed_dir=None, phase=None)


def independent_continuation(route, cooldown_state, *, retry=False, **options):
    run_route(route, retry=retry, **options)
    while True:
        status = read(status_path(route))
        if status["state"] != cooldown_state:
            return
        wait = datetime.fromisoformat(status["retry_at"]).timestamp() - time.time()
        if wait > 0 and not (ROOT / "STOP.json").exists():
            time.sleep(min(wait, 60))
            continue
        run_route(route, retry=True, **options)


def pause_dns_stalled_phase(status):
    folder = Path(status["seed_dir"])
    if (status["state"] != "running" or status["phase"] != "A11"
            or folder != ROOT / GLM_MODEL / f"s{status['seed']}" / (PROVIDER_GENERATION + "-retry")):
        raise RuntimeError("The current GLM phase is outside the DNS recovery boundary")
    phase = folder / "A11"
    [telemetry] = list(phase.glob("*/telemetry/http-attempts.jsonl"))
    attempts = [json.loads(line) for line in telemetry.read_text().splitlines() if line]
    if len(attempts) < 18 or any(
        row["outcome"].get("http_status") is not None
        or (row["outcome"].get("network_diagnostic") or {}).get("category") != "dns"
        for row in attempts
    ):
        raise RuntimeError("The active GLM phase has not consistently failed DNS")
    owner = status["pid"]
    worker = process_info(owner)
    if not worker or worker[2][1:] != ["-B", str(Path(__file__).resolve()), "provider-v2-continuation", GLM_MODEL]:
        raise RuntimeError("Cannot verify the original GLM route process")
    child = read(phase / "progress.json")["PID"]
    stat = (Path("/proc") / str(child) / "stat").read_text().rsplit(")", 1)[1].split()
    if int(stat[1]) != owner or os.getpgid(child) != child:
        raise RuntimeError("Cannot verify ownership of the GLM phase process group")
    os.killpg(child, signal.SIGTERM)
    for _ in range(60):
        current = read(status_path(GLM_MODEL))
        worker = process_info(owner)
        if current["state"] == "paused" and (not worker or worker[0] in ("Z", "X")):
            if not (folder / "result.json").is_file():
                raise RuntimeError("The stopped phase did not write its result ledger")
            return current
        time.sleep(.25)
    raise RuntimeError("Timed out waiting for the GLM phase ledger to close")


def launch_provider_v2(*, kimi_restart=False):
    data = json.load(sys.stdin)
    route, probe = data["model"], data["probe"]
    dns_fallback = data.get("dns_fallback") is True
    if route not in PROVIDER_ROUTES:
        raise ValueError("Unsupported provider continuation")
    if kimi_restart and (route != KIMI_NEW or dns_fallback):
        raise ValueError("This restart is Kimi-only")
    if dns_fallback and (route != GLM_MODEL or probe.get("dns_resolver") != RESOLVER):
        raise ValueError("A verified fallback DNS probe is required for GLM")
    previous_route = route if kimi_restart else original_route(route)
    frozen = read(ROOT / "manifest.json")["endpoint"]
    endpoint = {GPT_MODEL: GPT_ENDPOINT, GLM_MODEL: GLM_ENDPOINT, KIMI_NEW: frozen}[route]
    reported = {route, OBSERVED_LABELS.get(route)} - {None}
    if (probe.get("http_status") != 200 or probe.get("status") != "pass"
            or probe.get("finish_reason") != "stop" or probe.get("reported_model") not in reported):
        raise ValueError("A passing probe for this route is required")
    with (CONTROL / "resume.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        queue = read(CONTROL / "status.json")
        previous = read(status_path(previous_route))
        if ({previous_route, original_route(route)} & set(queue["active_routes"])
                or (ROOT / "STOP.json").exists()):
            raise RuntimeError("The route is not eligible for independent continuation")
        key = data.get("key")
        if route == KIMI_NEW and key is None and not kimi_restart:
            coordinator = process_info(queue["pid"])
            if not coordinator or coordinator[0] in ("Z", "X") or not any(
                arg.endswith("/resume_models.py") for arg in coordinator[2]
            ) or coordinator[2][-1] != "coordinate":
                raise RuntimeError("Original provider runtime credential unavailable")
            env_path = Path("/proc") / str(queue["pid"]) / "environ"
            runtime = dict(entry.split("=", 1) for entry in env_path.read_bytes().decode().split("\0")
                           if entry.startswith((ENV_KEY + "=", ENDPOINT_ENV + "=")))
            if runtime.get(ENDPOINT_ENV) != endpoint:
                raise RuntimeError("Original provider endpoint could not be verified")
            key = runtime.get(ENV_KEY)
        if not isinstance(key, str) or not key.startswith("sk-") or any(c.isspace() for c in key):
            raise ValueError("Valid runtime credential required")
        plan, _, _ = frozen_inputs(frozen)
        generation = KIMI_RESTART if kimi_restart else GLM_DNS_GENERATION if dns_fallback else PROVIDER_GENERATION
        target = CONTROL / generation / route
        if target.exists():
            raise RuntimeError("This continuation has already been recorded")
        if dns_fallback and previous["state"] == "running":
            previous = pause_dns_stalled_phase(previous)
        worker = process_info(previous.get("pid"))
        if previous["state"] != "paused" or (worker and worker[0] not in ("Z", "X")):
            raise RuntimeError("The route is not safely paused")
        target.mkdir(parents=True, exist_ok=False)
        write(target / "launch.json", {
            "started_utc": utc(), "model": route, "endpoint": endpoint, "previous_status": previous,
            "panel": plan["seeds"], "parent_manifest_sha256": sha(ROOT / "manifest.json"),
            "runner_sha256": sha(__file__), "upstream_identity_verified": False,
            "supersedes_model": previous_route if route != previous_route else None,
            "dns_fallback_resolver": RESOLVER if dns_fallback else None,
            "probe": {k: probe[k] for k in ("http_status", "reported_model", "status", "finish_reason", "elapsed_s")},
            "resume_policy": ("fresh model-specific WarmStart and both arms" if route != previous_route
                              else "retain completed phases and restart interrupted arms"),
        })
        if route != previous_route:
            if status_path(route).exists() or (ROOT / route).exists():
                raise RuntimeError("Replacement route already exists")
            save_route({"model": route, "completed_pairs": 0, "failed_pairs": 0, "total_pairs": len(plan["seeds"])},
                       state="launching", replaces_model=previous_route)
        try:
            action = "kimi-restart" if kimi_restart else "provider-v2-continuation"
            with (target / "worker.log").open("xb", buffering=0) as log:
                process = subprocess.Popen(
                    [sys.executable, "-B", __file__, action, route],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                    env=os.environ | {ENV_KEY: key, ENDPOINT_ENV: endpoint,
                                      ENV_DNS_FALLBACK: "1" if dns_fallback else "0"},
                )
        except OSError:
            if route != previous_route:
                save_route(read(status_path(route)), state="paused", reason="Replacement worker failed to start")
            raise
        print(json.dumps({"pid": process.pid, "model": route, "endpoint": endpoint, "timeout_s": TIMEOUT_S}))


def retry_gpt_provider_v2():
    data = json.load(sys.stdin)
    probe = data["probe"]
    if (probe["http_status"] != 200 or probe["reported_model"] != GPT_MODEL
            or probe["finish_reason"] != "stop" or not probe["valid_json"]
            or probe["json_fields"] != ["region", "request_id"]):
        raise ValueError("A passing formal Region probe is required")
    with (CONTROL / "resume.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status = read(status_path(GPT_MODEL))
        pid = status["pid"]
        worker = process_info(pid)
        target = CONTROL / PROVIDER_GENERATION / GPT_MODEL
        note = target / "thinking-compatibility.json"
        seed_dir = Path(status["seed_dir"])
        if (status["state"] != PROVIDER_COOLDOWN or status["phase"] != "A11"
                or (ROOT / "STOP.json").exists() or note.exists()
                or status["retry_seed"] != status["seed"]
                or seed_dir.name != PROVIDER_GENERATION
                or status["reason"] != "RuntimeError: EXP3_PAUSE permanent gateway response 400"
                or datetime.fromisoformat(status["retry_at"]).timestamp() - time.time() < 120
                or not worker or worker[0] in ("Z", "X")
                or worker[2][1:] != ["-B", str(Path(__file__).resolve()), "provider-v2-continuation", GPT_MODEL]):
            raise RuntimeError("The GPT worker is not safely waiting on the diagnosed HTTP 400")
        key = next((part.split("=", 1)[1] for part in
                    (Path("/proc") / str(pid) / "environ").read_bytes().decode().split("\0")
                    if part.startswith(ENV_KEY + "=")), None)
        if not key:
            raise RuntimeError("GPT runtime credential unavailable")
        write(note, {
            "utc": utc(), "model": GPT_MODEL, "endpoint": GPT_ENDPOINT, "seed": status["seed"],
            "reason": 'The gateway rejects reasoning effort "none" for this model.',
            "change": "Omit Chat thinking control and use provider default reasoning.",
            "previous_attempt_sha256": sha(seed_dir / "result.json"), "probe": probe,
        })
        os.kill(pid, signal.SIGTERM)
        save_route(status, state="launching", pid=None)
        try:
            with (target / "thinking-retry.log").open("xb", buffering=0) as log:
                process = subprocess.Popen(
                    [sys.executable, "-B", __file__, "provider-v2-continuation", GPT_MODEL, "--retry"],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                    env=os.environ | {ENV_KEY: key, ENDPOINT_ENV: GPT_ENDPOINT},
                )
        except OSError:
            save_route(status, state="paused", reason="GPT compatibility retry could not start")
            raise
        print(json.dumps({"pid": process.pid, "model": GPT_MODEL, "seed": status["seed"]}))


def launch_glm_backup():
    data = json.load(sys.stdin)
    key, probe = data["key"], data["probe"]
    if (not isinstance(key, str) or not key.startswith("sk-") or any(c.isspace() for c in key)
            or probe.get("status") != 200 or probe.get("label") != GLM_MODEL
            or probe.get("valid") is not True or probe.get("stop") is not True):
        raise ValueError("Valid runtime credential and passing GLM probe required")
    with (CONTROL / "resume.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        queue = read(CONTROL / "status.json")
        status = read(status_path(GLM_MODEL))
        worker = process_info(status["pid"])
        if (queue.get("generation") != GENERATION or GLM_MODEL in queue["active_routes"]
                or status["state"] != "paused" or status["phase"] != "A11"
                or "duplicate or excessive task call" not in (status.get("reason") or "")
                or (worker and worker[0] not in ("Z", "X")) or (ROOT / "STOP.json").exists()):
            raise RuntimeError("The GLM route is not safely paused on a budget stop")
        original_endpoint = read(ROOT / "manifest.json")["endpoint"]
        plan, _, _ = frozen_inputs(original_endpoint)
        seed = status["seed"]
        pair = ROOT / GLM_MODEL / f"s{seed}"
        prior = Path(status["seed_dir"])
        if (seed != plan["seeds"][0] or prior != pair / RETRY_DIR
                or not {"llm_v3", "A10"} <= completed_phases(attempts(pair)).keys()):
            raise RuntimeError("Unexpected GLM recovery boundary")
        failed = read(prior / "result.json")["phases"]["A11"]
        if failed["status"] == "completed" or failed["charges"]["API"] != plan["transport"]["physical_attempt_cap_by_phase"]["A11"]:
            raise RuntimeError("Prior GLM run did not reach the documented per-phase API budget")
        target = CONTROL / GLM_GENERATION
        target.mkdir(exist_ok=False)
        write(target / "launch.json", {
            "started_utc": utc(), "model": GLM_MODEL, "seed": seed, "endpoint": GLM_ENDPOINT,
            "warmstart_endpoint_on_first_seed": original_endpoint,
            "first_seed": "restart A11 using signed original-provider WarmStart; retain A10",
            "probe": {k: probe[k] for k in ("status", "label", "valid", "stop", "elapsed_s")},
            "parent_manifest_sha256": sha(ROOT / "manifest.json"), "prior_attempt_sha256": sha(prior / "result.json"),
            "previous_status": status, "runner_sha256": sha(__file__),
        })
        with (target / "worker.log").open("xb", buffering=0) as log:
            process = subprocess.Popen([sys.executable, "-B", __file__, "glm-backup-continuation"],
                       stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                       env=os.environ | {ENV_KEY: key, ENDPOINT_ENV: GLM_ENDPOINT})
        print(json.dumps({"pid": process.pid, "model": GLM_MODEL, "timeout_s": TIMEOUT_S, "seed": seed}))


def launch_claude_continuation():
    with (CONTROL / "resume.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        queue = read(CONTROL / "status.json")
        status = read(status_path(CLAUDE_MODEL))
        coordinator = process_info(queue["pid"])
        worker = process_info(status["pid"])
        if (queue.get("generation") != GENERATION or CLAUDE_MODEL in queue["active_routes"]
                or not coordinator or coordinator[0] in ("Z", "X")
                or coordinator[2][1:] != ["-B", str(Path(__file__).resolve()), "coordinate"]
                or (worker and worker[0] not in ("Z", "X"))
                or (ROOT / "STOP.json").exists()):
            raise RuntimeError("Cannot safely attach a Claude-only worker to this campaign")
        previous = ROOT / CLAUDE_MODEL / f"s{status['seed']}" / CLAUDE_ORIGINAL
        if (status["state"] != "paused" or status["phase"] != "llm_v3"
                or Path(status["seed_dir"]) != previous or "deep audit failed" not in (status.get("reason") or "")):
            raise RuntimeError("Claude is not paused on the diagnosed WarmStart audit problem")
        entries = (Path("/proc") / str(queue["pid"]) / "environ").read_bytes().decode().split("\0")
        runtime = dict(entry.split("=", 1) for entry in entries
                       if entry.startswith((ENV_KEY + "=", ENDPOINT_ENV + "=")))
        if not runtime.get(ENV_KEY):
            raise RuntimeError("Original campaign runtime credential unavailable")
        plan, _, _ = frozen_inputs(runtime[ENDPOINT_ENV])
        if status["seed"] != plan["seeds"][0]:
            raise RuntimeError("Unexpected seed for the Claude audit recovery")
        recovered = previous.parent / CLAUDE_RECOVERY
        recover_warmstart(previous, recovered, status["seed"])
        target = CONTROL / CLAUDE_GENERATION
        target.mkdir(exist_ok=False)
        note = {"started_utc": utc(), "model": CLAUDE_MODEL, "endpoint": runtime[ENDPOINT_ENV],
                "previous_status": status, "parent_manifest_sha256": sha(ROOT / "manifest.json"),
                "response_compatibility": "one complete Markdown JSON object fence; strict native validation",
                "warmstart_recovery": str(recovered / "recovery.json"),
                "scripts": {name: sha(EXPERIMENT / "scripts" / name) for name in
                            ("claude_chat.py", "resume_models.py", "run_models.py", "transport.py")}}
        write(target / "launch.json", note)
        with (target / "worker.log").open("xb", buffering=0) as log:
            process = subprocess.Popen([sys.executable, "-B", __file__, "claude-continuation"],
                       stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                       env=os.environ | runtime)
        print(json.dumps({"pid": process.pid, "model": CLAUDE_MODEL, "timeout_s": TIMEOUT_S}))


def launch_gemini_continuation():
    with (CONTROL / "resume.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        queue = read(CONTROL / "status.json")
        status = read(status_path(GEMINI_MODEL))
        runner = str(Path(__file__).resolve())
        coordinator = process_info(queue["pid"])
        worker = process_info(status["pid"])
        if (queue.get("generation") != GENERATION or GEMINI_MODEL in queue["active_routes"]
                or not coordinator or coordinator[0] in ("Z", "X")
                or coordinator[2][1:] != ["-B", runner, "coordinate"]
                or (worker and worker[0] not in ("Z", "X"))
                or (ROOT / "STOP.json").exists()):
            raise RuntimeError("Cannot safely attach a Gemini-only worker")
        entries = (Path("/proc") / str(queue["pid"]) / "environ").read_bytes().decode().split("\0")
        runtime = dict(entry.split("=", 1) for entry in entries
                       if entry.startswith((ENV_KEY + "=", ENDPOINT_ENV + "=")))
        if not runtime.get(ENV_KEY):
            raise RuntimeError("Original campaign runtime credential unavailable")
        plan, _, _ = frozen_inputs(runtime[ENDPOINT_ENV])
        seed = status["seed"]
        pair = ROOT / GEMINI_MODEL / f"s{seed}"
        previous = pair / RETRY_DIR
        if (seed not in plan["seeds"] or status["state"] != "paused" or status["phase"] != "A11"
                or Path(status["seed_dir"]) != previous
                or "terminal invalid-response limit" not in (status.get("reason") or "")
                or not {"llm_v3", "A10"} <= completed_phases(attempts(pair)).keys()):
            raise RuntimeError("Gemini is not paused on the diagnosed A11 formatting problem")
        target = CONTROL / GEMINI_GENERATION
        target.mkdir(exist_ok=False)
        write(target / "launch.json", {
            "started_utc": utc(), "model": GEMINI_MODEL, "seed": seed, "endpoint": runtime[ENDPOINT_ENV],
            "previous_status": status, "prior_attempt_sha256": sha(previous / "result.json"),
            "parent_manifest_sha256": sha(ROOT / "manifest.json"),
            "recovery": "Unwrap one complete Markdown JSON object fence and apply native validation; retain WarmStart and A10",
            "scripts": {name: sha(EXPERIMENT / "scripts" / name) for name in
                        ("claude_chat.py", "resume_models.py", "run_models.py", "transport.py")},
        })
        with (target / "worker.log").open("xb", buffering=0) as log:
            process = subprocess.Popen([sys.executable, "-B", runner, "gemini-continuation"],
                        stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                        env=os.environ | runtime)
        print(json.dumps({"pid": process.pid, "model": GEMINI_MODEL, "seed": seed}))


def coordinate():
    schedule = read(CONTROL / GENERATION / "launch.json")
    routes = schedule["routes"]
    active = {}
    while True:
        for route, process in list(active.items()):
            if process.poll() is None:
                continue
            del active[route]
            status = read(status_path(route))
            if status["state"] in ("queued", "running") or (
                status["state"] == "cooldown" and process.returncode != 0
            ):
                save_route(status, state="paused", reason=f"Worker exited without final status: {process.returncode}")
        stop = (ROOT / "STOP.json").exists()
        for route in routes:
            if route in active:
                continue
            status = read(status_path(route))
            state = status["state"]
            retry = state == "cooldown"
            if state != "queued" and not retry:
                continue
            if stop:
                save_route(status, state="held", reason="Manual stop flag present")
                continue
            if retry and datetime.fromisoformat(status["retry_at"]).timestamp() > time.time():
                continue
            suffix = f".s{status['retry_seed']}.retry" if retry else ""
            with (CONTROL / GENERATION / f"{route}{suffix}.log").open("xb", buffering=0) as log:
                cmd = [sys.executable, "-B", __file__, "route", route]
                if retry:
                    cmd.append("--retry")
                active[route] = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        summary = {route: read(status_path(route)) for route in routes}
        live = bool(active) or any(s["state"] == "cooldown" for s in summary.values())
        state = ("running" if live else "completed" if all(s["state"] == "completed" for s in summary.values()
                 ) else "finished_with_holds_or_failures")
        write(CONTROL / "status.json", {
            "generation": GENERATION, "state": state, "pid": os.getpid(), "updated_utc": utc(),
            "workers": len(routes), "active_routes": list(active), "timeout_s": TIMEOUT_S,
            "completed_pairs": sum(s["completed_pairs"] for s in summary.values()),
            "total_pairs": sum(s["total_pairs"] for s in summary.values()), "routes": summary,
        })
        if not live:
            return
        time.sleep(10)


def launch():
    data = json.load(sys.stdin)
    key = data["key"]
    if not isinstance(key, str) or not key.startswith("sk-") or any(c.isspace() for c in key):
        raise ValueError("Invalid gateway credential")
    plan, _, _ = frozen_inputs(data["endpoint"])
    target = CONTROL / GENERATION
    with (CONTROL / "resume.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = read(CONTROL / "status.json")
        if previous["state"] == "running" or previous["active_routes"]:
            raise RuntimeError("Previous queue is still running")
        for pid in {previous["pid"], *(p["pid"] for p in previous["routes"].values() if p.get("pid"))}:
            info = process_info(pid)
            if info and info[0] not in ("Z", "X") and any(arg.endswith("run_parallel.py") for arg in info[2]):
                raise RuntimeError("Previous Experiment 3 process still active")
        stop = ROOT / "STOP.json"
        if not stop.exists() or read(stop).get("reason") != "Two routes returned HTTP 402":
            raise RuntimeError("No matching HTTP 402 stop flag to acknowledge")
        target.mkdir(exist_ok=False)
        write(target / "previous-status.json", previous)
        labels = ("llm_v3", *plan["arms"])
        for route in plan["routes"]:
            history = [attempts(ROOT / route / f"s{seed}") for seed in plan["seeds"]]
            complete, failed = classify(history, labels)
            old = read(status_path(route))
            write(target / f"{route}.previous.json", old)
            save_route({"model": route, "total_pairs": len(plan["seeds"]), "completed_pairs": complete,
                        "failed_pairs": failed}, state="completed" if complete == len(history) else "queued")
        write(target / "launch.json", {
            "started_utc": utc(), "routes": plan["routes"], "timeout_s": TIMEOUT_S,
            "gateway_cooldown_s": COOLDOWN_S, "parent_manifest_sha256": sha(ROOT / "manifest.json"),
            "observed_response_labels_not_upstream_verified": OBSERVED_LABELS,
            "scripts": {name: sha(EXPERIMENT / "scripts" / name) for name in
                        ("resume_models.py", "run_models.py", "run_parallel.py", "transport.py", "report_models.py")},
        })
        stop.rename(target / "previous-STOP.json")
        env = os.environ | {ENV_KEY: key, ENDPOINT_ENV: data["endpoint"]}
        try:
            with (target / "coordinator.log").open("xb", buffering=0) as log:
                process = subprocess.Popen([sys.executable, "-B", __file__, "coordinate"], env=env,
                                           stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        except OSError:
            (target / "previous-STOP.json").rename(stop)
            raise
        print(json.dumps({"pid": process.pid, "routes": len(plan["routes"]), "timeout_s": TIMEOUT_S}))


def retry_observed_alias(route):
    label = OBSERVED_LABELS[route]
    control = CONTROL / GENERATION
    with (CONTROL / "resume.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        queue = read(CONTROL / "status.json")
        coordinator = process_info(queue["pid"])
        if ((ROOT / "STOP.json").exists() or queue.get("generation") != GENERATION
                or queue["state"] != "running" or route in queue["active_routes"]
                or not coordinator or coordinator[0] in ("Z", "X")
                or coordinator[2][1:] != ["-B", str(Path(__file__).resolve()), "coordinate"]):
            raise RuntimeError("Cannot confirm a running coordinator and an inactive route")
        path = status_path(route)
        status = read(path)
        if status["state"] != "paused" or "unexpected response model identity" not in (status.get("reason") or ""):
            raise RuntimeError("Route is not paused on a response label")
        seed = status["seed"]
        plan, _, _ = frozen_inputs(read(ROOT / "manifest.json")["endpoint"])
        if seed not in plan["seeds"]:
            raise RuntimeError("The interrupted seed is outside the active panel")
        pair = ROOT / route / f"s{seed}"
        original = Path(status["seed_dir"])
        if original not in (pair, pair / GENERATION):
            raise RuntimeError("Unexpected interrupted run directory")
        if ((pair / RETRY_DIR).exists()
                or (control / f"{route}.s{seed}.retry.log").exists()):
            raise RuntimeError("This seed already used its retry slot")
        logs = list((original / status["phase"]).glob("*/telemetry/http-attempts.jsonl"))
        if len(logs) != 1 or not logs[0].is_file():
            raise RuntimeError("Cannot uniquely locate the interrupted phase's gateway log")
        last = json.loads(logs[0].read_text().splitlines()[-1])
        if last["reported_model"] != label or (last.get("outcome") or {}).get("http_status") != 200:
            raise RuntimeError("The last response does not match the approved alias")
        note = control / f"{route}.s{seed}.alias-continuation.json"
        if note.exists():
            raise RuntimeError("Alias continuation already recorded")
        write(note, {
            "authorized_utc": utc(), "requested_model": route, "approved_gateway_response_label": label,
            "upstream_identity_verified": False, "seed": seed, "interrupted_phase": status["phase"],
            "previous_status": status, "response_evidence": str(logs[0]), "response_log_sha256": sha(logs[0]),
            "runner_sha256": sha(__file__),
        })
        save_route(status, state="cooldown", retry_at=utc(), retry_seed=seed, alias_provenance=str(note))
        print(json.dumps({"model": route, "seed": seed, "phase": status["phase"], "state": "retry_scheduled"}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("launch")
    sub.add_parser("coordinate")
    sub.add_parser("launch-claude")
    sub.add_parser("claude-continuation")
    sub.add_parser("launch-glm-backup")
    sub.add_parser("glm-backup-continuation")
    sub.add_parser("launch-gemini")
    sub.add_parser("gemini-continuation")
    sub.add_parser("launch-provider-v2")
    sub.add_parser("launch-kimi-restart")
    sub.add_parser("retry-gpt-provider-v2")
    provider = sub.add_parser("provider-v2-continuation")
    provider.add_argument("model", choices=PROVIDER_ROUTES)
    provider.add_argument("--retry", action="store_true")
    sub.add_parser("kimi-restart").add_argument("model", choices=(KIMI_NEW,))
    sub.add_parser("retry-alias").add_argument("model", choices=tuple(OBSERVED_LABELS))
    route = sub.add_parser("route")
    route.add_argument("model")
    route.add_argument("--retry", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "launch":
        launch()
    elif args.action == "launch-claude":
        launch_claude_continuation()
    elif args.action == "launch-glm-backup":
        launch_glm_backup()
    elif args.action == "launch-gemini":
        launch_gemini_continuation()
    elif args.action in ("launch-provider-v2", "launch-kimi-restart"):
        launch_provider_v2(kimi_restart=args.action == "launch-kimi-restart")
    elif args.action == "retry-gpt-provider-v2":
        retry_gpt_provider_v2()
    elif args.action == "retry-alias":
        retry_observed_alias(args.model)
    elif not os.environ.get(ENV_KEY):
        raise RuntimeError("Runtime credential missing")
    elif args.action == "coordinate":
        coordinate()
    elif args.action == "claude-continuation":
        independent_continuation(CLAUDE_MODEL, "claude_cooldown", claude_fence=True)
    elif args.action == "glm-backup-continuation":
        independent_continuation(GLM_MODEL, "glm_backup_cooldown", glm_backup=True)
    elif args.action == "gemini-continuation":
        run_route(GEMINI_MODEL, retry=False, gemini_fence=True)
    elif args.action == "provider-v2-continuation":
        independent_continuation(args.model, PROVIDER_COOLDOWN, retry=args.retry, provider_v2=True)
    elif args.action == "kimi-restart":
        independent_continuation(KIMI_NEW, PROVIDER_COOLDOWN, provider_v2=True, kimi_restart=True)
    else:
        run_route(args.model, retry=args.retry)


if __name__ == "__main__":
    main()
