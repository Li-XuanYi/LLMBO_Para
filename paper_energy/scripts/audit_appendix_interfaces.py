"""Extract archived contracts and verify them against the final protocol pins."""
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
FROZEN = ROOT / "evidence/method_snapshot/frozen_f1101"
OUT = ROOT / "evidence/appendix_interfaces"
ARCHIVE = WORKSPACE / "LLMBO_Para_latest_20261111/restored_experiments/runs/f1101"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def compact_json(value, level=0):
    """Keep scalar schema leaves compact without changing any JSON values."""
    compact = json.dumps(value, ensure_ascii=True, separators=(", ", ": "))
    if len(compact) + level * 2 <= 64:
        return compact
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            parts.append("  " * (level + 1) + json.dumps(key) + ": " + compact_json(item, level + 1))
        return "{\n" + ",\n".join(parts) + "\n" + "  " * level + "}"
    if isinstance(value, list):
        return "[\n" + ",\n".join("  " * (level + 1) + compact_json(item, level + 1) for item in value) + "\n" + "  " * level + "]"
    return compact


def main():
    OUT.mkdir(exist_ok=True)
    protocol = read(WORKSPACE / "outputs/experiment2_comparison_20261122/source/protocol.json")
    backend = read(WORKSPACE / "experiments/03_llm_comparison/design.json")
    checked = []
    for path in sorted(FROZEN.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(FROZEN).as_posix()
        expected = protocol["source_hashes"].get(relative)
        if expected:
            actual = digest(path)
            assert actual == expected, (relative, expected, actual)
            checked.append({"file": relative, "sha256": actual, "matches_final_protocol": True})
    assert len(checked) >= 10
    assert backend["source_fingerprint"] == protocol["source_fingerprint"]
    requests = {
        "warmstart": ARCHIVE / "s872104-llm_v3/20261101T055315Z_cb80e77f1d7c_1ac324c2/http/warm_start_electrothermal_request_a.request.json",
        "regional": ARCHIVE / "s872104-A11/20261101T061131Z_26c53ffbddb4_76784095/http/region_preference_electrothermal_request_a.request.json",
    }
    sources = {}
    for stage, path in requests.items():
        body = read(path)["body"]
        prompt_name = ("warm_start_candidates_electrothermal.txt" if stage == "warmstart"
                       else "region_preference_lgbo_v2_electrothermal.txt")
        prompt_path = FROZEN / "src/llmbo_para/prompts" / prompt_name
        prompt_text = prompt_path.read_text(encoding="utf-8")
        system_text = body["messages"][0]["content"]
        json_suffix = "\nReturn exactly one JSON object matching the supplied response contract."
        assert system_text in {prompt_text, prompt_text + json_suffix}, stage
        payload = json.loads(body["messages"][1]["content"])
        schema = payload["response_contract"]
        if stage == "regional":
            assert schema["properties"]["request_id"]["const"] == payload["request_id"]
            schema["properties"]["request_id"]["const"] = "<current-request-sha256>"
        target = OUT / (stage + "_response_schema.json")
        target.write_text(compact_json(schema) + "\n", encoding="ascii")
        assert read(target) == schema
        sources[stage] = {
            "source": str(path), "sha256": digest(path),
            "static_prompt_file": prompt_name, "static_prompt_sha256": digest(prompt_path),
            "archived_system_matches_static_prompt": True,
            "json_mode_suffix_appended": system_text == prompt_text + json_suffix,
            "historical_fit_rates": payload["fit_rates"],
            "schema_sha256": digest(target),
            "note": "Historical request supplies the interface, not evidence of final three-rate execution. Final protocol pins the same source code.",
        }
    result = {"verified_on": "2026-12-06", "source_fingerprint": protocol["source_fingerprint"],
              "backend_source_fingerprint_matches": True, "checked_files": checked,
              "archived_contract_sources": sources,
              "final_fit_rates": backend["fit_rates"],
              "backend_transport": backend["transport"]}
    (OUT / "consistency_check.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"matched_pinned_files": len(checked), "schemas_extracted": 2,
                      "final_fit_rates": backend["fit_rates"], "source_fingerprint": protocol["source_fingerprint"]}))


if __name__ == "__main__":
    main()
