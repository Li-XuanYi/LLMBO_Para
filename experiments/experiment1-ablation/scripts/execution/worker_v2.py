"""Apply the updated phase error limit through the original worker."""
from pathlib import Path
import time
from unittest.mock import patch

from common import TIMEOUT, append, utc, write
import worker

INVALID_LIMIT = 10
_worker_entry = worker.worker_entry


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
        directory = kwargs["store"].path
        append(directory / "telemetry/llm.jsonl", {
            "ordinal": outcome.get("ordinal"), "elapsed_s": time.perf_counter() - started,
            "invalid": bad, "outcome": outcome, "utc": utc(),
        })
        write(directory / "provider-validity.json", {
            "request_count": controller.requests, "cumulative_invalid": invalid,
            "stop_at_cumulative_invalid": INVALID_LIMIT, "timeout_s": TIMEOUT,
            "latest_invalid": bad, "latest_reason": outcome.get("reason"),
        })
        if outcome.get("http_status") in (401, 402, 403) or outcome.get("reason") == "missing_credential":
            raise RuntimeError("Provider authentication or billing refused")
        if invalid >= INVALID_LIMIT:
            raise RuntimeError("Ten cumulative invalid LLM replies; seed isolated")
        return reply

    controller.request = request
    return controller


def worker_entry(spec, connection):
    with patch.object(worker, "protect_controller", protect_controller):
        _worker_entry(spec, connection)


def supervise(spec, budget, progress, campaign):
    with patch.object(worker, "worker_entry", worker_entry):
        return worker.supervise(spec, budget, progress, Path(campaign) / "recovery-v2")
