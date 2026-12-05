"""Normalize one JSON fence for routes with archived formatting evidence."""
import json
import re
from pathlib import Path
import shutil
from unittest.mock import patch


MODEL = "claude-opus-5-5"
GEMINI_MODEL = "gemini-4-hydrogen"
FENCE_MODELS = (MODEL, GEMINI_MODEL)
FENCE = re.compile(r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```", re.IGNORECASE | re.DOTALL)


def normalize_envelope(envelope):
    try:
        choice = envelope["choices"][0]
        message = choice["message"]
        content = message["content"]
    except (TypeError, KeyError, IndexError):
        return envelope
    if choice.get("finish_reason") != "stop" or not isinstance(content, str):
        return envelope
    match = FENCE.fullmatch(content.strip())
    if not match:
        return envelope
    body = match[1]
    try:
        if not isinstance(json.loads(body), dict):
            return envelope
    except (ValueError, RecursionError):
        return envelope
    return {
        **envelope, "choices": [
            {**choice, "message": {**message, "content": body}},
            *envelope["choices"][1:],
        ],
    }


def request_worker(spec, payload, run_path, connection):
    from llmbo_para import electrothermal_requests as native

    post_json = native.ChatCompletionsTransport._post_json

    def normalize_post(transport, wire, *, task):
        archive = transport.store
        canonical_path = f"http/{task}.response.json"
        write_json = archive.write_json
        normalized = None

        def record(name, value):
            nonlocal normalized
            if name != canonical_path:
                return write_json(name, value)
            normalized = normalize_envelope(value)
            if normalized is not value:
                write_json(f"http/{task}.provider-envelope.json", value)
            return write_json(name, normalized)

        with patch.object(archive, "write_json", record):
            result = post_json(transport, wire, task=task)
        return result if normalized is None else normalized

    if spec["model"] not in FENCE_MODELS:
        raise ValueError("JSON fence compatibility worker used for an unsupported model")
    with patch.object(native.ChatCompletionsTransport, "_post_json", normalize_post):
        native._chat_request_worker(spec, payload, run_path, connection)


def recover_warmstart(previous, target, seed):
    from functools import partial
    from run_models import SOURCE, read, sha, utc, write
    import sys

    sys.path.insert(0, str(SOURCE / "src"))
    from llmbo_para.electrothermal_audit import audit_electrothermal_run
    from llmbo_para.electrothermal_requests import completion_summary
    from report_models import ablation, core, factorial, phase_data

    old = read(previous / "result.json")
    old_phase = old["phases"]["llm_v3"]
    if old["model"] != MODEL or old["seed"] != seed or old_phase["status"] != "failed_preserved":
        raise ValueError("Not the failed Claude WarmStart")
    phase = previous / "llm_v3"
    source = Path(read(phase / "worker-failure.json")["run_directory"])
    summary = read(source / "electrothermal-summary.json")
    if (source.parent != phase or source.is_symlink()
            or read(source / "audit.json")["issues"] != ["completion evidence differs from raw response"]
            or summary["kind"] != "llm_v3" or summary["status"] != "completed"
            or Path(summary["plan_path"]) != source / "initial-plan.json"
            or sha(summary["plan_path"]) != summary["plan_file_sha256"]
            or not any(o["kind"] == "llm" for o in read(source / "factorial-initialization.json")["origins"])):
        raise ValueError("Archived initialization does not qualify for telemetry-only recovery")

    target.mkdir(exist_ok=False)
    copied = target / "llm_v3" / source.name
    shutil.copytree(source, copied)
    updates = {}
    for envelope in sorted((copied / "http").glob("*.provider-envelope.json")):
        artifact = envelope.name.removesuffix(".provider-envelope.json")
        raw = read(envelope)
        canonical = read(envelope.with_name(artifact + ".response.json"))
        if raw.get("model") != MODEL or raw == canonical or normalize_envelope(raw) != canonical:
            raise ValueError("Normalized envelope differs from the original Claude reply")
        supervision = envelope.with_name(artifact + ".supervision.json")
        sup = read(supervision)
        before = completion_summary(raw, sup["max_tokens"])
        after = completion_summary(canonical, sup["max_tokens"])
        if sup["completion"] != before or {k for k in after if after[k] != before[k]} != {"answer_characters"}:
            raise ValueError("Unexpected completion evidence differences")
        [payload] = [p for p in (copied / "llm").glob("*.payload.json") if read(p)["artifact_task"] == artifact]
        outcome = payload.with_name(payload.name.replace(".payload.json", ".outcome.json"))
        out = read(outcome)
        if out["completion"] != before:
            raise ValueError("Archived request outcome differs from attempt evidence")
        [attempt] = (copied / "gateway-attempts" / artifact).glob("*/http/" + artifact + ".provider-envelope.json")
        attempt_sup = attempt.with_name(artifact + ".supervision.json")
        if read(attempt) != raw or read(attempt_sup) != sup:
            raise ValueError("Provider attempt archive differs from the published response")
        sup["completion"] = out["completion"] = after
        for path, value in ((supervision, sup), (attempt_sup, sup), (outcome, out)):
            write(path, value)
        updates[artifact] = (out["ordinal"], before, after)
    if not updates:
        raise ValueError("Missing original fenced response")
    for name in ("llm", "http-attempts"):
        path = copied / "telemetry" / (name + ".jsonl")
        rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
        for artifact, (ordinal, before, after) in updates.items():
            [row] = [r for r in rows if (r.get("ordinal") == ordinal if name == "llm" else
                    r.get("artifact") == artifact and (r.get("outcome") or {}).get("status") == "completed")]
            if row["outcome"]["completion"] != before:
                raise ValueError("Unexpected archived telemetry before normalization")
            row["outcome"]["completion"] = after
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf8")

    proof = audit_electrothermal_run(copied, deep=True)
    if not proof["passed"]:
        raise ValueError("Recovered initialization failed deep audit: " + str(proof["issues"]))
    write(copied / "audit.json", proof)
    worker = dict(summary, run_directory=str(copied), plan_path=str(copied / "initial-plan.json"),
                  audit_passed=True)
    status = {"status": "completed", "worker": worker, "wall_s": old["elapsed_s"],
              "charges": old_phase["charges"], "recovered_from": str(previous)}
    with patch.object(core, "verify_objectives", partial(core.verify_objectives, rates=ablation.RATES)):
        factorial.verify_pool(worker)
    phase_data(status, MODEL, seed, "llm_v3")
    write(target / "recovery.json", {"utc": utc(), "original_result_sha256": sha(previous / "result.json"),
          "original_audit_sha256": sha(source / "audit.json"), "corrected_fields": "completion.answer_characters",
          "source_run": str(source), "audit": proof, "additional_charges": {"DFN": 0, "API": 0}})
    write(target / "result.json", {"seed": seed, "model": MODEL, "status": "initialization_recovered",
                                  "phases": {"llm_v3": status}})
