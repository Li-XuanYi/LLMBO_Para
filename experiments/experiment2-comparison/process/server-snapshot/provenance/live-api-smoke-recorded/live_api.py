"""One-shot real transport for the comparison smoke tests."""
import hashlib
import json
from pathlib import Path
import stat
import sys
from urllib.parse import urlsplit

LIMIT = 180
ABLATION = "experiments/01_ablation/raw/formal-30seed-60s-3rate-20261120"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class LiveAPI:
    def __init__(self, root):
        path = root / "private/api.json"
        if path.is_symlink() or stat.S_IMODE(path.stat().st_mode) != 0o600:
            raise ValueError("Unexpected permissions for server credential")
        credential = read(path)
        self._key = credential["key"]
        self.model = credential["model"]
        self.endpoint = credential["url"].rstrip("/").removesuffix("/v1") + "/v1/chat/completions"
        parts = urlsplit(self.endpoint)
        frozen = read(root / ABLATION / "base-config.json")["llm"]
        if (not isinstance(self._key, str) or not self._key.strip()
                or parts.scheme != "https" or not parts.hostname or parts.username or parts.password
                or parts.path != "/v1/chat/completions" or parts.query or parts.fragment
                or self.endpoint != frozen["endpoint"] or self.model != frozen["model"]):
            raise ValueError("Server credential and frozen Experiment 1 API configuration differ")
        tools = str(root / "tools")
        sys.path.insert(0, tools)
        try:
            import probe_provider_speed as transport
        finally:
            sys.path.remove(tools)
        self._transport = transport
        self.sent = False
        self.record = {"requested_model": self.model, "timeout_s": LIMIT, "parsed": False}

    def complete(self, messages):
        if self.sent:
            raise RuntimeError("One request per method; retry is disabled")
        body = {"model": self.model, "messages": messages, "stream": False,
                "max_tokens": 8192, "thinking": {"type": "disabled"}}
        self.record.update(prompt_sha256=hashlib.sha256(json.dumps(
            messages, sort_keys=True).encode()).hexdigest())
        self._transport.LIMIT = LIMIT
        self.sent = True
        response = self._transport.bounded_http(self.endpoint, self._key, body)
        self.record.update({k: response[k] for k in ("HTTP", "elapsed_s", "error") if k in response})
        if not response["ok"]:
            raise RuntimeError("Live HTTP request failed; see API telemetry")
        envelope = response["body"]
        if not isinstance(envelope, dict):
            raise ValueError("Unexpected API response envelope")
        model = envelope.get("model")
        usage = envelope.get("usage")
        self.record.update(reported_model=model.replace(self._key, "[REDACTED]")
                           if isinstance(model, str) else None)
        if isinstance(usage, dict):
            self.record["usage"] = {k: usage[k] for k in (
                "prompt_tokens", "completion_tokens", "total_tokens") if type(usage.get(k)) is int}
        choices = envelope.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise ValueError("Expected one completion from API")
        choice = choices[0]
        finish = choice.get("finish_reason")
        self.record["finish_reason"] = finish.replace(self._key, "[REDACTED]") if isinstance(finish, str) else None
        message = choice.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        self.record["content_chars"] = len(content) if isinstance(content, str) else 0
        if finish != "stop" or not isinstance(content, str) or not content.strip():
            raise ValueError("Empty or unfinished API completion")
        return content.strip().replace(self._key, "[REDACTED]")


def battery_preference(api, ledger, losses):
    from llmbo_para.electrothermal_parameters import ELECTROTHERMAL_NAMES
    from llmbo_para.parameters import ParameterSpace
    from prompt import DEFAULT_SYSTEM_PROMPT, build_user_prompt, parse_assistant_response

    archive = Path(__file__).resolve().parents[1] / "config/base-config.json"
    specs = read(archive)["parameters"]
    names = list(ELECTROTHERMAL_NAMES)
    descriptions = ("negative active material volume fraction",
                    "positive active material volume fraction",
                    "negative solid-phase reference diffusivity",
                    "positive solid-phase reference diffusivity",
                    "cell thermal capacitance", "effective cell-to-ambient thermal conductance")
    bounds = {name: (specs[name]["lower"], specs[name]["upper"]) for name in names}
    units = {name: specs[name]["unit"] for name in names}
    space = ParameterSpace.from_bounds(bounds, {n: specs[n]["transform"] for n in names},
                                       units, profile="electrothermal_4e2t")
    parameters = [{"name": name, "bounds": bounds[name], "unit": units[name],
                   "description": meaning} for name, meaning in zip(names, descriptions)]
    history = [{"x": dict(zip(names, space.denormalize(row["x"]))), "loss": loss,
                "note": f"voltage RMSE={row['objectives'][0]:.7g} V, "
                        f"temperature RMSE={row['objectives'][1]:.7g} K"}
               for row, loss in zip(ledger.history, losses, strict=True)]
    prompt = build_user_prompt(
        background="Fit a six-parameter electrothermal DFN to voltage and cell temperature "
                   "at 0.5C, 1C, and 2C over 60 seconds.",
        parameters=parameters,
        objective="Minimize equal-weight augmented Tchebycheff loss: with u=voltage RMSE/0.1 V "
                  "and t=temperature RMSE/1 K, loss=0.5 max(u,t)+0.025(u+t).",
        history=history, batch_q=1, y_key="loss",
        extra_request="Return numeric values in physical units. Start the final answer on its own line.")
    text = api.complete([{"role": "system", "content": DEFAULT_SYSTEM_PROMPT},
                         {"role": "user", "content": prompt}])
    preference = parse_assistant_response(text)
    mode, confidence = preference["mode"], preference["confidence"]
    if mode not in ("point", "region") or not 0 < confidence <= 1:
        raise ValueError("Missing or unusable LGBO preference; fallback disabled")
    keys = ("point",) if mode == "point" else ("lb", "ub")
    compact = {"mode": mode, "confidence": confidence}
    physical = {}
    for key in keys:
        values = preference[key]
        if len(values) != len(names) or any(type(x) not in (int, float) for x in values):
            raise ValueError("LGBO coordinates must be six numeric values")
        compact[key] = list(space.normalize(values))
        physical[key] = values
    if mode == "region" and any(a >= b for a, b in zip(compact["lb"], compact["ub"])):
        raise ValueError("LGBO region must have strictly ordered bounds")
    api.record.update(parsed=True, preference_mode=mode, confidence=confidence,
                      preference_physical=physical)
    return names, compact
