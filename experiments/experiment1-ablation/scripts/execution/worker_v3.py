"""Retry gateway failures without changing the frozen per-round Region request."""
import json
from pathlib import Path
import shutil
import time
from unittest.mock import patch

from common import append, read, write
import worker
import worker_v2

REGION = "region_preference_electrothermal"
GATEWAY = (502, 503, 504)
BACKOFF = (3, 8)
MAX_ATTEMPTS = len(BACKOFF) + 1
_worker_entry = worker.worker_entry


class AttemptArchive:
    def __init__(self, path):
        self.path = path
        path.mkdir(parents=True, exist_ok=False)

    def write_json(self, name, value):
        write(self.path / name, value)

    def publish(self, store):
        directory = Path(store.path)
        for path in (self.path / "http").iterdir():
            target = directory / "http" / path.name
            target.parent.mkdir(exist_ok=True)
            with path.open("rb") as source, target.open("xb") as dest:
                shutil.copyfileobj(source, dest)
        events = self.path / "events.jsonl"
        if events.exists():
            for line in events.read_text(encoding="utf8").splitlines():
                store.append_event(json.loads(line))


def post_with_retries(native_post, transport, payload, deadline, charge_retry):
    store = transport.store
    artifact = payload["artifact_task"]
    attempt_dir = Path(store.path) / "gateway-attempts" / artifact
    for attempt in range(1, MAX_ATTEMPTS + 1):
        archive = AttemptArchive(attempt_dir / str(attempt))
        if attempt > 1:
            charge_retry(attempt)
        transport.store = archive
        transport.last_request_diagnostic = None
        try:
            result = native_post(transport, payload, deadline=deadline)
        except Exception:
            diagnostic = transport.last_request_diagnostic
            if (diagnostic and diagnostic.get("reason") == "http_error"
                    and diagnostic.get("http_status") in GATEWAY and attempt <= len(BACKOFF)
                    and (deadline is None or time.monotonic() + BACKOFF[attempt - 1] < deadline)):
                time.sleep(BACKOFF[attempt - 1])
                continue
            archive.publish(store)
            raise
        else:
            archive.publish(store)
            return result
        finally:
            transport.store = store


def protect_controller(controller):
    from llmbo_para.electrothermal_requests import (
        BoundedChatCompletionsTransport, LLMRequestFailure,
    )

    guarded = worker_v2.protect_controller(controller).request
    native_post = BoundedChatCompletionsTransport.post

    def request(payload, **kwargs):
        if controller.is_mock or payload.get("task") != REGION:
            return guarded(payload, **kwargs)
        store = kwargs["store"]
        budget = controller.execution_budget
        ordinal = controller.requests
        internal_error = None

        def post(transport, body, *, deadline=None):
            nonlocal internal_error
            try:
                return post_with_retries(native_post, transport, body, deadline, lambda attempt:
                    budget.charge_api(f"{store.run_id}:llm:{ordinal}:gateway-retry:{attempt}"))
            except LLMRequestFailure:
                raise
            except Exception as exc:
                internal_error = exc
                raise

        try:
            with patch.object(BoundedChatCompletionsTransport, "post", post):
                return guarded(payload, **kwargs)
        finally:
            if internal_error is not None:
                raise internal_error

    controller.request = request
    return controller


def worker_entry(spec, connection):
    with patch.object(worker, "protect_controller", protect_controller):
        _worker_entry(spec, connection)


def gateway_attempts(directory, payload):
    """Verify that physical attempts used the identical wire request."""
    artifact = payload["artifact_task"]
    attempt_dir = directory / "gateway-attempts" / artifact
    if not attempt_dir.exists():
        return []
    paths = sorted(attempt_dir.iterdir())
    if not 1 <= len(paths) <= MAX_ATTEMPTS or [p.name for p in paths] != [
            str(i) for i in range(1, len(paths) + 1)]:
        raise ValueError("Gateway attempt sequence differs")
    canonical = directory / "http"
    terminal_request = canonical / (artifact + ".request.json")
    terminal_body = read(terminal_request)["body"] if terminal_request.exists() else None
    outcomes = []
    for index, path in enumerate(paths, 1):
        files = path / "http"
        evidence = read(files / (artifact + ".supervision.json"))
        request = files / (artifact + ".request.json")
        if request.exists() and terminal_body is not None and read(request)["body"] != terminal_body:
            raise ValueError("Gateway retry changed the wire request")
        if index < len(paths):
            if evidence["reason"] != "http_error" or evidence["http_status"] not in GATEWAY:
                raise ValueError("A non-gateway failure was retried")
            if not request.is_file() or not evidence["http_request_started"]:
                raise ValueError("Gateway failure is missing request evidence")
        elif any((canonical / p.name).read_bytes() != p.read_bytes() for p in files.iterdir()):
            raise ValueError("Canonical HTTP artifacts differ from the final attempt")
        outcomes.append(evidence)
    return outcomes
