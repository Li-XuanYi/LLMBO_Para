"""Check a supplied gateway's catalog and chat route without logging secrets."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from urllib import error, parse, request


TARGETS = {
    "DeepSeek V4.1 Flash": "deepseek-v4.1-flash",
    "DeepSeek V4 Pro": "deepseek-v4-pro",
    "GPT 6.1 Sol": "gpt-6.1-sol",
    "GLM 5.3 Flash": "glm-5.3-flash",
    "Gemini 4 Hydrogen": "gemini-4-hydrogen",
    "Grok 4.7": "grok-4.7",
    "Kimi K3": "kimi-k3",
    "Claude Opus 5.5": "claude-opus-5-5",
}


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def credentials(path):
    text = path.read_text(encoding="utf-8-sig")
    urls = re.findall(r"https://[^\s\"'<>\uff0c\u3002\uff1b\uff09]+", text)
    keys = re.findall(r"\bsk-[a-zA-Z0-9_-]+", text)
    if len(urls) != 1 or len(keys) != 1:
        raise SystemExit("Expected exactly one HTTPS URL and one key in the credential file.")
    url = parse.urlsplit(urls[0])
    if not url.hostname or url.username or url.password or url.query or url.fragment:
        raise SystemExit("Unsafe or ambiguous gateway URL.")
    root = url.geturl().rstrip("/")
    if root.endswith("/chat/completions"):
        root = root.removesuffix("/chat/completions")
    if not url.path.strip("/"):
        root += "/v1"
    return root, keys[0]


def send(root, key, route, timeout, payload=None):
    headers = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": "LLMBO-Para/1",
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = request.Request(root + route, headers=headers,
                          data=json.dumps(payload).encode() if payload is not None else None)
    start = time.perf_counter()
    status = None
    data = None
    outcome = "ok"
    edge_error_code = None
    try:
        with request.build_opener(NoRedirect).open(req, timeout=timeout) as reply:
            status = reply.status
            data = json.loads(reply.read(2_000_000))
    except error.HTTPError as exc:
        status, outcome = exc.code, "http_error"
        with exc:
            try:
                details = json.loads(exc.read(8192))
                if (isinstance(details, dict) and details.get("cloudflare_error") is True
                        and type(details.get("error_code")) is int):
                    edge_error_code = details["error_code"]
            except (OSError, ValueError):
                pass
    except TimeoutError:
        outcome = "timeout"
    except (error.URLError, OSError):
        outcome = "transport_error"
    except (ValueError, UnicodeError):
        outcome = "invalid_json"
    result = {"http_status": status, "status": outcome, "elapsed_s": round(time.perf_counter() - start, 3)}
    if edge_error_code is not None:
        result["edge_error_code"] = edge_error_code
    return result, data


def normalized(s):
    return str(re.sub(r"[^a-z0-9]", "", s.casefold()))


def clean_label(text, key):
    if isinstance(text, str) and key not in text and len(text) <= 180 and not any(c.isspace() for c in text.strip(" ")):
        return text
    return None


def catalog_matches(ids):
    table = {}
    for label, wanted in TARGETS.items():
        norm = normalized(wanted)
        related = [i for i in ids if norm in normalized(i)]
        route = wanted if wanted in related else None
        table[label] = {"requested": wanted, "candidates": related, "route": route}
    return table


def check_chat(root, key, route, timeout):
    result, data = send(root, key, "/chat/completions", timeout, {
        "model": route,
        "messages": [{"role": "user", "content": 'Reply with exactly this JSON and nothing else: {"ok":true}'}],
        "max_tokens": 128,
        "stream": False,
    })
    if not isinstance(data, dict) or not isinstance(data.get("choices"), list) or not data["choices"]:
        return {**result, "status": "no_choices" if result["status"] == "ok" else result["status"]}
    choice = data["choices"][0]
    if not isinstance(choice, dict):
        return {**result, "status": "invalid_choice"}
    msg = choice.get("message")
    msg = msg if isinstance(msg, dict) else {}
    content = msg.get("content")
    valid_json = False
    if isinstance(content, str):
        try:
            answer = json.loads(content)
            valid_json = answer == {"ok": True} and answer["ok"] is True
        except ValueError:
            pass
    usage = data.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    detail = usage.get("completion_tokens_details")
    detail = detail if isinstance(detail, dict) else {}
    reported = clean_label(data.get("model"), key)
    return {
        **result, "status": "pass" if valid_json else "invalid_smoke_payload",
        "reported_model": reported, "alias_echo": reported == route,
        "finish_reason": clean_label(choice.get("finish_reason"), key),
        "has_content": bool(isinstance(content, str) and content.strip()),
        "has_reasoning": bool(msg.get("reasoning_content") or msg.get("reasoning")),
        "usage": {name: usage.get(name) if type(usage.get(name)) is int else None
                  for name in ("prompt_tokens", "completion_tokens", "total_tokens")},
        "reasoning_tokens": detail.get("reasoning_tokens") if type(detail.get("reasoning_tokens")) is int else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--chat", action="store_true")
    parser.add_argument("--workers", type=int, default=2, choices=(1, 2, 3))
    parser.add_argument("--route-overrides", type=Path, help="JSON mapping from target labels to catalog IDs")
    args = parser.parse_args()
    root, key = credentials(args.credentials_file)
    catalog, data = send(root, key, "/models", args.timeout)
    catalog_ok = isinstance(data, dict) and isinstance(data.get("data"), list)
    ids = sorted({label for item in (data["data"] if catalog_ok else []) if isinstance(item, dict)
                  if (label := clean_label(item.get("id"), key))})
    models = catalog_matches(ids)
    if args.route_overrides:
        overrides = json.loads(args.route_overrides.read_text(encoding="utf-8"))
        for model, route in overrides.items():
            if model not in models or route not in ids:
                raise SystemExit("Route override does not match an available catalog ID.")
            models[model]["route"] = route
    if args.chat:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            jobs = {label: pool.submit(check_chat, root, key, model["route"], args.timeout)
                    for label, model in models.items() if model["route"]}
            for label, model in models.items():
                model["chat_probe"] = jobs[label].result() if label in jobs else {"status": "not_tested_no_unique_route"}
    report = {
        "when_utc": datetime.now(timezone.utc).isoformat(),
        "catalog": {**catalog, "valid_list": catalog_ok, "id_count": len(ids)},
        "probe_timeout_s": args.timeout,
        "probe_chat_retries": 0,
        "upstream_identity_verified": False,
        "models": models,
    }
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="utf-8")
    print(output, end="")


if __name__ == "__main__":
    main()
