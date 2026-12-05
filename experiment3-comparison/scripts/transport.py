"""Experiment-local retry and route audit; leave the f1101 wire parser intact."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import os
from pathlib import Path
import time
from unittest.mock import patch

from common import append, read, utc, write
from worker_v3 import AttemptArchive


BACKOFF = (3, 8, 15, 25, 40)


def retryable(diagnostic):
    status = diagnostic.get("http_status")
    return (status in (408, 429) or type(status) is int and 500 <= status <= 599
            or diagnostic.get("reason") in ("transport_error", "timeout", "deadline_exceeded"))


def retry_delay(archive, artifact, default):
    try:
        headers = read(archive.path / "http" / (artifact + ".error.json")).get("headers", {})
        value = next(str(v) for k, v in headers.items() if k.lower() == "retry-after")
        try:
            wait = float(value)
        except ValueError:
            wait = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        return min(60, max(default, wait))
    except (OSError, TypeError, AttributeError, ValueError, StopIteration, OverflowError):
        return default


def post_with_retries(native_post, transport, payload, *, deadline, charge, expected_models):
    from llmbo_para.electrothermal_requests import LLMRequestFailure

    store = transport.store
    artifact = payload["artifact_task"]
    for index in range(len(BACKOFF) + 1):
        if index:
            charge(index + 1)
        archive = AttemptArchive(Path(store.path) / "gateway-attempts" / artifact / str(index + 1))
        transport.store = archive
        transport.last_request_diagnostic = None
        started = time.monotonic()
        try:
            result = native_post(transport, payload, deadline=deadline)
        except LLMRequestFailure:
            diagnosis = transport.last_request_diagnostic or {}
            wait = retry_delay(archive, artifact, BACKOFF[index]) if index < len(BACKOFF) else None
            repeat = wait is not None and retryable(diagnosis) and (
                deadline is None or time.monotonic() + wait < deadline)
            append(Path(store.path) / "telemetry" / "http-attempts.jsonl", {
                "artifact": artifact, "attempt": index + 1, "outcome": diagnosis,
                "elapsed_s": time.monotonic() - started, "backoff_s": wait if repeat else 0,
                "utc": utc(),
            })
            if not repeat:
                archive.publish(store)
                raise
        else:
            raw = read(archive.path / "http" / (artifact + ".response.json"))
            reported_model = raw.get("model")
            append(Path(store.path) / "telemetry" / "http-attempts.jsonl", {
                "artifact": artifact, "attempt": index + 1, "outcome": transport.last_request_diagnostic,
                "reported_model": reported_model, "elapsed_s": time.monotonic() - started,
                "backoff_s": 0, "utc": utc(),
            })
            archive.publish(store)
            if reported_model not in expected_models:
                raise RuntimeError("EXP3_PAUSE unexpected response model identity")
            return result
        finally:
            transport.store = store
        time.sleep(wait)


def guard(controller, *, expected_models, invalid_limit, timeout_s=300):
    from llmbo_para.electrothermal_requests import BoundedChatCompletionsTransport, LLMRequestFailure
    from claude_chat import FENCE_MODELS, request_worker
    from glm_dns import ENDPOINT, ENV_DNS_FALLBACK, request_worker as glm_dns_worker

    native_request = controller.request
    native_post = BoundedChatCompletionsTransport.post
    invalid = 0

    def request(payload, **kwargs):
        nonlocal invalid
        store = kwargs["store"]
        ordinal = controller.requests
        internal_error = None

        def post(transport, body, *, deadline=None):
            nonlocal internal_error
            try:
                def send():
                    return post_with_retries(native_post, transport, body, deadline=deadline,
                        charge=lambda attempt: controller.execution_budget.charge_api(
                            f"{store.run_id}:llm:{ordinal}:retry:{attempt}"),
                        expected_models=expected_models)

                if transport.model in FENCE_MODELS:
                    with patch.object(transport, "_request_worker", return_value=request_worker):
                        return send()
                if (transport.model == "glm-5.3-flash" and transport.endpoint == ENDPOINT
                        and os.environ.get(ENV_DNS_FALLBACK) == "1"):
                    with patch.object(transport, "_request_worker", return_value=glm_dns_worker):
                        return send()
                return send()
            except LLMRequestFailure:
                raise
            except Exception as exc:
                internal_error = exc
                raise

        started = time.monotonic()
        try:
            if controller.is_mock:
                answer = native_request(payload, **kwargs)
            else:
                with patch.object(BoundedChatCompletionsTransport, "post", post):
                    answer = native_request(payload, **kwargs)
        finally:
            outcome = controller.last_request_outcome or {}
            bad = answer is None if "answer" in locals() else True
            bad = bad or outcome.get("status") in ("failed", "skipped")
            invalid += int(bad)
            append(store.path / "telemetry" / "llm.jsonl", {
                "ordinal": outcome.get("ordinal"), "elapsed_s": time.monotonic() - started,
                "invalid": bad, "outcome": outcome, "utc": utc(),
            })
            write(store.path / "provider-validity.json", {
                "request_count": controller.requests, "cumulative_invalid": invalid,
                "stop_at_cumulative_invalid": invalid_limit, "timeout_s": timeout_s,
                "latest_invalid": bad, "latest_reason": outcome.get("reason"),
            })
            if internal_error is not None:
                raise internal_error
        if outcome.get("http_status") in (400, 401, 402, 403, 404, 422):
            raise RuntimeError("EXP3_PAUSE permanent gateway response " + str(outcome["http_status"]))
        if invalid >= invalid_limit:
            raise RuntimeError("EXP3_PAUSE terminal invalid-response limit exceeded for this seed phase")
        return answer

    controller.request = request
    return controller
