"""Linux isolation and observation hooks around unchanged f1101 experiments."""
from __future__ import annotations

import os
from pathlib import Path
import signal
import sys
import time

from common import SOURCE, append, read, utc, write


def protect_controller(controller):
    native_request = controller.request
    invalid = 0

    def request(*args, **kwargs):
        nonlocal invalid
        started = time.perf_counter()
        reply = native_request(*args, **kwargs)
        outcome = controller.last_request_outcome or {}
        bad = reply is None or outcome.get("status") in ("failed", "skipped")
        invalid += int(bad)
        store = kwargs["store"]
        append(store.path / "telemetry/llm.jsonl", {
            "ordinal": outcome.get("ordinal"), "elapsed_s": time.perf_counter() - started,
            "invalid": bad, "outcome": outcome, "utc": utc(),
        })
        write(store.path / "provider-validity.json", {
            "request_count": controller.requests, "cumulative_invalid": invalid,
            "stop_at_cumulative_invalid": 6, "timeout_s": 180,
            "latest_invalid": bad, "latest_reason": outcome.get("reason"),
        })
        if outcome.get("http_status") in (401, 402, 403) or outcome.get("reason") == "missing_credential":
            raise RuntimeError("Provider authentication or billing refused")
        if invalid >= 6:
            raise RuntimeError("Six cumulative invalid LLM replies; campaign stopped")
        return reply

    controller.request = request
    return controller


def worker_entry(spec, connection):
    os.setsid()
    connection.send(("ready", os.getpid()))
    if connection.recv() != ("go", None):
        raise RuntimeError("Worker start acknowledgement differs")
    sys.path[:0] = [str(SOURCE / "scripts"), str(SOURCE / "src")]
    import et_factorial_worker as native

    original_config = native.config_for
    original_controller = native._controller
    original_initial, original_formal = native.initialize_pool, native.run_formal

    def config_for(base, **kwargs):
        cfg = original_config(base, **kwargs)
        cfg["budgets"]["max_solver_calls"] = (
            0 if kwargs["software"] else
            len(cfg["fit_rates"]) * (kwargs["rounds"] if kwargs["kind"] == "arm" else 64))
        return cfg

    def controller(*args, **kwargs):
        return protect_controller(original_controller(*args, **kwargs))

    def observed(operation):
        def run(*args):
            store, backend = args[2], args[-1]
            backend.execution_budget = None
            from llmbo_para.mo_optimizer import Matern52GP
            fit = Matern52GP.fit
            counter = 0

            def timed_fit(gp, *values, **kwargs):
                nonlocal counter
                counter += 1
                tick = time.perf_counter()
                status = "failed"
                try:
                    result = fit(gp, *values, **kwargs)
                    status = "completed"
                    return result
                finally:
                    append(store.path / "telemetry/gp-fit.jsonl", {
                        "ordinal": counter, "elapsed_s": time.perf_counter() - tick,
                        "status": status, "utc": utc(),
                    })

            Matern52GP.fit = timed_fit
            started = time.perf_counter()
            try:
                result = operation(*args)
                write(store.path / "telemetry/compute.json", {
                    "elapsed_s_before_deep_audit": time.perf_counter() - started,
                    "GP_fits": counter, "utc": utc(),
                    "hook": "wall-clock observer; numerical source and returns unchanged",
                })
                return result
            finally:
                Matern52GP.fit = fit
        return run

    native.config_for = config_for
    native._controller = controller
    native.initialize_pool = observed(original_initial)
    native.run_formal = observed(original_formal)
    native.run_worker(spec, connection)


def supervise(spec, budget, progress, campaign, *, allow_stop=False):
    import multiprocessing
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()
    process = context.Process(target=worker_entry, args=(spec, child), daemon=False)
    process.start()
    child.close()
    group_ready, last_update = False, 0.
    result = None
    try:
        while time.monotonic() < spec["deadline"]:
            if (campaign / "STOP.json").exists() and not allow_stop:
                raise RuntimeError("Campaign stop flag set by another failed arm")
            if parent.poll(.2):
                kind, value = parent.recv()
                if kind == "ready":
                    if value != process.pid:
                        raise RuntimeError("Worker PID differs")
                    group_ready = True
                    parent.send(("go", None))
                elif kind in ("charge", "require"):
                    budget.charge(*value) if kind == "charge" else budget.require(value)
                    parent.send(("ok", None))
                elif kind == "result":
                    result = value
                    process.join(5)
                    if process.exitcode != 0:
                        raise RuntimeError("Worker did not exit cleanly")
                    return result
                elif kind == "error":
                    failure = read(Path(spec["output"]) / "worker-failure.json")
                    raise RuntimeError(failure["error_type"] + ": " + failure["reason"])
                else:
                    raise RuntimeError("Unknown worker event")
            if not process.is_alive() and not parent.poll():
                raise RuntimeError("Worker exited without a result")
            if time.monotonic() - last_update >= 10:
                last_update = time.monotonic()
                runs = list(Path(spec["output"]).glob("*/manifest.json"))
                rounds = len(list((runs[0].parent / "mo-rounds").glob("*.json"))) if runs else 0
                update = {"phase": spec["label"], "rounds": rounds, "PID": process.pid,
                          "counts": budget.counts(), "utc": utc()}
                write(progress, update)
        raise TimeoutError("Phase exceeded its frozen wall-clock limit")
    finally:
        if process.is_alive():
            if group_ready:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            else:
                process.terminate()
            process.join(5)
            if process.is_alive():
                if group_ready:
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                process.join(5)
        parent.close()
