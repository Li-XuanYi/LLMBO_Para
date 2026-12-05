"""Read archived evidence only; never import optimization or solver modules."""

from collections import Counter
import hashlib
import json
from pathlib import Path


BASE = Path("/home/wang/kitty/LLMBO_Para/experiments/01_ablation")
ROOT = BASE / "raw/formal-30seed-60s-3rate-20261120"
SEEDS = (192583, 446704, 993676, 713332, 211290, 644353,
         853734, 845958, 245821, 328096, 711237, 673607)
ARMS = ("A00", "A10", "A01", "A11")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value):
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"), allow_nan=False).encode("utf8")
    return hashlib.sha256(canonical).hexdigest()


def compact(record):
    return {key: record[key] for key in (
        "evaluation_id", "parameters", "objectives", "complete_pair_valid",
        "costs", "source_kind",
    )}


result = {
    "read_only": True,
    "source_summary_sha256": sha(BASE / "analysis/original_30_seeds/summary.json"),
    "archived_word_sha256": sha(BASE / "inputs/ablation_results.docx"),
    "runs": [],
    "pools": [],
}
for seed in SEEDS:
    state = read(ROOT / f"s{seed}/result.json")
    for kind, entry in state["pools"].items():
        directory = Path(entry["run_directory"])
        records = [read(path) for path in
                   sorted((directory / "electrothermal-evaluations").glob("*.json"))]
        provenance = read(directory / "factorial-initialization.json")
        result["pools"].append({
            "seed": seed, "kind": kind, "directory": str(directory.resolve()),
            "selected_ids": entry["selected_ids"],
            "records": [compact(record) for record in records],
            "origins": provenance["origins"],
        })
    for arm in ARMS:
        entry = state["arms"][arm]
        directory = Path(entry["run_directory"])
        config = read(directory / "manifest.json")["config"]
        events = [json.loads(line) for line in
                  (directory / "events.jsonl").read_text(encoding="utf8").splitlines()]
        saved = [event for event in events
                 if event.get("type") == "electrothermal_evaluation_saved"]
        rounds = [read(path) for path in sorted((directory / "mo-rounds").glob("*.json"))]
        by_id = {}
        for event in saved:
            path = directory / event["relative"]
            record = read(path)
            assert record["evaluation_id"] == event["evaluation_id"]
            assert digest(record) == event["content_sha256"]
            by_id[record["evaluation_id"]] = {
                **compact(record), "cached_event": event["cached"],
                "phase": event["phase"], "file": str(path.resolve()),
                "file_sha256": sha(path),
                "attempts": [rate["attempts"] for rate in record["rates"]],
            }
        ordered = []
        for index, event in enumerate(rounds, 1):
            row = by_id[event["evaluation_id"]]
            ordered.append({
                **row, "round": index,
                "selected_index": event["selected_index"],
                "selected_normalized": event["context"]["pool"][event["selected_index"]],
                "pool_size": len(event["context"]["pool"]),
                "weight": event["context"]["scalarization"]["weights"],
            })
        selected_ids = entry["selected_ids"]
        assert len(rounds) == 50
        result["runs"].append({
            "seed": seed, "arm": arm, "directory": str(directory.resolve()),
            "seed_in_config": config["optimization"]["seed"],
            "options": config["optimization"],
            "parameters": config["parameters"],
            "source_pin": read(directory / "source-execution-pin.json"),
            "initial_selected_ids": selected_ids,
            "ordered": ordered,
            "initial_records": [by_id[key] for key in selected_ids],
            "cached_counts_by_phase": dict(Counter(
                f'{event["phase"]}:cached={event["cached"]}' for event in saved)),
        })
print(json.dumps(result, ensure_ascii=True, allow_nan=False))
