"""One recorded real Region probe before an explicitly authorized recovery."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from common import PROJECT, SOURCE, TIMEOUT, read, sha, utc, verify, write


def probe(root, output):
    verify(root)
    if output.exists():
        raise FileExistsError("Recovery probes must retain their own evidence")
    output.mkdir(parents=True)
    sys.path.insert(0, str(PROJECT / "tools"))
    import probe_provider_speed as transport
    transport.LIMIT = float(TIMEOUT)
    credential = read(PROJECT / "private/api.json")
    config = read(root / "base-config.json")["llm"]
    endpoint = credential["url"].rstrip("/").removesuffix("/v1") + "/v1/chat/completions"
    if endpoint != config["endpoint"] or credential["model"] != config["model"]:
        raise ValueError("Frozen provider/model changed")
    directory = next((root / "s564973/A01").glob("*/manifest.json")).parent
    payload_file = directory / "llm/000039.payload.json"
    payload = read(payload_file)
    request_file = directory / "http" / (payload["artifact_task"] + ".request.json")
    body = read(request_file)["body"]
    write(output / "request-body.json", body)
    state = {"started_utc": utc(), "protocol_sha256": sha(root / "protocol.json"),
             "original_payload_sha256": sha(payload_file), "API": 1, "DFN": 0,
             "purpose": "Provider recovery check; never an optimization observation",
             "endpoint": endpoint, "model": config["model"], "timeout_s": TIMEOUT,
             "passed": False, "status": "requesting"}
    write(output / "probe.json", state)
    response = transport.bounded_http(endpoint, credential["key"], body)
    state.update({k: v for k, v in response.items() if k != "body"})
    if response["ok"]:
        try:
            raw = response["body"]
            safe = json.loads(json.dumps(raw).replace(credential["key"], "[REDACTED]"))
            write(output / "response.json", safe)
            choice = raw["choices"][0]
            state.update(reported_model=raw.get("model"), usage=raw.get("usage"),
                         finish_reason=choice.get("finish_reason"))
            if choice.get("finish_reason") != "stop":
                raise ValueError("Unfinished completion")
            sys.path.insert(0, str(SOURCE / "src"))
            from llmbo_para.electrothermal_lgbo_wire import decode_lgbo_action
            reply = json.loads(choice["message"]["content"])
            decode_lgbo_action(reply, payload)
            state.update(passed=True, region_kind=reply["region"]["kind"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            state["validation_error_type"] = type(exc).__name__
    state.update(status="completed", finished_utc=utc())
    write(output / "probe.json", state)
    print(json.dumps(state), flush=True)
    return 0 if state["passed"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raise SystemExit(probe(args.root.resolve(), args.output.resolve()))
